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
    All counts are households. ``rate_per_1000`` (presentations only) is households
    presenting per 1,000 population, as published by DfC using the latest NISRA
    mid-year estimates. The acceptances sheet publishes counts only, with no rate.

Coverage:
    Biannual, 2018/19 to present.
    Geography: 11 Local Government Districts (LGDs) + NI total.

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
from typing import TYPE_CHECKING, cast

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.excel import parse_sheet
from bolster.utils.fallback import PinnedRelease, ResolvedUrl, mark_fallback, resolve_url
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file  # noqa: F401

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

_SITE_ROOT = "https://www.communities-ni.gov.uk"

_HUB_URL = f"{_SITE_ROOT}/articles/northern-ireland-homelessness-bulletin"

# Pinned edition, served only with allow_fallback=True.
_PINNED_EDITION = "Oct-Mar 2025/26 bulletin"
_FALLBACK_URL = (
    "https://www.communities-ni.gov.uk/system/files/2026-06/ni-homelessness-bulletin-oct-mar-2026-tables.xlsx"
)

# Sheet names for each section
_SHEET_PRESENTATIONS_LGD = "1_3"
_SHEET_ACCEPTANCES_LGD = "2_3"


def _scrape_publication_url() -> str:
    """Find the most recent tables workbook on the DfC homelessness hub page."""
    candidates = [
        link["url"]
        for link in scrape_file_links(_HUB_URL, ".xlsx", base_url=_SITE_ROOT)
        if "homelessness-bulletin" in link["url"].lower() and "tables" in link["url"].lower()
    ]

    if not candidates:
        # Try following the first publication link on the hub page
        for a_tag in cast("list[Tag]", fetch_soup(_HUB_URL).find_all("a", href=True)):
            href = cast("str", a_tag["href"])
            if "homelessness-bulletin" in href.lower() and "publications" in href.lower():
                pub_url = make_absolute_url(href, _SITE_ROOT)
                candidates = [
                    link["url"]
                    for link in scrape_file_links(pub_url, ".xlsx", base_url=_SITE_ROOT)
                    if "table" in link["url"].lower()
                ]
                if candidates:
                    break

    if not candidates:
        raise NISRADataNotFoundError("no tables .xlsx link on the hub page or its first publication page")

    # Prefer the most recent by embedded date in path (YYYY-MM)
    def _date_key(u: str) -> str:
        m = re.search(r"/(\d{4}-\d{2})/", u)
        return m.group(1) if m else "0000-00"

    candidates.sort(key=_date_key, reverse=True)
    logger.info("Discovered homelessness bulletin URL: %s", candidates[0])
    return candidates[0]


def _resolve_publication_url(allow_fallback: bool) -> ResolvedUrl:
    """Resolve the workbook URL, serving the pinned edition only if allowed."""
    return resolve_url(
        _scrape_publication_url,
        allow_fallback=allow_fallback,
        pinned=PinnedRelease(_FALLBACK_URL, _PINNED_EDITION),
        error_cls=NISRADataNotFoundError,
        what="the latest homelessness bulletin tables workbook",
        searched=f"{_HUB_URL} (.xlsx links containing 'homelessness-bulletin' and 'tables', "
        "then the first publication page linked from the hub)",
    )


def get_latest_publication_url(allow_fallback: bool = False) -> str:
    """Scrape the DfC hub page for the latest homelessness bulletin Excel URL.

    Args:
        allow_fallback: If ``True``, return the pinned Oct–Mar 2025/26 edition URL
            when the hub page cannot be read or has no tables workbook. If
            ``False`` (default), raise instead.

    Returns:
        Absolute URL of the Excel tables file.

    Raises:
        NISRADataNotFoundError: If no workbook is found and ``allow_fallback`` is ``False``.

    Example:
        >>> url = get_latest_publication_url()
        >>> 'communities-ni.gov.uk' in url
        True
    """
    return _resolve_publication_url(allow_fallback).url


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
        and, when ``with_rate`` is true, ``rate_per_1000`` (households per 1,000
        population, as published). Rows with '*' suppressed counts are dropped.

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

    return pd.DataFrame(records)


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
    xl = pd.ExcelFile(file_path, engine="openpyxl")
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
    """Download and return the latest NI homelessness bulletin data.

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

    resolved = _resolve_publication_url(allow_fallback)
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

        df = pd.concat([pres, acc], ignore_index=True)

    if resolved.fallback_reason is None:
        return df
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
