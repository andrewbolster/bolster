"""Sub-regional residential property sales and sale-price statistics (NI).

Land and Property Services (LPS) statistics on residential property sales in Northern Ireland,
below the NI level, from the NISRA PxStat API. Two families of cube are wrapped, and they answer
different questions.

Verified sales counts, quarterly (Q1 2005 onward):
    - :func:`get_verified_sales_by_lgd` (``NIHPIVSLGD``): by Local Government District (LGD), plus the
      Northern Ireland total.
    - :func:`get_verified_sales_by_urban_rural` (``NIHPIVSUR``): urban and rural, plus the Northern
      Ireland total.

    A *verified* residential sale is, in the publisher's words, a sale "recorded by HM Revenue &
    Customs which could be matched to a domestic property in the NI Valuation List". Sales that
    cannot be matched to a domestic property are not counted. The counts are of all verified
    sales, not only those that meet the price-statistics filters below.
    ``bolster.data_sources.ni_house_price_index.get_sales_volumes`` carries the same quarterly NI
    total split by property type; the NI total here equals its ``Total`` column.

Annual descriptive price statistics (calendar years, 2005 onward):
    - :func:`get_price_statistics_by_accommodation_type` (``NIDHPSATLGD``): LGD x accommodation type.
    - :func:`get_price_statistics_by_ward` (``NIDHPSATWARD``): electoral ward x accommodation type.
    - :func:`get_price_statistics_by_sale_type` (``NIDHPSSTLGD``): LGD x sale type (existing or new dwelling).

    Each row carries the number of verified sales and the minimum, lower quartile, median, simple
    mean, upper quartile and maximum sale price, in pounds sterling (GBP). The publisher's notes
    say prices are "available where at least 30 sales were recorded in the area within the calendar
    year which could be included in the regression model", and that sales excluded from them are
    non-arms-length sales, sales of properties with habitable space under 30 square metres or over
    1,000 square metres, and sales under 20,000 pounds. Prices can be unpublished for an area-year
    whose ``verified_sales`` is somewhat above 30 (up to 42 in the district cube). Unpublished prices
    are ``NaN``, never zero. The annual ``verified_sales`` counts track the sum of the quarterly counts
    closely but not exactly (within 0.4 per cent for every year 2005 to 2024, and equal in 9 of those
    20 years); ward counts sum to slightly less than the district counts (by about 0.1 per cent or less
    in each year 2005 to 2024), which suggests a few sales carry no ward.
    (The ward cube publishes zero for the prices of ward-years with no sales; those are returned
    as ``NaN`` too, since a sale price cannot be zero.) The cubes have no Northern Ireland row; the
    quarterly cubes above carry NI totals.

Descriptive statistics versus the House Price Index:
    The descriptive statistics are raw, unstandardised summaries of the prices of the dwellings that
    happened to sell. The publisher warns that "annual median or simple mean prices should not be
    used to calculate the property price change over time", because the mix of properties sold
    (size, type, location) changes. The standardised price and index in
    :mod:`bolster.data_sources.ni_house_price_index` hold the mix constant and are the right
    measure of price change; these statistics describe what dwellings typically sold for in a
    place and year.

Original data source:
    https://www.finance-ni.gov.uk/articles/northern-ireland-house-price-index

PxStat matrices used:
    NIHPIVSLGD, NIHPIVSUR, NIDHPSATLGD, NIDHPSATWARD, NIDHPSSTLGD. The LPS open-data copies of the
    descriptive statistics on OpenDataNI (one CSV per district and sale category) also stop at
    2024, so they add no later year and are not wrapped.

Update Frequency: Quarterly (sales counts), annual (price statistics)
Geography: 11 LGDs, 462 wards (2014 boundaries), urban/rural (2015 classification)
Reference Period: 2005Q1 onward (counts), 2005 onward (prices)

Example:
    >>> from bolster.data_sources.nisra import property_sales
    >>> property_sales.PRICE_COLUMNS[0]
    'min_price'
"""

import logging

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.geography import with_lgd_code

logger = logging.getLogger(__name__)

NI_NAME = "Northern Ireland"
NI_CODE = "N92000002"

#: Price columns of the descriptive statistics frames, all in GBP.
PRICE_COLUMNS = ["min_price", "lower_quartile_price", "median_price", "mean_price", "upper_quartile_price", "max_price"]

_STATISTICS = {
    "VS": "verified_sales",
    "MIN": "min_price",
    "LQ": "lower_quartile_price",
    "MEDIAN": "median_price",
    "MEAN": "mean_price",
    "UQ": "upper_quartile_price",
    "MAX": "max_price",
}
_QUARTER_COLUMN = "TLIST(Q1)"
_YEAR_COLUMN = "TLIST(A1)"
_TOTAL_CODE = "All"


def _require(df: pd.DataFrame, column: str, value, matrix: str) -> pd.DataFrame:
    """Keep rows where ``column == value`` or raise listing what the matrix holds."""
    available = sorted(df[column].unique().tolist())
    if value not in available:
        raise NISRADataNotFoundError(f"{matrix} has no data for {value!r}; published: {available}")
    return df[df[column] == value].reset_index(drop=True)


def _verified_sales(
    matrix: str, area_code: str, area_label: str, period: str | None, force_refresh: bool
) -> pd.DataFrame:
    """Tidy one quarterly sales-count cube to period, area code, area and count."""
    raw = read_dataset(matrix, force_refresh=force_refresh)
    df = pd.DataFrame(
        {
            "period": raw[_QUARTER_COLUMN],
            "year": raw[_QUARTER_COLUMN].str.slice(0, 4).astype(int),
            "quarter": raw[_QUARTER_COLUMN].str.slice(4),
            "area_code": raw[area_code],
            "area": raw[area_label],
            "verified_sales": pd.to_numeric(raw["VALUE"], errors="coerce").astype("Int64"),
        }
    )
    if period is not None:
        df = _require(df, "period", period, matrix)
    df["is_total"] = df["area_code"] == NI_CODE
    return df.sort_values(["period", "area_code"]).reset_index(drop=True)


def get_verified_sales_by_lgd(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly verified residential property sales by Local Government District (``NIHPIVSLGD``).

    See the module notes for what a verified sale is. Rows include a Northern Ireland total
    (``is_total`` True, ``lgd_code`` NaN) which equals the sum of the 11 districts.

    Args:
        period: Keep one quarter such as ``"2025Q4"``. A quarter the cube does not hold raises
            :class:`NISRADataNotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period`` (``"2005Q1"``), ``year``, ``quarter`` (``"Q1"``), ``lgd``,
        ``verified_sales`` (nullable integer count), ``is_total`` and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_verified_sales_by_lgd(period="2025Q4")  # doctest: +SKIP
    """
    df = _verified_sales("NIHPIVSLGD", "LGD2014", "Local Government District", period, force_refresh)
    df = df.rename(columns={"area": "lgd"})[["period", "year", "quarter", "lgd", "verified_sales", "is_total"]]
    return with_lgd_code(df, "lgd")


def get_verified_sales_by_urban_rural(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly verified residential property sales, urban and rural (``NIHPIVSUR``).

    Uses the NISRA 2015 settlement-based urban/rural classification. Rows include a Northern
    Ireland total (``is_total`` True) which equals urban plus rural.

    Args:
        period: Keep one quarter such as ``"2025Q4"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``urban_rural`` (``"Urban"``,
        ``"Rural"`` or ``"Northern Ireland"``), ``urban_rural_code``, ``verified_sales`` and ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_verified_sales_by_urban_rural(period="2025Q4")  # doctest: +SKIP
    """
    df = _verified_sales("NIHPIVSUR", "UR2015", "Urban Rural", period, force_refresh)
    df = df.rename(columns={"area": "urban_rural", "area_code": "urban_rural_code"})
    return df[["period", "year", "quarter", "urban_rural", "urban_rural_code", "verified_sales", "is_total"]]


def _price_statistics(
    matrix: str,
    area: tuple[str, str],
    category: tuple[str, str],
    year: int | None,
    force_refresh: bool,
) -> pd.DataFrame:
    """Pivot one descriptive-statistics cube to one row per year, area and category."""
    area_code, area_label = area
    cat_code, cat_label = category
    raw = read_dataset(matrix, force_refresh=force_refresh)
    unknown = set(raw["STATISTIC"]) - set(_STATISTICS)
    absent = set(_STATISTICS) - set(raw["STATISTIC"])
    if unknown or absent:
        raise NISRAValidationError(
            f"{matrix} statistics changed: unexpected {sorted(unknown)}, missing {sorted(absent)}"
        )
    if year is not None:
        raw = _require(raw, _YEAR_COLUMN, year, matrix)
    wide = raw.pivot(index=[_YEAR_COLUMN, area_code, cat_code], columns="STATISTIC", values="VALUE")
    wide = wide.rename(columns=_STATISTICS).reset_index().rename(columns={_YEAR_COLUMN: "year"})
    wide[area_label] = wide[area_code].map(raw.drop_duplicates(area_code).set_index(area_code)[area_label])
    wide[cat_label] = wide[cat_code].map(raw.drop_duplicates(cat_code).set_index(cat_code)[cat_label])
    wide["is_total"] = wide[cat_code] == _TOTAL_CODE
    wide["verified_sales"] = wide["verified_sales"].astype("Int64")
    prices = wide[PRICE_COLUMNS].astype("float64")
    wide[PRICE_COLUMNS] = prices.mask(prices <= 0)
    return wide.sort_values(["year", area_code, cat_code]).reset_index(drop=True)


def get_price_statistics_by_accommodation_type(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Annual descriptive sale-price statistics by district and accommodation type (``NIDHPSATLGD``).

    See the module notes for what the statistics are computed over and when prices are withheld.
    Prices are GBP and unstandardised; do not difference them to measure price change.

    Args:
        year: Keep one calendar year; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame, one row per year, district and accommodation type, with columns ``year``, ``lgd``,
        ``accommodation_type`` (``"Apartment"``, ``"Detached"``, ``"Semi-detached"``, ``"Terrace"``
        or ``"All"``), ``accommodation_type_code``, ``is_total`` (the ``"All"`` rows),
        ``verified_sales``, the :data:`PRICE_COLUMNS` and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.

    Example:
        >>> get_price_statistics_by_accommodation_type(year=2024)  # doctest: +SKIP
    """
    df = _price_statistics(
        "NIDHPSATLGD",
        ("LGD2014", "Local Government District"),
        ("ACCTYPE", "Accommodation type"),
        year,
        force_refresh,
    )
    df = df.rename(
        columns={
            "Local Government District": "lgd",
            "Accommodation type": "accommodation_type",
            "ACCTYPE": "accommodation_type_code",
        }
    )
    columns = ["year", "lgd", "accommodation_type", "accommodation_type_code", "is_total", "verified_sales"]
    return with_lgd_code(df[[*columns, *PRICE_COLUMNS]], "lgd")


def get_price_statistics_by_sale_type(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Annual descriptive sale-price statistics by district and sale type (``NIDHPSSTLGD``).

    Sale type is ``"Existing dwelling"`` (a resale) or ``"New dwelling"``. See the module notes
    for the definitions; prices are GBP and unstandardised.

    Args:
        year: Keep one calendar year; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame, one row per year, district and sale type, with columns ``year``, ``lgd``,
        ``sale_type`` (``"Existing dwelling"``, ``"New dwelling"`` or ``"All"``), ``sale_type_code``,
        ``is_total``, ``verified_sales``, the :data:`PRICE_COLUMNS` and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.

    Example:
        >>> get_price_statistics_by_sale_type(year=2024)  # doctest: +SKIP
    """
    df = _price_statistics(
        "NIDHPSSTLGD", ("LGD2014", "Local Government District"), ("SALETYPE", "Sale type"), year, force_refresh
    )
    df = df.rename(columns={"Local Government District": "lgd", "Sale type": "sale_type", "SALETYPE": "sale_type_code"})
    columns = ["year", "lgd", "sale_type", "sale_type_code", "is_total", "verified_sales"]
    return with_lgd_code(df[[*columns, *PRICE_COLUMNS]], "lgd")


def get_price_statistics_by_ward(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Annual descriptive sale-price statistics by electoral ward and accommodation type (``NIDHPSATWARD``).

    Covers the 462 wards of the 2014 boundaries. ``ward_code`` and ``ward`` are as published (ward
    names carry a district suffix where the name alone is ambiguous). Wards are small: in most
    ward-years the 30-sale threshold means prices are withheld (``NaN``) while ``verified_sales``
    is still given. A ward-year with no sales has ``verified_sales`` 0 and ``NaN`` prices. See the
    module notes for the full rules; prices are GBP and unstandardised.

    The ``NIDHPSATWARD`` cube is about 35 MB and PxStat streams it slowly: the first download took
    about five and a half minutes on 2026-12-18. It is then cached on disk for 24 hours, so later
    calls (including for other years) read the cache.

    Args:
        year: Keep one calendar year; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame, one row per year, ward and accommodation type, with columns ``year``, ``ward_code``,
        ``ward``, ``accommodation_type``, ``accommodation_type_code``, ``is_total`` (the ``"All"``
        rows), ``verified_sales`` and the :data:`PRICE_COLUMNS`.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.

    Example:
        >>> get_price_statistics_by_ward(year=2024)  # doctest: +SKIP
    """
    df = _price_statistics("NIDHPSATWARD", ("WARD2014", "Ward"), ("ACCTYPE", "Accommodation type"), year, force_refresh)
    df = df.rename(
        columns={
            "WARD2014": "ward_code",
            "Ward": "ward",
            "Accommodation type": "accommodation_type",
            "ACCTYPE": "accommodation_type_code",
        }
    )
    columns = ["year", "ward_code", "ward", "accommodation_type", "accommodation_type_code", "is_total"]
    return df[[*columns, "verified_sales", *PRICE_COLUMNS]]
