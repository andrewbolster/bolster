"""Benefit Statistics Summary: duration of claim and claimants by extract date.

Department for Communities (DfC) statistics on how long Northern Ireland benefit
claimants have been on the benefit, and on the size of each caseload month by month.

Two publications are read:

- **Benefit Statistics Summary** (quarterly: February, May, August, November), one
  workbook per benefit linked from the publication page for each release. The
  duration-of-claim tables are read here:

  - a quarterly time series of claimants by duration of claim for Carer's Allowance,
    DLA, Income Support, Jobseeker's Allowance and Pension Credit (five years, ending
    at the release month), and
  - single-snapshot tables for Employment and Support Allowance (ESA), by age and by
    phase of claim.

  Attendance Allowance and State Pension publish no duration table.
- **Benefit claimants by extract date (provisional)**: one workbook with one sheet per
  benefit giving claimants (claims in payment for PIP) at each monthly or four-weekly
  extract date.

Data Source:
    **Topic page**: https://www.communities-ni.gov.uk/articles/benefits-statistics-summary

    **Extract-date page**:
    https://www.communities-ni.gov.uk/publications/benefit-claimants-extract-date-provisional

    The ``release`` identifier used throughout is the ``"YYYY-MM"`` month of the
    publication (``"2026-08"``).

Update Frequency: Quarterly (duration tables); monthly (extract-date workbook)
Geographic Coverage: Northern Ireland
Reference Period: five-year quarterly window per release; extract dates from 2021

.. note::
    Table and sheet numbers differ between benefits and between releases (Carer's
    Allowance duration is Table 9, Pension Credit Table 8, Income Support Table 4).
    Tables are therefore located by *title* text, never by number, and a workbook
    without the requested table raises :class:`BenefitTableNotFoundError` naming the
    release and benefit instead of being skipped or replaced by another table.

.. note::
    Counts are rounded to the nearest 10 in the summary workbooks and to the nearest
    100 in the extract-date workbook. Suppression symbols (``-``, ``*``, ``[x]`` and
    similar) are parsed to ``NaN``; any other non-numeric cell raises
    :class:`BenefitDataError`. The extract-date figures are provisional and are
    revised in later workbooks.

.. note::
    Duration bands differ by benefit. Five benefits split the long end at five years;
    Jobseeker's Allowance and Income Support stop at "2+ years" (``band_order`` 5),
    and Carer's Allowance has an extra ``Unknown`` band with no lower bound. A
    "5 years or over" claimant and a "2+ years" claimant are never mixed in one frame.

.. note::
    The "Under 3 months" band is only about 34% (Pension Credit) to 48% (Carer's
    Allowance) of the "3-6 months" band, because claims enter payment after the claim
    start date (processing lag and backdating). Flows into the first band are
    therefore undercounted, and cohort retention can only be measured from the 3-6
    month band (see :func:`retained_share`). DLA and Jobseeker's Allowance are closed
    to new claims, so cohort methods do not apply to them.

Example:
    >>> from bolster.data_sources.dfc import benefit_statistics_summary as bss
    >>> df = bss.get_duration_of_claim("pension-credit")
    >>> {"date", "duration_band", "band_order", "lower_bound_months", "claimants"} <= set(df.columns)
    True
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import numpy as np
import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.text import MONTH_TOKEN_PATTERN, month_number
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

if TYPE_CHECKING:
    from bs4.element import Tag

logger = logging.getLogger(__name__)

SITE_URL = "https://www.communities-ni.gov.uk"
TOPIC_URL = f"{SITE_URL}/articles/benefits-statistics-summary"
EXTRACT_DATE_URL = f"{SITE_URL}/publications/benefit-claimants-extract-date-provisional"

_PUBLICATION_SLUG_RE = re.compile(
    rf"/publications/benefits-statistics-summary-publication-[a-z-]*?-({MONTH_TOKEN_PATTERN})-(\d{{4}})/?$",
    re.IGNORECASE,
)

# A summary release is never revised in place; the extract-date workbook is replaced monthly
_SUMMARY_TTL_HOURS = 24 * 90
_EXTRACT_TTL_HOURS = 24 * 3

_downloader = CachedDownloader("dfc_benefit_statistics_summary", timeout=60)


class BenefitDataError(Exception):
    """Base exception for benefit statistics errors."""

    pass


class BenefitDataNotFoundError(BenefitDataError):
    """Raised when a publication, workbook or release cannot be located or downloaded."""

    pass


class BenefitTableNotFoundError(BenefitDataError):
    """Raised when a workbook has no table (or sheet) with the requested title."""

    pass


class BenefitCohortError(BenefitDataError, ValueError):
    """Raised when a cohort measure is requested for a benefit where it is not meaningful."""

    pass


download_file = bind_download_file(_downloader, BenefitDataNotFoundError, _SUMMARY_TTL_HOURS)


@dataclass(frozen=True)
class _Benefit:
    name: str
    file_pattern: re.Pattern[str] | None  # matches the summary workbook's file name
    sheet_pattern: re.Pattern[str]  # matches the title of the extract-date sheet
    duration: str | None  # "series", "snapshot" or None


def _benefit(name: str, file_pattern: str | None, sheet_pattern: str, duration: str | None) -> _Benefit:
    return _Benefit(
        name,
        re.compile(file_pattern, re.IGNORECASE) if file_pattern else None,
        re.compile(sheet_pattern, re.IGNORECASE),
        duration,
    )


# Workbook file names are matched by pattern, not stored as URLs, so a new upload month
# in the path does not matter.
_BENEFITS: dict[str, _Benefit] = {
    "attendance-allowance": _benefit(
        "Attendance Allowance", r"/bss-attendance-allowance-", r"^attendance allowance\b", None
    ),
    "carers-allowance": _benefit("Carer's Allowance", r"/bss-carers-allowance-", r"^carer.?s allowance\b", "series"),
    "dla": _benefit(
        "Disability Living Allowance", r"/bss-d[a-z-]*living-allowance-", r"^d\w* living allowance\b", "series"
    ),
    "esa": _benefit(
        "Employment and Support Allowance",
        r"/bss-employment-and-support-allowance-",
        r"^employment (and|&) support allowance\b",
        "snapshot",
    ),
    "income-support": _benefit("Income Support", r"/bss-income-support-", r"^income support\b", "series"),
    "jobseekers-allowance": _benefit(
        "Jobseeker's Allowance", r"/bss-jobseekers-allowance-", r"^jobseeker.?s allowance\b", "series"
    ),
    "pension-credit": _benefit("Pension Credit", r"/bss-pension-credit-", r"^pension credit\b", "series"),
    "state-pension": _benefit("State Pension", r"/bss-state-pension-", r"^state pension\b", None),
    # Only in the extract-date workbook
    "pip": _benefit("Personal Independence Payment", None, r"^personal independence payments?\b", None),
}

# Table titles, matched after lowercasing and removal of the "Table N:" prefix and "[note]" suffix
_TITLE_DURATION_SERIES = re.compile(r"claimants time series by duration of claim")
_TITLE_ESA_AGE = re.compile(r"claimants by age and duration of claim")
_TITLE_ESA_PHASE = re.compile(r"claimants by phase and duration of claim")

# Canonical band -> (band_order, lower bound in months, upper bound in months or inf).
# "2+ years" is the open top band of Jobseeker's Allowance and Income Support and never
# shares a frame with "2-5 years" or "5+ years".
_BANDS: dict[str, tuple[int, float, float]] = {
    "Unknown": (-1, np.nan, np.nan),
    "Under 3 months": (0, 0, 3),
    "3-6 months": (1, 3, 6),
    "6-12 months": (2, 6, 12),
    "1-2 years": (3, 12, 24),
    "2-5 years": (4, 24, 60),
    "5+ years": (5, 60, np.inf),
    "2+ years": (6, 24, np.inf),
}

_BAND_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern), band)
    for pattern, band in (
        (r"^unknown$", "Unknown"),
        (r"^(under|up to) 3 months$", "Under 3 months"),
        (r"^3( months)? (up )?to (under )?6 months$", "3-6 months"),
        (r"^6( months)? (up )?to (under )?(12 months|1 year)$", "6-12 months"),
        (r"^1( years?)? (up )?to (under )?2 years$", "1-2 years"),
        (r"^2( years?)? (up )?to (under )?5 years$", "2-5 years"),
        (r"^(5 years (or|and) over|over 5 years)$", "5+ years"),
        (r"^2 years (or|and) over$", "2+ years"),
    )
)

_SUPPRESSED = frozenset(
    {"", "-", "–", "—", "*", "x", "c", "z", "u", ":", "..", "...", "n/a", "na", "[x]", "[c]", "[z]"}
)
_NOTE_MARKER_RE = re.compile(r"\s*[\[{][^\]}]*[\]}]")
_TABLE_PREFIX_RE = re.compile(r"^.*?\btable\s+\d+\s*[:.]\s*", re.IGNORECASE)
_AGE_PREFIX_RE = re.compile(r"^\(\w\)\s*")
_MONTH_YEAR_RE = re.compile(rf"\b({MONTH_TOKEN_PATTERN})\s+(\d{{4}})\b", re.IGNORECASE)

# Rounding to 10 leaves each cell up to 5 out, so a row's bands can differ from its published total
_ROUNDING_ALLOWANCE_PER_CELL = 5


def list_benefits() -> pd.DataFrame:
    """List the benefits this module knows and which tables each has.

    Returns:
        One row per benefit with ``benefit`` (the key used by every function), ``name``,
        ``duration`` (``"series"`` for a quarterly time series read by
        :func:`get_duration_of_claim`, ``"snapshot"`` for the ESA tables read by
        :func:`get_esa_duration_snapshot`, ``None`` for no duration table) and
        ``extract_date`` (always ``True``).

    Example:
        >>> df = list_benefits()
        >>> sorted(df.loc[df["duration"] == "series", "benefit"])
        ['carers-allowance', 'dla', 'income-support', 'jobseekers-allowance', 'pension-credit']
    """
    return pd.DataFrame(
        [{"benefit": key, "name": b.name, "duration": b.duration, "extract_date": True} for key, b in _BENEFITS.items()]
    )


def _benefit_for(key: str) -> _Benefit:
    try:
        return _BENEFITS[key]
    except KeyError:
        raise ValueError(f"Unknown benefit {key!r}. Available: {', '.join(_BENEFITS)}") from None


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def list_publications(force_refresh: bool = False) -> list[dict]:
    """List the quarterly Benefit Statistics Summary releases, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dicts with ``release`` (``"YYYY-MM"``), ``year``, ``month`` and ``url`` (publication page).

    Raises:
        BenefitDataNotFoundError: If the topic page cannot be fetched or lists no releases.
    """
    try:
        soup = fetch_soup(TOPIC_URL, force_refresh=force_refresh)
    except Exception as e:
        raise BenefitDataNotFoundError(f"Could not fetch {TOPIC_URL}: {e}") from e

    publications: dict[str, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _PUBLICATION_SLUG_RE.search(href)
        if not match:
            continue
        month, year = month_number(match.group(1)), int(match.group(2))
        release = f"{year}-{month:02d}"
        publications.setdefault(
            release, {"release": release, "year": year, "month": month, "url": make_absolute_url(href, SITE_URL)}
        )

    if not publications:
        raise BenefitDataNotFoundError(f"No Benefit Statistics Summary releases found on {TOPIC_URL}")
    return sorted(publications.values(), key=lambda p: (p["year"], p["month"]), reverse=True)


def _resolve_publication(release: str | None, force_refresh: bool) -> dict:
    publications = list_publications(force_refresh=force_refresh)
    if release is None:
        return publications[0]
    for publication in publications:
        if publication["release"] == release:
            return publication
    available = ", ".join(p["release"] for p in publications)
    raise BenefitDataNotFoundError(
        f"No Benefit Statistics Summary release {release!r}. Available releases: {available}"
    )


def _summary_workbook_url(benefit: str, publication: dict, force_refresh: bool) -> str:
    pattern = _benefit_for(benefit).file_pattern
    if pattern is None:
        raise BenefitDataNotFoundError(f"{benefit!r} has no Benefit Statistics Summary workbook")
    try:
        links = scrape_file_links(publication["url"], file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as e:
        raise BenefitDataNotFoundError(f"Could not fetch {publication['url']}: {e}") from e
    for link in links:
        if pattern.search(link["url"]):
            return link["url"]
    raise BenefitDataNotFoundError(f"No {benefit} workbook linked on {publication['url']}")


# ---------------------------------------------------------------------------
# Workbook reading and cell parsing
# ---------------------------------------------------------------------------

Sheets = list[tuple[str, list[list[Any]]]]


def read_sheets(file_path: Path | str) -> Sheets:
    """Read every worksheet of an ``.xlsx`` workbook as raw rows.

    Args:
        file_path: Path to the workbook.

    Returns:
        ``(sheet_name, rows)`` pairs; cells keep their native type (``datetime``, ``int``, ``str``)
        and rows are right-trimmed of empty cells.
    """
    import openpyxl

    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    sheets: Sheets = []
    try:
        for ws in workbook.worksheets:
            rows: list[list[Any]] = []
            for raw in ws.iter_rows(values_only=True):
                cells = list(raw)
                while cells and (cells[-1] is None or cells[-1] == ""):
                    cells.pop()
                rows.append(cells)
            sheets.append((ws.title, rows))
    finally:
        workbook.close()
    return sheets


def parse_count(value: Any) -> float:
    """Parse a published cell into a number.

    Suppression symbols become ``NaN``; footnote markers and thousands separators are removed.

    Raises:
        BenefitDataError: If the cell is neither a number nor a recognised suppression symbol.

    Example:
        >>> parse_count("1,230")
        1230.0
        >>> import math
        >>> math.isnan(parse_count("[x]")) and math.isnan(parse_count(None)) and math.isnan(parse_count("-"))
        True
    """
    if value is None:
        return float("nan")
    if isinstance(value, bool):
        raise BenefitDataError(f"Unrecognised cell value {value!r}")
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = _NOTE_MARKER_RE.sub("", str(value)).strip().replace(",", "")
    if cleaned.lower() in _SUPPRESSED:
        return float("nan")
    try:
        return float(cleaned)
    except ValueError:
        raise BenefitDataError(
            f"Unrecognised cell value {value!r}: neither a number nor a suppression symbol"
        ) from None


def _title_of(rows: list[list[Any]]) -> str:
    """Lowercase title of a sheet's first cell without the ``Table N:`` prefix and ``[note]`` suffix."""
    if not rows or not rows[0] or rows[0][0] is None:
        return ""
    return _NOTE_MARKER_RE.sub("", _TABLE_PREFIX_RE.sub("", str(rows[0][0]))).strip().lower()


def find_table(sheets: Sheets, pattern: re.Pattern[str], what: str, context: str) -> list[list[Any]]:
    """Return the rows of the single worksheet whose title matches ``pattern``.

    Raises:
        BenefitTableNotFoundError: If no worksheet, or more than one, matches.
    """
    matches = [(name, rows) for name, rows in sheets if pattern.search(_title_of(rows))]
    if not matches:
        raise BenefitTableNotFoundError(f"{context} has no table titled like '{what}'")
    if len(matches) > 1:
        raise BenefitTableNotFoundError(
            f"{context} has several tables titled like '{what}' ({', '.join(n for n, _ in matches)})"
        )
    return matches[0][1]


def normalise_band(label: Any) -> str:
    """Map a published duration header onto the canonical band label.

    Raises:
        BenefitDataError: If the label is not a recognised duration band.

    Example:
        >>> normalise_band("Over 5 years")
        '5+ years'
        >>> normalise_band("1 year up to 2 years")
        '1-2 years'
        >>> normalise_band("2 years and over")
        '2+ years'
    """
    text = " ".join(str(label).split("\n")[-1].split()).lower()
    for pattern, band in _BAND_RULES:
        if pattern.match(text):
            return band
    raise BenefitDataError(f"Unrecognised duration band {label!r}")


def _band_columns(band: str) -> dict[str, Any]:
    order, lower, _ = _BANDS[band]
    return {"band_order": order, "lower_bound_months": lower}


def _is_total(label: Any) -> bool:
    return str(label).strip().lower() == "total"


def _check_total(row_label: Any, values: list[float], total: float, context: str) -> None:
    if np.isnan(total) or any(np.isnan(v) for v in values):
        return
    if abs(sum(values) - total) > _ROUNDING_ALLOWANCE_PER_CELL * (len(values) + 1):
        raise BenefitDataError(f"{context}: {row_label} bands sum to {sum(values):.0f} but the total is {total:.0f}")


def _header_index(rows: list[list[Any]], first_cell: str, context: str) -> int:
    for i, row in enumerate(rows[:12]):
        if row and row[0] is not None and str(row[0]).strip().lower() == first_cell.lower():
            return i
    raise BenefitTableNotFoundError(f"{context} has no header row starting '{first_cell}'")


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    df["lower_bound_months"] = df["lower_bound_months"].astype(float)
    df["band_order"] = df["band_order"].astype(int)
    df["claimants"] = df["claimants"].astype(float)
    return df


# ---------------------------------------------------------------------------
# Duration of claim: quarterly time series
# ---------------------------------------------------------------------------


def parse_duration_of_claim(file_path: Path | str, benefit: str, release: str) -> pd.DataFrame:
    """Parse the quarterly claimants-by-duration table of one summary workbook.

    Args:
        file_path: Path to the benefit's summary workbook.
        benefit: Benefit key (see :func:`list_benefits`).
        release: Release identifier, used in messages and the ``release`` column.

    Returns:
        Tidy frame with ``release``, ``benefit``, ``date``, ``duration_band``, ``band_order``,
        ``lower_bound_months`` and ``claimants``.

    Raises:
        BenefitTableNotFoundError: If the workbook has no claimants-by-duration time series.
        BenefitDataError: If the table is malformed, not contiguous quarterly, or a row's bands
            disagree with its total beyond rounding.
    """
    context = f"The {release} {benefit} workbook"
    rows = find_table(
        read_sheets(file_path), _TITLE_DURATION_SERIES, "claimants time series by duration of claim", context
    )
    header_at = _header_index(rows, "date", context)
    columns: list[tuple[int, str | None]] = []
    for j, label in enumerate(rows[header_at][1:], start=1):
        columns.append((j, None if _is_total(label) else normalise_band(label)))
    bands = [band for _, band in columns if band]
    if len(set(bands)) != len(bands) or not bands:
        raise BenefitDataError(f"{context} has duplicate or no duration bands: {bands}")
    total_col = next((j for j, band in columns if band is None), None)

    records: list[dict[str, Any]] = []
    for row in rows[header_at + 1 :]:
        stamp = row[0] if row else None
        if not hasattr(stamp, "year"):
            break
        date = pd.Timestamp(stamp)
        values = []
        for j, band in columns:
            if band is None:
                continue
            value = parse_count(row[j] if j < len(row) else None)
            values.append(value)
            records.append(
                {
                    "release": release,
                    "benefit": benefit,
                    "date": date,
                    "duration_band": band,
                    "claimants": value,
                    **_band_columns(band),
                }
            )
        if total_col is not None:
            _check_total(date.date(), values, parse_count(row[total_col] if total_col < len(row) else None), context)

    if not records:
        raise BenefitDataError(f"{context}: the duration table has no dated rows")
    df = pd.DataFrame(records)
    dates = sorted(df["date"].unique())
    steps = {(b.year - a.year) * 12 + b.month - a.month for a, b in zip(dates, dates[1:], strict=False)}
    if steps - {3}:
        raise BenefitDataError(f"{context}: duration dates are not contiguous quarters (month steps {sorted(steps)})")
    df = _finish(df).sort_values(["date", "band_order"], ignore_index=True)
    return df[["release", "benefit", "date", "duration_band", "band_order", "lower_bound_months", "claimants"]]


def get_duration_of_claim(benefit: str, release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Claimants by duration of claim, quarterly, for one benefit.

    The window is the five years ending at the release month. Duration bands are
    ``Under 3 months``, ``3-6 months``, ``6-12 months``, ``1-2 years``, then ``2-5 years``
    and ``5+ years`` (or ``2+ years`` for Jobseeker's Allowance and Income Support).
    Carer's Allowance also has an ``Unknown`` band. The ``Under 3 months`` band is
    undercounted (see the module notes).

    Args:
        benefit: One of ``carers-allowance``, ``dla``, ``income-support``,
            ``jobseekers-allowance``, ``pension-credit``. ESA has snapshot tables only
            (:func:`get_esa_duration_snapshot`); Attendance Allowance, State Pension and PIP have none.
        release: ``"YYYY-MM"`` of the release (default: latest).
        force_refresh: Bypass the caches.

    Returns:
        Tidy frame: ``release``, ``benefit``, ``date`` (quarter end), ``duration_band``,
        ``band_order`` (ascending with duration; ``-1`` for ``Unknown``), ``lower_bound_months``
        (``NaN`` for ``Unknown``) and ``claimants`` (rounded to 10; suppressed cells ``NaN``).

    Raises:
        ValueError: If ``benefit`` is unknown or publishes no duration time series.
        BenefitDataNotFoundError: If the release or workbook cannot be found.
        BenefitTableNotFoundError: If that release's workbook lacks the table.

    Example:
        >>> df = get_duration_of_claim("pension-credit")
        >>> bool(df["claimants"].notna().any())
        True
    """
    info = _benefit_for(benefit)
    if info.duration != "series":
        hint = " Use get_esa_duration_snapshot()." if info.duration == "snapshot" else ""
        raise ValueError(f"{benefit!r} has no quarterly duration-of-claim time series.{hint}")
    publication = _resolve_publication(release, force_refresh)
    url = _summary_workbook_url(benefit, publication, force_refresh)
    path = download_file(url, force_refresh=force_refresh)
    return parse_duration_of_claim(path, benefit, publication["release"])


# ---------------------------------------------------------------------------
# Duration of claim: ESA snapshot
# ---------------------------------------------------------------------------


def _title_month_end(rows: list[list[Any]], context: str) -> pd.Timestamp:
    title = _NOTE_MARKER_RE.sub("", str(rows[0][0]))
    matches = _MONTH_YEAR_RE.findall(title)
    if not matches:
        raise BenefitDataError(f"{context}: no 'Month YYYY' snapshot date in the table title")
    month_token, year = matches[-1][0], int(matches[-1][1])
    return cast(
        "pd.Timestamp", pd.Timestamp(year=year, month=month_number(month_token), day=1) + pd.offsets.MonthEnd(0)
    )


def parse_esa_duration_snapshot(file_path: Path | str, release: str, by: str = "age") -> pd.DataFrame:
    """Parse ESA claimants by duration of claim, by age or by phase, from one workbook.

    Raises:
        ValueError: If ``by`` is not ``"age"`` or ``"phase"``.
        BenefitTableNotFoundError: If the workbook lacks the table.
        BenefitDataError: If the table is malformed or a row disagrees with its total beyond rounding.
    """
    if by not in ("age", "phase"):
        raise ValueError(f"by must be 'age' or 'phase', not {by!r}")
    context = f"The {release} esa workbook"
    pattern, what = (
        (_TITLE_ESA_AGE, "claimants by age and duration of claim")
        if by == "age"
        else (
            _TITLE_ESA_PHASE,
            "claimants by phase and duration of claim",
        )
    )
    rows = find_table(read_sheets(file_path), pattern, what, context)
    as_at = _title_month_end(rows, context)
    header_at = _header_index(rows, "age band" if by == "age" else "duration of claim", context)
    header = rows[header_at]
    body = []
    for row in rows[header_at + 1 :]:
        if not row or row[0] is None or str(row[0]).strip() == "":
            break
        body.append(row)

    records: list[dict[str, Any]] = []

    def add(category: str, band: str, value: float) -> None:
        records.append(
            {
                "release": release,
                "as_at": as_at,
                "by": by,
                "category": category,
                "duration_band": band,
                "claimants": value,
                **_band_columns(band),
            }
        )

    if by == "age":
        bands = {j: (None if _is_total(h) else normalise_band(h)) for j, h in enumerate(header) if j > 0}
        for row in body:
            if _is_total(row[0]):
                continue
            category = _AGE_PREFIX_RE.sub("", str(row[0]).strip())
            values = []
            for j, band in bands.items():
                if band:
                    values.append(parse_count(row[j] if j < len(row) else None))
                    add(category, band, values[-1])
            total_col = next((j for j, band in bands.items() if band is None), None)
            if total_col is not None:
                _check_total(category, values, parse_count(row[total_col] if total_col < len(row) else None), context)
    else:
        phases = {j: str(h).strip() for j, h in enumerate(header) if j > 0}
        for row in body:
            if _is_total(row[0]):
                continue
            band = normalise_band(row[0])
            values = []
            for j, phase in phases.items():
                if not _is_total(phase):
                    values.append(parse_count(row[j] if j < len(row) else None))
                    add(phase, band, values[-1])
            total_col = next((j for j, phase in phases.items() if _is_total(phase)), None)
            if total_col is not None:
                _check_total(row[0], values, parse_count(row[total_col] if total_col < len(row) else None), context)

    if not records:
        raise BenefitDataError(f"{context}: the '{what}' table has no data rows")
    return _finish(pd.DataFrame(records)).sort_values(["category", "band_order"], ignore_index=True)


def get_esa_duration_snapshot(by: str = "age", release: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """ESA claimants by duration of claim for the release month, by age band or phase of claim.

    These are single-month snapshots, not a time series.

    Args:
        by: ``"age"`` (age band by duration) or ``"phase"`` (phase of claim by duration).
        release: ``"YYYY-MM"`` of the release (default: latest).
        force_refresh: Bypass the caches.

    Returns:
        Tidy frame: ``release``, ``as_at`` (month end), ``by``, ``category`` (age band without the
        ``(a)`` prefix, or phase), ``duration_band``, ``band_order``, ``lower_bound_months`` and
        ``claimants``. Total rows and columns are dropped.

    Raises:
        BenefitDataNotFoundError: If the release or workbook cannot be found.
        BenefitTableNotFoundError: If that release's workbook lacks the table.

    Example:
        >>> df = get_esa_duration_snapshot()
        >>> sorted(df["by"].unique())
        ['age']
    """
    if by not in ("age", "phase"):
        raise ValueError(f"by must be 'age' or 'phase', not {by!r}")
    publication = _resolve_publication(release, force_refresh)
    url = _summary_workbook_url("esa", publication, force_refresh)
    path = download_file(url, force_refresh=force_refresh)
    return parse_esa_duration_snapshot(path, publication["release"], by=by)


# ---------------------------------------------------------------------------
# Cohort retention
# ---------------------------------------------------------------------------

_COHORT_REFUSALS = {
    "dla": "it is closed to new claims, so no cohort enters its bands",
    "jobseekers-allowance": "it is closed to new claims, so no cohort enters its bands",
    "income-support": "it is closed to new claims and its duration table stops at '2+ years'",
    "pension-credit": "its 3-6 month band is too small for the longer bands: retention comes out above 100%",
    "esa": "its duration tables are single snapshots, not a time series",
}


def retained_share(
    benefit: str,
    from_band: str = "3-6 months",
    to_band: str = "1-2 years",
    release: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Share of an entry cohort still claiming when it reaches a longer duration band.

    Method: quarterly snapshots are three months apart, so claimants in a band
    ``[lo, hi)`` months are one quarter's intake wide. The people now in ``to_band`` entered
    ``from_band`` ``j`` quarters earlier, for each whole ``j`` with ``from_lo + 3j >= to_lo`` and
    ``from_hi + 3j <= to_hi``. The cohort is the sum of the ``from_band`` counts at those earlier
    snapshots, and ``retained_share`` is ``to_band`` now divided by that sum. For ``3-6 months``
    to ``1-2 years`` that is the 1-2 year band divided by the sum of the 3-6 month band three
    to six quarters earlier.

    Limits: it is measured from the 3-6 month band, not from claim start, because the
    ``Under 3 months`` band is undercounted (claims enter payment after the claim start date).
    It treats a band's change as retention only: claimants who leave and re-claim, and
    claims that start before the dataset window, are not tracked, and counts are rounded to 10.
    Only Carer's Allowance is accepted: its retention to 1-2 years is coherent (88% to 96% across
    2023 to 2026, about 92% on average),
    Pension Credit exceeds 100%, and DLA, Income Support and Jobseeker's Allowance are closed to new claims.

    Args:
        benefit: Must be ``carers-allowance``.
        from_band: Entry band, a finite band starting at 3 months or later (default ``"3-6 months"``).
        to_band: Later finite band (default ``"1-2 years"``).
        release: ``"YYYY-MM"`` of the release (default: latest).
        force_refresh: Bypass the caches.

    Returns:
        Frame with ``date`` (when ``to_band`` is observed), ``benefit``, ``from_band``, ``to_band``,
        ``cohort_claimants``, ``current_claimants`` and ``retained_share`` (0-1). Dates without
        every cohort snapshot in the window are omitted.

    Raises:
        BenefitCohortError: If the benefit or band pair is not meaningful for cohort retention.
        BenefitDataNotFoundError, BenefitTableNotFoundError: As :func:`get_duration_of_claim`.
    """
    _benefit_for(benefit)
    if benefit != "carers-allowance":
        reason = _COHORT_REFUSALS.get(benefit, "it publishes no duration-of-claim time series")
        raise BenefitCohortError(f"retained_share is not meaningful for {benefit!r}: {reason}")
    pair = _cohort_steps(from_band, to_band)
    df = get_duration_of_claim(benefit, release=release, force_refresh=force_refresh)
    return _retained_from_series(df, benefit, from_band, to_band, pair)


def _cohort_steps(from_band: str, to_band: str) -> tuple[int, int]:
    for band in (from_band, to_band):
        if band not in _BANDS or band == "Unknown":
            raise BenefitCohortError(f"Unknown duration band {band!r}")
    _, from_lo, from_hi = _BANDS[from_band]
    _, to_lo, to_hi = _BANDS[to_band]
    if from_lo < 3 or not np.isfinite(from_hi) or not np.isfinite(to_hi):
        raise BenefitCohortError(
            "from_band must start at 3 months or later (earlier bands are undercounted) and both bands must be bounded"
        )
    lag_min, lag_max = (to_lo - from_lo) / 3, (to_hi - from_hi) / 3
    if lag_min != int(lag_min) or lag_max != int(lag_max) or lag_min < 1 or lag_max < lag_min:
        raise BenefitCohortError(f"{from_band!r} cannot be followed into {to_band!r} on a quarterly series")
    return int(lag_min), int(lag_max)


def _retained_from_series(
    df: pd.DataFrame, benefit: str, from_band: str, to_band: str, steps: tuple[int, int]
) -> pd.DataFrame:
    wide = df.pivot(index="date", columns="duration_band", values="claimants").sort_index()
    for band in (from_band, to_band):
        if band not in wide.columns:
            raise BenefitTableNotFoundError(f"The {benefit} duration table has no {band!r} band")
    lag_min, lag_max = steps
    cohort = sum(wide[from_band].shift(lag) for lag in range(lag_min, lag_max + 1))
    out = pd.DataFrame(
        {
            "date": wide.index,
            "benefit": benefit,
            "from_band": from_band,
            "to_band": to_band,
            "cohort_claimants": cohort.to_numpy(),
            "current_claimants": wide[to_band].to_numpy(),
        }
    )
    out = out.dropna(subset=["cohort_claimants", "current_claimants"]).reset_index(drop=True)
    out["retained_share"] = out["current_claimants"] / out["cohort_claimants"]
    return out


# ---------------------------------------------------------------------------
# Claimants by extract date
# ---------------------------------------------------------------------------


def _extract_workbook_url(force_refresh: bool) -> str:
    try:
        links = scrape_file_links(EXTRACT_DATE_URL, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as e:
        raise BenefitDataNotFoundError(f"Could not fetch {EXTRACT_DATE_URL}: {e}") from e
    if not links:
        raise BenefitDataNotFoundError(f"No .xlsx workbook linked on {EXTRACT_DATE_URL}")
    return links[0]["url"]


def _sheet_title(rows: list[list[Any]]) -> str:
    for row in rows[:10]:
        for cell in row:
            if isinstance(cell, str) and re.search(r"by extract date\s*$", cell.strip(), re.IGNORECASE):
                return cell.strip()
    return ""


def parse_claimants_by_extract_date(file_path: Path | str, benefit: str | None = None) -> pd.DataFrame:
    """Parse the extract-date workbook into one tidy frame.

    Sheets are identified by the title line ("<Benefit> Claimants by Extract Date"), not by
    sheet name.

    Args:
        file_path: Path to the workbook.
        benefit: One benefit key, or ``None`` for every benefit.

    Returns:
        Frame with ``benefit``, ``date`` (extract date), ``claimants`` and ``measure``
        (``"claimants"``, or ``"claims_in_payment"`` for PIP).

    Raises:
        BenefitTableNotFoundError: If a requested benefit has no sheet.
        BenefitDataError: If a sheet is malformed.
    """
    wanted = [benefit] if benefit else list(_BENEFITS)
    if benefit:
        _benefit_for(benefit)
    sheets = [(rows, _sheet_title(rows)) for _, rows in read_sheets(file_path)]
    frames = []
    for key in wanted:
        pattern = _BENEFITS[key].sheet_pattern
        found = [rows for rows, title in sheets if title and pattern.search(title.lower())]
        if len(found) != 1:
            raise BenefitTableNotFoundError(
                f"The extract-date workbook has {len(found)} sheets titled like '{_BENEFITS[key].name} by extract date'"
            )
        frames.append(_parse_extract_sheet(found[0], key))
    return pd.concat(frames, ignore_index=True)


def _parse_extract_sheet(rows: list[list[Any]], key: str) -> pd.DataFrame:
    header_at = next(
        (i for i, row in enumerate(rows[:15]) if len(row) > 2 and str(row[1]).strip().lower() == "extract date"), None
    )
    if header_at is None:
        raise BenefitTableNotFoundError(f"The extract-date sheet for {key} has no 'Extract Date' header")
    measure = "claims_in_payment" if "claims in payment" in str(rows[header_at][2]).lower() else "claimants"
    records = []
    for row in rows[header_at + 1 :]:
        if len(row) < 3 or not hasattr(row[1], "year"):
            break
        records.append(
            {"benefit": key, "date": pd.Timestamp(row[1]), "claimants": parse_count(row[2]), "measure": measure}
        )
    if not records:
        raise BenefitDataError(f"The extract-date sheet for {key} has no dated rows")
    df = pd.DataFrame(records)
    if df["date"].duplicated().any():
        raise BenefitDataError(f"The extract-date sheet for {key} repeats an extract date")
    return df.sort_values("date", ignore_index=True)


def get_claimants_by_extract_date(benefit: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Provisional claimants (PIP: claims in payment) at each extract date.

    Extract dates are monthly or four-weekly depending on the benefit, and counts are
    rounded to 100. The figures are provisional and revised in later workbooks. The State
    Pension series stops in 2020 (the publisher suspended it pending a new system).

    Args:
        benefit: One benefit key (see :func:`list_benefits`), or ``None`` for all, stacked.
        force_refresh: Bypass the caches.

    A ``claimants`` of ``0`` is a published number, a blank or suppression symbol is ``NaN``. The Income Support
    sheet prints a numeric ``0`` at every extract from 19 October 2025 (it was 100 at 21 September and 5 October
    2025); the workbook's notes say only that figures are rounded to the nearest hundred, provisional and
    "an indicative guide", and give no reason for the zeros, so they are kept as published and not read here as
    suppressed.

    Returns:
        Frame with ``benefit``, ``date``, ``claimants`` and ``measure``.

    Raises:
        ValueError: If ``benefit`` is unknown.
        BenefitDataNotFoundError: If the workbook cannot be found.
        BenefitTableNotFoundError: If the workbook lacks the benefit's sheet.

    Example:
        >>> df = get_claimants_by_extract_date("carers-allowance")
        >>> bool((df["claimants"] > 0).all())
        True
    """
    if benefit:
        _benefit_for(benefit)
    path = download_file(
        _extract_workbook_url(force_refresh), cache_ttl_hours=_EXTRACT_TTL_HOURS, force_refresh=force_refresh
    )
    return parse_claimants_by_extract_date(path, benefit)
