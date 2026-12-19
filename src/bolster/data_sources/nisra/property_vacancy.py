"""Quarterly property vacancy rates by Local Government District and sector (LPS).

Land & Property Services (LPS) counts the properties on the rating system (valuation list) that are
recorded as vacant, at a point in time, by Local Government District (LGD) and sector. Two copies of
the series are published, and they are wrapped separately and as one PxStat-first series:

    - :func:`get_vacancy_rates_pxstat` (NISRA PxStat ``PRPTYVRLGD``): 2023Q1 to 2025Q2.
    - :func:`get_vacancy_rates_opendatani` (OpenDataNI package
      ``quarterly-property-vacancy-rates-by-district-council-and-sector``): 2021Q1 to the latest
      quarter (2026Q3 at the last check, so over a year newer than PxStat).
    - :func:`get_vacancy_rates`: PxStat for every quarter it holds, OpenDataNI for the quarters
      PxStat does not (2021Q1 to 2022Q4 and 2025Q3 onward). Every row has a ``source`` column
      (``"pxstat"`` or ``"opendatani"``); the two are never averaged or blended. Where both hold
      a quarter, PxStat wins and the OpenDataNI rows for it are dropped.

Definitions (from the LPS notes on both publications):
    A property is *vacant* if it is "recorded as vacant on the Land & Property Services (LPS) rating
    system". All properties on the valuation list that have district information are counted, including
    caravans, domestic garages, domestic stores, car parking spaces, shops, offices, warehouses and ATMs.
    The *domestic* sector is residential property of those kinds; the *non-domestic* sector is everything
    else, and mixed properties (part domestic, part non-domestic) are counted as non-domestic. ``All``
    is the two sectors together. The domestic property count is therefore not the housing stock (see
    :mod:`bolster.data_sources.nisra.housing_stock`): it includes caravans, garages, stores and parking
    spaces and excludes mixed properties. The vacancy rate is the number of vacant properties as a percentage of
    all properties in the same district and sector, as published rounded to one decimal place; it is
    not recomputed here. Rating legislation does not require ratepayers to notify LPS of every change
    in domestic occupancy, so the counts "may not accurately reflect all vacant properties".

Periods are quarter-ends: ``2025Q2`` is the position at 30 June 2025. OpenDataNI dates ("30th September
2026") must be quarter-end days or the loader raises.

Skipped: the OpenDataNI ``property-vacancy-rates-by-parliamentary-constituency-and-sector`` package
(a different geography, last modified well behind this series) is not wrapped.

Original data source:
    https://www.opendatani.gov.uk/@land-property/quarterly-property-vacancy-rates-by-district-council-and-sector

PxStat matrices used: PRPTYVRLGD.

Update Frequency: Quarterly
Geography: 11 LGDs plus the Northern Ireland total
Reference Period: 2021Q1 onward (OpenDataNI), 2023Q1 to 2025Q2 (PxStat)

Example:
    >>> from bolster.data_sources.nisra import property_vacancy
    >>> property_vacancy.SECTORS
    ('Domestic', 'Non-domestic', 'All')
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra._base import NISRAValidationError
from bolster.data_sources.nisra._opendatani import clean_numbers, read_resource_csv, require_period
from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.geography import with_lgd_code

logger = logging.getLogger(__name__)

NI_NAME = "Northern Ireland"
NI_CODE = "N92000002"

#: Sector labels used in the ``sector`` column.
SECTORS = ("Domestic", "Non-domestic", "All")

_PACKAGE = "quarterly-property-vacancy-rates-by-district-council-and-sector"
# sector -> (resource name fragments required, fragments excluded)
_RESOURCES = {
    "Domestic": (["domestic property vacancy"], ["non-domestic"]),
    "Non-domestic": (["non-domestic property vacancy"], []),
    "All": (["property vacancy rates by district council"], ["domestic"]),
}
_STATISTICS = {"ALLPRPTY": "properties", "VCNTPRPTY": "vacant_properties", "VCNRT": "vacancy_rate_pct"}
_SECTOR_CODES = {"DMSTC": "Domestic", "NDMSTC": "Non-domestic", "ALL": "All"}
_QUARTER_ENDS = {(3, 31): 1, (6, 30): 2, (9, 30): 3, (12, 31): 4}
_COLUMNS = [
    "period",
    "year",
    "quarter",
    "lgd",
    "sector",
    "properties",
    "vacant_properties",
    "vacancy_rate_pct",
    "is_total",
    "source",
]


def _finish(df: pd.DataFrame, source: str) -> pd.DataFrame:
    df["year"] = df["period"].str.slice(0, 4).astype(int)
    df["quarter"] = df["period"].str.slice(4)
    df["is_total"] = df["lgd"] == NI_NAME
    df["source"] = source
    df["properties"] = df["properties"].astype("Int64")
    df["vacant_properties"] = df["vacant_properties"].astype("Int64")
    df["vacancy_rate_pct"] = df["vacancy_rate_pct"].astype("float64")
    df = df.sort_values(["period", "sector", "is_total", "lgd"]).reset_index(drop=True)[_COLUMNS]
    return with_lgd_code(df, "lgd")


def get_vacancy_rates_pxstat(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly property vacancy by district and sector from PxStat ``PRPTYVRLGD`` (2023Q1 to 2025Q2).

    See the module notes for definitions. Includes a Northern Ireland total (``is_total`` True,
    ``lgd_code`` NaN) and, for each district, the Domestic, Non-domestic and All sectors.

    Args:
        period: Keep one quarter such as ``"2025Q2"``; an unpublished quarter raises
            :class:`NISRADataNotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``lgd``, ``sector``, ``properties``
        and ``vacant_properties`` (nullable integers), ``vacancy_rate_pct`` (as published, one decimal),
        ``is_total``, ``source`` (``"pxstat"``) and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.
        NISRAValidationError: If the cube's statistics or sectors differ from those expected.

    Example:
        >>> get_vacancy_rates_pxstat(period="2025Q2")  # doctest: +SKIP
    """
    raw = read_dataset("PRPTYVRLGD", force_refresh=force_refresh)
    for column, known in (("STATISTIC", _STATISTICS), ("SECTOR", _SECTOR_CODES)):
        unknown = set(raw[column]) - set(known)
        if unknown:
            raise NISRAValidationError(f"PRPTYVRLGD {column} has unexpected values {sorted(unknown)}")
    wide = raw.pivot(
        index=["TLIST(Q1)", "Local Government District", "SECTOR"], columns="STATISTIC", values="VALUE"
    ).reset_index()
    df = pd.DataFrame(
        {
            "period": wide["TLIST(Q1)"],
            "lgd": wide["Local Government District"],
            "sector": wide["SECTOR"].map(_SECTOR_CODES),
            **{name: wide[code] for code, name in _STATISTICS.items()},
        }
    )
    return require_period(_finish(df, "pxstat"), period, "PRPTYVRLGD")


def _odni_sector(sector: str, force_refresh: bool) -> pd.DataFrame:
    include, exclude = _RESOURCES[sector]
    raw = read_resource_csv(_PACKAGE, include, exclude, force_refresh)
    name = raw.attrs["resource"]["name"]
    columns = list(raw.columns)
    vacant = [c for c in columns if c.lower().startswith("number of vacant")]
    counts = [c for c in columns if c.lower().startswith("number of") and c not in vacant]
    rates = [c for c in columns if "vacancy rate" in c.lower()]
    if len(columns) != 5 or not len(vacant) == len(counts) == len(rates) == 1:
        raise NISRAValidationError(f"Unexpected columns in {name!r}: {columns}")
    return pd.DataFrame(
        {
            "period": raw[columns[0]].map(_odni_period),
            "lgd": raw[columns[1]].str.strip(),
            "sector": sector,
            "properties": clean_numbers(raw[counts[0]], name),
            "vacant_properties": clean_numbers(raw[vacant[0]], name),
            "vacancy_rate_pct": clean_numbers(raw[rates[0]], name),
        }
    )


def _odni_period(label: str) -> str:
    """Convert ``"30th September 2026"`` to ``"2026Q3"``, requiring a quarter-end date."""
    cleaned = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", str(label).strip())
    date = pd.to_datetime(cleaned, format="%d %B %Y", errors="coerce")
    if pd.isna(date) or (date.month, date.day) not in _QUARTER_ENDS:
        raise NISRAValidationError(f"Vacancy date {label!r} is not a calendar quarter end")
    return f"{date.year}Q{_QUARTER_ENDS[(date.month, date.day)]}"


def get_vacancy_rates_opendatani(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly property vacancy by district and sector from OpenDataNI (2021Q1 to the latest quarter).

    Reads the domestic, non-domestic and all-property CSVs of the LPS package, found by resource name
    through the CKAN API. See the module notes for definitions.

    Args:
        period: Keep one quarter such as ``"2026Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with the columns of :func:`get_vacancy_rates_pxstat` and ``source`` ``"opendatani"``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.
        NISRAValidationError: If a CSV has unexpected columns, a non-quarter-end date or an unparseable cell.

    Example:
        >>> get_vacancy_rates_opendatani(period="2026Q3")  # doctest: +SKIP
    """
    df = pd.concat([_odni_sector(sector, force_refresh) for sector in SECTORS], ignore_index=True)
    return require_period(_finish(df, "opendatani"), period, "OpenDataNI property vacancy rates")


def get_vacancy_rates(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly property vacancy by district and sector, PxStat first, OpenDataNI for the other quarters.

    PxStat rows are used for every quarter PxStat holds (2023Q1 to 2025Q2); OpenDataNI rows fill the
    quarters before and after it. The ``source`` column says which each row is from; the quarters
    each source contributes are in ``df.attrs["periods_by_source"]``.

    Args:
        period: Keep one quarter such as ``"2026Q3"``; a quarter in neither source raises
            :class:`NISRADataNotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download both sources.

    Returns:
        DataFrame with the columns of :func:`get_vacancy_rates_pxstat`.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_vacancy_rates(period="2026Q3")  # doctest: +SKIP
    """
    pxstat = get_vacancy_rates_pxstat(force_refresh=force_refresh)
    odni = get_vacancy_rates_opendatani(force_refresh=force_refresh)
    extra = odni[~odni["period"].isin(pxstat["period"].unique())]
    df = pd.concat([pxstat, extra], ignore_index=True)
    df = df.sort_values(["period", "sector", "is_total", "lgd"]).reset_index(drop=True)
    periods = df.groupby("source")["period"].agg(lambda s: sorted(s.unique())).to_dict()
    df = require_period(df, period, "Property vacancy rates")
    df.attrs["periods_by_source"] = periods
    return df
