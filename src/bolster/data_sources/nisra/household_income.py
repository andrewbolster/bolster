"""Gross disposable household income (GDHI) per head: Northern Ireland against the UK nations.

Office for National Statistics (ONS) regional accounts, republished by NISRA on PxStat as
``GDHIPH``, "Gross disposable household income per head of population", 1997 to 2022.

What it is:
    GDHI "is the amount of money that individuals in the household sector can spend or save after
    income distribution measures" (the publisher's note): income from employment, self-employment,
    property and benefits, less taxes, social contributions and interest paid. Values are in
    pounds sterling (GBP) **per head of the whole resident population** (children and pensioners
    included), at **current prices** (not adjusted for inflation, so compare across years only with
    a deflator) and on the ONS **residence basis** (income of the people who live in an area,
    wherever they work). It is a national-accounts aggregate, not a survey estimate, so no
    confidence intervals are published.

What the cube does not hold:
    Only five geographies: the United Kingdom, England, Wales, Scotland and Northern Ireland.
    There are **no UK regions below nation level and no Northern Ireland sub-regions** (the NUTS3
    areas or districts that ONS also publishes are not in this cube), so it cannot be used as a
    district-level income denominator; the cube holds no district or sub-regional rows at all.
    ONS publishes the full regional series at
    https://www.ons.gov.uk/economy/regionalaccounts/grossdisposablehouseholdincome/bulletins/regionalgrossdisposablehouseholdincomegdhi/1997to2022
    (this module reads PxStat only). The latest published year is 2022, a data lag of about two
    years at the time of writing.

Original data source:
    https://www.ons.gov.uk/economy/regionalaccounts/grossdisposablehouseholdincome

PxStat matrices used:
    GDHIPH

Update Frequency: Annual
Geography: United Kingdom and its four nations (ONS reference codes 1 to 5 as published by PxStat)
Reference Period: calendar years, 1997 to 2022 (as at the last PxStat update, September 2024)

Example:
    >>> from bolster.data_sources.nisra import household_income
    >>> household_income.UK_NAME
    'United Kingdom'
"""

import logging

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra.pxstat import read_dataset

logger = logging.getLogger(__name__)

UK_NAME = "United Kingdom"
NI_NAME = "Northern Ireland"

_YEAR = "TLIST(A1)"


def get_gdhi_per_head(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Gross disposable household income per head, by UK nation (``GDHIPH``).

    See the module notes for the definition (current prices, residence basis) and for what the
    cube does not hold (no sub-national areas).

    Args:
        year: Keep one calendar year. A year the cube does not hold raises
            :class:`NISRADataNotFoundError` listing the published years.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``year``, ``region`` (``"United Kingdom"``, ``"England"``, ``"Wales"``,
        ``"Scotland"``, ``"Northern Ireland"``), ``region_code`` (the code as published, a string
        of 1 to 5), ``gdhi_per_head_gbp`` (current-price pounds sterling per head, nullable
        integer), ``is_total`` (the United Kingdom rows) and ``is_ni`` (the Northern Ireland rows).

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.
        NISRAValidationError: If the cube no longer holds the United Kingdom or Northern Ireland.

    Example:
        >>> get_gdhi_per_head(year=2022)  # doctest: +SKIP
    """
    raw = read_dataset("GDHIPH", force_refresh=force_refresh)
    df = pd.DataFrame(
        {
            "year": raw[_YEAR].astype("int64"),
            "region": raw["Region Label"].str.strip(),
            "region_code": raw["REGION"].astype(str),
            "gdhi_per_head_gbp": pd.to_numeric(raw["VALUE"], errors="coerce").round().astype("Int64"),
        }
    )
    missing = {UK_NAME, NI_NAME} - set(df["region"])
    if missing:
        raise NISRAValidationError(f"GDHIPH no longer holds {sorted(missing)}; has {sorted(df['region'].unique())}")
    if year is not None:
        available = sorted(df["year"].unique().tolist())
        if year not in available:
            raise NISRADataNotFoundError(f"GDHIPH has no data for {year!r}; published: {available}")
        df = df[df["year"] == year]
    df = df.assign(is_total=df["region"] == UK_NAME, is_ni=df["region"] == NI_NAME)
    return df.sort_values(["year", "region_code"]).reset_index(drop=True)
