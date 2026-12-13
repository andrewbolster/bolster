"""Northern Ireland Housing Statistics (annual) - dwelling stock by tenure.

The annual Northern Ireland Housing Statistics publication from the Department for
Communities NI (DfC) has one tables workbook per section. Table 1.2a, in the Section 1
(Supply) workbook, is the estimated stock of dwellings by tenure and Local Government
District for a single reference year. It restores the dwelling stock table that the
quarterly bulletin dropped (its old Table 1.3, see
:func:`bolster.data_sources.nisra.housing_bulletin.get_dwelling_stock_by_tenure`): the
same six value columns under the same names.

Note: This data is **not** in the NISRA PxStat API. DfC publish it as an OpenDocument
Spreadsheet (``.ods``); the file URL changes every year, so it is discovered from the
publication page, never guessed, and the table is found by its title, not its sheet name.

Meaning of the figures (from the workbook's own notes):

* Counts are **dwellings**, **rounded to the nearest hundred** (totals may not sum).
* Total stock is the Land & Property Services count of domestic and mixed-use rated
  properties, excluding caravans, garages, stores and parking spaces.
* Occupied stock is the total less the unoccupied share taken from **Census 2021**; the
  split of occupied dwellings into owner occupied, privately rented and rent free also
  uses **Census 2021** tenure proportions. These are estimates, not counts.
* Social rented is Northern Ireland Housing Executive plus housing association stock.

Publisher:
    Department for Communities NI (DfC).
    Hub: https://www.communities-ni.gov.uk/articles/northern-ireland-housing-statistics

Coverage:
    Annual, published around October. One reference year per edition (2025 in the
    2025-26 edition), 11 Local Government Districts plus Northern Ireland.

Example:
    >>> from bolster.data_sources.nisra import housing_statistics
    >>> df = housing_statistics.get_dwelling_stock_by_tenure()
    >>> 'reference_year' in df.columns
    True
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, cast

import pandas as pd

from bolster.utils.excel import ExcelFile, find_marker_row, parse_sheet
from bolster.utils.geography import LGDS, with_lgd_code
from bolster.utils.text import collapse_whitespace
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file
from .housing_bulletin import normalise_lgd

if TYPE_CHECKING:
    from pathlib import Path

    from bs4 import Tag

logger = logging.getLogger(__name__)

_SITE_ROOT = "https://www.communities-ni.gov.uk"
_HUB_URL = f"{_SITE_ROOT}/articles/northern-ireland-housing-statistics"
_PUBLICATION_RE = re.compile(
    r"/publications/northern-ireland-housing-statistics-(\d{4})-(\d{2})(?![\d])", re.IGNORECASE
)

_TITLE = "Estimated stock of dwellings by Tenure and Local Government District"
_YEAR_RE = re.compile(r"(?<!\d)(\d{4})(?:1(?:,\d+)*)?\s*$")
_HEADER_MARKER = "local government district"
_FOOTNOTE_SUFFIX_RE = re.compile(r"\d+$")

# Published column label (footnote digits and case removed) -> output column.
_COLUMNS = {
    "total housing stock": "total_stock",
    "total occupied housing stock": "occupied_stock",
    "owner occupied": "owner_occupied",
    "rented privately or with job/business": "private_rented",
    "social rented": "social_rented",
    "lives rent free": "rent_free",
}
_KNOWN_LGDS = frozenset({d.name for d in LGDS} | {"Northern Ireland"})


def _publications(force_refresh: bool) -> list[tuple[str, str]]:
    """Publication pages listed on the hub as ``(edition, url)``, newest first."""
    soup = fetch_soup(_HUB_URL, force_refresh=force_refresh)
    found: dict[int, tuple[str, str]] = {}
    for anchor in soup.find_all("a", href=True):
        match = _PUBLICATION_RE.search(str(cast("Tag", anchor)["href"]))
        if match:
            start = int(match.group(1))
            found.setdefault(start, (f"{match.group(1)}-{match.group(2)}", f"{_SITE_ROOT}{match.group(0)}"))
    if not found:
        raise NISRADataNotFoundError(f"No Northern Ireland Housing Statistics publication is linked from {_HUB_URL}")
    return [found[start] for start in sorted(found, reverse=True)]


def _section1_url(edition: str, page_url: str, force_refresh: bool) -> str:
    """The Section 1 (Supply) ``.ods`` link on a publication page."""
    for link in scrape_file_links(page_url, ".ods", base_url=_SITE_ROOT, force_refresh=force_refresh):
        if "tables1" in link["url"].lower():
            return link["url"]
    raise NISRADataNotFoundError(f"No Section 1 (tables1) .ods workbook on the {edition} publication page {page_url}")


def _open_workbook(path: str | Path) -> pd.ExcelFile:
    """Open a workbook with the engine its extension implies (ODS needs ``odfpy``)."""
    engine = "odf" if str(path).lower().endswith(".ods") else "openpyxl"
    return ExcelFile(path, engine=engine)


def _find_table(workbook: pd.ExcelFile) -> tuple[pd.DataFrame, str] | None:
    """The sheet whose title names the tenure stock table, and that title. Sheet names are not trusted."""
    wanted = _TITLE.lower()
    for name in workbook.sheet_names:
        head = parse_sheet(workbook, str(name), header=None, nrows=1)
        if head.empty:
            continue
        title = collapse_whitespace(head.iat[0, 0])
        if wanted in title.lower():
            return parse_sheet(workbook, str(name), header=None), title
    return None


def _parse_table(raw: pd.DataFrame, title: str) -> pd.DataFrame:
    """Tidy the district rows of the table, locating each value column by its published label."""
    match = _YEAR_RE.search(title)
    if match is None:
        raise NISRAValidationError(f"No reference year at the end of the table title {title!r}")
    header_row = find_marker_row(raw, lambda v: collapse_whitespace(v).lower() == _HEADER_MARKER, max_rows=10)
    if header_row is None:
        raise NISRAValidationError(f"No {_HEADER_MARKER!r} header row in the table titled {title!r}")

    positions: dict[str, int] = {}
    for col in range(1, raw.shape[1]):
        label = _FOOTNOTE_SUFFIX_RE.sub("", collapse_whitespace(raw.iat[header_row, col])).strip().lower()
        if label in _COLUMNS:
            positions[_COLUMNS[label]] = col
    missing = set(_COLUMNS.values()) - set(positions)
    if missing:
        raise NISRAValidationError(f"Table columns not found by label: {sorted(missing)}")

    records = []
    for row in range(header_row + 1, raw.shape[0]):
        label = raw.iat[row, 0]
        if pd.isna(label):
            continue
        lgd = normalise_lgd(label)
        if lgd not in _KNOWN_LGDS:
            continue
        record: dict[str, object] = {"lgd": lgd}
        for name, col in positions.items():
            cell = pd.to_numeric(str(raw.iat[row, col]).replace(",", "").strip(), errors="coerce")
            record[name] = float(cell)
        records.append(record)
    df = pd.DataFrame(records, columns=["lgd", *_COLUMNS.values()])
    df["reference_year"] = int(match.group(1))
    return with_lgd_code(df)


def get_dwelling_stock_by_tenure(
    year: int | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Estimated dwelling stock by tenure and district (annual Table 1.2a).

    Args:
        year: Reference year of the stock estimate (e.g. ``2025``, published in the
            2025-26 edition). ``None`` (default) takes the newest edition.
        force_refresh: If ``True``, bypass the local cache and re-download.

    Returns:
        DataFrame with one row per LGD plus a ``'Northern Ireland'`` total and columns
        **lgd**, **total_stock**, **occupied_stock**, **owner_occupied**,
        **private_rented**, **social_rented**, **rent_free** (float dwellings, rounded to the
        nearest hundred, ``NaN`` where the workbook has no number; the same names and meaning as
        ``housing_bulletin.get_dwelling_stock_by_tenure``), **reference_year** (int) and **lgd_code**
        (ONS ``N09...`` district code, the join key to :mod:`bolster.utils.geography` and other sources;
        NaN on the ``'Northern Ireland'`` row).

    Raises:
        NISRADataNotFoundError: If the newest edition has no such table (``year=None``), or no
            edition published the table for ``year``; the editions checked are named. There is
            no fallback to another year.
        NISRAValidationError: If the table does not have the expected layout.

    Example:
        >>> df = get_dwelling_stock_by_tenure()
        >>> int(df['reference_year'].iloc[0]) >= 2025
        True
    """
    checked: list[str] = []
    for edition, page_url in _publications(force_refresh):
        try:
            url = _section1_url(edition, page_url, force_refresh)
            path = download_file(url, cache_ttl_hours=24 * 7, force_refresh=force_refresh)
            found = _find_table(_open_workbook(path))
            if found is None:
                raise NISRADataNotFoundError(f"No table titled {_TITLE!r} in the {edition} workbook {url}")
        except NISRADataNotFoundError as exc:
            if year is None:
                raise
            checked.append(f"{edition}: {exc}")
            continue
        df = _parse_table(*found)
        reference_year = int(df["reference_year"].iloc[0])
        if year is None or reference_year == year:
            logger.info("Housing statistics %s: dwelling stock for %s from %s", edition, reference_year, url)
            return df
        checked.append(f"{edition}: reference year {reference_year}")
        if reference_year < year:
            break
    raise NISRADataNotFoundError(f"No edition published dwelling stock by tenure for {year}; checked {checked}")


def validate_data(df: pd.DataFrame) -> bool:
    """Validate a DataFrame from :func:`get_dwelling_stock_by_tenure`.

    Args:
        df: Frame to check.

    Returns:
        ``True`` if all checks pass.

    Raises:
        NISRAValidationError: If empty, a district is unknown or missing, or a count is negative.

    Example:
        >>> validate_data(get_dwelling_stock_by_tenure())
        True
    """
    if df is None or df.empty:
        raise NISRAValidationError("Housing statistics DataFrame is empty")
    if set(df["lgd"]) != _KNOWN_LGDS:
        raise NISRAValidationError(f"Districts differ from the 11 LGDs plus Northern Ireland: {sorted(set(df['lgd']))}")
    if (df[list(_COLUMNS.values())].dropna(how="all") < 0).any().any():
        raise NISRAValidationError("Negative dwelling counts")
    return True
