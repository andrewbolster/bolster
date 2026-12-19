"""Annual mortgage possession cases by Local Government District (High Court Chancery Division).

Northern Ireland Courts and Tribunals Service (NICTS, Department of Justice) statistics on
mortgage cases in the Chancery Division of the High Court, from the NISRA PxStat API, by Local
Government District (LGD) and calendar year, 2012 onward:

    - :func:`get_mortgage_cases_by_lgd` (``MORTCASELGD``): cases received and cases disposed.
    - :func:`get_mortgage_final_orders_by_lgd` (``MORTDISORDLGD``): the last final order made on
      each disposed case, by type of order.

What is counted:
    "Writs and originating summonses issued in respect of mortgages", covering both Northern
    Ireland Housing Executive and private mortgages and **both domestic and commercial
    properties**. A plaintiff begins an action for an order for possession; "not all writs and
    originating summonses lead to eviction". The district is that of the first postcode on the
    case record (a case "may involve more than one address"), taken through the Central Postcode
    Directory, so cases whose postcode could not be matched have no district. The publisher gives
    the share of cases with a usable postcode: 2012 97.2 per cent, 2013 95.9, 2014 96.0, 2015 94.5,
    2016 95.4, 2017 95.2, 2018 94.5, 2019 95.5, 2020 96.7, 2021 95.7, 2022 95.6, 2023 95.2, 2024 95.8,
    2025 97.0. The published Northern Ireland row is a separate figure from the sum of the
    districts: the district counts add to less (see the reconciliation below).
    Primary and secondary disclosure control suppress small counts (cells under five), published
    as missing and returned as ``NaN``, never zero.

    Final orders (``MORTDISORDLGD``): ``possession`` (possession, and sale and possession, orders),
    ``suspended_possession`` (suspended possession and combined orders), ``other`` (strike out,
    dismissal and other orders) and ``all`` (all final orders made). The cube publishes the four
    as separate cells, each of which is subject to suppression, so the parts of a row may not sum
    to ``all`` when one part is suppressed.

Relation to :mod:`bolster.data_sources.justice.mortgages`:
    That module reads the NICTS quarterly bulletin, at Northern Ireland level only, and sums to
    calendar-year totals of court cases received and disposed (2007 onward). Against the Northern
    Ireland rows of these cubes, as at December 2026, the two agree exactly for cases received in
    every year 2012 to 2025 except 2023 (978 against 977), and for cases disposed in every year
    except 2023 (530 against 525) and 2024 (777 against 750): they are the same court records,
    differing only by later revisions. The bulletin's quarters sum to the cube's calendar year, so
    there is no financial-year offset. The district rows are the part that has a postcode: they
    sum to 93.6 to 97.7 per cent of the Northern Ireland row (see the coverage shares above), and
    the Northern Ireland row also equals the ``all`` final orders, because each disposed case has
    exactly one last final order. The justice module's outputs are not changed.

Original data source:
    https://www.justice-ni.gov.uk/topics/statistics-and-research/mortgage-possession-actions

PxStat matrices used:
    MORTCASELGD, MORTDISORDLGD

Update Frequency: Annual
Geography: 11 LGDs (2014 boundaries) and Northern Ireland
Reference Period: calendar years 2012 onward

Example:
    >>> from bolster.data_sources.nisra import mortgage_cases
    >>> mortgage_cases.ORDER_TYPES["ALL"]
    'all'
"""

import logging

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.geography import with_lgd_code

logger = logging.getLogger(__name__)

NI_NAME = "Northern Ireland"
NI_CODE = "N92000002"

#: Published order-type codes of ``MORTDISORDLGD`` (suffix after ``MORTDISORD``) and the names used here.
ORDER_TYPES = {"PSPO": "possession", "SPCO": "suspended_possession", "FOO": "other", "ALL": "all"}

_STATISTICS = {"MORTCASEREC": "cases_received", "MORTCASEDIS": "cases_disposed"}
_YEAR = "TLIST(A1)"
_DISTRICT = "Local Government District"


def _tidy(raw: pd.DataFrame, year: int | None, matrix: str) -> pd.DataFrame:
    """Common tidy step: year, district name (Northern Ireland named in full) and year filter."""
    df = raw.assign(
        year=raw[_YEAR].astype("int64"),
        lgd=raw[_DISTRICT].where(raw["LGD2014"] != NI_CODE, NI_NAME),
        is_total=raw["LGD2014"] == NI_CODE,
    )
    if year is not None:
        available = sorted(df["year"].unique().tolist())
        if year not in available:
            raise NISRADataNotFoundError(f"{matrix} has no data for {year!r}; published: {available}")
        df = df[df["year"] == year]
    return df


def get_mortgage_cases_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Mortgage cases received and disposed in the High Court, by district and year (``MORTCASELGD``).

    See the module notes for what a case is, the postcode rule and the Northern Ireland row.

    Args:
        year: Keep one calendar year such as ``2025``. An unpublished year raises
            :class:`NISRADataNotFoundError` listing the published years.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame, one row per year and district (plus a Northern Ireland row per year), with columns
        ``year``, ``lgd``, ``cases_received`` and ``cases_disposed`` (nullable integer counts, ``NA``
        where suppressed), ``is_total`` (the Northern Ireland rows, whose ``lgd_code`` is NaN) and
        ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.
        NISRAValidationError: If the cube's statistics changed.

    Example:
        >>> get_mortgage_cases_by_lgd(year=2025)  # doctest: +SKIP
    """
    raw = read_dataset("MORTCASELGD", force_refresh=force_refresh)
    unknown = set(raw["STATISTIC"]) - set(_STATISTICS)
    absent = set(_STATISTICS) - set(raw["STATISTIC"])
    if unknown or absent:
        raise NISRAValidationError(
            f"MORTCASELGD statistics changed: unexpected {sorted(unknown)}, missing {sorted(absent)}"
        )
    df = _tidy(raw, year, "MORTCASELGD")
    df = df.assign(VALUE=pd.to_numeric(df["VALUE"], errors="coerce"))
    wide = (
        df.pivot(index=["year", "lgd", "is_total"], columns="STATISTIC", values="VALUE")
        .rename(columns=_STATISTICS)
        .reset_index()
    )
    wide.columns.name = None
    for column in _STATISTICS.values():
        wide[column] = wide[column].round().astype("Int64")
    wide = wide.sort_values(["year", "is_total", "lgd"]).reset_index(drop=True)
    return with_lgd_code(wide[["year", "lgd", *_STATISTICS.values(), "is_total"]], "lgd", non_districts=(NI_NAME,))


def get_mortgage_final_orders_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Final orders made on disposed mortgage cases, by district, year and order type (``MORTDISORDLGD``).

    See the module notes for the order types. Suppressed cells are ``NA``, never zero.

    Args:
        year: Keep one calendar year; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame, one row per year, district (and Northern Ireland) and order type, with columns
        ``year``, ``lgd``, ``order_type`` (``"possession"``, ``"suspended_possession"``, ``"other"``
        or ``"all"``), ``orders`` (nullable integer count), ``is_total`` (the Northern Ireland rows),
        ``is_all_orders`` (the ``"all"`` rows) and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.
        NISRAValidationError: If the cube's order types changed.

    Example:
        >>> get_mortgage_final_orders_by_lgd(year=2025)  # doctest: +SKIP
    """
    raw = read_dataset("MORTDISORDLGD", force_refresh=force_refresh)
    suffixes = raw["MORTDISORD"].str.removeprefix("MORTDISORD")
    unknown = set(suffixes) - set(ORDER_TYPES)
    absent = set(ORDER_TYPES) - set(suffixes)
    if unknown or absent:
        raise NISRAValidationError(
            f"MORTDISORDLGD order types changed: unexpected {sorted(unknown)}, missing {sorted(absent)}"
        )
    df = _tidy(raw.assign(order_type=suffixes.map(ORDER_TYPES)), year, "MORTDISORDLGD")
    df = df.assign(orders=pd.to_numeric(df["VALUE"], errors="coerce").round().astype("Int64"))
    df["is_all_orders"] = df["order_type"] == ORDER_TYPES["ALL"]
    df = df.sort_values(["year", "is_total", "lgd", "order_type"]).reset_index(drop=True)
    columns = ["year", "lgd", "order_type", "orders", "is_total", "is_all_orders"]
    return with_lgd_code(df[columns], "lgd", non_districts=(NI_NAME,))
