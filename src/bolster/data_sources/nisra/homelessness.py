"""Northern Ireland Homelessness Bulletin statistics.

Biannual homelessness statistics from the Department for Communities NI (DfC),
sourced from Northern Ireland Housing Executive (NIHE) casework records.
Covers homeless presentations, acceptances, and temporary accommodation
placements, broken down by Local Government District (LGD).

Data is published approximately every six months (Apr–Sep and Oct–Mar periods),
roughly three months after each period ends.

Note: This data is **not** available in the NISRA PxStat API. It is published
directly by DfC as Excel workbooks.

Publisher:
    Department for Communities NI (DfC) / Northern Ireland Housing Executive (NIHE).
    Publication hub: https://www.communities-ni.gov.uk/articles/northern-ireland-homelessness-bulletin

Units:
    The households tables count households. The individuals tables (Apr-Sep 2026 bulletin onwards, see
    :func:`get_individuals_table`) count individuals, except that sheet 2.2 is titled households (see :func:`get_individuals_table`)
    and the placements tables (3.1, 3.2), which count placements: the workbook says they present "the overall number of
    placements in a given time period and [do] not represent distinct individuals. One individual may have several
    placements in a short timeframe." A ratio of ``placements`` to ``individuals`` therefore mixes units.
    All households-table counts are households. ``rate_per_1000`` (presentations only) is households
    presenting per 1,000 population, as published by DfC using the latest NISRA
    mid-year estimates. The acceptances sheet publishes counts only, with no rate.

Coverage:
    Households tables: biannual, 2018/19 to the latest release that has them (Oct-Mar 2025/26).
    Individuals tables: Apr-Sep 2026/27 onwards (one period so far).
    Geography: 11 Local Government Districts (LGDs) + NI total. Every district-keyed frame has a trailing
    ``lgd_code`` (ONS ``N09...``, NaN on the ``'Northern Ireland'`` row) and ``df.attrs["release"]``.

Example:
    >>> from bolster.data_sources.nisra import homelessness
    >>> df = homelessness.get_latest_data(section='presentations')
    >>> 'lgd' in df.columns
    True
"""

from __future__ import annotations

import contextlib
import logging
import re
import warnings
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, cast

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.excel import ExcelFile, parse_sheet, read_excel
from bolster.utils.fallback import FallbackWarning, PinnedRelease, ResolvedUrl, mark_fallback, resolve_url
from bolster.utils.geography import UnknownLGDError, lgd_code, with_lgd_code
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file  # noqa: F401

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

logger = logging.getLogger(__name__)

_SITE_ROOT = "https://www.communities-ni.gov.uk"

_HUB_URL = f"{_SITE_ROOT}/articles/northern-ireland-homelessness-bulletin"

# Pinned editions, served only with allow_fallback=True.
_PINNED_EDITION = "Oct-Mar 2025/26 bulletin"
_FALLBACK_URL = (
    "https://www.communities-ni.gov.uk/system/files/2026-06/ni-homelessness-bulletin-oct-mar-2026-tables.xlsx"
)
_PINNED_INDIVIDUALS_EDITION = "Apr-Sep 2026/27 bulletin (individuals tables)"
_PINNED_INDIVIDUALS_URL = "https://www.communities-ni.gov.uk/system/files/2026-12/ni-homelessness-bulletin-apr-sep-2026-tables-individuals.xlsx"

# Sheet names for each section of the households workbook
_SHEET_PRESENTATIONS_LGD = "1_3"
_SHEET_ACCEPTANCES_LGD = "2_3"

_PUBLICATION_PATH = re.compile(r"/publications/northern-ireland-homelessness-bulletin", re.IGNORECASE)


@dataclass(frozen=True)
class Release:
    """The bulletin release a tables workbook was taken from.

    Attributes:
        title: Title of the publication page, e.g. ``"Northern Ireland Homelessness Bulletin October 2025 - March 2026"``.
        page_url: URL of the publication page.
        workbook_url: URL of the tables workbook found on that page.
        newest_title: Title of the newest publication on the hub (whether or not it has this kind of workbook).
        is_newest: Whether ``page_url`` is the hub's newest publication.
    """

    title: str
    page_url: str
    workbook_url: str
    newest_title: str
    is_newest: bool


def _hub_publications() -> list[tuple[str, str]]:
    """List ``(title, url)`` of the publication pages linked from the hub, in hub order (newest first).

    Raises:
        NISRADataNotFoundError: If the hub links to no publication page.
    """
    seen: dict[str, str] = {}
    for a_tag in cast("list[Tag]", fetch_soup(_HUB_URL).find_all("a", href=True)):
        href = cast("str", a_tag["href"])
        if _PUBLICATION_PATH.search(href):
            seen.setdefault(make_absolute_url(href, _SITE_ROOT), a_tag.get_text(strip=True))
    if not seen:
        raise NISRADataNotFoundError("the hub page links to no homelessness bulletin publication page")
    return [(title, url) for url, title in seen.items()]


def _tables_workbook(page_url: str, individuals: bool) -> str | None:
    """Return the tables ``.xlsx`` on a publication page, or ``None``.

    The individuals workbook has ``individuals`` in its file name; the households workbook does not.
    """
    for link in scrape_file_links(page_url, ".xlsx", base_url=_SITE_ROOT):
        name = link["url"].lower()
        if "tables" in name and ("individuals" in name) == individuals:
            return cast("str", link["url"])
    return None


def _find_release(individuals: bool) -> Release:
    """Walk the hub's publication pages newest first and return the first with the wanted workbook.

    Raises:
        NISRADataNotFoundError: If no publication page has the wanted workbook.
    """
    publications = _hub_publications()
    for title, page_url in publications:
        workbook_url = _tables_workbook(page_url, individuals)
        if workbook_url is not None:
            return Release(title, page_url, workbook_url, publications[0][0], page_url == publications[0][1])
    kind = "individuals" if individuals else "households"
    raise NISRADataNotFoundError(f"none of the {len(publications)} publication pages has a {kind} tables workbook")


def _resolve_release(individuals: bool, allow_fallback: bool) -> tuple[ResolvedUrl, Release | None]:
    """Resolve the workbook URL, serving the pinned edition only if allowed.

    Returns:
        The resolved URL and the :class:`Release` it came from (``None`` when the pinned edition was served).
    """
    found: list[Release] = []

    def discover() -> str:
        found.append(_find_release(individuals))
        return found[0].workbook_url

    kind = "individuals" if individuals else "households"
    pinned = (
        PinnedRelease(_PINNED_INDIVIDUALS_URL, _PINNED_INDIVIDUALS_EDITION)
        if individuals
        else PinnedRelease(_FALLBACK_URL, _PINNED_EDITION)
    )
    resolved = resolve_url(
        discover,
        allow_fallback=allow_fallback,
        pinned=pinned,
        error_cls=NISRADataNotFoundError,
        what=f"the latest homelessness bulletin {kind} tables workbook",
        searched=f"the publication pages linked from {_HUB_URL}, newest first (an .xlsx link with 'tables' in its "
        f"name and {'with' if individuals else 'without'} 'individuals')",
    )
    return resolved, (found[0] if found else None)


def _mark_release(df: pd.DataFrame, release: Release) -> pd.DataFrame:
    """Record which release ``df`` came from in ``df.attrs["release"]``.

    When the release is not the hub's newest publication, also log a warning and emit a
    :class:`~bolster.utils.fallback.FallbackWarning`. No columns are added, so the frame keeps its schema.
    """
    df.attrs["release"] = {
        "title": release.title,
        "page_url": release.page_url,
        "workbook_url": release.workbook_url,
        "newest_publication": release.newest_title,
        "is_newest_publication": release.is_newest,
    }
    if not release.is_newest:
        message = (
            f"Serving the {release.title!r} tables: the newest publication ({release.newest_title!r}) "
            "has no workbook of this kind."
        )
        logger.warning(message)
        warnings.warn(message, FallbackWarning, stacklevel=3)
    return df


def get_latest_publication_url(allow_fallback: bool = False) -> str:
    """Find the newest households tables workbook (``ni-homelessness-bulletin-...-tables.xlsx``).

    Walks the publication pages linked from the DfC hub, newest first, and returns the first
    ``tables`` workbook whose file name does not contain ``individuals``. Since the Apr-Sep 2026
    bulletin DfC publishes only an individuals workbook, so this is the Oct-Mar 2026 release
    until a bulletin with households tables appears.

    Args:
        allow_fallback: If ``True``, return the pinned Oct–Mar 2025/26 edition URL
            when no publication page has a households workbook. If ``False`` (default), raise instead.

    Returns:
        Absolute URL of the Excel tables file.

    Raises:
        NISRADataNotFoundError: If no workbook is found and ``allow_fallback`` is ``False``.

    Example:
        >>> url = get_latest_publication_url()
        >>> 'communities-ni.gov.uk' in url
        True
    """
    return _resolve_release(False, allow_fallback)[0].url


def get_latest_individuals_publication_url(allow_fallback: bool = False) -> str:
    """Find the newest individuals tables workbook (``...-tables-individuals.xlsx``).

    Args:
        allow_fallback: If ``True``, return the pinned Apr–Sep 2026/27 individuals workbook URL
            when no publication page has one. If ``False`` (default), raise instead.

    Returns:
        Absolute URL of the Excel tables file.

    Raises:
        NISRADataNotFoundError: If no workbook is found and ``allow_fallback`` is ``False``.

    Example:
        >>> 'individuals' in get_latest_individuals_publication_url()
        True
    """
    return _resolve_release(True, allow_fallback)[0].url


_RATE_HEADER_MARKER = "per 1,000"
_LGD_HEADER_PREFIX = "local government district"


def _find_header_row(sheet_df: pd.DataFrame, sheet: str) -> int:
    """Return the index of the row whose first cell is the LGD column header.

    Raises:
        NISRAValidationError: If no such row exists in the sheet.
    """
    for idx in range(len(sheet_df)):
        cell = sheet_df.iat[idx, 0]
        if isinstance(cell, str) and cell.strip().lower().startswith(_LGD_HEADER_PREFIX):
            return idx
    raise NISRAValidationError(f"Sheet {sheet!r}: no 'Local government district' header row found")


def _clean_year(raw: object) -> str:
    """Strip a trailing footnote digit from a year label: ``'2023/242'`` -> ``'2023/24'``."""
    return re.sub(r"^(\d{4}/\d{2})\d+$", r"\1", str(raw).strip())


def _parse_lgd_period_sheet(
    sheet_df: pd.DataFrame,
    value_col_name: str,
    sheet: str,
    title_word: str,
    with_rate: bool,
) -> pd.DataFrame:
    """Parse a homelessness LGD-by-period sheet into long format.

    Two layouts are published, selected by ``with_rate``:

    - ``with_rate=True`` (sheet 1.3, presentations): each period spans two columns,
      a household count and "households presenting as homeless per 1,000 population".
      The header rows are the year row, the period row, then the column
      description row (the LGD header row). The year and period labels sit on the
      count column only, so they are forward-filled onto the rate column.
    - ``with_rate=False`` (sheet 2.3, acceptances): each period is a single
      household-count column; the year row is followed directly by the period
      row, which is the LGD header row. No rate is published.

    Data rows follow the header, one per LGD, ending with Northern Ireland.

    Args:
        sheet_df: Raw DataFrame read with ``header=None``.
        value_col_name: Name for the count column (e.g. ``'presentations'``).
        sheet: Sheet name, used in error messages.
        title_word: Word that must appear in the sheet title (``'presenting'`` /
            ``'accepted'``), guarding against reading the wrong table.
        with_rate: Whether the layout has a rate column after each count column.

    Returns:
        Long-format DataFrame with columns year, period, lgd, ``value_col_name``
        ``rate_per_1000`` when ``with_rate`` is true (households per 1,000
        population, as published) and a trailing ``lgd_code`` (ONS ``N09...``; NaN on the
        ``'Northern Ireland'`` row). Rows with '*' suppressed counts are dropped.

    Raises:
        NISRAValidationError: If the title, header rows or column layout are not
            the expected ones.
    """
    title = str(sheet_df.iat[0, 0]).lower()
    if title_word not in title:
        raise NISRAValidationError(f"Sheet {sheet!r}: title {sheet_df.iat[0, 0]!r} does not mention {title_word!r}")

    header_row = _find_header_row(sheet_df, sheet)
    period_row = header_row - 1 if with_rate else header_row
    if period_row < 1:
        raise NISRAValidationError(f"Sheet {sheet!r}: header rows are missing above the LGD header row")
    years_raw = list(sheet_df.iloc[period_row - 1])
    periods_raw = list(sheet_df.iloc[period_row])
    descriptions = [str(v) for v in sheet_df.iloc[header_row]]
    n_cols = sheet_df.shape[1]

    # Forward-fill: year/period labels may sit on the count column only
    years: list[str | None] = []
    periods: list[str | None] = []
    current_year: str | None = None
    current_period: str | None = None
    for y, p in zip(years_raw, periods_raw, strict=True):
        if pd.notna(y):
            current_year = _clean_year(y)
        if pd.notna(p):
            current_period = str(p).strip()
        years.append(current_year)
        periods.append(current_period)

    # (count column, rate column or None) for every period
    layout: list[tuple[int, int | None]] = []
    col = 1
    while col < n_cols:
        if years[col] is None or periods[col] is None:
            raise NISRAValidationError(f"Sheet {sheet!r}: column {col} has no year/period header")
        is_rate = _RATE_HEADER_MARKER in descriptions[col].lower()
        if with_rate:
            if is_rate or col + 1 >= n_cols or _RATE_HEADER_MARKER not in descriptions[col + 1].lower():
                raise NISRAValidationError(f"Sheet {sheet!r}: column {col} is not a count followed by a rate column")
            layout.append((col, col + 1))
            col += 2
        else:
            if any(
                _RATE_HEADER_MARKER in str(v).lower() for v in (sheet_df.iat[header_row, col], sheet_df.iat[0, col])
            ):
                raise NISRAValidationError(f"Sheet {sheet!r}: unexpected rate column at {col}")
            layout.append((col, None))
            col += 1
    if not layout:
        raise NISRAValidationError(f"Sheet {sheet!r}: no period columns found")

    records = []
    for row_idx in range(header_row + 1, len(sheet_df)):
        row = sheet_df.iloc[row_idx]
        lgd = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else None
        if not lgd or lgd in ("nan", "None", "") or lgd.lower().startswith("source"):
            continue
        # Stop at footnote rows
        if re.match(r"^\d+\.", lgd) or lgd.lower().startswith("note"):
            continue

        for count_col, rate_col in layout:
            raw_count = row.iloc[count_col]
            # Skip suppressed ('*') or missing values
            if str(raw_count).strip() in ("*", "nan", "None", ""):
                continue
            try:
                count = int(str(raw_count).replace(",", "").strip())
            except ValueError:
                continue

            record: dict[str, object] = {
                "year": years[count_col],
                "period": _normalise_period(cast("str", periods[count_col])),
                "lgd": lgd,
                value_col_name: count,
            }
            if rate_col is not None:
                rate: float | None = None
                with contextlib.suppress(ValueError, TypeError):
                    rate = float(str(row.iloc[rate_col]).replace(",", "").strip())
                record["rate_per_1000"] = rate
            records.append(record)

    table = pd.DataFrame(records)
    return with_lgd_code(table) if records else table


def _normalise_period(period: str) -> str:
    """Normalise period label variants to a consistent short form.

    Args:
        period: Raw period string from the spreadsheet header.

    Returns:
        Normalised string, e.g. ``'Apr-Sep'``, ``'Oct-Mar'``.

    Example:
        >>> _normalise_period('April-September')
        'Apr-Sep'
        >>> _normalise_period('October-March')
        'Oct-Mar'
    """
    period = period.strip()
    # Strip footnote markers
    period = re.sub(r"[¹²³⁴1234]\s*$", "", period).strip()

    mapping = {
        "april-september": "Apr-Sep",
        "october-march": "Oct-Mar",
        "july-december": "Jul-Dec",
        "january-june": "Jan-Jun",
    }
    lower = period.lower()
    for key, val in mapping.items():
        if lower.startswith(key[:5]):
            return val

    # Special cases: "Apr-Jun (Financial year Q1)" etc.
    if "apr" in lower and "jun" in lower:
        return "Apr-Jun"
    if "apr" in lower and "sep" in lower:
        return "Apr-Sep"
    if "oct" in lower and "mar" in lower:
        return "Oct-Mar"
    if "jul" in lower and "dec" in lower:
        return "Jul-Dec"
    if "jan" in lower and "jun" in lower:
        return "Jan-Jun"

    return period


def _read_sheet(file_path: str | Path, sheet: str) -> pd.DataFrame:
    """Read one sheet of the workbook with ``header=None``.

    Raises:
        NISRAValidationError: If the workbook has no sheet called ``sheet``.
    """
    xl = ExcelFile(file_path, engine="openpyxl")
    if sheet not in xl.sheet_names:
        raise NISRAValidationError(f"Workbook has no sheet {sheet!r}; found {xl.sheet_names}")
    return parse_sheet(xl, sheet, header=None)


def parse_presentations(file_path: str | Path) -> pd.DataFrame:
    """Parse the presentations-by-LGD sheet from a homelessness bulletin workbook.

    Args:
        file_path: Path to the downloaded Excel file.

    Returns:
        Long-format DataFrame with columns: year, period, lgd, presentations
        (households) and rate_per_1000 (households presenting per 1,000 population,
        as published in the sheet).

    Raises:
        NISRAValidationError: If the sheet is missing or does not have the expected layout.

    Example:
        >>> path = download_file(get_latest_publication_url(), cache_ttl_hours=24)
        >>> df = parse_presentations(path)
        >>> set(df.columns) >= {'year', 'period', 'lgd', 'presentations'}
        True
    """
    raw = _read_sheet(file_path, _SHEET_PRESENTATIONS_LGD)
    return _parse_lgd_period_sheet(raw, "presentations", _SHEET_PRESENTATIONS_LGD, "presenting", with_rate=True)


def parse_acceptances(file_path: str | Path) -> pd.DataFrame:
    """Parse the acceptances-by-LGD sheet from a homelessness bulletin workbook.

    Args:
        file_path: Path to the downloaded Excel file.

    Returns:
        Long-format DataFrame with columns: year, period, lgd, acceptances
        (households). The sheet publishes no rate, so there is no rate column.

    Raises:
        NISRAValidationError: If the sheet is missing or does not have the expected layout.

    Example:
        >>> path = download_file(get_latest_publication_url(), cache_ttl_hours=24)
        >>> df = parse_acceptances(path)
        >>> set(df.columns) >= {'year', 'period', 'lgd', 'acceptances'}
        True
    """
    raw = _read_sheet(file_path, _SHEET_ACCEPTANCES_LGD)
    return _parse_lgd_period_sheet(raw, "acceptances", _SHEET_ACCEPTANCES_LGD, "accepted", with_rate=False)


def get_latest_data(
    section: str = "presentations",
    force_refresh: bool = False,
    allow_fallback: bool = False,
) -> pd.DataFrame:
    """Download and return the NI homelessness bulletin data (households) from the latest release that has it.

    These are the households tables (workbook sheets ``1_3`` and ``2_3``). From the Apr-Sep 2026
    bulletin DfC publishes only an individuals workbook (see :func:`get_individuals_table`), so the data comes
    from the newest publication that has a households workbook, found by walking the hub's publication
    pages newest first: currently the **Oct-Mar 2026 bulletin**, which ends at 2025/26 Oct-Mar. The
    release served is recorded in ``df.attrs["release"]`` (``title``, ``page_url``, ``workbook_url``,
    ``newest_publication``, ``is_newest_publication``); when it is not the hub's newest publication a
    :class:`~bolster.utils.fallback.FallbackWarning` is emitted and a warning logged. No column is added.

    Args:
        section: Which section to return:
            - ``'presentations'`` (default): Households presenting as homeless
              by LGD and period.
            - ``'acceptances'``: Households accepted as homeless by LGD and period.
            - ``'all'``: Both sections combined with a ``'section'`` column.
        force_refresh: If ``True``, bypass the local cache and re-download.
        allow_fallback: If ``True``, serve the pinned Oct–Mar 2025/26 bulletin when the latest
            one cannot be found; the result is then marked (``fallback_used``, ``requested_period``
            and ``served_period`` columns, ``df.attrs["fallback"]``, a
            :class:`~bolster.utils.fallback.FallbackWarning`). If ``False`` (default), raise.

    Returns:
        Long-format DataFrame. For ``section='presentations'``, columns are:

        - **year** (str): Reporting year label (e.g. ``'2025/26'``).
        - **period** (str): Six-month period (e.g. ``'Oct-Mar'``, ``'Apr-Sep'``).
        - **lgd** (str): Local Government District name, or ``'Northern Ireland'``
          for the NI-wide total.
        - **presentations** (int): Households presenting as homeless.
        - **rate_per_1000** (float): Households presenting per 1,000 population,
          as published by DfC (population from the latest NISRA mid-year estimates).
        - **lgd_code** (str): ONS ``N09...`` district code, the join key to
          :mod:`bolster.utils.geography` and other sources; NaN on the ``'Northern Ireland'`` row.

        For ``section='acceptances'``, ``'presentations'`` is replaced by
        ``'acceptances'`` (households accepted as homeless) and there is no
        ``rate_per_1000`` column: the source sheet publishes counts only. For
        ``section='all'``, both are stacked in a ``'count'`` column with a
        ``'section'`` column (``'presentations'`` or ``'acceptances'``);
        ``rate_per_1000`` is NaN on acceptances rows.

    Raises:
        ValueError: If ``section`` is not one of the accepted values.
        NISRADataNotFoundError: If the latest workbook cannot be found and
            ``allow_fallback`` is ``False``, or the source file cannot be downloaded.

    Example:
        >>> df = get_latest_data()
        >>> 'lgd' in df.columns
        True
        >>> 'Northern Ireland' in df['lgd'].values
        True
    """
    valid = {"presentations", "acceptances", "all"}
    if section not in valid:
        raise ValueError(f"section must be one of {sorted(valid)!r}, got {section!r}")

    resolved, release = _resolve_release(False, allow_fallback)
    file_path = download_file(resolved.url, cache_ttl_hours=24 * 7, force_refresh=force_refresh)

    if section == "presentations":
        df = parse_presentations(file_path)
    elif section == "acceptances":
        df = parse_acceptances(file_path)
    else:
        # section == 'all'
        pres = parse_presentations(file_path)
        pres["section"] = "presentations"
        pres = pres.rename(columns={"presentations": "count"})

        acc = parse_acceptances(file_path)
        acc["section"] = "acceptances"
        acc = acc.rename(columns={"acceptances": "count"})

        stacked = pd.concat([pres, acc], ignore_index=True)
        # lgd_code stays the last column, after ``section``
        df = stacked[
            [c for c in stacked.columns if c != "lgd_code"] + ["lgd_code"]
        ]  # KeyError if a parser stops emitting it

    if resolved.fallback_reason is None:
        return _mark_release(df, cast("Release", release))
    return mark_fallback(
        df,
        requested="latest published bulletin",
        served=_PINNED_EDITION,
        reason=resolved.fallback_reason,
        served_url=resolved.url,
    )


def validate_data(df: pd.DataFrame, section: str = "presentations") -> bool:
    """Validate a homelessness bulletin DataFrame.

    Args:
        df: DataFrame returned by :func:`get_latest_data`.
        section: ``'presentations'`` or ``'acceptances'``, used to identify
            the count column.

    Returns:
        ``True`` if all checks pass.

    Raises:
        NISRAValidationError: If any check fails.

    Example:
        >>> df = get_latest_data('presentations')
        >>> validate_data(df, 'presentations')
        True
    """
    if df is None or df.empty:
        raise NISRAValidationError("Homelessness DataFrame is empty")

    count_col = "count" if "count" in df.columns else section
    required = {"year", "period", "lgd", count_col}
    missing = required - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing required columns: {sorted(missing)}")

    # Should cover multiple years (at least 5 periods of data)
    if len(df) < 5:
        raise NISRAValidationError(f"Too few rows ({len(df)}); expected at least 5")

    # NI total should be present
    if "Northern Ireland" not in df["lgd"].values:
        raise NISRAValidationError("'Northern Ireland' total row not found in lgd column")

    # No negative counts
    counts = df[count_col].dropna()
    if (counts < 0).any():
        raise NISRAValidationError(f"Negative values found in '{count_col}' column")

    # Sanity check: NI-wide presentations in a recent period should be > 1000
    ni_rows = df[df["lgd"] == "Northern Ireland"]
    if not ni_rows.empty:
        max_count = ni_rows[count_col].max()
        if max_count < 1000:
            raise NISRAValidationError(f"NI total {count_col} implausibly low (max={max_count}); expected >1000")

    return True


# ---------------------------------------------------------------------------
# Individuals tables (Apr-Sep 2026 bulletin onwards)
# ---------------------------------------------------------------------------

_YEAR_RE = re.compile(r"^(\d{4})[-/](\d{2})$")
_PERIOD_RE = re.compile(r"^[A-Za-z]{3,9}\s*-\s*[A-Za-z]{3,9}$")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_FOOTNOTE_RE = re.compile(r"^(\d+\.|source|back to)", re.IGNORECASE)
_SUPPRESSED = "*"
_NI = "Northern Ireland"
_TOTAL_LABEL = "Total"


def _text(value: object) -> str:
    """Cell text with whitespace collapsed; empty for a missing cell."""
    return "" if value is None or pd.isna(cast("Any", value)) else re.sub(r"\s+", " ", str(value)).strip()


def _number(value: object, table: str, *, integer: bool = True) -> int | float | None:
    """Parse a published cell. A suppressed (``*``) or empty cell is ``None``, never zero.

    Raises:
        NISRAValidationError: If the cell is text other than a suppression marker.
    """
    text = _text(value)
    if text in ("", _SUPPRESSED):
        return None
    try:
        number = float(text.replace(",", ""))
    except ValueError as exc:
        raise NISRAValidationError(f"Table {table!r}: unexpected non-numeric cell {text!r}") from exc
    return int(number) if integer else number


def _find_row(raw: pd.DataFrame, predicate: Callable[[str], bool], table: str, what: str) -> int:
    """Index of the first row whose first cell satisfies ``predicate``.

    Raises:
        NISRAValidationError: If there is none.
    """
    for idx in range(len(raw)):
        if predicate(_text(raw.iat[idx, 0]).lower()):
            return idx
    raise NISRAValidationError(f"Table {table!r}: no {what} row found")


def _counts(values: list[int | float | None]) -> pd.Series:
    """Counts as nullable integers: a suppressed cell is ``<NA>``."""
    return pd.Series(values, dtype="Int64")


def _parse_wide(raw: pd.DataFrame, table: str, dim: str, value: str, header: str) -> pd.DataFrame:
    """Parse a table with one column per category and one row per period.

    The header row's first cell is ``header`` (``Reason`` / ``Type of accommodation``); category columns run to the
    first ``Total`` column, anything beyond it is ignored. Rows are a year label (``2026-27``), then period rows
    (``Apr-Sep``), then a year ``Total`` row, which is kept only if it has values.

    Returns:
        Long frame with year, period, ``dim``, ``value`` (nullable integer) and ``is_total`` (``True`` on the
        sheet's ``Total`` column, which sums the category columns).

    Raises:
        NISRAValidationError: If the header, a ``Total`` column or any data row is missing.
    """
    header_row = _find_row(raw, lambda t: t == header.lower(), table, f"{header!r} header")
    cols: list[int] = []
    labels: list[str] = []
    for col in range(1, raw.shape[1]):
        label = _text(raw.iat[header_row, col])
        if not label:
            break
        cols.append(col)
        labels.append(label)
        if label == _TOTAL_LABEL:
            break
    if not labels or labels[-1] != _TOTAL_LABEL:
        raise NISRAValidationError(f"Table {table!r}: no 'Total' column in the header row")

    records: list[dict[str, object]] = []
    year: str | None = None
    for row in range(header_row + 1, len(raw)):
        label = _text(raw.iat[row, 0])
        if not label:
            continue
        match = _YEAR_RE.match(label)
        if match:
            year = f"{match[1]}/{match[2]}"
            continue
        if year is None or not (label == "Total" or _PERIOD_RE.match(label)):
            break
        values = [_number(raw.iat[row, col], table) for col in cols]
        if label == "Total" and all(v is None for v in values):
            continue
        period = label if label == "Total" else _normalise_period(label)
        records.extend(
            {"year": year, "period": period, dim: lab, value: val, "is_total": lab == _TOTAL_LABEL}
            for lab, val in zip(labels, values, strict=True)
        )
    if not records:
        raise NISRAValidationError(f"Table {table!r}: no data rows under the header")
    df = pd.DataFrame(records)
    df[value] = _counts(df[value].tolist())
    return df


def _column_labels(raw: pd.DataFrame, header_row: int, pattern: re.Pattern[str]) -> list[str | None]:
    """For each column, the nearest matching header label at or to its left (rows 1 to ``header_row``)."""
    out: list[str | None] = [None]
    current: str | None = None
    for col in range(1, raw.shape[1]):
        for row in range(1, header_row + 1):
            label = _text(raw.iat[row, col])
            if pattern.match(label):
                current = label
                break
        out.append(current)
    return out


def _parse_lgd(raw: pd.DataFrame, table: str, value: str) -> pd.DataFrame:
    """Parse a table with one row per local government district and one column per period.

    Year and period labels sit above the ``Local government district`` header (or in it) and apply to every
    column to their right until the next label. A column whose header says ``per 1,000`` holds the rate for the
    same period and goes in ``rate_per_1000``; any other column holds ``value``.

    Returns:
        Long frame with year, period, lgd, ``value`` (nullable integer), if published ``rate_per_1000``,
        ``is_total`` (``True`` on the ``Northern Ireland`` row, which is the sum of the districts) and a
        trailing ``lgd_code`` (NaN on the ``Northern Ireland`` row).

    Raises:
        NISRAValidationError: If a header or column label is missing, or a row is not a known district.
    """
    header_row = _find_row(raw, lambda t: t.startswith("local government district"), table, "district header")
    years = _column_labels(raw, header_row, _YEAR_RE)
    periods = _column_labels(raw, header_row, _PERIOD_RE)
    cells: dict[tuple[str, str, str], dict[str, int | float | None]] = {}
    for row in range(header_row + 1, len(raw)):
        lgd = _text(raw.iat[row, 0])
        if not lgd:
            continue
        if _FOOTNOTE_RE.match(lgd):
            break
        if lgd != _NI:
            try:
                lgd_code(lgd)
            except UnknownLGDError as exc:
                raise NISRAValidationError(f"Table {table!r}: {lgd!r} is not a local government district") from exc
        for col in range(1, raw.shape[1]):
            year, period = years[col], periods[col]
            if year is None or period is None:
                raise NISRAValidationError(f"Table {table!r}: column {col} has no year/period header")
            is_rate = "per 1,000" in _text(raw.iat[header_row, col]).lower()
            key = (_YEAR_RE.sub(r"\1/\2", year), _normalise_period(period), lgd)
            cells.setdefault(key, {})["rate_per_1000" if is_rate else value] = _number(
                raw.iat[row, col], table, integer=not is_rate
            )
    if not cells:
        raise NISRAValidationError(f"Table {table!r}: no district rows under the header")
    df = pd.DataFrame([{"year": y, "period": p, "lgd": lgd, **vals} for (y, p, lgd), vals in cells.items()])
    df[value] = _counts(df[value].tolist())
    if "rate_per_1000" in df.columns:
        df["rate_per_1000"] = df["rate_per_1000"].astype("float64")
    df["is_total"] = df["lgd"].eq(_NI)
    return with_lgd_code(df)


def _parse_snapshot(raw: pd.DataFrame, table: str, value: str) -> pd.DataFrame:
    """Parse table 3.3: accommodation type by banded length of stay, at one month's snapshot.

    The snapshot month sits in the first column beside the data rows (``Oct`` then ``2026``).

    Returns:
        Long frame with snapshot (``YYYY-MM``), accommodation_type, length_of_stay, ``value`` and ``is_total``
        (``True`` on the sheet's ``Total`` row of accommodation types and its ``Total`` length-of-stay column).

    Raises:
        NISRAValidationError: If the band header, the snapshot month or any data row is missing.
    """
    header_row = next((r for r in range(len(raw)) if _text(raw.iat[r, 2]).startswith("<")), None)
    if header_row is None:
        raise NISRAValidationError(f"Table {table!r}: no length-of-stay header row found")
    bands = [
        (col, _text(raw.iat[header_row, col])) for col in range(2, raw.shape[1]) if _text(raw.iat[header_row, col])
    ]
    rows = []
    for row in range(header_row + 1, len(raw)):
        if not _text(raw.iat[row, 1]):
            break
        rows.append(row)
    first_column = [_text(raw.iat[row, 0]) for row in rows]
    month = next((t for t in first_column if t[:3].lower() in _MONTHS), None)
    year = next((t for t in first_column if re.fullmatch(r"\d{4}", t)), None)
    if not rows or month is None or year is None:
        raise NISRAValidationError(f"Table {table!r}: no snapshot month/year or data rows beside the data")
    snapshot = f"{year}-{_MONTHS.index(month[:3].lower()) + 1:02d}"
    df = pd.DataFrame(
        [
            {
                "snapshot": snapshot,
                "accommodation_type": _text(raw.iat[row, 1]),
                "length_of_stay": band,
                value: _number(raw.iat[row, col], table),
                "is_total": _TOTAL_LABEL in (_text(raw.iat[row, 1]), band),
            }
            for row in rows
            for col, band in bands
        ]
    )
    df[value] = _counts(df[value].tolist())
    return df


@dataclass(frozen=True)
class _IndividualsTable:
    """How to find and parse one table of the individuals workbook."""

    title: re.Pattern[str]
    parse: Callable[[pd.DataFrame, str], pd.DataFrame]


# Tables are found by title (reference number and trailing footnote digit removed, lower case); sheet ids are not
# trusted: sheet "2.1C" is titled "2.1B", and sheet "3.2" is titled "3.2A".
_INDIVIDUALS_TABLES: dict[str, _IndividualsTable] = {
    "presentations_by_reason": _IndividualsTable(
        re.compile(r"individuals presenting as homeless by reason$"),
        partial(_parse_wide, dim="reason", value="individuals", header="Reason"),
    ),
    "presentations_by_district": _IndividualsTable(
        re.compile(r"individuals presenting as homeless by local government district$"),
        partial(_parse_lgd, value="individuals"),
    ),
    "acceptances_by_reason": _IndividualsTable(
        re.compile(r"individuals accepted as homeless by reason$"),
        partial(_parse_wide, dim="reason", value="accepted", header="Reason"),
    ),
    "acceptances_by_district": _IndividualsTable(
        re.compile(r"households accepted as homeless by local government district$"),
        partial(_parse_lgd, value="accepted"),
    ),
    "placements_by_type": _IndividualsTable(
        re.compile(r"placements in temporary accommodation by type of accommodation"),
        partial(_parse_wide, dim="accommodation_type", value="placements", header="Type of accommodation"),
    ),
    "placements_by_district": _IndividualsTable(
        re.compile(r"placements in temporary accomm?odation by local government district"),
        partial(_parse_lgd, value="placements"),
    ),
    "length_of_stay": _IndividualsTable(
        re.compile(r"individuals in temporary accommodation by banded length of stay"),
        partial(_parse_snapshot, value="individuals"),
    ),
}


def list_individuals_tables() -> list[str]:
    """Names accepted by :func:`get_individuals_table`.

    Example:
        >>> 'presentations_by_district' in list_individuals_tables()
        True
    """
    return list(_INDIVIDUALS_TABLES)


def _normalise_title(title: object) -> str:
    """Lower-case sheet title without its table reference or a trailing footnote digit.

    Example:
        >>> _normalise_title('3.3 Individuals in temporary accommodation by banded length of stay1')
        'individuals in temporary accommodation by banded length of stay'
    """
    text = re.sub(r"^\d+(\.\d+)?[A-Za-z]?\s+", "", _text(title)).lower()
    return re.sub(r"(?<=[a-z])\d+$", "", text)


def parse_individuals_table(file_path: str | Path, table: str) -> pd.DataFrame:
    """Parse one table of an individuals tables workbook, found by its title.

    Args:
        file_path: Path to the downloaded Excel file.
        table: One of :func:`list_individuals_tables`.

    Returns:
        Long-format DataFrame; see :func:`get_individuals_table` for the columns.

    Raises:
        ValueError: If ``table`` is not a known table.
        NISRAValidationError: If no sheet, or more than one, has the table's title, or the sheet does not have
            the expected layout.
    """
    if table not in _INDIVIDUALS_TABLES:
        raise ValueError(f"table must be one of {list_individuals_tables()!r}, got {table!r}")
    spec = _INDIVIDUALS_TABLES[table]
    xl = ExcelFile(file_path, engine="openpyxl")
    sheets = []
    for name in xl.sheet_names:
        head = read_excel(xl, sheet_name=name, header=None, nrows=1)
        if not head.empty and spec.title.match(_normalise_title(head.iat[0, 0])):
            sheets.append(name)
    if len(sheets) != 1:
        raise NISRAValidationError(
            f"Expected exactly one sheet titled like {spec.title.pattern!r} for {table!r}, found {sheets}"
            f" among {xl.sheet_names}"
        )
    return spec.parse(read_excel(xl, sheet_name=sheets[0], header=None), f"{table} (sheet {sheets[0]})")


def get_individuals_table(table: str, force_refresh: bool = False, allow_fallback: bool = False) -> pd.DataFrame:
    """Download and parse one table of the latest individuals tables workbook.

    From the Apr-Sep 2026 bulletin DfC publishes individual-level statistics in a separate
    ``...-tables-individuals.xlsx`` workbook. Tables are found by title, not sheet id. Suppressed cells (``*``)
    are ``<NA>`` (nullable integer) or NaN, never zero. The release read is in ``df.attrs["release"]``.

    Units differ between tables. ``presentations_*`` and ``length_of_stay`` count **individuals**; ``placements_*``
    count placements in temporary accommodation (one individual can have several). For the two acceptances tables
    the published labels disagree with the numbers: sheet 2.1 is titled "Individuals accepted" and sheet 2.2
    "Households accepted", yet both have the same Northern Ireland total (9,492 for Apr-Sep 2026/27), the 2.1
    sheet's own columns are headed "Status of households", and the households accepted for the same months in
    :mod:`bolster.data_sources.nisra.housing_bulletin` are far fewer (5,373). Both are returned as published in an
    ``accepted`` column and their unit is unconfirmed; do not add them to household counts. Periods are the
    six-month Apr-Sep / Oct-Mar halves of a financial year (``year`` ``'2026/27'``); the individuals workbook so
    far has only Apr-Sep 2026/27, so this is not yet a time series. ``length_of_stay`` is a snapshot of one month
    (``snapshot``, e.g. ``'2026-10'``).

    Args:
        table: One of :func:`list_individuals_tables`: ``presentations_by_reason`` (1.1),
            ``presentations_by_district`` (1.2, with ``rate_per_1000``, individuals per 1,000 population),
            ``acceptances_by_reason`` (2.1), ``acceptances_by_district`` (2.2),
            ``placements_by_type`` (3.1), ``placements_by_district`` (3.2) and ``length_of_stay`` (3.3).
            Reason and type tables include the sheet's ``Total`` column as a category.
        force_refresh: If ``True``, bypass the page and download caches.
        allow_fallback: If ``True``, serve the pinned Apr-Sep 2026/27 workbook when no newer one can be found; the
            result is then marked as in :func:`get_latest_data`. If ``False`` (default), raise.

    Returns:
        Long-format DataFrame. Columns: reason tables ``year, period, reason, <count>`` (``individuals`` or
        ``accepted``); district tables ``year, period, lgd, <count>`` (``individuals`` plus ``rate_per_1000``,
        ``accepted`` or ``placements``, and a trailing ``lgd_code``, NaN on the ``'Northern Ireland'`` row); ``placements_by_type``
        ``year, period, accommodation_type, placements``; ``length_of_stay``
        ``snapshot, accommodation_type, length_of_stay, individuals``. ``lgd`` includes ``'Northern Ireland'``;
        join to other sources on ``lgd_code`` (ONS ``N09...``, from :mod:`bolster.utils.geography`).

        Every frame also has ``is_total`` (bool), ``True`` on the published ``Total`` column of the reason and
        type tables, the ``Northern Ireland`` row of the district tables, and the ``Total`` row and column of
        ``length_of_stay``. These are sums of the other rows, so a ``groupby().sum()`` over a whole frame counts
        everything twice: filter ``df[~df.is_total]`` to add the categories, then reconcile to
        ``df[df.is_total]``. ``period`` can also be ``'Total'`` for a year's total row, so sum one ``period``
        value, not all of them. A suppressed cell is ``<NA>``, so components can sum to less than their total.
        For example::

            df = get_individuals_table('presentations_by_reason')
            by_reason = df[~df.is_total].groupby('period')['individuals'].sum()
            published = df[df.is_total].set_index('period')['individuals']

    Raises:
        ValueError: If ``table`` is unknown.
        NISRADataNotFoundError: If no individuals workbook is found and ``allow_fallback`` is ``False``.
        NISRAValidationError: If the table is missing from the workbook or does not parse.

    Example:
        >>> df = get_individuals_table('presentations_by_district')
        >>> 'rate_per_1000' in df.columns
        True
    """
    if table not in _INDIVIDUALS_TABLES:
        raise ValueError(f"table must be one of {list_individuals_tables()!r}, got {table!r}")
    resolved, release = _resolve_release(True, allow_fallback)
    file_path = download_file(resolved.url, cache_ttl_hours=24 * 7, force_refresh=force_refresh)
    df = parse_individuals_table(file_path, table)
    if resolved.fallback_reason is None:
        return _mark_release(df, cast("Release", release))
    return mark_fallback(
        df,
        requested="latest published individuals tables",
        served=_PINNED_INDIVIDUALS_EDITION,
        reason=resolved.fallback_reason,
        served_url=resolved.url,
    )


def get_individuals_presentations_by_reason(force_refresh: bool = False, allow_fallback: bool = False) -> pd.DataFrame:
    """Individuals presenting as homeless by reason (table 1.1): see :func:`get_individuals_table`."""
    return get_individuals_table("presentations_by_reason", force_refresh, allow_fallback)


def get_individuals_presentations_by_district(
    force_refresh: bool = False, allow_fallback: bool = False
) -> pd.DataFrame:
    """Individuals presenting as homeless by LGD, with a per-1,000 rate (table 1.2): see :func:`get_individuals_table`."""
    return get_individuals_table("presentations_by_district", force_refresh, allow_fallback)


def get_individuals_acceptances_by_reason(force_refresh: bool = False, allow_fallback: bool = False) -> pd.DataFrame:
    """Accepted as homeless by reason (table 2.1, titled individuals; unit unconfirmed): see :func:`get_individuals_table`."""
    return get_individuals_table("acceptances_by_reason", force_refresh, allow_fallback)


def get_individuals_acceptances_by_district(force_refresh: bool = False, allow_fallback: bool = False) -> pd.DataFrame:
    """Accepted as homeless by LGD (table 2.2, titled households; unit unconfirmed): see :func:`get_individuals_table`."""
    return get_individuals_table("acceptances_by_district", force_refresh, allow_fallback)


def get_temporary_accommodation_placements_by_type(
    force_refresh: bool = False, allow_fallback: bool = False
) -> pd.DataFrame:
    """Temporary accommodation placements by type (table 3.1): see :func:`get_individuals_table`.

    The ``placements`` column counts placements, not distinct individuals (the workbook's note 1 to table 3.1:
    "One individual may have several placements in a short timeframe"), although the sheet title ends
    "- Individuals". Do not divide it by the ``individuals`` column of the presentations tables.
    """
    return get_individuals_table("placements_by_type", force_refresh, allow_fallback)


def get_temporary_accommodation_placements_by_district(
    force_refresh: bool = False, allow_fallback: bool = False
) -> pd.DataFrame:
    """Temporary accommodation placements by LGD (table 3.2): see :func:`get_individuals_table`.

    The ``placements`` column counts placements, not distinct individuals (see
    :func:`get_temporary_accommodation_placements_by_type`); the sheet title ends "- Individuals".
    """
    return get_individuals_table("placements_by_district", force_refresh, allow_fallback)


def get_temporary_accommodation_by_length_of_stay(
    force_refresh: bool = False, allow_fallback: bool = False
) -> pd.DataFrame:
    """Individuals in temporary accommodation by length of stay at a monthly snapshot (table 3.3): see :func:`get_individuals_table`."""
    return get_individuals_table("length_of_stay", force_refresh, allow_fallback)
