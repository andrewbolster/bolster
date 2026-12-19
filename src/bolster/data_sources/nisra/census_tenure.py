"""Household tenure from the Census, including the private rented sector, by district (NI).

Counts of households by tenure from the NISRA PxStat census cubes. These are the only official,
machine-readable sub-regional figures on the *size* of the private rented sector in Northern Ireland that
this library found; they are counts of households, not rents. For private rents by area see
:mod:`bolster.data_sources.ons_private_rents` (ONS Broad Rental Market Areas).

- :func:`get_household_tenure_by_lgd` (``TS031``): households by tenure and Local Government District
  (LGD), Census 2011 and 2021, eight tenure categories.
- :func:`get_household_tenure_history` (``TS001``): Northern Ireland households by tenure, Census 1981 to
  2021, five categories.

The two cubes use different category boundaries (``TS031`` splits owner occupation, social renting and
private renting more finely than ``TS001``), so they are not interchangeable: ``TS001`` "Private rented"
is one category, while ``TS031`` private renting is "Rented from: Private landlord or letting agency"
alone, with "Rented from: Other" and "Lives rent free" separate.

Source:
    https://www.nisra.gov.uk/statistics/census

PxStat matrices used:
    TS031, TS001

Update Frequency: Decennial (Census)
Geography: 11 LGDs (TS031), Northern Ireland (TS001)
Reference Period: Census 2011 and 2021 (TS031); 1981 to 2021 (TS001)

Example:
    >>> from bolster.data_sources.nisra import census_tenure
    >>> census_tenure.PRIVATE_RENTED
    'Rented from: Private landlord or letting agency'
"""

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError
from bolster.data_sources.nisra.pxstat import read_dataset

#: The ``TS031`` tenure label for renting from a private landlord or letting agency.
PRIVATE_RENTED = "Rented from: Private landlord or letting agency"


def _require_year(df: pd.DataFrame, year: int | None, matrix: str) -> pd.DataFrame:
    """Keep one census year or raise listing the years the cube holds."""
    if year is None:
        return df
    available = sorted(df["year"].unique().tolist())
    if year not in available:
        raise NISRADataNotFoundError(f"{matrix} has no data for {year!r}; published: {available}")
    return df[df["year"] == year].reset_index(drop=True)


def get_household_tenure_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Households by tenure and district, Census 2011 and 2021 (``TS031``).

    Args:
        year: Keep one census year (``2011`` or ``2021``); another year raises
            :class:`NISRADataNotFoundError` listing the published years.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with ``year``, ``lgd_code``, ``lgd``, ``tenure_code``, ``tenure`` and ``households``
        (a count). There is no Northern Ireland total row; sum the districts.

    Raises:
        NISRADataNotFoundError: If ``year`` is not published.

    Example:
        >>> get_household_tenure_by_lgd(year=2021)  # doctest: +SKIP
    """
    raw = read_dataset("TS031", force_refresh=force_refresh)
    df = pd.DataFrame(
        {
            "year": raw["TLIST(A1)"].astype(int),
            "lgd_code": raw["LGD2014"],
            "lgd": raw["Local Government District"],
            "tenure_code": raw["HH_TENURE_AGG8"],
            "tenure": raw["Tenure"],
            "households": pd.to_numeric(raw["VALUE"], errors="coerce").astype("Int64"),
        }
    )
    df = _require_year(df, year, "TS031")
    return df.sort_values(["year", "lgd_code", "tenure_code"]).reset_index(drop=True)


def get_household_tenure_history(force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland households by tenure, Census 1981 to 2021 (``TS001``).

    Args:
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with ``year``, ``tenure_code``, ``tenure`` and ``households`` (a count).

    Example:
        >>> get_household_tenure_history()  # doctest: +SKIP
    """
    raw = read_dataset("TS001", force_refresh=force_refresh)
    df = pd.DataFrame(
        {
            "year": raw["TLIST(A1)"].astype(int),
            "tenure_code": raw["HH_TENURE_HIST"],
            "tenure": raw["Household Tenure"],
            "households": pd.to_numeric(raw["VALUE"], errors="coerce").astype("Int64"),
        }
    )
    return df.sort_values(["year", "tenure_code"]).reset_index(drop=True)
