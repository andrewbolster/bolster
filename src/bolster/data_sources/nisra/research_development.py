"""NISRA Northern Ireland Research and Development (R&D) Survey Data Source.

Expenditure on research and development performed in Northern Ireland, and the people doing it,
annually. Six PxStat matrices are read:

- ``get_gerd`` (``GERDCASH``, 2011 onwards): GERD split into BERD, HERD and GovERD, current prices
- ``get_berd_by_sector`` (``BERDSECTOR``, 2011 onwards): BERD by manufacturing, services and other subsections
- ``get_berd_by_lgd`` (``BERDLGD``, 2022 onwards): BERD by Local Government District
- ``get_berd_employment`` (``BERDEMPLOYMENTFTE`` and ``BERDEMPLOYMENTHC``, 2022 onwards): business R&D staff,
  as full-time equivalents and as headcount
- ``get_gerd_indicator`` (``INDRESDEVNI``, 2011 onwards): the Programme for Government indicator, total GERD

``get_berd_breakdown`` reads BERD by company size, source of funding, ownership, capital and non-capital
spend and type of research from the survey's Excel workbook, which covers the latest two years only.

What the acronyms mean
----------------------
All four are expenditure on R&D *performed in* Northern Ireland, by the sector that performs it,
whoever pays for it:

- ``GERD``: Gross Expenditure on R&D, the total of the three below
- ``BERD``: Business Expenditure on R&D (the business sector, "in-house" spend)
- ``HERD``: Higher Education Expenditure on R&D (universities)
- ``GovERD``: Government Expenditure on R&D (government and research councils' own facilities)

Money is pounds sterling (millions) in **current prices**: it is not adjusted for inflation, and no
constant-price series is published in PxStat. The release's own real-terms growth figure cannot be
reproduced from these matrices. Periods are labelled "Financial year" by the publisher and are
returned as published, as the integer ``year``; no calendar-year mapping is applied.

Suppression
-----------
Cells that NISRA suppresses for disclosure are ``NaN`` and are never imputed or replaced by zero.
This only affects ``get_berd_by_sector`` (82 of 360 cells at the 2025 release, concentrated in the
smaller manufacturing and services subsections). Never sum the non-suppressed subsections and
present the result as a total: use the published ``is_total`` rows.

What does not match
-------------------
- ``get_gerd_indicator`` is the Programme for Government indicator cube. Only its latest year equals
  ``get_gerd``; its 2011-2024 values are on the pre-revision basis and are up to about 320 million
  pounds higher than the revised ``GERD`` series. Do not splice or compare the two across years.
- ``get_berd_employment`` has full-time equivalents (rounded to the nearest 10) and a separate
  headcount; the two are different measures and are not interchangeable.
- ``BERD`` is enterprise-level spend located by the district of the performing site, not the number
  of businesses or local units in a district.

Original data source:
    https://www.nisra.gov.uk/statistics/business-statistics/research-and-development

Update Frequency: Annual
Geographic Coverage: Northern Ireland, with a Local Government District cut for BERD

Example:
    >>> from bolster.data_sources.nisra import research_development as rd
    >>> df = rd.get_gerd(year="latest")
    >>> sorted(df["sector"])
    ['BERD', 'GERD', 'GovERD', 'HERD']
"""

import logging
import re
from typing import Final, cast
from urllib.parse import unquote

import numpy as np
import pandas as pd

from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.excel import ExcelFile, parse_sheet
from bolster.utils.geography import LGDS
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file

logger = logging.getLogger(__name__)

MATRICES: Final[dict[str, str]] = {
    "gerd": "GERDCASH",
    "sector": "BERDSECTOR",
    "lgd": "BERDLGD",
    "fte": "BERDEMPLOYMENTFTE",
    "headcount": "BERDEMPLOYMENTHC",
    "indicator": "INDRESDEVNI",
}

SECTORS: Final[dict[str, str]] = {
    "BERD": "Business expenditure on R&D",
    "HERD": "Higher education expenditure on R&D",
    "GovERD": "Government expenditure on R&D",
    "GERD": "Total expenditure on R&D",
}

EMPLOYMENT_CATEGORIES: Final[dict[str, str]] = {
    "RESEARCHERS": "researchers",
    "TECHNICIANS": "technicians",
    "OTHER": "other",
    "ALL": "all",
    "TOTALHEADCOUNT": "all",
}

# BERDSECTOR code -> (group, is_total). Every published code is listed so that a new one fails loudly.
_MANUFACTURING: Final = (
    "TRANSPORTMANUFACTURING",
    "COMPUTERMANUFACTURING",
    "METALMANUFACTURING",
    "MACHINERYMANUFACTURING",
    "CHEMICALMANUFACTURING",
    "FOODMANUFACTURING",
    "WOODMANUFACTURING",
    "RUBBERMANUFACTURING",
    "OTHERMANUFACTURING",
    "ELECTRICALMANUFACTURING",
    "TEXTILEMANUFACTURING",
    "COKEMANUFACTURING",
)
_SERVICES: Final = (
    "INFOANDCOMMS",
    "PROFESSIONAL",
    "WHOLESALEANDRETAIL",
    "FINANCEANDINSURANCE",
    "OTHERSERVICES",
    "ACCOMODATIONANDFOOD",
)
_OTHER: Final = ("MINING", "CONSTRUCTION", "OTHER")
SECTOR_GROUPS: Final[dict[str, tuple[str, bool]]] = {
    **dict.fromkeys(_MANUFACTURING, ("manufacturing", False)),
    **dict.fromkeys(_SERVICES, ("services", False)),
    **dict.fromkeys(_OTHER, ("other", False)),
    "TOTALMANUFACTURING": ("manufacturing", True),
    "TOTALSERVICES": ("services", True),
    "TOTALOTHER": ("other", True),
}

# The code NISRA uses for the whole of Northern Ireland in the district cube (a NUTS-style area code).
NI_CODE: Final = "N92000002"

_YEAR_COLUMN: Final = "TLIST(A1)"
_GBP_M_UNIT: Final = "Pounds Sterling (£), Millions"
_COUNT_UNIT: Final = "Number"

# Published values are rounded to one decimal place (to the nearest 10 for FTE counts); a sum of n
# rounded addends can differ from a rounded total by up to half a unit per rounded figure.
_GBP_M_ROUNDING: Final = 0.05
_FTE_ROUNDING: Final = 5.0


def _read(
    matrix: str, unit: str, dimension: tuple[str, str] | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Read one matrix into ``year``, ``statistic``, optional ``code`` and ``value`` columns.

    Args:
        matrix: PxStat matrix code.
        unit: Expected value of the ``UNIT`` column (compared ignoring letter case).
        dimension: ``(code column, label column)`` of an extra dimension, if the matrix has one.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        One row per cell, sorted by year, with ``code`` and ``label`` columns when there is an extra
        dimension. Unpublished (suppressed) values are ``NaN``.

    Raises:
        NISRAValidationError: If an expected column is missing, the unit is not ``unit``, a value is
            not numeric, or a cell appears more than once.
    """
    raw = read_dataset(matrix, force_refresh=force_refresh)
    needed = {"STATISTIC", _YEAR_COLUMN, "VALUE", "UNIT"} | set(dimension or ())
    missing = sorted(needed - set(raw.columns))
    if missing:
        raise NISRAValidationError(f"{matrix} is missing columns {missing}; found {list(raw.columns)}")

    units = {str(u).strip().casefold() for u in raw["UNIT"].dropna().unique()}
    if units != {unit.casefold()}:
        raise NISRAValidationError(f"{matrix} has units {sorted(units)}, expected {unit!r}")

    value = pd.to_numeric(raw["VALUE"], errors="coerce")
    if (raw["VALUE"].notna() & value.isna()).any():
        raise NISRAValidationError(f"{matrix} has a VALUE that is neither a number nor empty")

    frame = pd.DataFrame(
        {
            "year": pd.to_numeric(raw[_YEAR_COLUMN], errors="raise").astype(int),
            "statistic": raw["STATISTIC"].astype(str),
            "value": value,
        }
    )
    keys = ["year", "statistic"]
    if dimension:
        frame["code"] = raw[dimension[0]].astype(str)
        frame["label"] = raw[dimension[1]].astype(str)
        keys.append("code")
    if frame.duplicated(keys).any():
        raise NISRAValidationError(f"{matrix} has more than one row for the same cell")
    return frame.sort_values(keys).reset_index(drop=True)


def latest_year(df: pd.DataFrame) -> int:
    """Return the most recent ``year`` in a frame returned by one of the getters.

    Args:
        df: A frame with a ``year`` column.

    Raises:
        NISRADataNotFoundError: If the frame has no rows.

    Example:
        >>> latest_year(pd.DataFrame({"year": [2023, 2025, 2024]}))
        2025
    """
    if df.empty:
        raise NISRADataNotFoundError("No R&D rows to take a latest year from")
    return int(df["year"].max())


def _select_year(df: pd.DataFrame, year: int | str | None, matrix: str) -> pd.DataFrame:
    """Restrict ``df`` to ``year``; ``"latest"`` means the newest year in the matrix.

    Raises:
        NISRADataNotFoundError: If the requested year is not in the matrix. No other year is served.
        ValueError: If ``year`` is a string other than ``"latest"``.

    Example:
        >>> frame = pd.DataFrame({"year": [2024, 2025]})
        >>> _select_year(frame, "latest", "GERDCASH")["year"].tolist()
        [2025]
    """
    if year is None:
        return df
    available = sorted(int(y) for y in df["year"].unique())
    if isinstance(year, str):
        if year.strip().casefold() != "latest":
            raise ValueError(f"year must be an integer, 'latest' or None, got {year!r}")
        wanted = available[-1]
    else:
        wanted = int(year)
    if wanted not in available:
        raise NISRADataNotFoundError(
            f"{matrix} has no data for {wanted}; it covers {available[0]} to {available[-1]}. No other year is substituted."
        )
    return df[df["year"] == wanted].reset_index(drop=True)


def get_gerd(year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Gross expenditure on R&D split into business, higher education and government (GERDCASH).

    Args:
        year: A year, ``"latest"`` for the newest year, or ``None`` for every year (2011 onwards).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        One row per year and sector: ``year``, ``sector`` (``BERD``, ``HERD``, ``GovERD`` or
        ``GERD``, the total), ``sector_label`` and ``value_gbp_m`` (current prices).

    Raises:
        NISRADataNotFoundError: If ``year`` is not published; no other year is served.
        NISRAValidationError: If the matrix does not have the expected shape or sectors.
        ValueError: If ``year`` is not recognised.

    Example:
        >>> df = get_gerd(year="latest")  # doctest: +SKIP
        >>> set(df["sector"]) == {"BERD", "HERD", "GovERD", "GERD"}  # doctest: +SKIP
        True
    """
    frame = _read(MATRICES["gerd"], _GBP_M_UNIT, force_refresh=force_refresh)
    unknown = sorted(set(frame["statistic"]) - set(SECTORS))
    if unknown:
        raise NISRAValidationError(f"GERDCASH has unexpected sectors {unknown}")
    frame = frame.rename(columns={"statistic": "sector", "value": "value_gbp_m"})
    frame.insert(2, "sector_label", frame["sector"].map(SECTORS))
    return _select_year(frame, year, MATRICES["gerd"])


def get_berd_by_sector(year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """In-house business R&D spend by industry subsection (BERDSECTOR).

    Args:
        year: A year, ``"latest"`` for the newest year, or ``None`` for every year (2011 onwards).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        ``year``, ``sector_code``, ``sector`` (the published subsection name), ``group``
        (``manufacturing``, ``services`` or ``other``), ``is_total`` (``True`` for the published
        group totals) and ``value_gbp_m``. Suppressed cells are ``NaN``: do not sum the
        subsections, use the ``is_total`` rows.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published; no other year is served.
        NISRAValidationError: If the matrix has an unexpected shape or a subsection code that is
            not in :data:`SECTOR_GROUPS`.
        ValueError: If ``year`` is not recognised.

    Example:
        >>> df = get_berd_by_sector(year="latest")  # doctest: +SKIP
        >>> sorted(df.loc[df["is_total"], "group"])  # doctest: +SKIP
        ['manufacturing', 'other', 'services']
    """
    frame = _read(
        MATRICES["sector"], _GBP_M_UNIT, dimension=("BERDSECTOR", "Industry Subsection"), force_refresh=force_refresh
    )
    unknown = sorted(set(frame["code"]) - set(SECTOR_GROUPS))
    if unknown:
        raise NISRAValidationError(f"BERDSECTOR has unexpected subsections {unknown}")
    frame = frame.drop(columns="statistic").rename(
        columns={"code": "sector_code", "label": "sector", "value": "value_gbp_m"}
    )
    frame = frame[["year", "sector_code", "sector", "value_gbp_m"]]
    frame.insert(3, "group", frame["sector_code"].map(lambda c: SECTOR_GROUPS[c][0]))
    frame.insert(4, "is_total", frame["sector_code"].map(lambda c: SECTOR_GROUPS[c][1]))
    return _select_year(frame, year, MATRICES["sector"])


def get_berd_by_lgd(year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """In-house business R&D spend by Local Government District (BERDLGD).

    Args:
        year: A year, ``"latest"`` for the newest year, or ``None`` for every year (2022 onwards).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        ``year``, ``lgd_code`` (``N09000001`` to ``N09000011``, or ``N92000002`` for the whole of
        Northern Ireland), ``lgd`` and ``value_gbp_m``. Unlike the NIETS district cut, the 11
        districts add up to the NI row, to within rounding. The ``lgd_code`` is the join key to
        :func:`bolster.utils.geography.lgd_name` and to other district-level modules.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published; no other year is served.
        NISRAValidationError: If the matrix has an unexpected shape or a district code that is not
            one of the 11 districts or NI.
        ValueError: If ``year`` is not recognised.

    Example:
        >>> df = get_berd_by_lgd(year="latest")  # doctest: +SKIP
        >>> int(df["lgd_code"].nunique())  # doctest: +SKIP
        12
    """
    frame = _read(
        MATRICES["lgd"], _GBP_M_UNIT, dimension=("LGD2014", "Local Government Districts"), force_refresh=force_refresh
    )
    allowed = {d.code for d in LGDS} | {NI_CODE}
    unknown = sorted(set(frame["code"]) - allowed)
    if unknown:
        raise NISRAValidationError(f"BERDLGD has unexpected area codes {unknown}")
    frame = frame.drop(columns="statistic").rename(columns={"code": "lgd_code", "label": "lgd", "value": "value_gbp_m"})
    frame = frame[["year", "lgd_code", "lgd", "value_gbp_m"]]
    return _select_year(frame, year, MATRICES["lgd"])


def get_berd_employment(year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """People employed on in-house business R&D, as full-time equivalents and as headcount.

    Reads ``BERDEMPLOYMENTFTE`` and ``BERDEMPLOYMENTHC``. The two are different measures: do not
    mix them in one calculation.

    Args:
        year: A year, ``"latest"`` for the newest year, or ``None`` for every year (2022 onwards).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        ``year``, ``basis`` (``fte`` or ``headcount``), ``category`` (``researchers``,
        ``technicians``, ``other`` or ``all``) and ``value`` (a number of people; FTE counts are
        rounded to the nearest 10). Headcount has only the ``all`` category.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published in both matrices; no other year is served.
        NISRAValidationError: If a matrix has an unexpected shape or category.
        ValueError: If ``year`` is not recognised.

    Example:
        >>> df = get_berd_employment(year="latest")  # doctest: +SKIP
        >>> sorted(df["basis"].unique())  # doctest: +SKIP
        ['fte', 'headcount']
    """
    parts = []
    for basis in ("fte", "headcount"):
        frame = _read(MATRICES[basis], _COUNT_UNIT, force_refresh=force_refresh)
        unknown = sorted(set(frame["statistic"]) - set(EMPLOYMENT_CATEGORIES))
        if unknown:
            raise NISRAValidationError(f"{MATRICES[basis]} has unexpected categories {unknown}")
        frame["category"] = frame["statistic"].map(EMPLOYMENT_CATEGORIES)
        frame.insert(1, "basis", basis)
        parts.append(frame.drop(columns="statistic"))
    combined = pd.concat(parts, ignore_index=True).sort_values(["year", "basis", "category"], ignore_index=True)
    return _select_year(combined, year, "BERDEMPLOYMENTFTE and BERDEMPLOYMENTHC")


def get_gerd_indicator(year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Total GERD as published for the Programme for Government indicator (INDRESDEVNI).

    Only the latest year equals the revised ``GERD`` of :func:`get_gerd`; earlier years are on the
    pre-revision basis. Prefer :func:`get_gerd` for any series longer than one year.

    Args:
        year: A year, ``"latest"`` for the newest year, or ``None`` for every year (2011 onwards).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        ``year`` and ``value_gbp_m``.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published; no other year is served.
        NISRAValidationError: If the matrix does not have the expected shape.
        ValueError: If ``year`` is not recognised.

    Example:
        >>> df = get_gerd_indicator(year="latest")  # doctest: +SKIP
        >>> list(df.columns)  # doctest: +SKIP
        ['year', 'value_gbp_m']
    """
    frame = _read(MATRICES["indicator"], _GBP_M_UNIT, force_refresh=force_refresh)
    frame = frame.drop(columns="statistic").rename(columns={"value": "value_gbp_m"})
    return _select_year(frame, year, MATRICES["indicator"])


_HUB_URL: Final = "https://www.nisra.gov.uk/statistics/business-statistics/research-and-development"
_PUBLICATION_RE: Final = re.compile(r"/publications/northern-ireland-research-development-survey-(\d{4})$")

#: Breakdown name -> first header cell of its table in the workbook.
BERD_BREAKDOWNS: Final[dict[str, str]] = {
    "company_size": "Company size",
    "funding": "Source of funds",
    "ownership": "Ownership",
    "expenditure_type": "In-house Spend Type",
    "research_type": "Research Type",
}


def _workbook_url(force_refresh: bool = False) -> str:
    """The Excel reference tables of the latest R&D survey publication.

    Raises:
        NISRADataNotFoundError: If no publication or no reference workbook can be found.
    """
    try:
        soup = fetch_soup(_HUB_URL, force_refresh=force_refresh)
        editions = {}
        for link in soup.find_all("a", href=True):
            href = str(link["href"])
            if match := _PUBLICATION_RE.search(href.rstrip("/")):
                editions[int(match.group(1))] = href
        if not editions:
            raise NISRADataNotFoundError(f"No R&D survey publication is linked from {_HUB_URL}")
        year = max(editions)
        page = editions[year]
        page = page if page.startswith("http") else f"https://www.nisra.gov.uk{page}"
        files = scrape_file_links(page, file_extension=".xlsx", force_refresh=force_refresh)
    except NISRADataNotFoundError:
        raise
    except Exception as exc:
        raise NISRADataNotFoundError(f"Could not find the R&D workbook: {exc}") from exc
    for file in files:
        # The page also offers a back series; the reference tables are named "R&D <year> Excel"
        if f"r&d {year} excel" in unquote(file["url"]).lower():
            return cast("str", file["url"])
    raise NISRADataNotFoundError(f"No 'R&D {year} Excel' workbook on {page}")


def _breakdown_rows(sheet: pd.DataFrame, header: int, where: str) -> list[dict]:
    """Records from a table whose header row is preceded by a row of years, one column pair per year."""
    years = {col: int(value) for col, value in sheet.iloc[header - 1].items() if pd.notna(value)}
    records = []
    for index in range(header + 1, len(sheet)):
        label, first = sheet.iat[index, 0], sheet.iat[index, min(years, default=1)]
        if pd.isna(label) or pd.isna(first):
            break
        for col, year in years.items():
            value = pd.to_numeric(sheet.iat[index, col], errors="coerce")
            share = pd.to_numeric(sheet.iat[index, col + 1], errors="coerce")
            records.append(
                {
                    "year": year,
                    "category": str(label).strip(),
                    "is_total": str(label).strip().startswith("Total"),
                    "value_gbp_m": float(value),
                    "share_pct": float(share) * 100,
                }
            )
    if not records:
        raise NISRAValidationError(f"No data rows in {where}")
    return records


def get_berd_breakdown(by: str, year: int | str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """In-house business R&D spend by one of the workbook-only breakdowns.

    Args:
        by: ``"company_size"``, ``"funding"``, ``"ownership"``, ``"expenditure_type"`` (capital and
            non-capital) or ``"research_type"`` (a split of non-capital spend).
        year: A year, ``"latest"`` for the newest year, or ``None`` for both published years.
        force_refresh: Bypass the page and download caches.

    Returns:
        ``year``, ``category``, ``is_total`` (the published total and subtotal rows), ``value_gbp_m``
        (current prices) and ``share_pct`` (the publisher's percentage of the table's total).

    Raises:
        ValueError: If ``by`` or ``year`` is not recognised.
        NISRADataNotFoundError: If the workbook or table cannot be found, or ``year`` is not published.
        NISRAValidationError: If the table has no data rows.
    """
    if by not in BERD_BREAKDOWNS:
        raise ValueError(f"by must be one of {list(BERD_BREAKDOWNS)}, got {by!r}")
    url = _workbook_url(force_refresh)
    wanted = BERD_BREAKDOWNS[by]
    with ExcelFile(download_file(url, force_refresh=force_refresh)) as workbook:
        for name in workbook.sheet_names:
            sheet = parse_sheet(workbook, name, header=None)
            headers = [i for i in range(1, len(sheet)) if str(sheet.iat[i, 0]).strip() == wanted]
            if headers:
                records = _breakdown_rows(sheet, headers[0], f"{wanted!r} table in {url}")
                break
        else:
            raise NISRADataNotFoundError(f"No table headed {wanted!r} in {url}")
    frame = pd.DataFrame(records).sort_values("year", kind="stable", ignore_index=True)
    return _select_year(frame, year, f"the {by} table")


_GETTERS: Final = {
    "gerd": get_gerd,
    "sector": get_berd_by_sector,
    "lgd": get_berd_by_lgd,
    "employment": get_berd_employment,
    "indicator": get_gerd_indicator,
}


def get_latest_data(table: str = "gerd", force_refresh: bool = False) -> pd.DataFrame:
    """Return the newest year of one R&D cut.

    Args:
        table: One of ``"gerd"``, ``"sector"``, ``"lgd"``, ``"employment"`` or ``"indicator"``.
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        The frame of the chosen getter for its newest year; read ``year`` to see which year it is.

    Raises:
        ValueError: If ``table`` is not one of the supported values.

    Example:
        >>> latest_year(get_latest_data("gerd")) >= 2025  # doctest: +SKIP
        True
    """
    if table not in _GETTERS:
        raise ValueError(f"table must be one of {list(_GETTERS)}, got {table!r}")
    return _GETTERS[table](year="latest", force_refresh=force_refresh)


_REQUIRED: Final[dict[str, list[str]]] = {
    "gerd": ["year", "sector", "value_gbp_m"],
    "sector": ["year", "sector_code", "group", "is_total", "value_gbp_m"],
    "lgd": ["year", "lgd_code", "value_gbp_m"],
    "employment": ["year", "basis", "category", "value"],
    "indicator": ["year", "value_gbp_m"],
}


def _sum_matches(parts: pd.Series, total: float, rounding: float) -> bool:
    """True if the rounded ``parts`` sum to the rounded ``total`` within half a unit per rounded figure."""
    return abs(float(parts.sum()) - total) <= rounding * (len(parts) + 1) + 1e-9


def _complete(values: pd.Series, needed: list[str]) -> bool:
    """True if every label in ``needed`` is present in ``values`` and none of the values is suppressed."""
    return set(needed) <= set(values.index) and not values.isna().any()


def _breaks_sum(values: pd.Series, parts: list[str], total: str, rounding: float) -> bool:
    """True if every figure is published and ``parts`` do not add up to ``total`` to within rounding."""
    return _complete(values, [*parts, total]) and not _sum_matches(values[parts], values[total], rounding)


def _gerd_problem(df: pd.DataFrame) -> str | None:
    for year in df["year"].unique():
        by_sector = df[df["year"] == year].set_index("sector")["value_gbp_m"]
        if _breaks_sum(by_sector, ["BERD", "HERD", "GovERD"], "GERD", _GBP_M_ROUNDING):
            return f"BERD + HERD + GovERD does not equal GERD in {year}"
    return None


def _lgd_problem(df: pd.DataFrame) -> str | None:
    for year in df["year"].unique():
        rows = df[df["year"] == year]
        is_ni = rows["lgd_code"] == NI_CODE
        if is_ni.any() and rows["value_gbp_m"].notna().all():
            ni_value = float(rows.loc[is_ni, "value_gbp_m"].iloc[0])
            if not _sum_matches(rows.loc[~is_ni, "value_gbp_m"], ni_value, _GBP_M_ROUNDING):
                return f"the districts do not add up to Northern Ireland in {year}"
    return None


def _sector_problem(df: pd.DataFrame) -> str | None:
    # Suppression only removes addends, so the published subsections can never exceed their total.
    for year in df["year"].unique():
        for group in df["group"].unique():
            rows = df[(df["year"] == year) & (df["group"] == group)]
            totals = rows.loc[rows["is_total"], "value_gbp_m"].dropna()
            parts = rows.loc[~rows["is_total"], "value_gbp_m"].dropna()
            limit = float(totals.iloc[0]) + _GBP_M_ROUNDING * (len(parts) + 1) if len(totals) == 1 else np.inf
            if float(parts.sum()) > limit:
                return f"published {group} subsections exceed their total in {year}"
    return None


def _employment_problem(df: pd.DataFrame) -> str | None:
    parts = ["researchers", "technicians", "other"]
    for year in df["year"].unique():
        rows = df[(df["year"] == year) & (df["basis"] == "fte")]
        by_category = rows.set_index("category")["value"]
        if _breaks_sum(by_category, parts, "all", _FTE_ROUNDING):
            return f"FTE researchers, technicians and other do not equal all in {year}"
    return None


_PROBLEMS: Final = {
    "gerd": _gerd_problem,
    "lgd": _lgd_problem,
    "sector": _sector_problem,
    "employment": _employment_problem,
}


def _is_consistent(df: pd.DataFrame, table: str) -> str | None:
    """Return a description of the first additive identity that fails, or ``None`` if all hold."""
    check = _PROBLEMS.get(table)
    return check(df) if check else None


def validate_data(df: pd.DataFrame | None, table: str) -> bool:
    """Validate the integrity of a frame returned by one of the getters.

    Checks that the frame is not empty, has the columns of ``table``, that no value is negative, and
    the additive identities that hold in the published data (to within rounding): ``BERD + HERD +
    GovERD = GERD``; the 11 districts sum to Northern Ireland; the published subsections never exceed
    their group total; FTE researchers, technicians and other sum to all.

    Args:
        df: Frame returned by a getter.
        table: One of ``"gerd"``, ``"sector"``, ``"lgd"``, ``"employment"`` or ``"indicator"``.

    Returns:
        ``True`` if validation passes, ``False`` otherwise (the reason is logged).

    Example:
        >>> validate_data(pd.DataFrame(), "gerd")
        False
    """
    if table not in _REQUIRED:
        logger.warning("Unknown R&D table: %s", table)
        return False
    if df is None or df.empty:
        logger.warning("R&D %s frame is empty", table)
        return False
    missing = [c for c in _REQUIRED[table] if c not in df.columns]
    if missing:
        logger.warning("R&D %s frame is missing columns: %s", table, missing)
        return False
    value_column = "value" if table == "employment" else "value_gbp_m"
    if (df[value_column] < 0).any():
        logger.warning("R&D %s has negative values", table)
        return False
    problem = _is_consistent(df, table)
    if problem:
        logger.warning("R&D %s: %s", table, problem)
        return False
    return True
