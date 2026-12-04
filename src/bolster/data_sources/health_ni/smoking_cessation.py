"""Stop smoking service statistics for Northern Ireland (Department of Health), via NISRA PxStat.

The Department of Health and NISRA publish annual statistics on the people who
set a quit date with an HSC stop smoking service and the self-reported outcome
four weeks later. Five PxStat matrices are read:

``SMKCES03``
    Northern Ireland by financial year, 2011/12-2024/25: people setting a quit
    date, people who quit at the 4 week follow-up, and the outcome percentages.
``SMKCES0104``
    The latest year by sex and age band (counts and percentages).
``SMKCES10``
    Percentage quitting at 4 weeks by provider type (community clinic, GP
    practice, hospital, pharmacist, other), the two latest years.
``SMKCES13``
    Share of quit dates (adults aged 18 and over) by deprivation quintile, the
    two latest years.
``SMKCES23B``
    4 and 52 week outcomes by HSC Trust, 2023/24 only.

Update Frequency: Annual. PxStat lags the Department's Excel bulletin: the
matrices end at 2024/25 (2023/24 for the Trust matrix) while the bulletin for
2025/26 is already published. The bulletin is not read here, and the latest
year returned is whatever PxStat holds, stated in the ``financial_year``
column; no other year is substituted for a missing one.
Geographic Coverage: Northern Ireland and the five HSC Trusts.

Data Source:
    **Publication**: https://www.health-ni.gov.uk/publications/statistics-smoking-cessation-services-northern-ireland-202526

    **PxStat**: https://data.nisra.gov.uk/ (matrices listed above)

Notes:
    - A "4 week quitter" is a person who set a quit date and self-reports not
      smoking at the 4 week follow-up; people lost to follow-up count as not
      quitting in ``pct_quit_4w`` (it is quit_4w / quit_dates).
    - Geography is HSC Trust (``BHSCT``, ``NHSCT``, ``SEHSCT``, ``SHSCT``,
      ``WHSCT``) plus Northern Ireland (``N92000002``). There is no crosswalk
      from Trusts to Local Government Districts in this repository; do not join
      these frames to district data by name.
    - Years are financial years (April to March), not calendar years.
    - Join on the code columns (``trust_code``, ``provider_code``,
      ``quintile_code``, ``gender_code``, ``age_code``), never the labels:
      labels change letter case between re-publications.
    - Percentages in ``SMKCES03`` before 2023/24 are published rounded to whole numbers.

Example:
    >>> from bolster.data_sources.health_ni import smoking_cessation
    >>> df = smoking_cessation.get_national_series()  # doctest: +SKIP
    >>> {"financial_year", "quit_dates", "quit_4w"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset

from ._base import NISRADataNotFoundError, NISRAValidationError

logger = logging.getLogger(__name__)

#: Geography code of the Northern Ireland total row.
NI_CODE = "N92000002"

_MATRIX_CODES = {
    "national": "SMKCES03",
    "age_sex": "SMKCES0104",
    "provider": "SMKCES10",
    "quintile": "SMKCES13",
    "trust": "SMKCES23B",
}

_BASE_COLUMNS = {"STATISTIC", "TLIST(A1)", "VALUE"}


def _fetch(key: str, required: set[str]) -> pd.DataFrame:
    """Read a matrix, raising a clear error if it is missing, empty or restructured.

    Raises:
        NISRADataNotFoundError: If the matrix is unknown, unreachable or has no rows.
        NISRAValidationError: If an expected column is absent or a value is negative.
    """
    code = _MATRIX_CODES[key]
    try:
        raw = read_dataset(code)
    except PxStatError as exc:
        raise NISRADataNotFoundError(f"PxStat matrix {code} is not available: {exc}") from exc
    if raw.empty:
        raise NISRADataNotFoundError(f"PxStat matrix {code} returned no rows")
    missing = (required | _BASE_COLUMNS) - set(raw.columns)
    if missing:
        raise NISRAValidationError(f"PxStat matrix {code} is missing columns {sorted(missing)}")
    if (raw["VALUE"].dropna() < 0).any():
        raise NISRAValidationError(f"PxStat matrix {code} contains negative values")
    return raw


def _year_columns(raw: pd.DataFrame) -> pd.DataFrame:
    year = raw["TLIST(A1)"].astype(str)
    return pd.DataFrame({"financial_year": year, "year_start": year.str.slice(0, 4).astype(int)})


def _wide(raw: pd.DataFrame, key: str, dims: dict[str, str], stats: dict[str, str]) -> pd.DataFrame:
    """Pivot STATISTIC rows to columns.

    Args:
        raw: Matrix as read from PxStat.
        key: Matrix key, for error messages.
        dims: Source column -> output column for the identifying dimensions (codes and labels).
        stats: STATISTIC code -> output column.
    """
    code = _MATRIX_CODES[key]
    present = set(raw["STATISTIC"].astype(str))
    absent = set(stats) - present
    if absent:
        raise NISRAValidationError(f"PxStat matrix {code} is missing statistics {sorted(absent)}")
    frame = _year_columns(raw)
    for source, target in dims.items():
        frame[target] = raw[source].astype(str)
    frame["statistic"] = raw["STATISTIC"].astype(str)
    frame["value"] = raw["VALUE"].astype(float)
    frame = frame[frame["statistic"].isin(stats)]
    index = ["financial_year", "year_start", *dims.values()]
    if frame.duplicated(subset=[*index, "statistic"]).any():
        raise NISRAValidationError(f"PxStat matrix {code} has duplicate rows for {index}")
    wide = frame.pivot(index=index, columns="statistic", values="value").reset_index()
    wide.columns.name = None
    wide = wide.rename(columns=stats)
    wide = wide[[*index, *stats.values()]]
    return wide.sort_values(index).reset_index(drop=True)


def get_national_series() -> pd.DataFrame:
    """Northern Ireland quit dates and 4 week outcomes by financial year.

    Returns:
        DataFrame with ``financial_year`` (``"2024/25"``), ``year_start`` (``2024``), ``quit_dates`` (people
        setting a quit date), ``quit_4w`` (people who quit at 4 weeks), ``pct_quit_4w``,
        ``pct_not_quit_4w`` and ``pct_lost_to_follow_up`` (the last three are published percentages of
        ``quit_dates``; before 2023/24 they are whole numbers).

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("national", {"NI"})
    df = _wide(
        raw,
        "national",
        {"NI": "geography_code"},
        {
            "QUITDATE": "quit_dates",
            "QUIT4W": "quit_4w",
            "PER_QUIT4": "pct_quit_4w",
            "PER_NQUIT4": "pct_not_quit_4w",
            "PER_NKL": "pct_lost_to_follow_up",
        },
    ).drop(columns="geography_code")
    validate_data(df, key=["financial_year"], min_years=2)
    return df


def get_by_trust() -> pd.DataFrame:
    """4 week and 52 week outcomes by HSC Trust (2023/24 only).

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``trust_code`` (``BHSCT``..``WHSCT``, plus
        ``N92000002`` for Northern Ireland), ``trust`` (published short name, e.g. ``"Belfast"``),
        ``quit_dates``, ``quit_4w``, ``followed_up_52w``, ``quit_52w``, ``pct_quit_52w`` (of all quit dates),
        ``pct_4w_quitters_still_quit_52w`` and ``pct_quit_4w`` (``quit_4w / quit_dates``, computed).

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("trust", {"HSCT", "Health and Social Care Trust"})
    df = _wide(
        raw,
        "trust",
        {"HSCT": "trust_code", "Health and Social Care Trust": "trust"},
        {
            "QUITDATE": "quit_dates",
            "QUIT4W": "quit_4w",
            "FU52W": "followed_up_52w",
            "QUIT52W": "quit_52w",
            "PER_QUIT52W": "pct_quit_52w",
            "PER_4QUIT52": "pct_4w_quitters_still_quit_52w",
        },
    )
    df["pct_quit_4w"] = df["quit_4w"] / df["quit_dates"] * 100
    validate_data(df, key=["financial_year", "trust_code"], min_years=1)
    return df


def get_by_provider_type() -> pd.DataFrame:
    """Percentage quitting at 4 weeks by type of service provider (two latest years).

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``provider_code`` (``"1"``..``"5"`` or ``"TOTAL"``),
        ``provider_type`` (published label) and ``pct_quit_4w``.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("provider", {"PROV_TYPE", "Provider type"})
    df = _wide(
        raw,
        "provider",
        {"PROV_TYPE": "provider_code", "Provider type": "provider_type"},
        {"PER_QUIT4": "pct_quit_4w"},
    )
    validate_data(df, key=["financial_year", "provider_code"], min_years=1)
    return df


def get_by_deprivation() -> pd.DataFrame:
    """Share of quit dates among adults (18+) by deprivation quintile (two latest years).

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``quintile_code`` (``"1"`` most deprived ..
        ``"5"`` least deprived, ``"6"`` not known), ``quintile`` (published label) and
        ``pct_of_quit_dates_18plus``. This is each quintile's share of the people setting a quit date,
        not a rate per head of population.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("quintile", {"DEP_QUINTILE", "Deprivation quintile"})
    df = _wide(
        raw,
        "quintile",
        {"DEP_QUINTILE": "quintile_code", "Deprivation quintile": "quintile"},
        {"PER_QUITDATE_18+": "pct_of_quit_dates_18plus"},
    )
    validate_data(df, key=["financial_year", "quintile_code"], min_years=1)
    return df


def get_by_age_sex() -> pd.DataFrame:
    """Quit dates and 4 week outcomes by sex and age band (latest year only).

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``gender_code`` (``"1"`` males, ``"2"`` females,
        ``"ALL"``), ``gender``, ``age_code`` (``"1"``..``"5"`` or ``"ALL"``), ``age_band``, the counts
        ``quit_dates``, ``quit_4w``, ``not_quit_4w``, ``lost_to_follow_up`` and the published percentages
        ``pct_of_quit_dates``, ``pct_quit_4w``, ``pct_not_quit_4w``, ``pct_lost_to_follow_up``.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("age_sex", {"GENDER", "Gender Label", "AGE", "Age band"})
    df = _wide(
        raw,
        "age_sex",
        {"GENDER": "gender_code", "Gender Label": "gender", "AGE": "age_code", "Age band": "age_band"},
        {
            "QUITDATE": "quit_dates",
            "QUIT4W": "quit_4w",
            "NQUIT4": "not_quit_4w",
            "NKL": "lost_to_follow_up",
            "PER_QUITDATE": "pct_of_quit_dates",
            "PER_QUIT4": "pct_quit_4w",
            "PER_NQUIT4": "pct_not_quit_4w",
            "PER_NKL": "pct_lost_to_follow_up",
        },
    )
    validate_data(df, key=["financial_year", "gender_code", "age_code"], min_years=1)
    return df


def validate_data(df: pd.DataFrame, key: list[str] | None = None, min_years: int = 1) -> bool:
    """Validate a DataFrame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.
        min_years: Minimum number of distinct financial years required.

    Returns:
        True when the data is valid.

    Raises:
        NISRAValidationError: If the frame is empty, has too few years, duplicates a key, has negative
            counts or a percentage above 100.

    Example:
        >>> validate_data(pd.DataFrame({"year_start": [2023], "quit_dates": [10.0], "pct_quit_4w": [60.0]}))
        True
    """
    if df.empty:
        raise NISRAValidationError("Stop smoking service data is empty")
    if df["year_start"].nunique() < min_years:
        raise NISRAValidationError(f"Fewer than {min_years} distinct years in stop smoking service data")
    if key and df.duplicated(subset=key).any():
        raise NISRAValidationError(f"Duplicate rows for key {key}")
    for column in df.columns:
        if column.startswith(("quit_", "not_quit", "lost_", "followed_")) and (df[column].dropna() < 0).any():
            raise NISRAValidationError(f"Negative counts in column {column}")
        if column.startswith("pct_") and (df[column].dropna() > 100.0001).any():
            raise NISRAValidationError(f"Percentage above 100 in column {column}")
    return True
