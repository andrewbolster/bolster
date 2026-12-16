"""DAERA June Agricultural and Horticultural Census, Northern Ireland.

The census records what is farmed on every registered NI agricultural holding on
1 June each year: how many farms there are, the land they farm, the animals on
them and the people who work them. DAERA publishes it; NISRA PxStat carries a
sub-regional core series and DAERA publishes a workbook with the detail PxStat
lacks.

Sources:
    **PxStat** (four matrices, all titled "Farm Census", all with the same 20
    statistics, see :data:`STATISTICS`):

    =========  ==================  =========  =========================================
    Matrix     Geography           Years      Geography codes
    =========  ==================  =========  =========================================
    FCLGD      Local government   1999-2026  ``N09000001``..``N09000011`` + NI
               district (LGD2014)
    FCWARD     Ward (Ward2014)    1999-2026  ``N08...`` (462 wards) + NI
    FCDEA      District electoral 1999-2025  ``N10...`` (80 DEAs) + NI
               area (DEA2014)
    FCAA       Assembly area      1999-2024  ``N06000001``..``N06000018`` + NI
    =========  ==================  =========  =========================================

    The geographies are published on different cycles, so their latest years
    differ; :func:`get_latest_year` reports each one.

    **DAERA workbook** ``Agricultural Census in Northern Ireland YYYY - Data Tables.xlsx``
    (found by scraping the DAERA publication page for the release year). Only the
    NI-level time-series tables that add detail over PxStat are read, located by
    their title: individual crops, cattle by class, sheep, horses, goats, pigs,
    poultry and the labour force, five census years each (:data:`DETAILED_TABLES`).

Definitions worth knowing:
    * ``F`` counts **farms** (holdings, located by their registered business
      address, not by where the land is). ``C``, ``S``, ``P`` and ``PO`` count
      **animals** (head of cattle, sheep, pigs; birds) on 1 June, not holdings.
    * ``CH`` is **crops** only (cereals, other field crops, horticulture). ``GH`` is
      **grass plus hill and rough grazing**; woodland and other land are in
      ``AFH`` (area farmed) but in neither. For NI 2026 ``AFH`` 1,034,866 =
      ``CH`` 45,932 + ``GH`` 960,364 + woods 17,568 + other land 11,003 ha.
    * ``FA`` is farmers, partners, directors and spouses (40,665 in 2026);
      ``OW`` other workers; ``AL`` = ``FA`` + ``OW``. The ``SE`` label
      ("Self employed") equals the *full-time* farmers, partners, directors and
      spouses row of Table 3.8 (20,805 in 2026); it is not the self-employed
      share of ``FA``. ``SP`` (spouses) is NaN in every 2026 district row.
    * ``VSF``/``SF``/``MF``/``LF`` partition ``F`` into farm business size bands.
      ``LFAF`` + ``NLFAF`` = ``F`` (inside / outside Less Favoured Areas).
    * ``AVGSOF`` is a ratio (mean standard output per farm, EUR thousand): it must
      not be summed, and its NI row is the NI mean.

Gotchas:
    * ``FCLGD``/``FCWARD``/``FCDEA``/``FCAA`` include a **Northern Ireland total row**
      (``is_total``) beside the districts: summing every row double counts.
    * **Suppression**: cells withheld for disclosure control are NaN, never zero
      (about 5% of recent ``FCLGD`` values, about 20% of recent ``FCWARD`` values;
      in the workbook the ``[s]`` marker becomes NaN). Before 2013 (``FCLGD``),
      2012 (``FCWARD``), 2015 (``FCDEA``) and 2010 (``FCAA``) only the NI row has
      values: those rows are returned with NaN so the gap is visible, not
      filled. Small published figures are disclosure-controlled, so district
      values can differ from the NI row by a few units (2026 poultry: 9 birds).
    * The reference date is **1 June**, so ``year`` is a census year, not a calendar
      or financial year.
    * ``FCLGD`` and ``FCWARD`` use ``N92000002`` for Northern Ireland.

Example:
    >>> from bolster.data_sources import daera_agricultural_census as census
    >>> df = census.get_census("lgd", statistic="F", year=2026)  # doctest: +SKIP
    >>> bool(df["is_total"].any())  # doctest: +SKIP
    True
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import cast

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import parse_count, parse_sheet
from bolster.utils.geography import with_lgd_code
from bolster.utils.text import clean_label
from bolster.utils.web import scrape_file_links

from .nisra import pxstat

logger = logging.getLogger(__name__)

DAERA_BASE_URL = "https://www.daera-ni.gov.uk"
DAERA_CENSUS_PAGE = DAERA_BASE_URL + "/publications/agricultural-census-northern-ireland-{year}"

NI_CODE = "N92000002"
NI_NAME = "Northern Ireland"

_downloader = CachedDownloader("daera", timeout=60)
_CACHE_TTL_HOURS = 24 * 7


class DAERADataNotFoundError(Exception):
    """The DAERA census workbook, or a table in it, could not be located."""


class CensusYearNotPublishedError(ValueError):
    """The requested census year is not in the source; no other year is substituted."""


class CensusValidationError(Exception):
    """A census DataFrame failed validation checks."""


download_file = bind_download_file(_downloader, DAERADataNotFoundError, _CACHE_TTL_HOURS)


@dataclass(frozen=True)
class Statistic:
    """One of the 20 census statistics carried by every ``FC*`` matrix.

    Attributes:
        code: PxStat ``STATISTIC`` code.
        label: PxStat label.
        column: Snake-case column name used by :func:`get_lgd_profile`.
        unit: ``farms``, ``hectares``, ``head``, ``birds``, ``persons`` or ``EUR thousand``.
        additive: ``False`` for the ratio ``AVGSOF``, which must not be summed.
    """

    code: str
    label: str
    column: str
    unit: str
    additive: bool = True


STATISTICS: dict[str, Statistic] = {
    s.code: s
    for s in (
        Statistic("F", "Number of Farms", "farms", "farms"),
        Statistic("LFAF", "LFA farms", "lfa_farms", "farms"),
        Statistic("NLFAF", "Non LFA farms", "non_lfa_farms", "farms"),
        Statistic("AFH", "Area farmed in hectares", "area_farmed_ha", "hectares"),
        Statistic("AVGSOF", "Average SO/farm", "avg_standard_output_keur", "EUR thousand", additive=False),
        Statistic("CH", "Crops in hectares", "crops_ha", "hectares"),
        Statistic("GH", "Grass in hectares", "grass_ha", "hectares"),
        Statistic("C", "Cattle", "cattle", "head"),
        Statistic("S", "Sheep", "sheep", "head"),
        Statistic("P", "Pigs", "pigs", "head"),
        Statistic("PO", "Poultry", "poultry", "birds"),
        Statistic("FA", "Farmers", "farmers", "persons"),
        Statistic("SE", "Self employed", "self_employed", "persons"),
        Statistic("SP", "Spouses", "spouses", "persons"),
        Statistic("OW", "Other workers", "other_workers", "persons"),
        Statistic("AL", "Agricultural labour", "labour_force", "persons"),
        Statistic("VSF", "Very Small farms", "very_small_farms", "farms"),
        Statistic("SF", "Small farms", "small_farms", "farms"),
        Statistic("MF", "Medium farms", "medium_farms", "farms"),
        Statistic("LF", "Large farms", "large_farms", "farms"),
    )
}

# geography -> (PxStat matrix, geography code column)
GEOGRAPHIES: dict[str, tuple[str, str]] = {
    "lgd": ("FCLGD", "LGD2014"),
    "ward": ("FCWARD", "Ward2014"),
    "dea": ("FCDEA", "DEA2014"),
    "assembly_area": ("FCAA", "AA"),
}

_CENSUS_COLUMNS = [
    "year",
    "geography_code",
    "geography",
    "statistic",
    "statistic_label",
    "unit",
    "value",
    "is_total",
]


def _geography(geography: str) -> tuple[str, str]:
    try:
        return GEOGRAPHIES[geography]
    except KeyError:
        raise ValueError(f"Unknown geography {geography!r}; choose from {sorted(GEOGRAPHIES)}") from None


def _read(geography: str, force_refresh: bool) -> tuple[pd.DataFrame, str]:
    matrix, code_col = _geography(geography)
    return pxstat.read_dataset(matrix, force_refresh=force_refresh), code_col


def get_latest_year(geography: str = "lgd", force_refresh: bool = False) -> int:
    """Latest census year in the matrix for ``geography`` (``FCLGD`` 2026, ``FCDEA`` 2025, ``FCAA`` 2024).

    Args:
        geography: One of ``lgd``, ``ward``, ``dea``, ``assembly_area``.
        force_refresh: Bypass the 24 h PxStat cache.

    Raises:
        ValueError: For an unknown geography.
    """
    raw, _ = _read(geography, force_refresh)
    return int(raw["TLIST(A1)"].max())


def get_census(
    geography: str = "lgd",
    statistic: str | list[str] | None = None,
    year: int | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Census statistics in long form for one geography.

    Args:
        geography: ``lgd`` (FCLGD), ``ward`` (FCWARD), ``dea`` (FCDEA) or ``assembly_area`` (FCAA).
        statistic: One code or a list of codes from :data:`STATISTICS`; default all 20.
        year: A single census year (1 June); default every year in the matrix.
        force_refresh: Bypass the 24 h PxStat cache.

    Returns:
        One row per year, geography and statistic with columns ``year``, ``geography_code``,
        ``geography``, ``statistic``, ``statistic_label``, ``unit``, ``value`` (NaN where
        suppressed or not published), ``is_total`` (True on the Northern Ireland row) and, for
        ``lgd`` only, a trailing ``lgd_code`` (NaN on the NI row).

    Raises:
        ValueError: For an unknown geography or statistic code.
        CensusYearNotPublishedError: If ``year`` is not in the matrix (never falls back to
            another year).
    """
    raw, code_col = _read(geography, force_refresh)
    label_col = raw.columns[list(raw.columns).index(code_col) + 1]

    if statistic is not None:
        wanted = [statistic] if isinstance(statistic, str) else list(statistic)
        unknown = [code for code in wanted if code not in STATISTICS]
        if unknown:
            raise ValueError(f"Unknown statistic {unknown}; choose from {sorted(STATISTICS)}")
        raw = raw[raw["STATISTIC"].isin(wanted)]

    if year is not None:
        available = sorted(raw["TLIST(A1)"].unique())
        if year not in available:
            raise CensusYearNotPublishedError(
                f"Census year {year} is not published for {geography!r} ({_geography(geography)[0]}); "
                f"available {available[0]}-{available[-1]}"
            )
        raw = raw[raw["TLIST(A1)"] == year]

    df = pd.DataFrame(
        {
            "year": raw["TLIST(A1)"].astype(int),
            "geography_code": raw[code_col],
            "geography": raw[label_col],
            "statistic": raw["STATISTIC"],
            "statistic_label": raw["Statistic Label"],
            "unit": raw["UNIT"],
            "value": raw["VALUE"].astype(float),
            "is_total": raw[code_col] == NI_CODE,
        }
    )
    df = df.sort_values(["year", "geography_code", "statistic"]).reset_index(drop=True)
    if geography == "lgd":
        df = with_lgd_code(df, "geography")
    return df


def get_lgd_census(statistic: str | list[str] | None = None, year: int | None = None, force_refresh: bool = False):
    """:func:`get_census` for local government districts (FCLGD, 1999-2026)."""
    return get_census("lgd", statistic, year, force_refresh)


def get_ward_census(statistic: str | list[str] | None = None, year: int | None = None, force_refresh: bool = False):
    """:func:`get_census` for wards (FCWARD, 1999-2026; over 50% of ward values are suppressed)."""
    return get_census("ward", statistic, year, force_refresh)


def get_lgd_profile(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """One row per district (and NI) and year, one column per statistic.

    This is the join-ready view: ``lgd_code`` keys against ``nisra.population`` and the other
    district-keyed frames. Column names are :attr:`Statistic.column` (``farms``, ``cattle``, ...).

    Args:
        year: A single census year; default every year.
        force_refresh: Bypass the 24 h PxStat cache.

    Returns:
        Columns ``year``, ``geography_code``, ``geography``, ``is_total``, the 20 statistics, then ``lgd_code``.
    """
    long = get_census("lgd", year=year, force_refresh=force_refresh)
    keys = ["year", "geography_code", "geography", "is_total"]
    wide = long.pivot(index=keys, columns="statistic", values="value").reindex(columns=list(STATISTICS))
    wide = wide.rename(columns={code: s.column for code, s in STATISTICS.items()}).reset_index()
    wide.columns.name = None
    return with_lgd_code(wide, "geography")


def validate_data(df: pd.DataFrame) -> bool:
    """Check a frame from :func:`get_census` is well formed.

    Raises:
        CensusValidationError: On missing columns, an empty frame, unknown statistic codes, a negative
            value, duplicate year/geography/statistic keys or an ``is_total`` flag off the NI row.
    """
    missing = set(_CENSUS_COLUMNS) - set(df.columns)
    if missing:
        raise CensusValidationError(f"Missing columns: {sorted(missing)}")
    if df.empty:
        raise CensusValidationError("Census frame is empty")
    unknown = set(df["statistic"]) - set(STATISTICS)
    if unknown:
        raise CensusValidationError(f"Unknown statistics: {sorted(unknown)}")
    if (df["value"] < 0).any():
        raise CensusValidationError("Negative census values")
    if df.duplicated(["year", "geography_code", "statistic"]).any():
        raise CensusValidationError("Duplicate year/geography/statistic rows")
    if (
        not df.loc[df["is_total"], "geography_code"].eq(NI_CODE).all()
        or df.loc[~df["is_total"], "geography_code"].eq(NI_CODE).any()
    ):
        raise CensusValidationError("is_total must be True exactly on the Northern Ireland row")
    return True


# ── DAERA workbook: NI detail tables ─────────────────────────────────────────

# key -> (normalised table title, unit)
DETAILED_TABLES: dict[str, tuple[str, str]] = {
    "crops": ("crop areas", "hectares"),
    "cattle": ("cattle and calves", "head"),
    "sheep": ("sheep", "head"),
    "horses": ("horses and ponies", "head"),
    "goats": ("goats", "head"),
    "pigs": ("pigs", "head"),
    "poultry": ("poultry", "birds"),
    "labour": ("farmers and other workers", "persons"),
}

_DETAILED_COLUMNS = ["year", "category", "item", "value", "unit", "is_total"]
_TITLE_RE = re.compile(r"^Table \d+\.\d+[a-z]?:?\s", re.IGNORECASE)
_TITLE_PREFIX_RE = re.compile(r"^Table \d+\.\d+[a-z]?:?\s*", re.IGNORECASE)
_TITLE_TAIL_RE = re.compile(r",\s*Northern Ireland.*$|\s*\[\d+\]\s*$", re.IGNORECASE)
_NOTE_RE = re.compile(r"\s*\[\d+\]")
_SUPPRESSED = frozenset({"[s]", "[x]", "-", "*"})


def get_workbook_url(year: int | None = None, force_refresh: bool = False) -> str:
    """URL of the DAERA data-tables workbook for a census year.

    Args:
        year: Census year; default the latest PxStat ``FCLGD`` year.
        force_refresh: Bypass the page and PxStat caches.

    Raises:
        CensusYearNotPublishedError: If DAERA has no publication page, or no workbook, for ``year``.
    """
    year = year if year is not None else get_latest_year("lgd", force_refresh)
    page = DAERA_CENSUS_PAGE.format(year=year)
    try:
        links = scrape_file_links(page, ".xlsx", base_url=DAERA_BASE_URL, force_refresh=force_refresh)
    except OSError as exc:  # requests.RequestException subclasses OSError
        raise CensusYearNotPublishedError(f"No DAERA agricultural census page for {year}: {page}") from exc
    if not links:
        raise CensusYearNotPublishedError(f"No census workbook linked from {page}")
    return links[0]["url"]


def _number(value: object, where: str) -> float:
    """A workbook cell as a float; strings carry commas and ``[s]`` marks a suppressed cell (NaN)."""
    if isinstance(value, str):
        text = value.replace(",", "").strip()
        if text.lower() in _SUPPRESSED:
            return float("nan")
        try:
            value = float(text)
        except ValueError:
            raise DAERADataNotFoundError(f"Unexpected non-numeric value {value!r} in {where}") from None
    return parse_count(value, where, error_cls=DAERADataNotFoundError)


def _normalise_title(cell: object) -> str:
    return _TITLE_TAIL_RE.sub("", _TITLE_PREFIX_RE.sub("", clean_label(cell))).strip().lower()


def _find_block(workbook: pd.ExcelFile, wanted: str) -> tuple[pd.DataFrame, int]:
    """The sheet and title-row index of the one table whose normalised title is ``wanted``."""
    found: list[tuple[pd.DataFrame, int]] = []
    for name in workbook.sheet_names:
        sheet = parse_sheet(workbook, str(name), header=None)
        if sheet.empty:
            continue
        for row in range(len(sheet)):
            cell = clean_label(sheet.iat[row, 0])
            if _TITLE_RE.match(cell) and _normalise_title(cell) == wanted:
                found.append((sheet, row))
    if len(found) != 1:
        raise DAERADataNotFoundError(f"Expected one table titled {wanted!r} in the census workbook, found {len(found)}")
    return found[0]


def _parse_block(sheet: pd.DataFrame, title_row: int, unit: str) -> pd.DataFrame:
    header = next(
        (r for r in range(title_row + 1, len(sheet)) if clean_label(sheet.iat[r, 0])),
        None,
    )
    if header is None:
        raise DAERADataNotFoundError("Census table has no header row")
    years = {
        col: int(clean_label(sheet.iat[header, col]))
        for col in range(1, sheet.shape[1])
        if re.fullmatch(r"\d{4}", clean_label(sheet.iat[header, col]))
    }
    records = []
    for row in range(header + 1, len(sheet)):
        label = clean_label(sheet.iat[row, 0])
        if not label or label.startswith("["):
            break
        label = _NOTE_RE.sub("", label).strip()
        category, _, item = label.partition(" - ")
        for col, year in years.items():
            records.append(
                {
                    "year": year,
                    "category": category if item else None,
                    "item": item or category,
                    "value": _number(sheet.iat[row, col], f"{label!r} {year}"),
                    "unit": unit,
                    "is_total": label.startswith("Total"),
                }
            )
    return pd.DataFrame.from_records(records, columns=_DETAILED_COLUMNS)


def get_detailed_table(
    table: str, year: int | None = None, release_year: int | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """A Northern Ireland detail table from the DAERA workbook, in long form.

    Adds what PxStat lacks: individual crops (``crops``), cattle by class (``cattle``), ``sheep``,
    ``horses``, ``goats``, ``pigs``, ``poultry`` and ``labour``. Each table covers the release year
    and the four before it. Tables are found by title, so a renumbered workbook still parses.

    Args:
        table: A key of :data:`DETAILED_TABLES`.
        year: Keep one census year; ``CensusYearNotPublishedError`` if the table lacks it.
        release_year: Which census's workbook to read; default the latest.
        force_refresh: Bypass the download and page caches.

    Returns:
        Columns ``year``, ``category`` (text before `` - `` in the published label, else None),
        ``item``, ``value`` (NaN where the workbook shows ``[s]``), ``unit`` and ``is_total``
        (``Total ...`` rows, which sum other rows of the table).

    Raises:
        ValueError: For an unknown table key.
        DAERADataNotFoundError: If the workbook lacks the table or a cell is not a number.
        CensusYearNotPublishedError: If the release or ``year`` is not published.
    """
    if table not in DETAILED_TABLES:
        raise ValueError(f"Unknown table {table!r}; choose from {sorted(DETAILED_TABLES)}")
    title, unit = DETAILED_TABLES[table]
    workbook = load_workbook(get_workbook_url(release_year, force_refresh), download_file, force_refresh=force_refresh)
    sheet, row = _find_block(workbook, title)
    df = _parse_block(sheet, row, unit)
    if year is not None:
        available = sorted(df["year"].unique())
        if year not in available:
            raise CensusYearNotPublishedError(f"Year {year} is not in the {table!r} table; it covers {available}")
        df = df[df["year"] == year].reset_index(drop=True)
    return df


def validate_detailed(df: pd.DataFrame) -> bool:
    """Check a frame from :func:`get_detailed_table` is well formed.

    Raises:
        CensusValidationError: On missing columns, an empty frame, negative values or no total row.
    """
    missing = set(_DETAILED_COLUMNS) - set(df.columns)
    if missing:
        raise CensusValidationError(f"Missing columns: {sorted(missing)}")
    if df.empty:
        raise CensusValidationError("Detailed census table is empty")
    if (cast("pd.Series", df["value"]) < 0).any():
        raise CensusValidationError("Negative census values")
    if not df["is_total"].any():
        raise CensusValidationError("No total row found")
    return True
