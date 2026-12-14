"""Personal Independence Payment (PIP) Statistics.

Provides access to the Department for Communities (DfC) quarterly *Personal
Independence Payment statistics* for Northern Ireland: claims in payment by local
government district and by age band and sex, and the monthly registration,
clearance, award-rate and award-level series.

Data Source:
    **Topic page**:
    https://www.communities-ni.gov.uk/articles/personal-independence-payment-statistics

    The topic page links one publication page per release
    (``/publications/personal-independence-payment-statistics-<month>-<year>``);
    each publication page links a supplementary-tables workbook (``.ods`` from
    November 2024, ``.xlsx`` before). Releases are quarterly (February, May,
    August, November) and the ``release`` identifier used throughout is the
    ``"YYYY-MM"`` month in the publication slug, which is also the month of the
    snapshot date (``as_at``).

Update Frequency: Quarterly
Geographic Coverage: Northern Ireland, by local government district
Reference Period: monthly series over a rolling five-year window; snapshots at the
    last day of the release month. District tables exist from the February 2023
    release, and the age table shares that layout from the same release (earlier workbooks
    are XLSX with a different layout and no district table).

.. note::
    **Table numbers drift between releases** (the district table is Table 25 in
    the 2023 workbooks and Table 9 from February 2024). Tables are therefore located
    by their *title* text, never by number, and a release that lacks a requested
    table raises :class:`PIPTableNotFoundError` naming the release rather than
    being skipped.

.. note::
    **The district table changes shape at the February 2024 release.** Up to the November 2023
    workbook it is "PIP Claims in Payment by Local Government District and DLA Reassessment
    Indicator" with ``New Claims``, ``Reassessment Claims`` and ``Total Claims`` columns. From the
    February 2024 workbook it is "PIP Claims in Payment by Local Government District" with only
    ``New Claims`` and ``Total Claims``: the table does not publish reassessments, so
    ``reassessment_claims`` is ``NaN`` (not published), never zero. Note that summing a column of
    ``NaN`` in pandas gives ``0.0``; use ``sum(min_count=1)`` to keep it missing. The workbooks
    themselves say of the change: "From the February 2024 release (published May 2024), the PIP
    Supplementary Tables document has been streamlined to provide clearer and more user-friendly
    breakdowns of PIP statistics. This includes the removal of some content that was repeated across
    multiple tables, limiting monthly breakdowns in time series tables to five years, and removal of
    DLA Reassessment from DLA/New Claim breakdowns." Its glossary defines ``New Claims`` as "Claims to
    PIP which do not originate from an existing Disability Living Allowance claim" and
    ``Reassessment`` as "A claim that has been reassessed from Disability Living Allowance for PIP",
    and note 9 to the February 2024 and later district tables says "New Claims refer to claims that
    were not a result of the reassessment of working age DLA claimants to PIP. These reassessments
    were completed in November 2019." The workbooks give no further definition of how ``new_claims``
    in the two layouts relate, so treat ``new_claims`` (and ``total_claims``) before and from
    February 2024 as separately published series, and do not compare ``new_claims`` across the break.

.. note::
    Counts are rounded to the nearest 10. Suppressed or unavailable cells carry a
    symbol (``-``, ``*``, ``[x]`` and similar) in place of a number; these are parsed
    to ``NaN`` explicitly. Any other non-numeric cell raises
    :class:`PIPDataError` rather than being silently dropped.

Example:
    >>> from bolster.data_sources.dfc import personal_independence_payment as pip
    >>> df = pip.get_claims_by_lgd()
    >>> {"release", "as_at", "district", "lgd_name", "total_claims"} <= set(df.columns)
    True
"""

import logging
import re
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

import numpy as np
import pandas as pd
from odf.opendocument import load as load_ods
from odf.table import Table, TableCell, TableRow
from odf.text import P

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.geography import LGDS, UnknownLGDError, lgd_code, lgd_name
from bolster.utils.text import MONTH_TOKEN_PATTERN, clean_column_name, month_number
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

if TYPE_CHECKING:
    from bs4.element import Tag
    from odf.element import Element

logger = logging.getLogger(__name__)

SITE_URL = "https://www.communities-ni.gov.uk"
TOPIC_URL = f"{SITE_URL}/articles/personal-independence-payment-statistics"

_PUBLICATION_SLUG_RE = re.compile(
    rf"/publications/personal-independence-payment-statistics-({MONTH_TOKEN_PATTERN})-(\d{{4}})/?$",
    re.IGNORECASE,
)

# Publications are quarterly and a release is never revised in place
_CACHE_TTL_HOURS = 24 * 90

_downloader = CachedDownloader("dfc_personal_independence_payment", timeout=60)

# The eleven local government districts, as NISRA names them
LGD_NAMES: tuple[str, ...] = tuple(sorted(d.name for d in LGDS))

# Published row for claims that could not be allocated to a district
_UNALLOCATED_ROW = "not listed"

# Table titles (matched case-insensitively after the "Table N:" prefix is removed)
_TITLE_LGD = re.compile(r"claims in payment by local government district")
_TITLE_AGE_SEX = re.compile(r"claims in payment by age and gender")
_TITLE_AWARD_LEVELS = re.compile(r"claims in payment by level of award.*all claims")
_TITLE_REGISTRATIONS = re.compile(r"pip registrations by rules employed")
_TITLE_CLEARANCES = re.compile(r"pip clearances summary")
_TITLE_AWARD_RATES = re.compile(r"pip award rates")

# First release carrying each snapshot table; earlier workbooks lack the table or use another layout
_HISTORY_START = {"lgd": "2023-02", "age_sex": "2023-02"}

# Cells that mean "no value published"
_SUPPRESSED = frozenset(
    {"", "-", "–", "—", "*", "x", "c", "z", "u", ":", "..", "...", "n/a", "na", "[x]", "[c]", "[z]"}
)
_NOTE_MARKER_RE = re.compile(r"\s*[\[{][^\]}]*[\]}]")
_AGE_PREFIX_RE = re.compile(r"^\(\w\)\s*")
_TABLE_PREFIX_RE = re.compile(r"^.*?\btable\s+\d+\s*[:.]\s*", re.IGNORECASE)
_AS_AT_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{2,4})")

# Spreadsheet ODS rows/cells may carry huge repeat counts for trailing filler
_MAX_REPEAT = 60


class PIPDataError(Exception):
    """Base exception for PIP statistics errors."""

    pass


class PIPDataNotFoundError(PIPDataError):
    """Raised when a publication, workbook or release cannot be located or downloaded."""

    pass


class PIPTableNotFoundError(PIPDataError):
    """Raised when a release's workbook has no table with the requested title."""

    pass


class PIPValidationError(PIPDataError):
    """Raised when parsed data fails validation."""

    pass


# download_file(url, cache_ttl_hours=_CACHE_TTL_HOURS, force_refresh=False) -> Path,
# raising PIPDataNotFoundError in place of DownloadError.
download_file = bind_download_file(_downloader, PIPDataNotFoundError, _CACHE_TTL_HOURS)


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
        PIPDataNotFoundError: If the topic page cannot be fetched or lists no releases.
    """
    try:
        soup = fetch_soup(TOPIC_URL, force_refresh=force_refresh)
    except Exception as e:
        raise PIPDataNotFoundError(f"Could not fetch {TOPIC_URL}: {e}") from e

    publications: dict[str, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _PUBLICATION_SLUG_RE.search(href)
        if not match:
            continue
        month, year = month_number(match.group(1)), int(match.group(2))
        release = f"{year}-{month:02d}"
        publications.setdefault(
            release,
            {"release": release, "year": year, "month": month, "url": make_absolute_url(href, SITE_URL)},
        )

    if not publications:
        raise PIPDataNotFoundError(f"No PIP statistics releases found on {TOPIC_URL}")
    return sorted(publications.values(), key=lambda p: (p["year"], p["month"]), reverse=True)


def _publication_file_url(publication: dict, force_refresh: bool = False) -> str:
    """Return the supplementary-tables workbook URL linked from a publication page."""
    for extension in (".ods", ".xlsx"):
        try:
            links = scrape_file_links(publication["url"], file_extension=extension, force_refresh=force_refresh)
        except Exception as e:
            raise PIPDataNotFoundError(f"Could not fetch {publication['url']}: {e}") from e
        if links:
            return links[0]["url"]
    raise PIPDataNotFoundError(f"No .ods or .xlsx tables file linked on {publication['url']}")


def _resolve_publication(release: str | None, force_refresh: bool = False) -> dict:
    publications = list_publications(force_refresh=force_refresh)
    if release is None:
        return publications[0]
    for publication in publications:
        if publication["release"] == release:
            return publication
    available = ", ".join(p["release"] for p in publications)
    raise PIPDataNotFoundError(f"No PIP statistics release {release!r}. Available releases: {available}")


def find_latest_publication(force_refresh: bool = False) -> dict:
    """Find the latest release and its workbook.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dict with ``release`` (``"YYYY-MM"``), ``year``, ``month``, ``url`` (publication page)
        and ``file_url`` (the supplementary-tables workbook).

    Raises:
        PIPDataNotFoundError: If no release or workbook can be located.

    Example:
        >>> latest = find_latest_publication()
        >>> latest["file_url"].endswith((".ods", ".xlsx"))
        True
    """
    publication = list_publications(force_refresh=force_refresh)[0]
    return {**publication, "file_url": _publication_file_url(publication, force_refresh)}


# ---------------------------------------------------------------------------
# Raw workbook reading
# ---------------------------------------------------------------------------

Sheets = list[tuple[str, list[list[str]]]]


def _ods_rows(table: "Element") -> list[list[str]]:
    """Cell text of an ODS worksheet, read directly so time-like values (``6485:34``) cannot break parsing."""
    rows: list[list[str]] = []
    for row in table.getElementsByType(TableRow):
        repeat = min(int(row.getAttribute("numberrowsrepeated") or 1), _MAX_REPEAT)
        cells: list[str] = []
        for cell in row.getElementsByType(TableCell):
            n = min(int(cell.getAttribute("numbercolumnsrepeated") or 1), _MAX_REPEAT)
            cells.extend([" ".join(str(p) for p in cell.getElementsByType(P)).strip()] * n)
        while cells and not cells[-1]:
            cells.pop()
        if cells:
            rows.extend([list(cells)] * repeat)
    return rows


def read_sheets(file_path: Path | str) -> Sheets:
    """Read every worksheet of a PIP workbook as raw text rows.

    Works for both ``.ods`` and ``.xlsx`` (detected from the file's contents, not its name).
    pandas is avoided because its ODF reader fails on time-like cells in these workbooks.

    Args:
        file_path: Path to the workbook.

    Returns:
        ``(sheet_name, rows)`` pairs, each row a list of stripped strings with trailing blanks
        removed and blank rows dropped.
    """
    path = Path(file_path)
    with zipfile.ZipFile(path) as archive:
        is_ods = "META-INF/manifest.xml" in archive.namelist()
    if is_ods:
        doc = load_ods(str(path))
        return [(str(t.getAttribute("name")), _ods_rows(t)) for t in doc.spreadsheet.getElementsByType(Table)]

    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheets: Sheets = []
    for ws in workbook.worksheets:
        rows = []
        for raw in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v).strip() for v in raw]
            while cells and not cells[-1]:
                cells.pop()
            if cells:
                rows.append(cells)
        sheets.append((ws.title, rows))
    return sheets


def _title_of(rows: list[list[str]]) -> str:
    """Table title in lowercase, with any "Official statistics in development - Table N:" prefix removed."""
    if not rows or not rows[0]:
        return ""
    return _TABLE_PREFIX_RE.sub("", rows[0][0]).strip().lower()


def find_table(sheets: Sheets, title_pattern: re.Pattern[str], release: str, what: str) -> list[list[str]]:
    """Return the rows of the single worksheet whose title matches ``title_pattern``.

    Tables are located by title because their numbers change between releases.

    Args:
        sheets: Output of :func:`read_sheets`.
        title_pattern: Compiled lowercase regex searched in the title (after the ``Table N:`` prefix).
        release: Release identifier, used in error messages.
        what: Human description of the table, used in error messages.

    Raises:
        PIPTableNotFoundError: If no worksheet (or more than one) matches.
    """
    matches = [(name, rows) for name, rows in sheets if title_pattern.search(_title_of(rows))]
    if not matches:
        raise PIPTableNotFoundError(f"The {release} workbook has no table titled like '{what}'")
    if len(matches) > 1:
        names = ", ".join(name for name, _ in matches)
        raise PIPTableNotFoundError(f"The {release} workbook has several tables titled like '{what}' ({names})")
    return matches[0][1]


def _header_index(rows: list[list[str]], first_cell: str, release: str, what: str) -> int:
    """Index of the header row whose first cell equals ``first_cell`` (case-insensitive)."""
    for i, row in enumerate(rows[:12]):
        if row and row[0].strip().lower() == first_cell.lower():
            return i
    raise PIPTableNotFoundError(f"The {release} '{what}' table has no header row starting '{first_cell}'")


# ---------------------------------------------------------------------------
# Cell parsing
# ---------------------------------------------------------------------------


def parse_count(text: str) -> float:
    """Parse a published cell into a number.

    Handles comma grouping, a trailing ``%`` (returned as the number, so ``"52%"`` is ``52.0``),
    embedded footnote markers, and the suppression symbols DfC uses in place of a value,
    which become ``NaN``.

    Raises:
        PIPDataError: If the cell is neither a number nor a recognised suppression symbol.

    Example:
        >>> parse_count("52,080")
        52080.0
        >>> parse_count("33%")
        33.0
        >>> import math
        >>> math.isnan(parse_count("-")) and math.isnan(parse_count("[x]"))
        True
    """
    cleaned = _NOTE_MARKER_RE.sub("", str(text)).strip().replace(",", "")
    if cleaned.lower() in _SUPPRESSED:
        return float("nan")
    try:
        return float(cleaned.rstrip("%"))
    except ValueError:
        raise PIPDataError(f"Unrecognised cell value {text!r}: neither a number nor a suppression symbol") from None


def parse_as_at(rows: list[list[str]], release: str) -> pd.Timestamp:
    """Read the snapshot date from a table's subtitle (``"at 31 August 2026 [note 12]"``).

    Raises:
        PIPDataError: If no date is found in the first rows.

    Example:
        >>> parse_as_at([["Table 9: x"], ["at 31 August 2026  [note 12]"]], "2026-08")
        Timestamp('2026-08-31 00:00:00')
    """
    for row in rows[:4]:
        match = _AS_AT_RE.search(" ".join(row))
        if match:
            day, month_name, year = match.groups()
            year_number = int(year) + (2000 if len(year) == 2 else 0)
            try:
                return cast(
                    "pd.Timestamp", pd.Timestamp(year=year_number, month=month_number(month_name), day=int(day))
                )
            except (ValueError, KeyError):
                continue
    raise PIPDataError(f"Could not find an 'at <date>' snapshot date in the {release} table subtitle")


def normalise_lgd(name: str) -> str:
    """Map a published district name onto the NISRA spelling.

    Raises:
        PIPDataError: If the name is not one of the eleven districts.

    Example:
        >>> normalise_lgd("Newry, Mourne & Down")
        'Newry, Mourne and Down'
    """
    try:
        return lgd_name(lgd_code(name))
    except UnknownLGDError:
        pass
    raise PIPDataError(f"Unknown local government district {name!r}; expected one of {', '.join(LGD_NAMES)}")


# ---------------------------------------------------------------------------
# Table parsers
# ---------------------------------------------------------------------------


def parse_lgd_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the claims-in-payment-by-district table.

    Args:
        rows: Raw rows of the table.
        release: Release identifier (``"YYYY-MM"``).

    Returns:
        One row per published district row (including ``Not Listed``) with columns ``release``,
        ``as_at``, ``district`` (as published), ``lgd_name`` (NISRA spelling; ``NaN`` for ``Not Listed``),
        ``new_claims``, ``reassessment_claims`` (``NaN``, meaning not published, from the February 2024
        release, whose district table has no Reassessment column; see the module notes for the
        publisher's wording and for the change in what ``new_claims`` is published alongside),
        ``total_claims`` and ``is_unallocated`` (``True`` on the ``Not Listed`` row, claims the
        publisher does not place in a district). The published ``Total`` row is kept in
        ``df.attrs["published_total"]``.

        ``Not Listed`` has ``lgd_name`` ``NaN``, so it drops out of a join or ``groupby`` on
        ``lgd_name``; the district rows then sum to less than the published total. Use
        ``df.is_unallocated`` to select or exclude it explicitly, and ``fillna``/``dropna`` on
        ``lgd_name`` only deliberately.
    """
    as_at = parse_as_at(rows, release)
    start = _header_index(rows, "Local Government District", release, "claims by district")
    header = rows[start]
    columns: dict[int, str] = {}
    for i, label in enumerate(header[1:], start=1):
        if label.strip().startswith("%"):
            continue
        columns[i] = clean_column_name(_NOTE_MARKER_RE.sub("", label))
    if "total_claims" not in columns.values():
        raise PIPDataError(f"The {release} district table has no 'Total Claims' column (columns: {header})")

    records, total = [], None
    for row in rows[start + 1 :]:
        label = _NOTE_MARKER_RE.sub("", row[0]).strip()
        if not label:
            continue
        values = {name: parse_count(row[i]) if i < len(row) else float("nan") for i, name in columns.items()}
        if label.lower() == "total":
            total = values["total_claims"]
            break
        is_unallocated = label.lower() == _UNALLOCATED_ROW
        district_name = np.nan if is_unallocated else normalise_lgd(label)
        records.append(
            {
                "release": release,
                "as_at": as_at,
                "district": label,
                "lgd_name": district_name,
                "new_claims": values.get("new_claims", float("nan")),
                "reassessment_claims": values.get("reassessment_claims", float("nan")),
                "total_claims": values["total_claims"],
                "is_unallocated": is_unallocated,
            }
        )
    df = pd.DataFrame.from_records(records)
    found = set(df["lgd_name"].dropna()) if not df.empty else set()
    if found != set(LGD_NAMES):
        raise PIPDataError(f"The {release} district table is missing districts: {sorted(set(LGD_NAMES) - found)}")
    df.attrs["published_total"] = total
    return df


def parse_age_sex_table(rows: list[list[str]], release: str) -> pd.DataFrame:
    """Parse the claims-in-payment-by-age-and-gender table.

    Returns:
        One row per age band with columns ``release``, ``as_at``, ``age_band`` (``"16-24"`` ... ``"66+"``,
        in published order), ``female``, ``male`` and ``total`` (each rounded independently, so
        ``total`` can differ from ``female + male`` by up to 10). The published ``Total`` row is kept
        in ``df.attrs["published_total"]``.
    """
    as_at = parse_as_at(rows, release)
    start = _header_index(rows, "Age Band (years)", release, "claims by age and gender")
    header = [clean_column_name(h) for h in rows[start]]
    for needed in ("female", "male", "total"):
        if needed not in header:
            raise PIPDataError(f"The {release} age table has no '{needed}' column (columns: {rows[start]})")
    index = {name: header.index(name) for name in ("female", "male", "total")}

    records, total = [], None
    for row in rows[start + 1 :]:
        label = _AGE_PREFIX_RE.sub("", _NOTE_MARKER_RE.sub("", row[0]).strip())
        if not label:
            continue
        values = {k: parse_count(row[i]) if i < len(row) else float("nan") for k, i in index.items()}
        if label.lower() == "total":
            total = values["total"]
            break
        records.append({"release": release, "as_at": as_at, "age_band": label, **values})
    if not records:
        raise PIPDataError(f"The {release} age table has no age-band rows")
    df = pd.DataFrame.from_records(records)
    df.attrs["published_total"] = total
    return df


def parse_time_series(
    rows: list[list[str]], release: str, what: str, prefix: str = "", suffix: str = ""
) -> pd.DataFrame:
    """Parse a ``Date`` + value columns monthly table (``"Sep 2021"`` rows) into a frame indexed by ``month``.

    Returns:
        Columns ``month`` (first day of the month) then one cleaned column per published header,
        wrapped in ``prefix``/``suffix``. Rows stop at the first label that is not a month.
    """
    start = _header_index(rows, "Date", release, what)
    names = [f"{prefix}{clean_column_name(_NOTE_MARKER_RE.sub('', h))}{suffix}" for h in rows[start][1:]]
    records = []
    for row in rows[start + 1 :]:
        try:
            month = pd.to_datetime(row[0].strip(), format="%b %Y")
        except (ValueError, TypeError):
            break
        records.append(
            {"month": month, **{n: parse_count(row[i]) if i < len(row) else np.nan for i, n in enumerate(names, 1)}}
        )
    if not records:
        raise PIPDataError(f"The {release} '{what}' table has no monthly rows")
    return pd.DataFrame.from_records(records)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _open_release(release: str | None, force_refresh: bool) -> tuple[str, Sheets]:
    publication = _resolve_publication(release, force_refresh)
    url = _publication_file_url(publication, force_refresh)
    return publication["release"], read_sheets(download_file(url, force_refresh=force_refresh))


def get_claims_by_lgd(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """PIP claims in payment by local government district at a release's snapshot date.

    Args:
        release: ``"YYYY-MM"`` release (see :func:`list_publications`); the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_lgd_table`. Counts are rounded to 10; ``Not Listed`` has ``lgd_name`` ``NaN``
        and ``is_unallocated`` ``True``. Joining on ``lgd_name`` silently drops that row, so the
        joined districts sum to ``df.attrs["published_total"]`` minus ``Not Listed``: filter on
        ``df[~df.is_unallocated]`` for the eleven districts, or keep the whole frame to reconcile to
        the published total.

    Raises:
        PIPTableNotFoundError: If the release has no district table (before February 2023).

    Example:
        >>> df = get_claims_by_lgd()
        >>> sorted(df["lgd_name"].dropna())[0]
        'Antrim and Newtownabbey'
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_lgd_table(
        find_table(sheets, _TITLE_LGD, release_id, "claims in payment by local government district"), release_id
    )


def get_claims_by_age_sex(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """PIP claims in payment by age band and sex at a release's snapshot date.

    The age bands are the publisher's, ``16-24``, ``25-34``, ``35-44``, ``45-54``, ``55-65`` and ``66+``,
    and they do not match the five-year bands (``00-04`` ... ``90+``, column ``age_5``) of
    :mod:`bolster.data_sources.nisra.population`. ``25-34``, ``35-44`` and ``45-54`` are each two
    five-year bands; ``16-24`` starts at age 16, ``55-65`` ends at 65 and ``66+`` starts at 66, none
    of which falls on a five-year boundary, so a rate per head for those three bands needs the
    population to be apportioned by the caller. The publisher's note 11 to the table says: "Following
    the increase in State Pension Age to 66 in October 2020 for both men and women, Working Age
    claimants are now defined as aged between 16 and 65. From the November 2020 publication onwards,
    age bands in this publication have been updated where appropriate to reflect this."

    The age table is Northern Ireland only. The district table (:func:`get_claims_by_lgd`) has no age
    or sex split, so claims by age within a district are not published in these workbooks.

    Args:
        release: ``"YYYY-MM"`` release; the latest if omitted.
        force_refresh: Bypass the cache.

    Returns:
        See :func:`parse_age_sex_table`.

    Example:
        >>> df = get_claims_by_age_sex()
        >>> list(df["age_band"])
        ['16-24', '25-34', '35-44', '45-54', '55-65', '66+']
    """
    release_id, sheets = _open_release(release, force_refresh)
    return parse_age_sex_table(
        find_table(sheets, _TITLE_AGE_SEX, release_id, "claims in payment by age and gender"), release_id
    )


def get_monthly_flows(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Monthly PIP registrations, clearances (with award outcomes and clearance times) and award rates.

    Three published time series are joined on ``month``: registrations by rules employed
    (``normal_rules_registrations``, ``srel_registrations``, ``total_registrations``), the clearances
    summary (``claims_awarded``, ``claims_disallowed``, ``claims_withdrawn``, ``clearances_total``,
    average weeks to clear) and award rates (``award_rate_*_pct``, percentages as numbers, e.g. ``33.0``).
    The window is the rolling five years the release publishes.

    Raises:
        PIPTableNotFoundError: If the release lacks one of the three tables (releases before
            November 2024 use a different layout and are not supported here).

    Example:
        >>> df = get_monthly_flows()
        >>> {"month", "total_registrations", "clearances_total"} <= set(df.columns)
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    registrations = parse_time_series(
        find_table(sheets, _TITLE_REGISTRATIONS, release_id, "PIP registrations by rules employed"),
        release_id,
        "registrations",
    )
    clearances = parse_time_series(
        find_table(sheets, _TITLE_CLEARANCES, release_id, "PIP clearances summary"), release_id, "clearances summary"
    )
    rates = parse_time_series(
        find_table(sheets, _TITLE_AWARD_RATES, release_id, "PIP award rates"),
        release_id,
        "award rates",
        prefix="award_rate_",
        suffix="_pct",
    )
    df = (
        registrations.merge(clearances, on="month", how="outer")
        .merge(rates, on="month", how="outer")
        .sort_values("month")
    )
    df.insert(0, "release", release_id)
    return df.reset_index(drop=True)


def get_award_levels(release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Monthly PIP claims in payment by level of award (daily living / mobility, enhanced / standard).

    Returns:
        ``release``, ``month`` and one column per award combination (e.g. ``enhanced_dl_enhanced_mob``),
        plus ``total`` where published.

    Raises:
        PIPTableNotFoundError: If the release has no all-claims level-of-award time series.

    Example:
        >>> df = get_award_levels()
        >>> "enhanced_dl_enhanced_mob" in df.columns
        True
    """
    release_id, sheets = _open_release(release, force_refresh)
    rows = find_table(sheets, _TITLE_AWARD_LEVELS, release_id, "claims in payment by level of award (all claims)")
    df = parse_time_series(rows, release_id, "claims by level of award")
    df.insert(0, "release", release_id)
    return df


TableName = Literal["lgd", "age_sex"]


def history(
    table: TableName, since: str | None = None, until: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """One tidy time series of a snapshot table across every release.

    Walks the releases on the topic page from ``since`` (default: the first release carrying the
    table in the shared layout, February 2023 for both) to ``until`` (default:
    the latest) and concatenates each release's frame, oldest first. This downloads one workbook per
    release (cached).

    For ``"lgd"`` the series has a break at the February 2024 release: ``reassessment_claims`` is ``NaN``
    (not published) from then on and ``new_claims`` is published in a table without the reassessment
    split (see the module notes); the two parts are not one comparable series.

    Args:
        table: ``"lgd"`` or ``"age_sex"``.
        since: First ``"YYYY-MM"`` release to include.
        until: Last ``"YYYY-MM"`` release to include.
        force_refresh: Bypass the cache.

    Raises:
        PIPTableNotFoundError: Naming the release, if any release in range lacks the table (for
            example ``since="2022-11"`` for ``"lgd"``). Releases are never skipped or substituted.
        PIPDataError: If ``table`` is unknown.

    Example:
        >>> h = history("age_sex", since="2025-08")
        >>> h["release"].nunique() >= 4
        True
    """
    if table not in _HISTORY_START:
        raise PIPDataError(f"Unknown table {table!r}; expected one of {sorted(_HISTORY_START)}")
    since = since or _HISTORY_START[table]
    publications = [
        p
        for p in sorted(list_publications(force_refresh=force_refresh), key=lambda p: p["release"])
        if p["release"] >= since and (until is None or p["release"] <= until)
    ]
    if not publications:
        raise PIPDataNotFoundError(f"No PIP statistics releases between {since} and {until or 'latest'}")
    title, parser, what = (
        (_TITLE_LGD, parse_lgd_table, "claims in payment by local government district")
        if table == "lgd"
        else (_TITLE_AGE_SEX, parse_age_sex_table, "claims in payment by age and gender")
    )
    frames = []
    for publication in publications:
        url = _publication_file_url(publication, force_refresh)
        sheets = read_sheets(download_file(url, force_refresh=force_refresh))
        frames.append(parser(find_table(sheets, title, publication["release"], what), publication["release"]))
    return pd.concat(frames, ignore_index=True)


def validate_data(df: pd.DataFrame, tolerance: float = 0.01) -> bool:
    """Check a district or age frame sums to its published total (within rounding).

    Counts are rounded to 10 individually, so the check allows ``tolerance`` (default 1%) relative
    difference between the summed column and ``df.attrs["published_total"]``. Works on a single
    release's frame, not on :func:`history` output.

    Raises:
        PIPValidationError: If the frame is empty, has several releases, is missing its total, or does not reconcile.

    Example:
        >>> validate_data(get_claims_by_lgd())
        True
    """
    if df.empty:
        raise PIPValidationError("Frame is empty")
    if df["release"].nunique() != 1:
        raise PIPValidationError("validate_data takes a single release; validate each release separately")
    column = "total_claims" if "total_claims" in df.columns else "total"
    published = df.attrs.get("published_total")
    if published is None or np.isnan(published):
        raise PIPValidationError("Frame has no published total to reconcile against")
    summed = float(df[column].sum())
    if abs(summed - published) > tolerance * published:
        raise PIPValidationError(f"{column} sums to {summed:,.0f} but the published total is {published:,.0f}")
    if (df[column].dropna() < 0).any():
        raise PIPValidationError(f"Negative counts in {column}")
    return True
