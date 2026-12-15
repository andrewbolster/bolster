"""Universal Credit (UC) Statistics.

Provides access to the Department for Communities (DfC) quarterly *Universal Credit
statistics* for Northern Ireland: monthly claimants (in total, by local government
district and by age band), a claimant age-by-gender snapshot, monthly household
series (households, family types, average payments, new claim advances and sanctions),
the Move to UC (legacy-benefit migration) notification and claim tables, the benefit cap tables, the monthly
claimants in each conditionality regime, households with each additional element, households receiving
housing support (and whom it is paid to) and the Local Housing Allowance by Broad Rental Market Area.

Data Source:
    **Topic page**:
    https://www.communities-ni.gov.uk/articles/universal-credit-statistics

    The topic page links one publication page per release
    (``/publications/universal-credit-statistics-<month>-<year>``); each publication
    page links a supplementary-tables workbook (``.ods``; ``.xlsx`` in 2022). Releases
    are quarterly (February, May, August, November) and the ``release`` identifier used
    throughout is the ``"YYYY-MM"`` month in the publication slug, which is also the
    latest month of every series in that workbook.

Update Frequency: Quarterly
Geographic Coverage: Northern Ireland, by local government district
Reference Period: monthly series from the start of the window to the release month. Workbooks
    up to February 2026 start in October 2017 (the NI roll-out); from May 2026 the window is
    the five years to the release month (the May and August 2026 claimant series start in May and August 2021).
    Earlier windows are reached with the ``release`` argument. The workbooks do not explain the change of window,
    so a series pulled from different releases covers different months.

.. note::
    **Table numbers drift between releases** (the district table is "Table 5c" up to the
    August 2024 workbook, "Table 07" in the 2025-26 workbooks). Tables are located by
    their *title* text, never by number, and a release that lacks a requested table (or
    uses another layout, such as the November 2021 workbook) raises
    :class:`UCTableNotFoundError` naming the release rather than being skipped.

.. note::
    Counts are rounded to the nearest 10, so district and age columns need not add up
    exactly to the published ``Total Claimants``. Suppressed cells (``-``) are parsed to
    ``NaN``, never zero. Any other non-numeric cell raises :class:`UCDataError`.

.. note::
    UC claimants include people in work on low earnings, so the caseload is not an
    unemployment measure. The extract-date workbook read by
    :func:`bolster.data_sources.dfc.benefit_statistics_summary.get_claimants_by_extract_date`
    carries the legacy benefits, not Universal Credit.

.. note::
    **The monthly series do not mark the migration of legacy-benefit claimants.** The workbook says UC "began
    rolling out on a phased geographical basis in Northern Ireland on 27 September 2017" and that "Roll out for
    new claims in Northern Ireland completed on 5 December 2018", and that UC "replaces six existing benefits and
    tax credits; Income-based Jobseekers Allowance, Income-related Employment and Support Allowance, Income
    Support, Working Tax Credit, Child Tax Credit and Housing Benefit". Its Move to UC tables (see below) start in
    October 2023; no monthly claimant, household or district series carries a marker for that period, so growth
    in them is not separated into new claims and migrated claims.

.. note::
    The Move to UC tables are cumulative snapshots at the release month (October 2023 onwards),
    not monthly series, and exist from the May 2024 workbook; earlier releases raise
    :class:`UCTableNotFoundError`. Their layout changed in February 2025 and the publisher revised
    the counting method in February 2026, so figures for the same snapshot are not comparable
    across that revision. The benefit cap tables exist from the August 2025 workbook.

.. note::
    The workbooks describe all of these as experimental statistics that are subject to revision in any
    future release (retrospective actions, ongoing quality assurance), and the latest months are
    revised between releases (the same month can differ by a few hundred in consecutive workbooks). No
    figure is flagged provisional cell by cell. The August 2026 workbook also notes that the method for
    households with no additional elements was revised, so that series is not comparable with workbooks
    published before the revision. The additional element published as "Limited Capability for Work"
    up to February 2026 is headed "LCWRA" from May 2026; columns are kept as published. The Local
    Housing Allowance table (August 2025 workbook onwards) is a snapshot by Broad Rental Market Area,
    which is not a local government district and carries no ``lgd_code``.

Example:
    >>> from bolster.data_sources.dfc import universal_credit as uc
    >>> df = uc.get_claimants_by_lgd()
    >>> {"month", "lgd_code", "lgd_name", "claimants"} <= set(df.columns)
    True
"""

import logging
import re
from typing import TYPE_CHECKING, Literal, cast

import numpy as np
import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.geography import LGDS, UnknownLGDError, lgd_code, lgd_name
from bolster.utils.text import MONTH_TOKEN_PATTERN, clean_column_name, month_number
from bolster.utils.timestamps import as_timestamp
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

from .personal_independence_payment import Sheets, read_sheets

if TYPE_CHECKING:
    from bs4.element import Tag

logger = logging.getLogger(__name__)

SITE_URL = "https://www.communities-ni.gov.uk"
_PAGE_URL = f"{SITE_URL}/articles/universal-credit-statistics"

_PAGE_SLUG_RE = re.compile(
    rf"/publications/universal-credit-statistics-({MONTH_TOKEN_PATTERN})-(\d{{4}})/?$",
    re.IGNORECASE,
)

# Publications are quarterly and a release is never revised in place
_CACHE_TTL_HOURS = 24 * 90

_downloader = CachedDownloader("dfc_uc_statistics", timeout=60)

# The eleven local government districts, as NISRA names them
LGD_NAMES: tuple[str, ...] = tuple(sorted(d.name for d in LGDS))

# Table titles, matched on lowercase text after the "Table N -" prefix and any note marker are removed
_TABLE_TITLES: dict[str, tuple[re.Pattern[str], str]] = {
    "claimants": (re.compile(r"^claimants on universal credit"), "claimants on universal credit"),
    "households": (re.compile(r"^households on universal credit"), "households on universal credit"),
    "family_types": (
        re.compile(r"^households by family type \(in payment\)"),
        "households by family type (in payment)",
    ),
    "average_payment": (
        re.compile(r"^average \(mean\) payment by family type"),
        "average (mean) payment by family type",
    ),
    "advances": (
        re.compile(r"^households who availed of a new claim advance(?!\s+by)"),
        "households who availed of a new claim advance",
    ),
    "sanctions": (
        re.compile(r"^number of claimants with payment amount reduced due to a uc sanction"),
        "number of claimants with payment amount reduced due to a UC sanction",
    ),
}
_TITLE_LGD = (re.compile(r"^claimants by local government districts?"), "claimants by local government districts")
_TITLE_AGE = (re.compile(r"^claimants by age(?!\s+and)"), "claimants by age")
_TITLE_AGE_SEX = (re.compile(r"^claimants by age and gender"), "claimants by age and gender")

_TITLE_MOVE_NOTIFICATIONS = (re.compile(r"^'?move to uc'? notifications"), "move to UC notifications")
_TITLE_MOVE_CLAIMS = (re.compile(r"^'?move to uc'? (?:claims|household claim rate)"), "move to UC claims")

_CAP_TITLES: dict[str, tuple[re.Pattern[str], str]] = {
    "households": (re.compile(r"^households capped(?!\s+by)"), "households capped"),
    "average_amount": (re.compile(r"^average amount capped"), "average amount capped"),
    "amount_bands": (re.compile(r"^amount capped in bandings"), "amount capped in bandings"),
    "children": (
        re.compile(r"^number of children in capped households"),
        "number of children in capped households",
    ),
    "family_type": (re.compile(r"^family type\b"), "family type"),
    "supplementary_payments": (
        re.compile(r"^individuals receiving a benefit cap administrative welfare supplementary payment"),
        "individuals receiving a benefit cap administrative welfare supplementary payment",
    ),
}
_TITLE_CONDITIONALITY = (
    re.compile(r"^number of claimants in each conditionality regime"),
    "number of claimants in each conditionality regime",
)
_ELEMENT_TITLES: dict[str, tuple[re.Pattern[str], str]] = {
    "households": (
        re.compile(r"^households in payment with additional elements"),
        "households in payment with additional elements",
    ),
    "average_amount": (
        re.compile(r"^average element amount for households in payment"),
        "average element amount for households in payment",
    ),
}
_HOUSING_TITLES: dict[str, tuple[re.Pattern[str], str]] = {
    "support": (
        re.compile(r"^households \(in payment\) receiving housing support"),
        "households (in payment) receiving housing support",
    ),
    "payment_route": (
        re.compile(r"^households \(in payment\) where support payments made direct"),
        "households (in payment) where support payments made direct to landlord or to claimant",
    ),
    "social_payment_route": (
        re.compile(r"^social rental sector households by payment"),
        "social rental sector households by payment direct to landlord or to claimant",
    ),
    "private_payment_route": (
        re.compile(r"^private rental sector households by payment"),
        "private rental sector households by payment direct to landlord or to claimant",
    ),
}
_TITLE_LHA = (
    re.compile(r"^number of households receiving lha by broad rental market area"),
    "number of households receiving LHA by broad rental market area",
)
_TITLE_CAP_LGD = (
    re.compile(r"^number of households capped by local government districts?"),
    "number of households capped by local government district",
)

SeriesName = Literal["claimants", "households", "family_types", "average_payment", "advances", "sanctions"]

ElementMeasure = Literal["households", "average_amount"]

HousingSeriesName = Literal["support", "payment_route", "social_payment_route", "private_payment_route"]

BenefitCapSeriesName = Literal[
    "households", "average_amount", "amount_bands", "children", "family_type", "supplementary_payments"
]

# Row labels of the Move to UC notifications table; releases differ in case and wording
_MOVE_STATUSES = {
    "total": "Total notifications",
    "total notifications": "Total notifications",
    "claim still to be made": "Claim still to be made",
    "process stopped": "Process stopped",
    "claim pending": "Claim pending",
    "claim closed (before verification)": "Claim closed (before verification)",
    "claim to uc": "Claim to UC",
    "claimed uc": "Claim to UC",
}
_MOVE_NOTIFICATION_COLUMNS = (
    ("notifications_sent", "notifications sent"),
    ("households", "all households"),
    ("households_deadline_reached", "households that had reached"),
    ("households_deadline_not_reached", "households that had not reached"),
)
_MOVE_HOUSEHOLD_TYPES = ("Single", "Couple", "All")
_DEADLINE_LONG_RE = re.compile(rf"(\d{{1,2}})\s+({MONTH_TOKEN_PATTERN})\s+(\d{{4}})", re.IGNORECASE)
_DEADLINE_SHORT_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2})\b")

# Columns of the monthly frames that must add up to a published total: (parts, total)
_BREAKDOWNS: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        (
            "no_work_requirements",
            "planning_for_work",
            "preparing_for_work",
            "searching_for_work",
            "working_with_requirements",
            "working_no_requirements",
        ),
        "total_claimants",
    ),
    (("no_housing_support", "housing_support"), "total_households"),
    (("direct_to_landlord", "paid_to_claimant"), "total_households"),
)
_LHA_COLUMNS = (
    ("households_receiving_lha", "number of households receiving lha"),
    ("households_with_shortfall", "number of households with shortfall"),
    ("median_monthly_shortfall", "median monthly shortfall"),
)
_LHA_TOTAL_LABELS = frozenset({"total", "total (ni)", "northern ireland"})
_NI_SUFFIX_RE = re.compile(r"\s*\(NI\)$")

# Published labels for claimants whose district or age is not known
_UNALLOCATED = frozenset({"unknown", "na", "not listed", "not known"})

# Cells that mean "no value published"
_SUPPRESSED = frozenset({"", "-", "–", "—", "*", "x", "c", "z", ":", "..", "n/a", "[x]", "[c]", "[z]"})
_NOTE_MARKER_RE = re.compile(r"\s*[\[{][^\]}]*[\]}]")
_TABLE_PREFIX_RE = re.compile(r"^table\s+\w+\s*[-–:.]\s*", re.IGNORECASE)
_AT_MONTH_RE = re.compile(rf"\bat\s+({MONTH_TOKEN_PATTERN})\s+(\d{{4}})", re.IGNORECASE)
_AGE_LABEL_RE = re.compile(r"^(\d+)\s*-\s*(\d+)$")

# Counts are published rounded to this multiple
ROUNDING = 10


class UCDataError(Exception):
    """Base exception for Universal Credit statistics errors."""

    pass


class UCDataNotFoundError(UCDataError):
    """Raised when a publication, workbook or release cannot be located or downloaded."""

    pass


class UCTableNotFoundError(UCDataError):
    """Raised when a release's workbook has no table with the requested title or layout."""

    pass


class UCValidationError(UCDataError):
    """Raised when parsed data fails validation."""

    pass


# download_file(url, cache_ttl_hours=_CACHE_TTL_HOURS, force_refresh=False) -> Path,
# raising UCDataNotFoundError in place of DownloadError.
download_file = bind_download_file(_downloader, UCDataNotFoundError, _CACHE_TTL_HOURS)


# ---------------------------------------------------------------------------
# Publication discovery
# ---------------------------------------------------------------------------


def list_publications(force_refresh: bool = False) -> list[dict]:
    """List the quarterly releases linked from the DfC topic page, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dicts with ``release`` (``"YYYY-MM"``), ``year``, ``month`` and ``url`` (the publication page).

    Raises:
        UCDataNotFoundError: If the topic page cannot be fetched or lists no releases.
    """
    try:
        soup = fetch_soup(_PAGE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise UCDataNotFoundError(f"Could not fetch {_PAGE_URL}: {e}") from e

    publications: dict[str, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _PAGE_SLUG_RE.search(href)
        if not match:
            continue
        month, year = month_number(match.group(1)), int(match.group(2))
        release = f"{year}-{month:02d}"
        publications.setdefault(
            release,
            {"release": release, "year": year, "month": month, "url": make_absolute_url(href, SITE_URL)},
        )

    if not publications:
        raise UCDataNotFoundError(f"No Universal Credit statistics releases found on {_PAGE_URL}")
    return sorted(publications.values(), key=lambda p: (p["year"], p["month"]), reverse=True)


def _publication_file_url(publication: dict, force_refresh: bool = False) -> str:
    """Return the supplementary-tables workbook URL linked from a publication page."""
    for extension in (".ods", ".xlsx"):
        try:
            links = scrape_file_links(publication["url"], file_extension=extension, force_refresh=force_refresh)
        except Exception as e:
            raise UCDataNotFoundError(f"Could not fetch {publication['url']}: {e}") from e
        if links:
            return links[0]["url"]
    raise UCDataNotFoundError(f"No .ods or .xlsx tables file linked on {publication['url']}")


def _resolve_publication(release: str | None, force_refresh: bool = False) -> dict:
    publications = list_publications(force_refresh=force_refresh)
    if release is None:
        return publications[0]
    for publication in publications:
        if publication["release"] == release:
            return publication
    available = ", ".join(p["release"] for p in publications)
    raise UCDataNotFoundError(f"No Universal Credit statistics release {release!r}. Available releases: {available}")


def find_latest_publication(force_refresh: bool = False) -> dict:
    """Find the latest release and its workbook.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dict with ``release`` (``"YYYY-MM"``), ``year``, ``month``, ``url`` (publication page)
        and ``file_url`` (the supplementary-tables workbook).

    Raises:
        UCDataNotFoundError: If no release or workbook can be located.

    Example:
        >>> latest = find_latest_publication()
        >>> latest["file_url"].endswith((".ods", ".xlsx"))
        True
    """
    publication = list_publications(force_refresh=force_refresh)[0]
    return {**publication, "file_url": _publication_file_url(publication, force_refresh)}


# ---------------------------------------------------------------------------
# Table lookup and cell parsing
# ---------------------------------------------------------------------------


def _title_of(rows: list[list[str]]) -> str:
    """Table title in lowercase, without the ``Table N -`` prefix or note markers."""
    if not rows or not rows[0]:
        return ""
    title = _NOTE_MARKER_RE.sub("", _TABLE_PREFIX_RE.sub("", rows[0][0].strip()))
    return title.strip().lower()


def find_table(sheets: Sheets, title: tuple[re.Pattern[str], str], release: str) -> list[list[str]]:
    """Return the rows of the single worksheet whose title matches the pattern.

    Tables are located by title because their numbers change between releases.

    Args:
        sheets: Output of :func:`bolster.data_sources.dfc.personal_independence_payment.read_sheets`.
        title: ``(compiled lowercase regex, human description)``.
        release: Release identifier, used in error messages.

    Raises:
        UCTableNotFoundError: If no worksheet (or more than one) matches.
    """
    pattern, what = title
    matches = [(name, rows) for name, rows in sheets if pattern.search(_title_of(rows))]
    if not matches:
        raise UCTableNotFoundError(f"The {release} workbook has no table titled like '{what}'")
    if len(matches) > 1:
        names = ", ".join(name for name, _ in matches)
        raise UCTableNotFoundError(f"The {release} workbook has several tables titled like '{what}' ({names})")
    return matches[0][1]


def _header_index(rows: list[list[str]], first_cell: str, release: str, what: str) -> int:
    """Index of the header row whose first cell equals ``first_cell`` (case-insensitive)."""
    for i, row in enumerate(rows[:12]):
        if row and row[0].strip().lower() == first_cell.lower():
            return i
    raise UCTableNotFoundError(f"The {release} '{what}' table has no header row starting '{first_cell}'")


def parse_count(text: str) -> float:
    """Parse a published cell into a number.

    Handles comma grouping, a leading ``£``, a trailing ``%``, embedded footnote markers and the
    suppression symbols DfC uses in place of a value, which become ``NaN``.

    Raises:
        UCDataError: If the cell is neither a number nor a recognised suppression symbol.

    Example:
        >>> parse_count("272,360")
        272360.0
        >>> parse_count("£1,401")
        1401.0
        >>> import math
        >>> math.isnan(parse_count("-"))
        True
    """
    cleaned = _NOTE_MARKER_RE.sub("", str(text)).strip().replace(",", "").lstrip("£")
    if cleaned.lower() in _SUPPRESSED:
        return float("nan")
    try:
        return float(cleaned.rstrip("%"))
    except ValueError:
        raise UCDataError(f"Unrecognised cell value {text!r}: neither a number nor a suppression symbol") from None


def parse_month(text: str) -> pd.Timestamp | None:
    """Parse a ``"Aug 2021"`` row label into the first day of that month; ``None`` if it is not a month."""
    try:
        return pd.to_datetime(text.strip(), format="%b %Y")
    except (ValueError, TypeError):
        return None


def normalise_age_band(label: str) -> str:
    """``"16 - 24"`` becomes ``"16-24"``; ``"60+"`` and ``"Unknown"`` are kept.

    Example:
        >>> normalise_age_band("25 - 29")
        '25-29'
    """
    text = _NOTE_MARKER_RE.sub("", label).strip()
    match = _AGE_LABEL_RE.match(text)
    return f"{match.group(1)}-{match.group(2)}" if match else text


def _district_codes(label: str) -> tuple[str | float, str | float]:
    """``(lgd_code, lgd_name)`` for a published district label; ``NaN`` for unallocated claimants."""
    if label.lower() in _UNALLOCATED:
        return np.nan, np.nan
    try:
        code = lgd_code(label)
    except UnknownLGDError:
        raise UCDataError(
            f"Unknown local government district {label!r}; expected one of {', '.join(LGD_NAMES)}"
        ) from None
    return code, lgd_name(code)


# ---------------------------------------------------------------------------
# Table parsers
# ---------------------------------------------------------------------------


def parse_monthly(rows: list[list[str]], release: str, what: str) -> pd.DataFrame:
    """Parse a ``Month`` + value columns table into a wide frame.

    Returns:
        ``release``, ``month`` (first day of the month) and one cleaned column per published header
        (``£`` amounts and counts as numbers; suppressed cells ``NaN``). Rows stop at the first label
        that is not a month.

    Raises:
        UCTableNotFoundError: If there is no ``Month`` header (layout of the November 2021 workbook).
        UCDataError: If the table has no monthly rows or a cell cannot be parsed.
    """
    start = _header_index(rows, "Month", release, what)
    names = [clean_column_name(_NOTE_MARKER_RE.sub("", h)) for h in rows[start][1:]]
    records = []
    for row in rows[start + 1 :]:
        month = parse_month(row[0])
        if month is None:
            break
        records.append(
            {
                "release": release,
                "month": month,
                **{n: parse_count(row[i]) if i < len(row) else np.nan for i, n in enumerate(names, 1)},
            }
        )
    if not records:
        raise UCDataError(f"The {release} '{what}' table has no monthly rows")
    return pd.DataFrame.from_records(records)


def _melt_monthly(
    rows: list[list[str]],
    release: str,
    what: str,
    label_column: str,
    total_column: str = "total_claimants",
    value_column: str = "claimants",
) -> pd.DataFrame:
    """Wide month-by-category table to long ``release, month, <label>, <value>, <total>``."""
    wide = parse_monthly(rows, release, what)
    if total_column not in wide.columns:
        raise UCDataError(f"The {release} '{what}' table has no '{total_column.replace('_', ' ').title()}' column")
    header = rows[_header_index(rows, "Month", release, what)][1:]
    labels = {clean_column_name(_NOTE_MARKER_RE.sub("", h)): _NOTE_MARKER_RE.sub("", h).strip() for h in header}
    categories = [c for c in wide.columns if c not in ("release", "month", total_column)]
    long = wide.melt(
        id_vars=["release", "month", total_column],
        value_vars=categories,
        var_name=label_column,
        value_name=value_column,
    )
    long[label_column] = pd.Categorical(
        long[label_column].map(labels), categories=[labels[c] for c in categories], ordered=True
    )
    long = long.sort_values(["month", label_column])
    long[label_column] = long[label_column].astype(str)
    return long.reset_index(drop=True)


def parse_lgd_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the claimants-by-district table.

    Returns:
        Long frame, one row per month and published district column, with ``release``, ``month``,
        ``district`` (as published), ``lgd_code`` and ``lgd_name`` (``NaN`` for the unallocated
        ``Unknown`` column), ``claimants`` and ``total_claimants`` (the published total for the month).
        Counts are rounded to 10.

    Raises:
        UCDataError: If a district is unrecognised or one of the eleven districts is missing.
    """
    long = _melt_monthly(rows, release, "claimants by local government districts", "district")
    long = _with_district_codes(long, release)
    return long[["release", "month", "district", "lgd_code", "lgd_name", "claimants", "total_claimants"]]


def _with_district_codes(long: pd.DataFrame, release: str) -> pd.DataFrame:
    """Add ``lgd_code`` and ``lgd_name`` to a long frame with a ``district`` column; all eleven must be present."""
    codes = {label: _district_codes(label) for label in long["district"].unique()}
    long["lgd_code"] = long["district"].map(lambda d: codes[d][0])
    long["lgd_name"] = long["district"].map(lambda d: codes[d][1])
    missing = sorted(set(LGD_NAMES) - set(long["lgd_name"].dropna()))
    if missing:
        raise UCDataError(f"The {release} district table is missing districts: {missing}")
    return long


def parse_cap_lgd_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the households-capped-by-district table.

    Returns:
        Long frame, one row per month and published district column, with ``release``, ``month``,
        ``district`` (as published), ``lgd_code`` and ``lgd_name`` (``NaN`` for the unallocated
        ``Unknown`` column), ``households`` and ``total_households`` (the published total for the month).
        Counts are rounded to 10.

    Raises:
        UCDataError: If a district is unrecognised or one of the eleven districts is missing.
    """
    long = _melt_monthly(
        rows, release, "households capped by local government district", "district", "total_households", "households"
    )
    long = _with_district_codes(long, release)
    return long[["release", "month", "district", "lgd_code", "lgd_name", "households", "total_households"]]


def _find_column_header(rows: list[list[str]], column: int, first_cell: str, release: str, what: str) -> int:
    """Index of the header row whose cell at ``column`` equals ``first_cell`` (case-insensitive)."""
    for i, row in enumerate(rows[:12]):
        if len(row) > column and row[column].strip().lower() == first_cell.lower():
            return i
    raise UCTableNotFoundError(
        f"The {release} '{what}' table has no header row with '{first_cell}' in column {column + 1}"
    )


def _data_rows(rows: list[list[str]]) -> list[list[str]]:
    """Rows up to the first one with no value cells (the blank line or footnote that ends a table)."""
    out = []
    for row in rows:
        if len(row) < 2 or all(not c.strip() for c in row[1:]):
            break
        out.append(row)
    return out


def _deadline_date(text: str) -> pd.Timestamp | None:
    """Parse ``"31 August 2026"`` or ``"31/05/24"`` from a header into a date; ``None`` if absent."""
    long = _DEADLINE_LONG_RE.search(text)
    if long:
        return as_timestamp(
            pd.Timestamp(year=int(long.group(3)), month=month_number(long.group(2)), day=int(long.group(1)))
        )
    short = _DEADLINE_SHORT_RE.search(text)
    if short:
        return as_timestamp(
            pd.Timestamp(year=2000 + int(short.group(3)), month=int(short.group(2)), day=int(short.group(1)))
        )
    return None


def _release_month(release: str) -> pd.Timestamp:
    year, month = release.split("-")
    return as_timestamp(pd.Timestamp(year=int(year), month=int(month), day=1))


def parse_move_to_uc_notifications(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the Move to UC notifications table (a snapshot cumulative from October 2023).

    Returns:
        One row per notification status (``Total notifications``, ``Claim still to be made``,
        ``Process stopped``, ``Claim pending``, ``Claim closed (before verification)`` (from
        February 2025), ``Claim to UC``) with ``release``, ``month`` (the release month, the snapshot),
        ``deadline_date`` (the date households are classed as having reached their migration deadline by),
        ``status``, ``notifications_sent`` (notifications), and three household counts: ``households``,
        ``households_deadline_reached`` and ``households_deadline_not_reached``. Counts are rounded to 10.

    Raises:
        UCTableNotFoundError: If there is no ``Notifications Sent`` header.
        UCDataError: If the columns are not the four expected, the deadline date is missing, a status is
            unrecognised or the table has no rows.
    """
    what = "move to UC notifications"
    start = _find_column_header(rows, 1, "Notifications Sent", release, what)
    header = [_NOTE_MARKER_RE.sub("", h).strip().lower() for h in rows[start]]
    for offset, (_, prefix) in enumerate(_MOVE_NOTIFICATION_COLUMNS, 1):
        if len(header) <= offset or not header[offset].startswith(prefix):
            raise UCDataError(f"The {release} '{what}' table has unexpected columns: {header[1:]}")
    deadline = _deadline_date(rows[start][3])
    if deadline is None:
        raise UCDataError(f"The {release} '{what}' table header has no migration deadline date: {rows[start][3]!r}")

    records = []
    for row in _data_rows(rows[start + 1 :]):
        label = _NOTE_MARKER_RE.sub("", row[0]).strip()
        status = _MOVE_STATUSES.get(label.lower())
        if status is None:
            raise UCDataError(f"The {release} '{what}' table has unrecognised status {label!r}")
        records.append(
            {
                "release": release,
                "month": _release_month(release),
                "deadline_date": deadline,
                "status": status,
                **{
                    name: parse_count(row[i]) if i < len(row) else np.nan
                    for i, (name, _) in enumerate(_MOVE_NOTIFICATION_COLUMNS, 1)
                },
            }
        )
    if not records:
        raise UCDataError(f"The {release} '{what}' table has no rows")
    return pd.DataFrame.from_records(records)


def _move_claim_record(release: str, combination: str, household_type: str, counts: list[str]) -> dict:
    notifications, moved, rate = (parse_count(c) for c in counts)
    return {
        "release": release,
        "month": _release_month(release),
        "benefit_combination": combination,
        "household_type": household_type,
        "notifications": notifications,
        "moved_to_uc": moved,
        "move_rate_pct": rate,
    }


def parse_move_to_uc_claims(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the Move to UC claims table (households that had reached their migration deadline).

    Two layouts are published. From February 2025 the table has one row per legacy-benefit
    combination (``ESA & HB``, ``Tax Credit Only``, ... and ``Total``) with Single, Couple and All
    column groups; in May and August 2024 it has only the ``Single``, ``Couple`` and ``Total`` rows, which
    are returned with ``benefit_combination`` ``"Total"``.

    Returns:
        Long frame with ``release``, ``month`` (the release month, the snapshot), ``benefit_combination``
        (a row the publisher left unlabelled is ``"Not stated"``), ``household_type`` (``Single``,
        ``Couple`` or ``All``), ``notifications`` (notifications sent), ``moved_to_uc`` and ``move_rate_pct``
        (whole percent as published). Counts are rounded to 10; suppressed cells are ``NaN``.

    Raises:
        UCTableNotFoundError: If the table has neither header layout.
        UCDataError: If a household column group is missing or the table has no rows.
    """
    what = "move to UC claims"
    first = [r[0].strip().lower() if r else "" for r in rows[:12]]
    records = []
    if "benefit combination" in first:
        start = first.index("benefit combination")
        header = [_NOTE_MARKER_RE.sub("", h).strip().lower() for h in rows[start]]
        groups = {}
        for household_type in _MOVE_HOUSEHOLD_TYPES:
            names = (
                f"{household_type.lower()} - total notifications sent",
                f"{household_type.lower()} - moved to uc",
                f"{household_type.lower()} - move rate (%)",
            )
            if any(n not in header for n in names):
                raise UCDataError(f"The {release} '{what}' table has no '{household_type}' column group: {header}")
            groups[household_type] = [header.index(n) for n in names]
        for row in _data_rows(rows[start + 1 :]):
            label = _NOTE_MARKER_RE.sub("", row[0]).strip() or "Not stated"
            for household_type, idx in groups.items():
                counts = [row[i] if i < len(row) else "" for i in idx]
                records.append(_move_claim_record(release, label, household_type, counts))
    elif "households" in first:
        start = first.index("households")
        for row in _data_rows(rows[start + 1 :]):
            label = _NOTE_MARKER_RE.sub("", row[0]).strip()
            household_type = "All" if label.lower() == "total" else label
            counts = [row[i] if i < len(row) else "" for i in (1, 2, 3)]
            records.append(_move_claim_record(release, "Total", household_type, counts))
    else:
        raise UCTableNotFoundError(
            f"The {release} '{what}' table has neither a 'Benefit Combination' nor a 'Households' header row"
        )
    if not records:
        raise UCDataError(f"The {release} '{what}' table has no rows")
    return pd.DataFrame.from_records(records)


def parse_age_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the claimants-by-age table.

    Returns:
        Long frame, one row per month and age band, with ``release``, ``month``, ``age_band``
        (``"16-24"`` ... ``"60+"`` and ``"Unknown"``), ``claimants`` and ``total_claimants``.
    """
    long = _melt_monthly(rows, release, "claimants by age", "age_band")
    long["age_band"] = long["age_band"].map(normalise_age_band)
    return long[["release", "month", "age_band", "claimants", "total_claimants"]]


def parse_age_sex_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the claimants-by-age-and-gender snapshot.

    Returns:
        One row per gender (``Male``, ``Female``, ``Unknown``) and age band, with ``release``,
        ``month`` (the snapshot month from the table title), ``gender``, ``age_band`` and ``claimants``.
        The published ``Total`` row and column are kept in ``df.attrs["published_total"]`` (the
        all-claimant total) and not repeated as rows.

    Raises:
        UCDataError: If the title carries no ``at <month> <year>`` or the table has no rows.
    """
    match = _AT_MONTH_RE.search(rows[0][0] if rows and rows[0] else "")
    if not match:
        raise UCDataError(f"The {release} age and gender table title has no 'at <month> <year>' date")
    month = pd.Timestamp(year=int(match.group(2)), month=month_number(match.group(1)), day=1)
    start = _header_index(rows, "Gender", release, "claimants by age and gender")
    header = [_NOTE_MARKER_RE.sub("", h).strip() for h in rows[start]]
    total_col = next((i for i, h in enumerate(header) if h.lower().startswith("total")), None)
    if total_col is None:
        raise UCDataError(f"The {release} age and gender table has no 'Total' column (columns: {header})")
    bands = [(i, normalise_age_band(h)) for i, h in enumerate(header) if 0 < i < total_col]

    records, total = [], np.nan
    for row in rows[start + 1 :]:
        gender = _NOTE_MARKER_RE.sub("", row[0]).strip()
        if not gender:
            continue
        if gender.lower() == "total":
            total = parse_count(row[total_col]) if total_col < len(row) else np.nan
            break
        for i, band in bands:
            value = parse_count(row[i]) if i < len(row) else np.nan
            records.append({"release": release, "month": month, "gender": gender, "age_band": band, "claimants": value})
    if not records:
        raise UCDataError(f"The {release} age and gender table has no gender rows")
    df = pd.DataFrame.from_records(records)
    df.attrs["published_total"] = total
    return df


def parse_lha_by_brma(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the Local Housing Allowance (LHA) by Broad Rental Market Area snapshot.

    Returns:
        One row per Broad Rental Market Area (BRMA) with ``release``, ``month`` (the snapshot month from
        the table title), ``brma`` (the published name without the ``(NI)`` suffix some releases add),
        ``households_receiving_lha``, ``households_with_shortfall`` (households whose contractual rent
        exceeds their LHA rate) and ``median_monthly_shortfall`` (pounds a month; the workbook does not
        say whether the median is over shortfall households only or all households receiving LHA).
        Counts are rounded to 10;
        suppressed cells are ``NaN``. The published Northern Ireland total row is kept in
        ``df.attrs["published_total"]`` (a dict of the three columns) and not repeated as a row. A BRMA is a
        rental market area, not a local government district, so the frame has no ``lgd_code``.

    Raises:
        UCDataError: If the title carries no ``at <month> <year>``, the columns are not the three expected,
            there is no total row or no BRMA row.
        UCTableNotFoundError: If there is no ``BRMA`` header row.
    """
    what = "households receiving LHA by broad rental market area"
    match = _AT_MONTH_RE.search(rows[0][0] if rows and rows[0] else "")
    if not match:
        raise UCDataError(f"The {release} '{what}' table title has no 'at <month> <year>' date")
    month = pd.Timestamp(year=int(match.group(2)), month=month_number(match.group(1)), day=1)
    start = _header_index(rows, "BRMA", release, what)
    header = [_NOTE_MARKER_RE.sub("", h).strip().lower() for h in rows[start]]
    for offset, (_, prefix) in enumerate(_LHA_COLUMNS, 1):
        if len(header) <= offset or not header[offset].startswith(prefix):
            raise UCDataError(f"The {release} '{what}' table has unexpected columns: {header[1:]}")

    records, total = [], None
    for row in _data_rows(rows[start + 1 :]):
        label = _NOTE_MARKER_RE.sub("", row[0]).strip()
        values = {name: parse_count(row[i]) if i < len(row) else np.nan for i, (name, _) in enumerate(_LHA_COLUMNS, 1)}
        if label.lower() in _LHA_TOTAL_LABELS:
            total = values
            continue
        records.append({"release": release, "month": month, "brma": _NI_SUFFIX_RE.sub("", label), **values})
    if not records:
        raise UCDataError(f"The {release} '{what}' table has no BRMA rows")
    if total is None:
        raise UCDataError(f"The {release} '{what}' table has no Northern Ireland total row")
    df = pd.DataFrame.from_records(records)
    df.attrs["published_total"] = total
    return df


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _open_release(release: str | None, force_refresh: bool) -> tuple[str, Sheets]:
    publication = _resolve_publication(release, force_refresh)
    url = _publication_file_url(publication, force_refresh)
    return publication["release"], read_sheets(download_file(url, force_refresh=force_refresh))


def get_series(series: SeriesName, release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """A monthly Universal Credit series, wide, over the release's rolling window.

    Args:
        series: One of

            * ``"claimants"``: ``claimants`` (individuals).
            * ``"households"``: ``total_households``, ``households_in_payment``, ``households_not_in_payment``.
            * ``"family_types"``: households in payment by ``couple_without_children``,
              ``couple_with_child_ren``, ``single_without_children``, ``lone_parents`` and ``total_households``.
              ``couple_with_child_ren`` is the workbook's "Couple with child(ren)" with its parentheses cleaned to
              underscores. It is deprecated, to be removed in a future release, not before 0.14.0; the trailing
              column ``couple_with_children`` is an identical copy to use instead.
            * ``"average_payment"``: mean monthly payment in pounds for the same family types.
            * ``"advances"``: ``households_availing_of_an_advance`` and ``average_advance`` (pounds) for new
              claim advances.
            * ``"sanctions"``: ``claimants_sanctioned``, claimants whose payment was reduced.
        release: ``"YYYY-MM"`` release (see :func:`list_publications`); the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        ``release``, ``month`` (first day of the month) and the columns above. Counts are rounded to 10.
        The window depends on the release: October 2017 to the release month up to February 2026, the five
        years to the release month from May 2026.

    Raises:
        UCDataError: If ``series`` is unknown.
        UCTableNotFoundError: If the release has no such table (for example the sanctions table in the
            November 2022 workbook is titled as a proportion) or uses another layout.

    Example:
        >>> df = get_series("claimants")
        >>> {"month", "claimants"} <= set(df.columns)
        True
    """
    if series not in _TABLE_TITLES:
        raise UCDataError(f"Unknown series {series!r}; expected one of {sorted(_TABLE_TITLES)}")
    release_id, sheets = _open_release(release, force_refresh)
    title = _TABLE_TITLES[series]
    frame = parse_monthly(find_table(sheets, title, release_id), release_id, title[1])
    if series == "family_types" and "couple_with_child_ren" in frame.columns:
        frame["couple_with_children"] = frame["couple_with_child_ren"]
    return frame


def get_claimants_by_lgd(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Universal Credit claimants by local government district, every month of the release's window.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_lgd_table`. Join to other datasets on ``lgd_code``.

    Example:
        >>> df = get_claimants_by_lgd()
        >>> sorted(df["lgd_name"].dropna().unique())[0]
        'Antrim and Newtownabbey'
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_lgd_table(find_table(sheets, _TITLE_LGD, release_id), release_id)


def get_claimants_by_age(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Universal Credit claimants by age band, every month of the release's window.

    Returns:
        See :func:`parse_age_table`.

    Raises:
        UCTableNotFoundError: If the release has no age table (releases before August 2024).

    Example:
        >>> df = get_claimants_by_age()
        >>> "16-24" in set(df["age_band"])
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_age_table(find_table(sheets, _TITLE_AGE, release_id), release_id)


def get_claimants_by_age_sex(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Universal Credit claimants by age band and gender at the release month.

    Returns:
        See :func:`parse_age_sex_table`.

    Raises:
        UCTableNotFoundError: If the release has no age and gender table (releases before August 2024).

    Example:
        >>> df = get_claimants_by_age_sex()
        >>> set(df["gender"]) >= {"Male", "Female"}
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_age_sex_table(find_table(sheets, _TITLE_AGE_SEX, release_id), release_id)


def get_move_to_uc_notifications(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Move to UC notifications by status, cumulative from October 2023 to the release month.

    Move to UC is the managed migration of legacy-benefit claimants (tax credits, ESA, Income Support,
    JSA, Housing Benefit) to Universal Credit. The table is a snapshot, so each release gives one set of
    rows; stack several releases to see the progression.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_move_to_uc_notifications`.

    Raises:
        UCTableNotFoundError: If the release has no Move to UC table (releases before May 2024).

    Example:
        >>> df = get_move_to_uc_notifications()
        >>> "Claim to UC" in set(df["status"])
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_move_to_uc_notifications(find_table(sheets, _TITLE_MOVE_NOTIFICATIONS, release_id), release_id)


def get_move_to_uc_claims(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Move to UC claims: households past their migration deadline that moved to UC, by legacy benefit.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_move_to_uc_claims`.

    Raises:
        UCTableNotFoundError: If the release has no Move to UC table (releases before May 2024).

    Example:
        >>> df = get_move_to_uc_claims()
        >>> total = df[(df["benefit_combination"] == "Total") & (df["household_type"] == "All")]
        >>> bool(total["moved_to_uc"].iloc[0] > 0)
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_move_to_uc_claims(find_table(sheets, _TITLE_MOVE_CLAIMS, release_id), release_id)


def get_benefit_cap(
    series: BenefitCapSeriesName, release: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """A monthly benefit cap series, wide, over the release's window.

    Args:
        series: One of

            * ``"households"``: ``housing_benefit_caseload``, ``universal_credit_caseload`` and
              ``total_caseload``, households whose payment was capped.
            * ``"average_amount"``: ``weekly_average_amount_capped`` in pounds.
            * ``"amount_bands"``: ``total_households`` and a column per band of weekly amount capped
              (``up_to_10``, ``10_to_20`` ... ``120_plus``).
            * ``"children"``: ``total_households`` by number of children (``0_to_2`` ... ``7_or_above``).
            * ``"family_type"``: ``total_households`` by ``single_with_children``, ``couple_with_children``
              and ``single_no_children``.
            * ``"supplementary_payments"``: ``total_wsps``, ``universal_credit_wsps`` and
              ``housing_benefit_wsps``, individuals receiving a benefit cap Administrative Welfare
              Supplementary Payment (individuals, not households).
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        ``release``, ``month`` (first day of the month) and the columns above. Counts are rounded to 10;
        suppressed cells are ``NaN``.

    Raises:
        UCDataError: If ``series`` is unknown.
        UCTableNotFoundError: If the release has no such table (releases before August 2025).

    Example:
        >>> df = get_benefit_cap("households")
        >>> {"month", "total_caseload"} <= set(df.columns)
        True
    """
    if series not in _CAP_TITLES:
        raise UCDataError(f"Unknown benefit cap series {series!r}; expected one of {sorted(_CAP_TITLES)}")
    release_id, sheets = _open_release(release, force_refresh)
    title = _CAP_TITLES[series]
    return parse_monthly(find_table(sheets, title, release_id), release_id, title[1])


def get_benefit_cap_by_lgd(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Households whose payment was capped, by local government district and month.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_cap_lgd_table`. Join to other datasets on ``lgd_code``.

    Raises:
        UCTableNotFoundError: If the release has no such table (releases before August 2025).

    Example:
        >>> df = get_benefit_cap_by_lgd()
        >>> validate_data(df)
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_cap_lgd_table(find_table(sheets, _TITLE_CAP_LGD, release_id), release_id)


def get_conditionality(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Claimants in each conditionality regime, every month of the release's window.

    The regime sets what a claimant must do to keep receiving UC (for example ``searching_for_work``
    must look for work, ``no_work_requirements`` has none). Regimes are exclusive, so they add up to
    ``total_claimants`` within rounding.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        ``release``, ``month``, ``no_work_requirements``, ``planning_for_work``, ``preparing_for_work``,
        ``searching_for_work``, ``working_with_requirements``, ``working_no_requirements`` and
        ``total_claimants`` (individuals). Counts are rounded to 10; suppressed cells are ``NaN``.
        Join the total to :func:`get_series` ``("claimants")`` on ``month``.

    Raises:
        UCTableNotFoundError: If the release has no such table (the November 2022 workbook and earlier).

    Example:
        >>> df = get_conditionality()
        >>> validate_breakdown(df)
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_monthly(find_table(sheets, _TITLE_CONDITIONALITY, release_id), release_id, _TITLE_CONDITIONALITY[1])


def get_additional_elements(
    measure: ElementMeasure = "households", release: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Households in payment with each additional element of UC, monthly.

    Additional elements are the housing, child, disability, carer and childcare amounts added to the
    standard allowance. A household can receive several, so the element columns overlap and do not add up.

    Args:
        measure: ``"households"`` for the number of households receiving each element (plus
            ``no_additional_elements`` and ``households_in_payment``) or ``"average_amount"`` for the mean
            monthly amount of each element in pounds.
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        ``release``, ``month`` and one column per element as published: ``housing``, ``child``,
        ``carer``, ``disabled_child``, ``childcare`` and the limited capability for work element, column
        ``limited_capability_for_work`` up to the February 2026 workbook ("Limited Capability for Work") and
        ``lcwra`` from May 2026 ("LCWRA"). Counts and amounts are rounded to 10.

    Raises:
        UCDataError: If ``measure`` is unknown.
        UCTableNotFoundError: If the release has no such table.

    Example:
        >>> df = get_additional_elements("average_amount")
        >>> bool(df["housing"].iloc[-1] > 0)
        True
    """
    if measure not in _ELEMENT_TITLES:
        raise UCDataError(f"Unknown additional elements measure {measure!r}; expected one of {sorted(_ELEMENT_TITLES)}")
    release_id, sheets = _open_release(release, force_refresh)
    title = _ELEMENT_TITLES[measure]
    return parse_monthly(find_table(sheets, title, release_id), release_id, title[1])


def get_housing_support(
    series: HousingSeriesName = "support", release: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Households in payment receiving UC housing support, and who the support is paid to, monthly.

    Args:
        series: One of

            * ``"support"``: ``no_housing_support``, ``housing_support`` and ``total_households``.
            * ``"payment_route"``: households with housing support paid ``direct_to_landlord`` or
              ``paid_to_claimant``, with ``total_households`` (equal to ``housing_support`` above).
            * ``"social_payment_route"``: the same split for social rental sector households.
            * ``"private_payment_route"``: the same split for private rental sector households.
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        ``release``, ``month`` and the columns above (households). Counts are rounded to 10; suppressed
        cells are ``NaN``. Social plus private households need not equal the all-tenure total in
        ``"payment_route"`` (other tenures, rounding).

    Raises:
        UCDataError: If ``series`` is unknown.
        UCTableNotFoundError: If the release has no such table.

    Example:
        >>> df = get_housing_support("private_payment_route")
        >>> validate_breakdown(df)
        True
    """
    if series not in _HOUSING_TITLES:
        raise UCDataError(f"Unknown housing support series {series!r}; expected one of {sorted(_HOUSING_TITLES)}")
    release_id, sheets = _open_release(release, force_refresh)
    title = _HOUSING_TITLES[series]
    return parse_monthly(find_table(sheets, title, release_id), release_id, title[1])


def get_lha_by_brma(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Households receiving Local Housing Allowance (LHA) by Broad Rental Market Area, at the release month.

    LHA is the housing support rate for private renters. A shortfall is a contractual rent above the LHA rate.

    Only releases from August 2025 carry the table, and each release holds one snapshot (the month in the
    table title, e.g. "at August 2026"), not a series: build a time series by reading one release per
    snapshot. The table's columns are headed "Number of households receiving LHA", "Number of households
    with shortfall between contractual rent and LHA" and "Median Monthly Shortfall". The workbook does not
    say whether the median is taken over the households with a shortfall only or over all households
    receiving LHA, and it has no note on the table that defines it, so this module does not assume either.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_lha_by_brma`. BRMAs are not local government districts, so there is no ``lgd_code``.

    Raises:
        UCTableNotFoundError: If the release has no LHA table (releases before August 2025).

    Example:
        >>> df = get_lha_by_brma()
        >>> validate_breakdown(df)
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_lha_by_brma(find_table(sheets, _TITLE_LHA, release_id), release_id)


def validate_data(df: pd.DataFrame) -> bool:
    """Check a long district or age frame is consistent with its published monthly totals.

    Counts are rounded to 10 individually, so for each month the summed ``claimants`` (or ``households``
    for the benefit cap) may differ from ``total_claimants`` (``total_households``) by up to 5 per published
    column. Works on one release's frame from :func:`get_claimants_by_lgd`, :func:`get_claimants_by_age` or
    :func:`get_benefit_cap_by_lgd`.

    Raises:
        UCValidationError: If the frame is empty, spans several releases, lacks the total column, has
            negative counts, or a month does not reconcile.

    Example:
        >>> validate_data(get_claimants_by_lgd())
        True
    """
    if df.empty:
        raise UCValidationError("Frame is empty")
    if df["release"].nunique() != 1:
        raise UCValidationError("validate_data takes a single release; validate each release separately")
    value = "households" if "households" in df.columns and "claimants" not in df.columns else "claimants"
    total = f"total_{value}"
    if total not in df.columns:
        raise UCValidationError(f"Frame has no '{total}' column to reconcile against")
    if (df[value].dropna() < 0).any():
        raise UCValidationError(f"Negative {value.rstrip(chr(115))} counts")
    for month, group in df.groupby("month"):
        tolerance = ROUNDING / 2 * len(group)
        summed = float(group[value].sum())
        published = float(group[total].iloc[0])
        if abs(summed - published) > tolerance:
            raise UCValidationError(
                f"{cast('pd.Timestamp', month):%Y-%m}: {value} sum to {summed:,.0f} but the published total is {published:,.0f}"
            )
    return True


def validate_move_to_uc(df: pd.DataFrame) -> bool:
    """Check a Move to UC frame from :func:`get_move_to_uc_notifications` or :func:`get_move_to_uc_claims`.

    Notifications: in each count column the statuses other than ``Total notifications`` must add up to
    the total within rounding (5 per published cell). Claims: counts are not negative, ``moved_to_uc``
    does not exceed ``notifications`` and ``move_rate_pct`` is within 0 to 100.

    Raises:
        UCValidationError: If the frame is empty, spans several releases, is neither frame, or a check fails.

    Example:
        >>> validate_move_to_uc(get_move_to_uc_notifications())
        True
    """
    if df.empty:
        raise UCValidationError("Frame is empty")
    if df["release"].nunique() != 1:
        raise UCValidationError("validate_move_to_uc takes a single release; validate each release separately")
    if "status" in df.columns:
        parts = df[df["status"] != "Total notifications"]
        total_rows = df[df["status"] == "Total notifications"]
        if len(total_rows) != 1:
            raise UCValidationError("Notifications frame needs exactly one 'Total notifications' row")
        for column in (name for name, _ in _MOVE_NOTIFICATION_COLUMNS):
            if (df[column].dropna() < 0).any():
                raise UCValidationError(f"Negative counts in {column}")
            summed, published = float(parts[column].sum()), float(total_rows[column].iloc[0])
            if abs(summed - published) > ROUNDING / 2 * (len(parts) + 1):
                raise UCValidationError(
                    f"{column}: statuses sum to {summed:,.0f} but the published total is {published:,.0f}"
                )
        return True
    if "moved_to_uc" in df.columns:
        if (df[["notifications", "moved_to_uc"]].dropna() < 0).any().any():
            raise UCValidationError("Negative counts in the claims frame")
        if (df["moved_to_uc"] > df["notifications"]).any():
            raise UCValidationError("moved_to_uc exceeds notifications")
        if not df["move_rate_pct"].dropna().between(0, 100).all():
            raise UCValidationError("move_rate_pct outside 0 to 100")
        return True
    raise UCValidationError("Frame is neither a Move to UC notifications nor claims frame")


def validate_breakdown(df: pd.DataFrame) -> bool:
    """Check a conditionality, housing support, payment route or LHA frame is internally consistent.

    Monthly frames from :func:`get_conditionality` and :func:`get_housing_support` (``"support"`` and the
    three payment routes): counts are not negative and, for each month, the parts add up to the published
    total within rounding (5 per published cell). :func:`get_lha_by_brma`: counts are not negative,
    households with a shortfall do not exceed households receiving LHA, and the BRMA rows add up to the
    published Northern Ireland total within rounding.

    Raises:
        UCValidationError: If the frame is empty, spans several releases, is none of these frames, or a
            check fails.

    Example:
        >>> validate_breakdown(get_housing_support("support"))
        True
    """
    if df.empty:
        raise UCValidationError("Frame is empty")
    if df["release"].nunique() != 1:
        raise UCValidationError("validate_breakdown takes a single release; validate each release separately")
    if "brma" in df.columns:
        return _validate_lha(df)
    for parts, total in _BREAKDOWNS:
        if {*parts, total} <= set(df.columns):
            break
    else:
        raise UCValidationError("Frame is neither a conditionality, housing support nor LHA frame")
    if (df[[*parts, total]].dropna() < 0).any().any():
        raise UCValidationError("Negative counts in the frame")
    tolerance = ROUNDING / 2 * (len(parts) + 1)
    for _, row in df.iterrows():
        summed, published = float(row[list(parts)].sum()), float(row[total])
        if abs(summed - published) > tolerance:
            raise UCValidationError(
                f"{cast('pd.Timestamp', row['month']):%Y-%m}: {', '.join(parts)} sum to {summed:,.0f} "
                f"but the published total is {published:,.0f}"
            )
    return True


def _validate_lha(df: pd.DataFrame) -> bool:
    counts = ["households_receiving_lha", "households_with_shortfall", "median_monthly_shortfall"]
    if (df[counts].dropna() < 0).any().any():
        raise UCValidationError("Negative values in the LHA frame")
    if (df["households_with_shortfall"] > df["households_receiving_lha"]).any():
        raise UCValidationError("households_with_shortfall exceeds households_receiving_lha")
    published = df.attrs.get("published_total")
    if published is None:
        raise UCValidationError("LHA frame has no published total in attrs (it was filtered or rebuilt)")
    for column in counts[:2]:
        summed = float(df[column].sum())
        if abs(summed - published[column]) > ROUNDING / 2 * (len(df) + 1):
            raise UCValidationError(
                f"{column}: BRMAs sum to {summed:,.0f} but the published total is {published[column]:,.0f}"
            )
    return True
