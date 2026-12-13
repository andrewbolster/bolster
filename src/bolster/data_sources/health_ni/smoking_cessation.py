"""Stop smoking service statistics for Northern Ireland (Department of Health), via NISRA PxStat.

The Department of Health and NISRA publish annual statistics on the people who
set a quit date with an HSC stop smoking service and the self-reported outcome
four weeks later. Thirteen PxStat matrices are read:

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
``SMKCES23C``
    4 and 52 week outcomes by deprivation quintile, 2023/24 only.
``SMKCES05A``, ``SMKCES05B``
    The latest year by HSC Trust and sex, and by HSC Trust and age band.
``SMKCES06``
    People setting a quit date by month, 2017/18-2024/25.
``SMKCES14``, ``SMKCES15``
    Pregnant women: 4 week outcomes by HSC Trust (latest year) and share of
    quit dates by deprivation quintile (two latest years).
``SMKCES17``, ``SMKCES18``
    Quit dates and outcomes by average cigarettes smoked per weekday and per
    weekend day before the quit date (latest year).

Update Frequency: Annual. PxStat lags the Department's Excel bulletin: the
matrices end at 2024/25 (2023/24 for the 52 week matrices) while the bulletin for
2025/26 is already published. The latest year of a PxStat accessor is whatever PxStat
holds, stated in the ``financial_year`` column; no other year is substituted for a
missing one.

**The Excel bulletin** (``Data from Smoking Cessation Database 2025/26``) is read separately, by the
``get_bulletin_*`` accessors, for three tables located by title rather than sheet name: the national
series 2011/12-2025/26 (Table 3), the 2025/26 outcomes by HSC Trust (Table 8) and the 52 week outcomes
for 2024/25 by Trust and by deprivation quintile (Tables 22b and 22c, which are stacked on one sheet).
Their frames carry a ``source`` column (``"bulletin_2025_26"``) and are never spliced onto the PxStat
series; :func:`compare_national_series` lists where the two agree. The other bulletin tables are not read.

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
    - The sources do not all agree. For 2023/24 the 52 week matrices (``SMKCES23B``, ``SMKCES23C``) give
      9,395 quit dates and 5,664 quitters at 4 weeks against 9,196 and 5,553 in the national series
      (``SMKCES03``, ``SMKCES06``). For 2024/25 the sex split by Trust (``SMKCES05A``) sums to 9,575
      against 9,587 in the age split (``SMKCES05B``) and the national series. Each accessor returns its
      own matrix as published.
    - ``gender_code`` is ``"1"`` for females and ``"2"`` for males in every matrix that has it.
    - Percentages in ``SMKCES03`` before 2023/24 are published rounded to whole numbers; so are the
      percentages of the bulletin's Table 3 before 2023/24.
    - The workbook does not label 2025/26 as provisional. Its metadata says the statistics reflect a download from
      the live system taken in August 2026 and that the 52 week follow-up figures (Tables 22a-c) come from that
      live system and "may include a number of clients that were not included in the official smoking cessation
      statistics": 2024/25 shows 9,946 quit dates in Table 22b against 9,587 in Table 3 and in PxStat.
    - Bulletin cells the publisher withholds (``-``, ``<0.1``) are read as NaN, never zero.

Example:
    >>> from bolster.data_sources.health_ni import smoking_cessation
    >>> df = smoking_cessation.get_national_series()  # doctest: +SKIP
    >>> {"financial_year", "quit_dates", "quit_4w"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import parse_count, parse_sheet, read_table_by_title, sheet_titles
from bolster.utils.text import clean_label, parse_financial_year
from bolster.utils.web import scrape_file_links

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
    "quintile_52w": "SMKCES23C",
    "trust_sex": "SMKCES05A",
    "trust_age": "SMKCES05B",
    "month": "SMKCES06",
    "maternity_trust": "SMKCES14",
    "maternity_quintile": "SMKCES15",
    "weekday": "SMKCES17",
    "weekend": "SMKCES18",
}

_CONSUMPTION_COLUMNS = {
    "weekday": ("AVCIGWD", "Average cigarettes smoked per weekday"),
    "weekend": ("AVCIGWE", "Average cigarettes smoked per weekend"),
}

_BASE_COLUMNS = {"STATISTIC", "TLIST(A1)", "VALUE"}


def _fetch(key: str, required: set[str], force_refresh: bool = False) -> pd.DataFrame:
    """Read a matrix, raising a clear error if it is missing, empty or restructured.

    Raises:
        NISRADataNotFoundError: If the matrix is unknown, unreachable or has no rows.
        NISRAValidationError: If an expected column is absent or a value is negative.
    """
    code = _MATRIX_CODES[key]
    try:
        raw = read_dataset(code, force_refresh=force_refresh)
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


def get_national_series(force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland quit dates and 4 week outcomes by financial year.

    The ``quit_dates`` totals here are the official statistics and differ from the same year's total in the 52
    week deprivation tables (:func:`get_52w_by_deprivation`, :func:`get_bulletin_52w_by_deprivation`), for example
    9,196 here against 9,395 for 2023/24. The PxStat note on the 52 week matrix is: "Please note that these figures
    are extracted from a live web-based computer system and may include a number of clients that were not included
    in the official smoking cessation statistics. For this reason, figures presented here may differ from those in
    earlier tables and those previously published."
    The workbook's national-series table (Table 3) says nothing about the difference, and no cohort definition
    beyond that note is published.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year`` (``"2024/25"``), ``year_start`` (``2024``), ``quit_dates`` (people
        setting a quit date), ``quit_4w`` (people who quit at 4 weeks), ``pct_quit_4w``,
        ``pct_not_quit_4w`` and ``pct_lost_to_follow_up`` (the last three are published percentages of
        ``quit_dates``; before 2023/24 they are whole numbers).

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("national", {"NI"}, force_refresh=force_refresh)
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


def get_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """4 week and 52 week outcomes by HSC Trust (2023/24 only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``trust_code`` (``BHSCT``..``WHSCT``, plus
        ``N92000002`` for Northern Ireland), ``trust`` (published short name, e.g. ``"Belfast"``),
        ``quit_dates``, ``quit_4w``, ``followed_up_52w``, ``quit_52w``, ``pct_quit_52w`` (of all quit dates),
        ``pct_4w_quitters_still_quit_52w`` and ``pct_quit_4w`` (``quit_4w / quit_dates``, computed).

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("trust", {"HSCT", "Health and Social Care Trust"}, force_refresh=force_refresh)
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


def get_by_provider_type(force_refresh: bool = False) -> pd.DataFrame:
    """Percentage quitting at 4 weeks by type of service provider (two latest years).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``provider_code`` (``"1"``..``"5"`` or ``"TOTAL"``),
        ``provider_type`` (published label) and ``pct_quit_4w``.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("provider", {"PROV_TYPE", "Provider type"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "provider",
        {"PROV_TYPE": "provider_code", "Provider type": "provider_type"},
        {"PER_QUIT4": "pct_quit_4w"},
    )
    validate_data(df, key=["financial_year", "provider_code"], min_years=1)
    return df


def get_by_deprivation(force_refresh: bool = False) -> pd.DataFrame:
    """Share of quit dates among adults (18+) by deprivation quintile (two latest years).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``quintile_code`` (``"1"`` most deprived ..
        ``"5"`` least deprived, ``"6"`` not known), ``quintile`` (published label) and
        ``pct_of_quit_dates_18plus``. This is each quintile's share of the people setting a quit date,
        not a rate per head of population.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("quintile", {"DEP_QUINTILE", "Deprivation quintile"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "quintile",
        {"DEP_QUINTILE": "quintile_code", "Deprivation quintile": "quintile"},
        {"PER_QUITDATE_18+": "pct_of_quit_dates_18plus"},
    )
    validate_data(df, key=["financial_year", "quintile_code"], min_years=1)
    return df


def get_by_age_sex(force_refresh: bool = False) -> pd.DataFrame:
    """Quit dates and 4 week outcomes by sex and age band (latest year only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``gender_code`` (``"1"`` females, ``"2"`` males,
        ``"ALL"``), ``gender``, ``age_code`` (``"1"``..``"5"`` or ``"ALL"``), ``age_band``, the counts
        ``quit_dates``, ``quit_4w``, ``not_quit_4w``, ``lost_to_follow_up`` and the published percentages
        ``pct_of_quit_dates``, ``pct_quit_4w``, ``pct_not_quit_4w``, ``pct_lost_to_follow_up``.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("age_sex", {"GENDER", "Gender Label", "AGE", "Age band"}, force_refresh=force_refresh)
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


def get_by_trust_and_sex(force_refresh: bool = False) -> pd.DataFrame:
    """People setting a quit date by HSC Trust and sex (latest year only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``trust_code``, ``trust``, ``gender_code``
        (``"1"`` females, ``"2"`` males), ``gender``, ``quit_dates`` and ``pct_of_quit_dates`` (the share of
        the Trust's quit dates). There is no all-persons row: the two sexes sum to slightly less than the
        age-band total of :func:`get_by_trust_and_age`.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch(
        "trust_sex", {"HSCT", "Health and Social Care Trust", "GENDER", "Gender Label"}, force_refresh=force_refresh
    )
    df = _wide(
        raw,
        "trust_sex",
        {
            "HSCT": "trust_code",
            "Health and Social Care Trust": "trust",
            "GENDER": "gender_code",
            "Gender Label": "gender",
        },
        {"QUITDATE": "quit_dates", "PER_QUITDATE": "pct_of_quit_dates"},
    )
    validate_data(df, key=["financial_year", "trust_code", "gender_code"], min_years=1)
    return df


def get_by_trust_and_age(force_refresh: bool = False) -> pd.DataFrame:
    """People setting a quit date by HSC Trust and age band (latest year only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``trust_code``, ``trust``, ``age_code`` (``"1"``..``"5"``),
        ``age_band``, ``quit_dates`` and ``pct_of_quit_dates`` (the share of the Trust's quit dates). There is no
        all-ages row.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("trust_age", {"HSCT", "Health and Social Care Trust", "AGE", "Age band"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "trust_age",
        {"HSCT": "trust_code", "Health and Social Care Trust": "trust", "AGE": "age_code", "Age band": "age_band"},
        {"QUITDATE": "quit_dates", "PER_QUITDATE": "pct_of_quit_dates"},
    )
    validate_data(df, key=["financial_year", "trust_code", "age_code"], min_years=1)
    return df


def get_by_month(force_refresh: bool = False) -> pd.DataFrame:
    """People setting a quit date by month of the financial year, 2017/18 onwards.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``month_code`` (``"1"`` April .. ``"12"`` March, or
        ``"TOTAL"``), ``month_label`` (published month name) and ``quit_dates``, ordered by year then month with
        the total last.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("month", {"QDMONTH", "Quit date month"}, force_refresh=force_refresh)
    df = _wide(raw, "month", {"QDMONTH": "month_code", "Quit date month": "month_label"}, {"QUITDATE": "quit_dates"})
    order = pd.to_numeric(df["month_code"], errors="coerce").fillna(13)
    df = df.assign(_order=order).sort_values(["year_start", "_order"]).drop(columns="_order").reset_index(drop=True)
    validate_data(df, key=["financial_year", "month_code"], min_years=2)
    return df


def get_maternity_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """Pregnant women setting a quit date and their 4 week outcome by HSC Trust (latest year only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``trust_code``, ``trust``, ``quit_dates``, ``quit_4w``,
        ``not_quit_4w``, ``lost_to_follow_up`` and the published percentages ``pct_quit_4w``, ``pct_not_quit_4w``
        and ``pct_lost_to_follow_up`` (of the Trust's pregnant women setting a quit date). Counts are small
        (tens) in some Trusts.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("maternity_trust", {"HSCT", "Health and Social Care Trust"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "maternity_trust",
        {"HSCT": "trust_code", "Health and Social Care Trust": "trust"},
        {
            "QUITDATE_PREG": "quit_dates",
            "QUIT4W_PREG": "quit_4w",
            "NQUIT4_PREG": "not_quit_4w",
            "NKL_PREG": "lost_to_follow_up",
            "PER_QUIT4_PREG": "pct_quit_4w",
            "PER_NQUIT4_PREG": "pct_not_quit_4w",
            "PER_NKL_PREG": "pct_lost_to_follow_up",
        },
    )
    validate_data(df, key=["financial_year", "trust_code"], min_years=1)
    return df


def get_maternity_by_deprivation(force_refresh: bool = False) -> pd.DataFrame:
    """Share of pregnant women setting a quit date by deprivation quintile (two latest years).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``quintile_code`` (``"1"`` most deprived .. ``"5"``
        least deprived, ``"6"`` not known), ``quintile`` and ``pct_of_quit_dates``. It is each quintile's share
        of pregnant women setting a quit date, not a rate per head of population, and is not restricted to
        adults as :func:`get_by_deprivation` is.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("maternity_quintile", {"DEP_QUINTILE", "Deprivation quintile"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "maternity_quintile",
        {"DEP_QUINTILE": "quintile_code", "Deprivation quintile": "quintile"},
        {"PER_QUITDATE_PREG": "pct_of_quit_dates"},
    )
    validate_data(df, key=["financial_year", "quintile_code"], min_years=1)
    return df


def get_by_cigarettes_smoked(day_type: str = "weekday", force_refresh: bool = False) -> pd.DataFrame:
    """Quit dates and 4 week outcomes by average cigarettes smoked before the quit date (latest year only).

    Args:
        day_type: ``"weekday"`` (average per weekday) or ``"weekend"`` (average per weekend day).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``band_code`` (``"1"`` under 10 .. ``"6"`` 40 or more,
        ``"7"`` unknown), ``cigarettes_band`` (published label), ``quit_dates``, ``pct_of_quit_dates`` and the
        published outcome percentages of that band's quit dates ``pct_quit_4w``, ``pct_not_quit_4w`` and
        ``pct_lost_to_follow_up``. Consumption is self-reported at registration.

    Raises:
        ValueError: If ``day_type`` is not ``"weekday"`` or ``"weekend"``.
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    if day_type not in _CONSUMPTION_COLUMNS:
        raise ValueError(f"day_type must be one of {sorted(_CONSUMPTION_COLUMNS)}, got {day_type!r}")
    code_col, label_col = _CONSUMPTION_COLUMNS[day_type]
    raw = _fetch(day_type, {code_col, label_col}, force_refresh=force_refresh)
    df = _wide(
        raw,
        day_type,
        {code_col: "band_code", label_col: "cigarettes_band"},
        {
            "QUITDATE": "quit_dates",
            "PER_QUITDATE": "pct_of_quit_dates",
            "PER_QUIT": "pct_quit_4w",
            "PER_NQUIT": "pct_not_quit_4w",
            "PER_NKL": "pct_lost_to_follow_up",
        },
    )
    validate_data(df, key=["financial_year", "band_code"], min_years=1)
    return df


def get_52w_by_deprivation(force_refresh: bool = False) -> pd.DataFrame:
    """4 week and 52 week outcomes by deprivation quintile (2023/24 only).

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``quintile_code`` (``"1"`` most deprived .. ``"5"`` least
        deprived, ``"ALL"`` for the total, which also counts people with no recorded quintile), ``quintile``,
        ``quit_dates``, ``quit_4w``, ``followed_up_52w``, ``quit_52w``, ``pct_quit_52w`` (of all quit dates),
        ``pct_4w_quitters_still_quit_52w``, ``pct_4w_quitters_resumed_52w``, ``pct_4w_quitters_lost_52w`` and
        ``pct_quit_4w`` (``quit_4w / quit_dates``, computed). The ``"ALL"`` row equals the Northern Ireland row of
        :func:`get_by_trust`, not the national series.

    The ``"ALL"`` ``quit_dates`` (9,395 for 2023/24) is not the national series figure (9,196 in
    :func:`get_national_series`). The matrix's own note says: "Please note that these figures are extracted from a
    live web-based computer system and may include a number of clients that were not included in the official
    smoking cessation statistics. For this reason, figures presented here may differ from those in earlier tables
    and those previously published." It does not say how many clients differ or which they are.

    Raises:
        NISRADataNotFoundError: If the matrix is missing or empty.
        NISRAValidationError: If the matrix structure or values are not as expected.
    """
    raw = _fetch("quintile_52w", {"DEP_QUINTILE", "Deprivation quintile"}, force_refresh=force_refresh)
    df = _wide(
        raw,
        "quintile_52w",
        {"DEP_QUINTILE": "quintile_code", "Deprivation quintile": "quintile"},
        {
            "QUITDATE": "quit_dates",
            "QUIT4W": "quit_4w",
            "FU52W": "followed_up_52w",
            "QUIT52W": "quit_52w",
            "PER_QUIT52W": "pct_quit_52w",
            "PER_4QUIT52": "pct_4w_quitters_still_quit_52w",
            "PER_4NQUIT52": "pct_4w_quitters_resumed_52w",
            "PER_4NKL52": "pct_4w_quitters_lost_52w",
        },
    )
    df["pct_quit_4w"] = df["quit_4w"] / df["quit_dates"] * 100
    validate_data(df, key=["financial_year", "quintile_code"], min_years=1)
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


# ---------------------------------------------------------------------------
# Excel bulletin: the 2025/26 edition, read separately from the PxStat matrices
# ---------------------------------------------------------------------------

#: Financial year of the bulletin edition read here.
BULLETIN_EDITION = "2025/26"
#: Value of the ``source`` column of every bulletin frame.
BULLETIN_SOURCE = "bulletin_2025_26"

_EDITION_PAGE = (
    "https://www.health-ni.gov.uk/publications/statistics-smoking-cessation-services-northern-ireland-202526"
)
_FILE_PATTERN = re.compile(r"data-smoking-cessation-database-(\d{2})-(\d{2})\.xlsx$", re.IGNORECASE)

# Annual publication -- re-check monthly for a new edition.
_CACHE_TTL_HOURS = 24 * 30
_downloader = CachedDownloader("dh_stop_service_bulletin", timeout=60)
download_file = bind_download_file(_downloader, NISRADataNotFoundError, _CACHE_TTL_HOURS)

_TITLE_PREFIX_RE = re.compile(r"^Table\s+\S+?:\s*", re.IGNORECASE)
_TITLE_RANGE_RE = re.compile(r"\s*\(\s*\d{4}/\d{2}\s*(?:[-–]\s*\d{4}/\d{2}\s*)?\)\s*$")
_TITLE_YEAR_RE = re.compile(r"\(?\s*(\d{4}/\d{2})\s*\)?$")
_YEAR_RE = re.compile(r"^\d{4}/\d{2}$")
_CI_RE = re.compile(r"^(\d+(?:\.\d+)?)\s+to\s+(\d+(?:\.\d+)?)$")

#: The publisher's markers for a withheld or below-threshold cell: read as NaN, never zero.
_SUPPRESSED = {"-", "–", "<0.1"}

# Table titles without the "Table N:" prefix, trailing period and year range, lower case.
_NATIONAL_TITLE = "comparison of key statistics"
_TRUST_TITLE_PREFIX = (
    "outcome at 4 weeks of people setting a quit date (based on self-report) by health & social care trust"
)
_FOLLOW_UP_SHEET_TITLE = "quit success at 4 and 52 week follow ups"
_FOLLOW_UP_TRUST_TITLE = "quit success at 4 and 52 week follow ups by trust"
_FOLLOW_UP_QUINTILE_TITLE = "quit success at 4 and 52 week follow ups by deprivation quintile"

#: Trust code by lower-case published name; the totals are the Northern Ireland row.
_TRUST_CODES = {
    "belfast": "BHSCT",
    "northern": "NHSCT",
    "south eastern": "SEHSCT",
    "southern": "SHSCT",
    "western": "WHSCT",
    "northern ireland": NI_CODE,
    "total, all health & social care trusts": NI_CODE,
}
_TRUST_NAMES = {
    "BHSCT": "Belfast",
    "NHSCT": "Northern",
    "SEHSCT": "South Eastern",
    "SHSCT": "Southern",
    "WHSCT": "Western",
    NI_CODE: "Northern Ireland",
}
#: Deprivation quintile code by lower-case published label (``"ALL"`` is the all-clients row).
_QUINTILE_CODES = {
    "most deprived": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "least deprived": "5",
    "northern ireland": "ALL",
}

# (substring of the lower-case published label, output column), tested in order.
_NATIONAL_ROWS = [
    ("number setting a quit date", "quit_dates"),
    ("number quit at 4 week", "quit_4w"),
    ("% quit at 4 week", "pct_quit_4w"),
    ("% not quit at 4 week", "pct_not_quit_4w"),
    ("% not known", "pct_lost_to_follow_up"),
]
_TRUST_HEADERS = [
    ("number of people setting a quit date", "quit_dates"),
    ("% who had successfully quit", "pct_quit_4w"),
    ("% who had not quit", "pct_not_quit_4w"),
    ("% not known", "pct_lost_to_follow_up"),
    ("confidence intervals", "prevalence_ci"),
    ("prevalence", "pct_prevalence"),
]
_FOLLOW_UP_HEADERS = [
    ("number that set an initial quit date", "quit_dates"),
    ("still not smoking at 52 weeks", "pct_4w_quitters_still_quit_52w"),
    ("resumed smoking at 52 weeks", "pct_4w_quitters_resumed_52w"),
    ("subsequently lost to follow up", "pct_4w_quitters_lost_52w"),
    ("successfully quit at 4 weeks", "quit_4w"),
    ("followed up at 52 weeks", "followed_up_52w"),
    ("successfully quit at 52 weeks", "quit_52w"),
    ("% quit at 52 weeks of those who set", "pct_quit_52w"),
]
_FOLLOW_UP_COLUMNS = [
    "quit_dates",
    "quit_4w",
    "followed_up_52w",
    "quit_52w",
    "pct_quit_52w",
    "pct_4w_quitters_still_quit_52w",
    "pct_4w_quitters_resumed_52w",
    "pct_4w_quitters_lost_52w",
]


def get_bulletin_url(force_refresh: bool = False) -> str:
    """Find the 2025/26 bulletin workbook on the publication page.

    The workbook sits under a dated folder of the publisher's file store, so its link is read from the page, never
    constructed.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the workbook.

    Raises:
        NISRADataNotFoundError: If the page cannot be read or does not link exactly one workbook for the edition.
    """
    try:
        links = scrape_file_links(_EDITION_PAGE, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as exc:
        raise NISRADataNotFoundError(f"Could not read the {BULLETIN_EDITION} publication page: {exc}") from exc
    urls = set()
    for link in links:
        match = _FILE_PATTERN.search(link["url"])
        if match and f"20{match[1]}/{match[2]}" == BULLETIN_EDITION:
            urls.add(link["url"])
    if not urls:
        raise NISRADataNotFoundError(f"No {BULLETIN_EDITION} database workbook is linked from {_EDITION_PAGE}")
    if len(urls) > 1:
        raise NISRADataNotFoundError(f"Several {BULLETIN_EDITION} database workbooks are linked: {sorted(urls)}")
    return urls.pop()


def _open(force_refresh: bool) -> pd.ExcelFile:
    return load_workbook(get_bulletin_url(force_refresh=force_refresh), download_file, force_refresh=force_refresh)


def _normalise_title(title: object) -> str:
    """A table title without its ``Table N:`` prefix, trailing period and parenthesised year(s), lower case."""
    text = _TITLE_PREFIX_RE.sub("", clean_label(title)).rstrip(". ")
    return _TITLE_RANGE_RE.sub("", text).lower()


def _sheet_titles(workbook: pd.ExcelFile) -> dict[str, str]:
    """Sheet name to table title as published, for every sheet whose first cell is a ``Table N:`` title."""
    return sheet_titles(workbook, title_re=_TITLE_PREFIX_RE)


def list_bulletin_tables(force_refresh: bool = False) -> pd.DataFrame:
    """Every table sheet in the 2025/26 bulletin workbook.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``sheet`` and ``title`` (the first table title on the sheet, as published). A sheet can
        stack several tables (``Table 22a,b,c``); only its first title is listed.

    Raises:
        NISRADataNotFoundError: If the workbook cannot be found or has no table sheets.
    """
    titles = _sheet_titles(_open(force_refresh))
    if not titles:
        raise NISRADataNotFoundError("The bulletin workbook has no table sheets")
    return pd.DataFrame({"sheet": list(titles), "title": list(titles.values())})


def _read_table(workbook: pd.ExcelFile, title: str) -> tuple[pd.DataFrame, str]:
    """Raw cells and published title of the one sheet whose first table title is ``title``.

    Raises:
        NISRADataNotFoundError: If no sheet, or more than one sheet, has that title.
    """
    found, sheet = read_table_by_title(
        workbook,
        title,
        title_re=_TITLE_PREFIX_RE,
        normalise=_normalise_title,
        error_cls=NISRADataNotFoundError,
        workbook_name="bulletin",
    )
    return sheet, found


def _number(value: object, where: str) -> float:
    """A published number; the publisher's withheld markers and blank cells become NaN, never zero.

    Raises:
        NISRAValidationError: If the cell is neither a number nor a withheld marker, or is negative.
    """
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=NISRAValidationError)


def _label(value: object) -> str:
    """A row label; a whole number read from a numeric cell (``2``) becomes ``"2"``."""
    if isinstance(value, (int, float)) and not pd.isna(value) and float(value).is_integer():
        return str(int(value))
    return clean_label(value)


def _match_columns(header: pd.Series, rules: list[tuple[str, str]], where: str) -> dict[str, int]:
    """Output column to sheet column for a header row; every rule must match exactly one header cell.

    Raises:
        NISRAValidationError: If a header cell matches no rule, or an expected header is missing or repeated.
    """
    found: dict[str, int] = {}
    for col in range(1, len(header)):
        text = clean_label(header.iloc[col]).lower()
        if not text:
            continue
        target = next((name for needle, name in rules if needle in text), None)
        if target is None:
            raise NISRAValidationError(f"Unexpected column {text!r} in {where}")
        if target in found:
            raise NISRAValidationError(f"Column for {target!r} appears twice in {where}")
        found[target] = col
    missing = {name for _, name in rules} - set(found)
    if missing:
        raise NISRAValidationError(f"{where} is missing columns {sorted(missing)}")
    return found


def _is_notes(label: str) -> bool:
    return label.lower().startswith(("notes", "source:"))


def _require_codes(df: pd.DataFrame, column: str, expected: set[str], where: str) -> None:
    found = set(df[column]) if not df.empty else set()
    if found != expected:
        raise NISRAValidationError(f"{where} does not cover {sorted(expected)}: found {sorted(found)}")


def _title_year(title: str, where: str) -> str:
    """The financial year a table title ends with (``... 2025/26`` or ``(2024/25)``)."""
    match = _TITLE_YEAR_RE.search(title.rstrip(". "))
    if not match:
        raise NISRAValidationError(f"No financial year at the end of the title of {where}: {title!r}")
    try:
        return parse_financial_year(match[1])[0]
    except ValueError as exc:
        raise NISRAValidationError(f"Invalid financial year in the title of {where}: {title!r}") from exc


def _national_table(sheet: pd.DataFrame) -> pd.DataFrame:
    where = "bulletin Table 3"
    header = next((i for i in range(len(sheet)) if clean_label(sheet.iat[i, 0]) == "Key statistics"), None)
    if header is None:
        raise NISRAValidationError(f"Could not find the 'Key statistics' header row in {where}")
    years: dict[int, str] = {}
    for col in range(1, sheet.shape[1]):
        label = clean_label(sheet.iat[header, col])
        if not _YEAR_RE.match(label):
            break
        years[col] = label
    starts = [int(label[:4]) for label in years.values()]
    if not years or starts != list(range(starts[0], starts[0] + len(starts))):
        raise NISRAValidationError(f"Financial years are missing or not consecutive in {where}: {list(years.values())}")
    if list(years.values())[-1] != BULLETIN_EDITION:
        raise NISRAValidationError(f"{where} does not end at {BULLETIN_EDITION}: {list(years.values())[-1]}")
    values: dict[str, list[float]] = {}
    for index in range(header + 1, len(sheet)):
        label = clean_label(sheet.iat[index, 0])
        if _is_notes(label):
            break
        if not label:
            continue
        target = next((name for needle, name in _NATIONAL_ROWS if label.lower().startswith(needle)), None)
        if target is None:
            raise NISRAValidationError(f"Unexpected row {label!r} in {where}")
        if target in values:
            raise NISRAValidationError(f"Row for {target!r} appears twice in {where}")
        values[target] = [_number(sheet.iat[index, col], f"{where}, {label} {year}") for col, year in years.items()]
    missing = {name for _, name in _NATIONAL_ROWS} - set(values)
    if missing:
        raise NISRAValidationError(f"{where} is missing rows {sorted(missing)}")
    df = pd.DataFrame({"financial_year": list(years.values()), "year_start": starts, **values})
    df["source"] = BULLETIN_SOURCE
    validate_data(df, key=["financial_year"], min_years=2)
    return df


def get_bulletin_national_series(force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland quit dates and 4 week outcomes by financial year, 2011/12-2025/26, from the bulletin (Table 3).

    This is a separate source from :func:`get_national_series` and is not spliced onto it; see
    :func:`compare_national_series`. The workbook does not label 2025/26 as provisional.

    These ``quit_dates`` are the official statistics. They differ from the same year's ``"ALL"`` total in the 52
    week deprivation tables (:func:`get_bulletin_52w_by_deprivation`): 9,587 here against 9,946 for 2024/25. The
    workbook's note on the 52 week tables is quoted there; the national-series table (Table 3) says nothing about
    the difference.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``quit_dates``, ``quit_4w``, ``pct_quit_4w``,
        ``pct_not_quit_4w``, ``pct_lost_to_follow_up`` (percentages of ``quit_dates``, published as whole numbers
        before 2023/24) and ``source`` (``"bulletin_2025_26"``).

    Raises:
        NISRADataNotFoundError: If the workbook or the table cannot be found.
        NISRAValidationError: If the table is not as expected, or does not end at 2025/26.
    """
    sheet, _ = _read_table(_open(force_refresh), _NATIONAL_TITLE)
    return _national_table(sheet)


def _ci_bounds(value: object, where: str) -> tuple[float, float]:
    """Lower and upper bound of a ``"11.2 to 13.5"`` interval; a withheld marker or blank cell is NaN."""
    if isinstance(value, str):
        if match := _CI_RE.match(value.strip()):
            return float(match[1]), float(match[2])
        if value.strip() not in _SUPPRESSED:
            raise NISRAValidationError(f"Unexpected confidence interval {value!r} in {where}")
    elif not pd.isna(value):
        raise NISRAValidationError(f"Unexpected confidence interval {value!r} in {where}")
    return float("nan"), float("nan")


def _trust_table(sheet: pd.DataFrame, title: str) -> pd.DataFrame:
    where = "bulletin Table 8"
    year = _title_year(title, where)
    if year != BULLETIN_EDITION:
        raise NISRAValidationError(f"{where} is for {year}, not {BULLETIN_EDITION}")
    header = next(
        (i for i in range(len(sheet)) if clean_label(sheet.iat[i, 1]).lower().startswith("number of people")), None
    )
    if header is None:
        raise NISRAValidationError(f"Could not find the header row in {where}")
    columns = _match_columns(sheet.iloc[header], _TRUST_HEADERS, where)
    survey_year = re.search(r"\d{4}/\d{2}", clean_label(sheet.iat[header, columns["pct_prevalence"]]))
    if survey_year is None:
        raise NISRAValidationError(f"The prevalence column of {where} does not name its survey year")
    numeric = {name: col for name, col in columns.items() if name != "prevalence_ci"}
    records = []
    for index in range(header + 1, len(sheet)):
        label = clean_label(sheet.iat[index, 0])
        if _is_notes(label):
            break
        if not label:
            continue
        code = _TRUST_CODES.get(label.lower())
        if code is None:
            raise NISRAValidationError(f"Unrecognised HSC Trust {label!r} in {where}")
        low, high = _ci_bounds(sheet.iat[index, columns["prevalence_ci"]], f"{where}, {label}")
        records.append(
            {
                "financial_year": year,
                "year_start": int(year[:4]),
                "trust_code": code,
                "trust": _TRUST_NAMES[code],
                **{name: _number(sheet.iat[index, col], f"{where}, {label}") for name, col in numeric.items()},
                "pct_prevalence_ci_low": low,
                "pct_prevalence_ci_high": high,
                "prevalence_year": survey_year[0],
                "source": BULLETIN_SOURCE,
            }
        )
    df = pd.DataFrame(records)
    _require_codes(df, "trust_code", set(_TRUST_NAMES), where)
    validate_data(df, key=["financial_year", "trust_code"], min_years=1)
    return df.sort_values("trust_code").reset_index(drop=True)


def get_bulletin_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """4 week outcomes of people setting a quit date in 2025/26 by HSC Trust, from the bulletin (Table 8).

    Trust is the location of the service provider. The table also carries adult cigarette smoking prevalence by
    Trust from the Health Survey Northern Ireland, which is by home location and is a different population from
    the service users.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``financial_year`` (``"2025/26"``), ``year_start``, ``trust_code`` (``BHSCT``..``WHSCT``,
        ``N92000002`` for the all-Trusts total), ``trust``, ``quit_dates``, the published percentages of
        ``quit_dates`` ``pct_quit_4w``, ``pct_not_quit_4w`` and ``pct_lost_to_follow_up``, the survey
        ``pct_prevalence`` with ``pct_prevalence_ci_low`` / ``pct_prevalence_ci_high`` (95% interval) and
        ``prevalence_year`` (the survey year, ``"2024/25"``), and ``source``. Withheld cells are NaN.

    Raises:
        NISRADataNotFoundError: If the workbook or the table cannot be found.
        NISRAValidationError: If the table is not as expected or is not for 2025/26.
    """
    workbook = _open(force_refresh)
    matches = [s for s, t in _sheet_titles(workbook).items() if _normalise_title(t).startswith(_TRUST_TITLE_PREFIX)]
    if len(matches) != 1:
        raise NISRADataNotFoundError(f"Expected one table titled {_TRUST_TITLE_PREFIX!r}, found {len(matches)}")
    sheet = parse_sheet(workbook, matches[0], header=None)
    return _trust_table(sheet, clean_label(sheet.iat[0, 0]))


def _follow_up_table(sheet: pd.DataFrame, title_key: str, code_column: str, label_column: str) -> pd.DataFrame:
    """A 52 week sub-table stacked on the follow-up sheet, found by its own title."""
    starts = [
        i
        for i in range(len(sheet))
        if isinstance(sheet.iat[i, 0], str)
        and _TITLE_PREFIX_RE.match(sheet.iat[i, 0].strip())
        and _normalise_title(sheet.iat[i, 0]) == title_key
    ]
    if len(starts) != 1:
        raise NISRADataNotFoundError(f"Expected one table titled {title_key!r}, found {len(starts)}")
    start = starts[0]
    where = f"bulletin table {title_key!r}"
    year = _title_year(clean_label(sheet.iat[start, 0]), where)
    header = next((i for i in range(start + 1, min(start + 4, len(sheet))) if not pd.isna(sheet.iat[i, 1])), None)
    if header is None:
        raise NISRAValidationError(f"Could not find the header row of {where}")
    columns = _match_columns(sheet.iloc[header], _FOLLOW_UP_HEADERS, where)
    by_trust = code_column == "trust_code"
    codes = _TRUST_CODES if by_trust else _QUINTILE_CODES
    records = []
    for index in range(header + 1, len(sheet)):
        label = _label(sheet.iat[index, 0])
        if not label or _is_notes(label):
            break
        code = codes.get(label.lower())
        if code is None:
            raise NISRAValidationError(f"Unrecognised row {label!r} in {where}")
        records.append(
            {
                "financial_year": year,
                "year_start": int(year[:4]),
                code_column: code,
                label_column: _TRUST_NAMES[code] if by_trust else label,
                **{name: _number(sheet.iat[index, col], f"{where}, {label}") for name, col in columns.items()},
                "source": BULLETIN_SOURCE,
            }
        )
    df = pd.DataFrame(records)
    _require_codes(df, code_column, set(_TRUST_NAMES) if by_trust else set(_QUINTILE_CODES.values()), where)
    validate_data(df, key=["financial_year", code_column], min_years=1)
    ordered = ["financial_year", "year_start", code_column, label_column, *_FOLLOW_UP_COLUMNS, "source"]
    return df[ordered].sort_values(code_column).reset_index(drop=True)


def get_bulletin_52w_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """4 week and 52 week outcomes of people setting a quit date in 2024/25 by HSC Trust (Table 22b).

    The 52 week tables come from the live database rather than the official statistics extract, so their 2024/25
    totals differ from Table 3 and from PxStat (9,946 quit dates against 9,587). The quit date year is 2024/25,
    not the bulletin's 2025/26.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``financial_year`` (``"2024/25"``), ``year_start``, ``trust_code`` (``N92000002`` for the
        Northern Ireland row), ``trust``, ``quit_dates``, ``quit_4w``, ``followed_up_52w``, ``quit_52w``,
        ``pct_quit_52w`` (of ``quit_dates``), the percentages of 4 week quitters ``pct_4w_quitters_still_quit_52w``,
        ``pct_4w_quitters_resumed_52w`` and ``pct_4w_quitters_lost_52w``, and ``source``. Trust is the location of
        the service provider. Withheld cells are NaN.

    Raises:
        NISRADataNotFoundError: If the workbook or the table cannot be found.
        NISRAValidationError: If the table is not as expected.
    """
    sheet, _ = _read_table(_open(force_refresh), _FOLLOW_UP_SHEET_TITLE)
    return _follow_up_table(sheet, _FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")


def get_bulletin_52w_by_deprivation(force_refresh: bool = False) -> pd.DataFrame:
    """4 week and 52 week outcomes of people setting a quit date in 2024/25 by deprivation quintile (Table 22c).

    Quintile is that of the client postcode; the all-clients row also counts people with no recorded quintile (56 in
    the published notes). See :func:`get_bulletin_52w_by_trust` for the live-database caveat.

    The ``"ALL"`` ``quit_dates`` (9,946 for 2024/25) is not the national series figure (9,587 in
    :func:`get_bulletin_national_series`). The workbook's note to Tables 22a to 22c says: "Please note that these
    figures are extracted from a live web-based computer system and may include a number of clients that were not
    included in the official smoking cessation statistics. For this reason, figures presented here may differ from
    those in earlier tables and those previously published." It does not say how many clients differ or which they
    are.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame shaped like :func:`get_bulletin_52w_by_trust` with ``quintile_code`` (``"1"`` most deprived ..
        ``"5"`` least deprived, ``"ALL"``) and ``quintile`` (published label) in place of the Trust columns.

    Raises:
        NISRADataNotFoundError: If the workbook or the table cannot be found.
        NISRAValidationError: If the table is not as expected.
    """
    sheet, _ = _read_table(_open(force_refresh), _FOLLOW_UP_SHEET_TITLE)
    return _follow_up_table(sheet, _FOLLOW_UP_QUINTILE_TITLE, "quintile_code", "quintile")


def compare_national_series(force_refresh: bool = False) -> pd.DataFrame:
    """Where the bulletin's national series and the PxStat national series overlap, and whether they agree.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame, one row per financial year in both sources (2025/26 is bulletin-only and absent), with
        ``financial_year``, ``year_start``, ``quit_dates_bulletin``, ``quit_dates_pxstat``, ``quit_dates_diff``
        (bulletin minus PxStat) and the same three columns for ``quit_4w``.

    Raises:
        NISRAValidationError: If the two sources share no year.
    """
    bulletin = get_bulletin_national_series(force_refresh=force_refresh)
    matrix = get_national_series(force_refresh=force_refresh)
    merged = bulletin[["financial_year", "year_start", "quit_dates", "quit_4w"]].merge(
        matrix[["financial_year", "quit_dates", "quit_4w"]],
        on="financial_year",
        suffixes=("_bulletin", "_pxstat"),
        validate="one_to_one",
    )
    if merged.empty:
        raise NISRAValidationError("The bulletin and PxStat national series share no financial year")
    for column in ("quit_dates", "quit_4w"):
        merged[f"{column}_diff"] = merged[f"{column}_bulletin"] - merged[f"{column}_pxstat"]
    columns = [f"{c}_{s}" for c in ("quit_dates", "quit_4w") for s in ("bulletin", "pxstat", "diff")]
    return merged[["financial_year", "year_start", *columns]].sort_values("year_start").reset_index(drop=True)
