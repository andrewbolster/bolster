"""NISRA Multiple Deprivation Measure (NIMDM 2017) Module.

Provides access to the Northern Ireland Multiple Deprivation Measure 2017,
which ranks all 890 Super Output Areas (SOAs) on overall deprivation and
seven domain ranks. Rank 1 is the most deprived SOA in each domain.

Domains:
    - Income
    - Employment
    - Health Deprivation and Disability
    - Education, Skills and Training
    - Access to Services
    - Living Environment
    - Crime and Disorder

Caveat:
    The health and employment domains are built partly from benefit and health
    data, so they are coupled with benefit uptake. Deprivation is a correlate
    of need, not an independent explanation of it. NIMDM is the 2017 edition.

Data Source:
    Publication page: https://www.nisra.gov.uk/publications/nimdm17-soa-level-results
    Direct file: https://www.nisra.gov.uk/files/nisra/publications/NIMDM17_SOAresults.xls

Update Frequency:
    Infrequent. NIMDM2017 is the current release; NIMDM2021 is pending
    Census 2021 data integration. The download URL is stable and has no
    year in the path, so it will need to be updated when NIMDM2021 publishes.

Example:
    >>> from bolster.data_sources.nisra import deprivation
    >>> df = deprivation.get_latest_data()
    >>> 'mdm_rank' in df.columns
    True
    >>> df['soa_code'].nunique()
    890
"""

import logging

import pandas as pd

from bolster.utils.excel import read_excel
from bolster.utils.geography import LGDS, UnknownLGDError, lgd_code, lgd_name

from ._base import NISRADataError, NISRAValidationError, download_file

logger = logging.getLogger(__name__)

NIMDM_SOA_URL = "https://www.nisra.gov.uk/files/nisra/publications/NIMDM17_SOAresults.xls"

_SHEET_NAME = "MDM"

_COLUMN_MAP = {
    "LGD2014NAME": "lgd",
    "2015 Default Urban/Rural ": "urban_rural",
    "SOA2001": "soa_code",
    "SOA2001_name": "soa_name",
    "Multiple Deprivation Measure Rank \n(where 1 is most deprived)": "mdm_rank",
    "Income Domain Rank \n(where 1 is most deprived)": "income_rank",
    "Employment Domain Rank (where 1 is most deprived)": "employment_rank",
    "Health Deprivation and Disability Domain Rank (where 1 is most deprived)": "health_disability_rank",
    "Education, Skills and Training Domain Rank (where 1 is most deprived)": "education_rank",
    "Access to Services Domain Rank (where 1 is most deprived)": "access_to_services_rank",
    "Living Environment Domain Rank (where 1 is most deprived)": "living_environment_rank",
    "Crime and Disorder Domain Rank (where 1 is most deprived)": "crime_disorder_rank",
}

_EXPECTED_SOA_COUNT = 890

_EXPECTED_LGDS = frozenset(d.name for d in LGDS)

_RANK_COLUMNS = [
    "mdm_rank",
    "income_rank",
    "employment_rank",
    "health_disability_rank",
    "education_rank",
    "access_to_services_rank",
    "living_environment_rank",
    "crime_disorder_rank",
]


def get_latest_data(force_refresh: bool = False) -> pd.DataFrame:
    """Get the latest NIMDM SOA-level deprivation ranks.

    Args:
        force_refresh: Force re-download even if cached.

    Returns:
        DataFrame with columns: lgd, urban_rural, soa_code, soa_name,
        mdm_rank, income_rank, employment_rank, health_disability_rank,
        education_rank, access_to_services_rank, living_environment_rank,
        crime_disorder_rank. Rank 1 is the most deprived SOA.

    Raises:
        NISRADataError: If the data file cannot be downloaded or parsed.

    Example:
        >>> df = get_latest_data()
        >>> 'mdm_rank' in df.columns
        True
    """
    path = download_file(NIMDM_SOA_URL, cache_ttl_hours=24 * 30, force_refresh=force_refresh)

    try:
        df = read_excel(path, sheet_name=_SHEET_NAME, engine="calamine")
    except Exception as e:  # pragma: no cover - requires a corrupt upstream file to exercise
        raise NISRADataError(f"Failed to parse NIMDM SOA results: {e}") from e

    df = df.rename(columns=_COLUMN_MAP)
    df = df[[c for c in _COLUMN_MAP.values() if c in df.columns]]

    for col in _RANK_COLUMNS:  # pragma: no branch - every rank column is always present in _COLUMN_MAP
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    return df.reset_index(drop=True)


def validate_data(df: pd.DataFrame) -> bool:
    """Validate the NIMDM DataFrame for internal consistency.

    Args:
        df: DataFrame as returned by :func:`get_latest_data`.

    Returns:
        True if all checks pass.

    Raises:
        NISRAValidationError: Describing the first failing check.

    Example:
        >>> import pandas as pd
        >>> ranks = list(range(1, 891))  # one row per NI Super Output Area
        >>> df = pd.DataFrame({
        ...     "soa_code": [f"95AA{i:04d}" for i in ranks],
        ...     "soa_name": [f"SOA_{i}" for i in ranks],
        ...     "lgd": ["Antrim and Newtownabbey"] * len(ranks),
        ...     "urban_rural": ["Rural"] * len(ranks),
        ...     **{col: ranks for col in _RANK_COLUMNS},
        ... })
        >>> validate_data(df)
        True
    """
    required = {"soa_code", "soa_name", "lgd", *_RANK_COLUMNS}
    missing = required - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing required columns: {missing}")

    if df.empty:
        raise NISRAValidationError("DataFrame is empty")

    n_soa = df["soa_code"].nunique()
    if n_soa < 800:
        raise NISRAValidationError(f"Expected ~890 SOAs, got {n_soa}")

    if df["soa_code"].duplicated().any():
        dupes = df.loc[df["soa_code"].duplicated(), "soa_code"].tolist()
        raise NISRAValidationError(f"Duplicate soa_code values found: {dupes[:5]}")

    n_rows = len(df)
    for col in _RANK_COLUMNS:
        ranks = df[col].dropna()
        if (ranks < 1).any() or (ranks > n_rows).any():
            raise NISRAValidationError(f"{col} has values outside the expected 1-{n_rows} range")
        if ranks.nunique() < n_rows * 0.95:
            raise NISRAValidationError(f"{col} should be (near-)unique ranks, got {ranks.nunique()} unique values")

    return True


def summarise_by_lgd(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Summarise NIMDM 2017 deprivation ranks by Local Government District.

    Rank 1 is the most deprived SOA, so the most-deprived 10% and 20% are the
    SOAs with ``mdm_rank`` <= 10% and 20% of the number of SOAs present
    (89 and 178 for the 890 NI SOAs; the cut-offs are derived from the data).

    The health and employment domains are built partly from benefit and health
    data, so they are coupled with benefit uptake. Treat deprivation as a
    correlate of need, not an independent explanation of it. NIMDM is the 2017
    edition.

    Args:
        df: SOA-level data as returned by :func:`get_latest_data`. Fetched if
            omitted.

    Returns:
        One row per district (11), sorted by district name, with columns:
        lgd, soa_count, n_most_deprived_10pct, share_most_deprived_10pct,
        n_most_deprived_20pct, share_most_deprived_20pct, mean_mdm_rank,
        median_mdm_rank and a ``mean_<domain>_rank`` column for each domain
        rank column. Shares are fractions of the district's SOAs (0-1).

    Raises:
        NISRAValidationError: If columns are missing, the data does not have
            890 unique SOAs, or a district name is missing or unexpected.

    Example:
        >>> import pandas as pd
        >>> ranks = list(range(1, 891))
        >>> lgds = sorted(_EXPECTED_LGDS)
        >>> df = pd.DataFrame({
        ...     "soa_code": [f"95AA{i:04d}" for i in ranks],
        ...     "lgd": [lgds[i % 11] for i in range(890)],
        ...     **{col: ranks for col in _RANK_COLUMNS},
        ... })
        >>> int(summarise_by_lgd(df)["soa_count"].sum())
        890
    """
    if df is None:
        df = get_latest_data()

    required = {"soa_code", "lgd", *_RANK_COLUMNS}
    missing = required - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing required columns: {sorted(missing)}")

    n_soa = len(df)
    if n_soa != _EXPECTED_SOA_COUNT or df["soa_code"].nunique() != _EXPECTED_SOA_COUNT:
        raise NISRAValidationError(
            f"Expected {_EXPECTED_SOA_COUNT} unique SOAs, got {n_soa} rows and {df['soa_code'].nunique()} unique codes"
        )

    if df["lgd"].isna().any():
        raise NISRAValidationError(f"{int(df['lgd'].isna().sum())} SOAs have no district name")
    canonical: dict[str, str] = {}
    for name in set(df["lgd"]):
        try:
            canonical[name] = lgd_name(lgd_code(name))
        except UnknownLGDError:
            continue
    found = set(canonical.values())
    unexpected = sorted(set(df["lgd"]) - canonical.keys())
    if unexpected or found != _EXPECTED_LGDS:
        raise NISRAValidationError(
            f"District names differ from the 11 expected: unexpected={unexpected}, "
            f"missing={sorted(_EXPECTED_LGDS - found)}"
        )
    if df["mdm_rank"].isna().any():
        raise NISRAValidationError("mdm_rank has missing values")

    cut_10 = n_soa // 10
    cut_20 = n_soa // 5
    work = df[["lgd", *_RANK_COLUMNS]].astype(dict.fromkeys(_RANK_COLUMNS, float))
    work["lgd"] = work["lgd"].map(canonical)
    work["_top10"] = work["mdm_rank"] <= cut_10
    work["_top20"] = work["mdm_rank"] <= cut_20
    grouped = work.groupby("lgd")
    out = pd.DataFrame(
        {
            "soa_count": grouped.size(),
            "n_most_deprived_10pct": grouped["_top10"].sum().astype(int),
            "n_most_deprived_20pct": grouped["_top20"].sum().astype(int),
            "mean_mdm_rank": grouped["mdm_rank"].mean(),
            "median_mdm_rank": grouped["mdm_rank"].median(),
        }
    )
    out["share_most_deprived_10pct"] = out["n_most_deprived_10pct"] / out["soa_count"]
    out["share_most_deprived_20pct"] = out["n_most_deprived_20pct"] / out["soa_count"]
    for c in _RANK_COLUMNS[1:]:
        out[f"mean_{c}"] = grouped[c].mean()
    cols = [
        "soa_count",
        "n_most_deprived_10pct",
        "share_most_deprived_10pct",
        "n_most_deprived_20pct",
        "share_most_deprived_20pct",
        "mean_mdm_rank",
        "median_mdm_rank",
        *[f"mean_{c}" for c in _RANK_COLUMNS[1:]],
    ]
    return out[cols].reset_index().sort_values("lgd").reset_index(drop=True)
