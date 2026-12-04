"""ApprenticeshipsNI statistics (Department for the Economy), via NISRA PxStat.

ApprenticeshipsNI is the Department for the Economy's Level 2 and Level 3
apprenticeship programme. Four PxStat matrices carry its headline figures:

``APPSNILGD``
    ApprenticeshipsNI occupancy by Local Government District and level,
    calendar years 2019-2024.
``APPSNIAA``
    The same measure by NI Assembly Area (18 areas) and level.
``ALLAPPLGD``
    ApprenticeshipsNI combined with Higher Level Apprenticeships (HLA) in
    further education and in higher education institutions, by LGD, as starts
    and occupancy per academic year, 2017/18-2024/25.
``ALLAPPSTEM``
    The same combination restricted to narrow-STEM subjects, by sex.

Occupancy is the number of apprentices on the programme during the period
(participation); a start counts only in the first year of an apprenticeship.

Update Frequency: Annual (PxStat lags the department's Excel bulletin, which
runs to later months than the matrices do).
Geographic Coverage: Northern Ireland, 11 Local Government Districts, 18 Assembly Areas.

Data Source:
    **Publication hub**: https://www.economy-ni.gov.uk/articles/apprenticeshipsni-statistics

    **PxStat**: https://data.nisra.gov.uk/ (matrices listed above)

Notes:
    - Geography rows carry the Northern Ireland total (``N92000002``) and an
      ``Unknown`` row for apprentices whose address could not be placed.
    - Small cells are suppressed in the source and come through as ``NaN``.
    - Join on the ``*_code`` columns, never the labels: labels change letter
      case between re-publications.
    - The calendar-year series (``APPSNILGD``, ``APPSNIAA``) and the
      academic-year series (``ALLAPPLGD``, ``ALLAPPSTEM``) are different
      vintages and do not reconcile for the same label year.

Example:
    >>> from bolster.data_sources.dfe import apprenticeships_ni
    >>> df = apprenticeships_ni.get_occupancy_by_lgd()  # doctest: +SKIP
    >>> {"year", "lgd_code", "level_code", "occupancy"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils.geography import UnknownLGDError, lgd_name

from ._base import DfEDataNotFoundError, DfEValidationError

logger = logging.getLogger(__name__)

_LGD_LEVEL_MATRIX = "APPSNILGD"
_AA_LEVEL_MATRIX = "APPSNIAA"
_LGD_TYPE_MATRIX = "ALLAPPLGD"
_STEM_MATRIX = "ALLAPPSTEM"

#: Geography code of the Northern Ireland total row in every matrix.
NI_CODE = "N92000002"
#: Geography code of apprentices whose district or area is unknown.
UNKNOWN_CODE = "Unknown"

_BASE_COLUMNS = {"TLIST(A1)", "STATISTIC", "VALUE"}


def _fetch(matrix: str, required: set[str]) -> pd.DataFrame:
    """Read a matrix, raising a clear error if it is missing, empty or restructured.

    Raises:
        DfEDataNotFoundError: If the matrix is unknown, unreachable or has no rows.
        DfEValidationError: If an expected column is absent or a value is negative.
    """
    try:
        raw = read_dataset(matrix)
    except PxStatError as exc:
        raise DfEDataNotFoundError(f"PxStat matrix {matrix} is not available: {exc}") from exc
    if raw.empty:
        raise DfEDataNotFoundError(f"PxStat matrix {matrix} returned no rows")
    missing = (required | _BASE_COLUMNS) - set(raw.columns)
    if missing:
        raise DfEValidationError(f"PxStat matrix {matrix} is missing columns {sorted(missing)}")
    if (raw["VALUE"].dropna() < 0).any():
        raise DfEValidationError(f"PxStat matrix {matrix} contains negative values")
    return raw


def _geography_label(code: str, source_label: str) -> str:
    """Canonical LGD name for a district code; the source label for the NI total and unknown rows."""
    try:
        return lgd_name(code)
    except UnknownLGDError:
        return source_label


def _first_year(period: pd.Series) -> pd.Series:
    """Calendar year (``2019``) or first year of an academic year (``2017/18`` -> ``2017``) as int."""
    return period.astype(str).str.slice(0, 4).astype(int)


def get_occupancy_by_lgd() -> pd.DataFrame:
    """ApprenticeshipsNI occupancy by Local Government District and level.

    Returns:
        DataFrame with ``year`` (calendar year), ``lgd_code`` (``N09000001``..``N09000011``, plus
        ``N92000002`` for Northern Ireland and ``Unknown``), ``lgd`` (canonical district name), ``level_code``
        (``Level2``, ``Level2-3``, ``Level3``, ``LevelNA``, ``All``), ``level`` and ``occupancy``. Suppressed
        cells are ``NaN``. The ``All`` level is the published total, which includes the ``Unknown`` district
        and so exceeds the sum of the 11 districts.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    raw = _fetch(_LGD_LEVEL_MATRIX, {"LGD2014", "Local Government District", "Level", "Level Label"})
    df = pd.DataFrame(
        {
            "year": _first_year(raw["TLIST(A1)"]),
            "lgd_code": raw["LGD2014"].astype(str),
            "lgd": [
                _geography_label(c, n) for c, n in zip(raw["LGD2014"], raw["Local Government District"], strict=True)
            ],
            "level_code": raw["Level"].astype(str),
            "level": raw["Level Label"].astype(str),
            "occupancy": raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["year", "lgd_code", "level_code"])
    return df


def get_occupancy_by_assembly_area() -> pd.DataFrame:
    """ApprenticeshipsNI occupancy by Assembly Area and level.

    Returns:
        DataFrame with ``year`` (calendar year), ``aa_code`` (``N06000001``..``N06000018``, plus ``N92000002``
        for Northern Ireland and ``Unknown``), ``assembly_area`` (the published label), ``level_code``,
        ``level`` and ``occupancy`` (``NaN`` where suppressed).

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    raw = _fetch(_AA_LEVEL_MATRIX, {"AA", "Assembly Area", "Level", "Level Label"})
    df = pd.DataFrame(
        {
            "year": _first_year(raw["TLIST(A1)"]),
            "aa_code": raw["AA"].astype(str),
            "assembly_area": raw["Assembly Area"].astype(str),
            "level_code": raw["Level"].astype(str),
            "level": raw["Level Label"].astype(str),
            "occupancy": raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["year", "aa_code", "level_code"])
    return df


def get_by_lgd_and_type() -> pd.DataFrame:
    """ApprenticeshipsNI and Higher Level Apprenticeships by district, as starts and occupancy.

    Returns:
        DataFrame with ``academic_year`` (``"2024/25"``), ``year_start`` (``2024``), ``lgd_code``, ``lgd``,
        ``type_code`` (``APPSNI``, ``HLAFE``, ``HLAHEI`` or ``ALLAPP`` for their sum), ``type``,
        ``measure_code`` (``START`` is first-year starts only; ``ALL`` is occupancy across all years of an
        apprenticeship) and ``value`` (``NaN`` where suppressed, which is every higher-education HLA cell
        for 2017/18 when the strand had not begun).

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    raw = _fetch(_LGD_TYPE_MATRIX, {"LGD", "Local Government District", "APPTYPE", "Type of apprenticeship"})
    df = pd.DataFrame(
        {
            "academic_year": raw["TLIST(A1)"].astype(str),
            "year_start": _first_year(raw["TLIST(A1)"]),
            "lgd_code": raw["LGD"].astype(str),
            "lgd": [_geography_label(c, n) for c, n in zip(raw["LGD"], raw["Local Government District"], strict=True)],
            "type_code": raw["APPTYPE"].astype(str),
            "type": raw["Type of apprenticeship"].astype(str),
            "measure_code": raw["STATISTIC"].astype(str),
            "value": raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["academic_year", "lgd_code", "type_code", "measure_code"])
    return df


def get_stem_by_sex() -> pd.DataFrame:
    """Narrow-STEM apprenticeships by programme and sex, as starts and occupancy.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``type_code`` (``APPSNI``, ``HLAFE``, ``HLAHEI``),
        ``type``, ``sex_code`` (``1`` female, ``2`` male, ``ALL``), ``sex``, ``measure_code`` (``START`` or
        ``ALL``, as in :func:`get_by_lgd_and_type`) and ``value`` (``NaN`` where suppressed).

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    raw = _fetch(_STEM_MATRIX, {"APPTYPE", "Type of apprenticeship", "SEX", "Sex Label"})
    df = pd.DataFrame(
        {
            "academic_year": raw["TLIST(A1)"].astype(str),
            "year_start": _first_year(raw["TLIST(A1)"]),
            "type_code": raw["APPTYPE"].astype(str),
            "type": raw["Type of apprenticeship"].astype(str),
            "sex_code": raw["SEX"].astype(str),
            "sex": raw["Sex Label"].astype(str),
            "measure_code": raw["STATISTIC"].astype(str),
            "value": raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["academic_year", "type_code", "sex_code", "measure_code"])
    return df


def validate_data(df: pd.DataFrame, key: list[str] | None = None, min_years: int = 2) -> bool:
    """Validate a DataFrame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.
        min_years: Minimum number of distinct years required.

    Returns:
        True when the data is valid.

    Raises:
        DfEValidationError: If the frame is empty, has too few years, duplicates a key or has negative values.

    Example:
        >>> validate_data(pd.DataFrame({"year": [2023, 2024], "occupancy": [1.0, 2.0]}))
        True
    """
    if df.empty:
        raise DfEValidationError("ApprenticeshipsNI data is empty")
    year_col = "year" if "year" in df.columns else "year_start"
    if df[year_col].nunique() < min_years:
        raise DfEValidationError(f"Fewer than {min_years} distinct years in ApprenticeshipsNI data")
    if key and df.duplicated(subset=key).any():
        raise DfEValidationError(f"Duplicate rows for key {key}")
    values = df["occupancy"] if "occupancy" in df.columns else df["value"]
    if (values.dropna() < 0).any():
        raise DfEValidationError("Negative values in ApprenticeshipsNI data")
    return True
