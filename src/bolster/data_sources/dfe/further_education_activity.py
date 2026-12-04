"""Further Education sector activity by district and Assembly Area (Department for the Economy), via NISRA PxStat.

Four PxStat matrices carry regulated Further Education (FE) college activity
by where the student lives:

``FEENROLLGD``
    Number of regulated enrolments at FE colleges by Local Government District,
    academic years 2017/18-2024/25.
``FEENROLAA``
    The same measure by NI Assembly Area (18 areas).
``FEACHMLGD``
    Number of achievements in FE colleges by Local Government District.
``FEACHMAA``
    The same measure by Assembly Area.

Enrolments are regulated enrolments only (a student can hold several in a
year), so they exceed the number of students. An achievement is a qualification
gained in the year.

Update Frequency: Annual (PxStat lags the department's Excel bulletin, which
carries a later academic year and many college-level tables that are not in
PxStat; those are not read here).
Geographic Coverage: Northern Ireland, 11 Local Government Districts, 18 Assembly Areas.

Data Source:
    **Publication hub**: https://www.economy-ni.gov.uk/articles/further-education-sector-activity-northern-ireland

    **PxStat**: https://data.nisra.gov.uk/ (matrices listed above)

Notes:
    - Each matrix carries the Northern Ireland total (``N92000002``) as a row beside the districts or areas.
    - The Northern Ireland total exceeds the sum of the districts (and of the areas): it includes students whose
      residence is not placed in a district. In 2024/25 enrolments, NI is 92,160 against 90,240 across the areas.
    - Counts are published rounded to the nearest 5.
    - Join on the ``*_code`` columns, never the labels: labels change letter
      case between re-publications.
    - Values are academic-year counts and are not directly comparable with
      calendar-year series.

Example:
    >>> from bolster.data_sources.dfe import further_education_activity
    >>> df = further_education_activity.get_enrolments_by_lgd()  # doctest: +SKIP
    >>> {"academic_year", "lgd_code", "enrolments"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils.geography import UnknownLGDError, lgd_name

from ._base import DfEDataNotFoundError, DfEValidationError

logger = logging.getLogger(__name__)

_ENROL_LGD_MATRIX = "FEENROLLGD"
_ENROL_AA_MATRIX = "FEENROLAA"
_ACHIEVE_LGD_MATRIX = "FEACHMLGD"
_ACHIEVE_AA_MATRIX = "FEACHMAA"

#: Geography code of the Northern Ireland total row in every matrix.
NI_CODE = "N92000002"

_BASE_COLUMNS = {"TLIST(A1)", "VALUE"}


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
    """Canonical LGD name for a district code; the source label for the NI total row."""
    try:
        return lgd_name(code)
    except UnknownLGDError:
        return source_label


def _lgd_frame(matrix: str, value_name: str) -> pd.DataFrame:
    raw = _fetch(matrix, {"LGD2014", "Local Government District"})
    df = pd.DataFrame(
        {
            "academic_year": raw["TLIST(A1)"].astype(str),
            "year_start": raw["TLIST(A1)"].astype(str).str.slice(0, 4).astype(int),
            "lgd_code": raw["LGD2014"].astype(str),
            "lgd": [
                _geography_label(c, n) for c, n in zip(raw["LGD2014"], raw["Local Government District"], strict=True)
            ],
            value_name: raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["academic_year", "lgd_code"])
    return df


def _aa_frame(matrix: str, value_name: str) -> pd.DataFrame:
    raw = _fetch(matrix, {"AA", "Assembly Area"})
    df = pd.DataFrame(
        {
            "academic_year": raw["TLIST(A1)"].astype(str),
            "year_start": raw["TLIST(A1)"].astype(str).str.slice(0, 4).astype(int),
            "aa_code": raw["AA"].astype(str),
            "assembly_area": raw["Assembly Area"].astype(str),
            value_name: raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["academic_year", "aa_code"])
    return df


def get_enrolments_by_lgd() -> pd.DataFrame:
    """Regulated FE enrolments by Local Government District of residence.

    Returns:
        DataFrame with ``academic_year`` (``"2024/25"``), ``year_start`` (``2024``), ``lgd_code``
        (``N09000001``..``N09000011``, plus ``N92000002`` for Northern Ireland), ``lgd`` (canonical district
        name) and ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _lgd_frame(_ENROL_LGD_MATRIX, "enrolments")


def get_enrolments_by_assembly_area() -> pd.DataFrame:
    """Regulated FE enrolments by Assembly Area of residence.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``aa_code`` (``N06000001``..``N06000018``, plus
        ``N92000002`` for Northern Ireland), ``assembly_area`` (the published label) and ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _aa_frame(_ENROL_AA_MATRIX, "enrolments")


def get_achievements_by_lgd() -> pd.DataFrame:
    """FE achievements by Local Government District of residence.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_lgd` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _lgd_frame(_ACHIEVE_LGD_MATRIX, "achievements")


def get_achievements_by_assembly_area() -> pd.DataFrame:
    """FE achievements by Assembly Area of residence.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_assembly_area` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _aa_frame(_ACHIEVE_AA_MATRIX, "achievements")


def get_activity_by_lgd() -> pd.DataFrame:
    """Enrolments and achievements by district, joined on year and district code.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``lgd_code``, ``lgd``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment`` (achievements divided by enrolments; a ratio of
        two counts, not a pass rate, since they are not the same cohort).

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their
            year-district keys differ.
    """
    return _combine(get_enrolments_by_lgd(), get_achievements_by_lgd(), ["academic_year", "year_start", "lgd_code"])


def get_activity_by_assembly_area() -> pd.DataFrame:
    """Enrolments and achievements by Assembly Area, joined on year and area code.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``aa_code``, ``assembly_area``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment``.

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their
            year-area keys differ.
    """
    return _combine(
        get_enrolments_by_assembly_area(),
        get_achievements_by_assembly_area(),
        ["academic_year", "year_start", "aa_code"],
    )


def _combine(enrolments: pd.DataFrame, achievements: pd.DataFrame, key: list[str]) -> pd.DataFrame:
    label = [c for c in enrolments.columns if c not in key and c != "enrolments"]
    merged = enrolments.merge(
        achievements[[*key, "achievements"]], on=key, how="outer", validate="one_to_one", indicator=True
    )
    if (merged["_merge"] != "both").any():
        raise DfEValidationError(f"Enrolment and achievement matrices cover different {key} combinations")
    merged = merged.drop(columns="_merge")
    merged["achievements_per_enrolment"] = merged["achievements"] / merged["enrolments"]
    return merged[[*key, *label, "enrolments", "achievements", "achievements_per_enrolment"]]


def validate_data(df: pd.DataFrame, key: list[str] | None = None, min_years: int = 2) -> bool:
    """Validate a DataFrame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.
        min_years: Minimum number of distinct academic years required.

    Returns:
        True when the data is valid.

    Raises:
        DfEValidationError: If the frame is empty, has too few years, duplicates a key or has negative counts.

    Example:
        >>> validate_data(pd.DataFrame({"year_start": [2023, 2024], "enrolments": [1.0, 2.0]}))
        True
    """
    if df.empty:
        raise DfEValidationError("Further education activity data is empty")
    if df["year_start"].nunique() < min_years:
        raise DfEValidationError(f"Fewer than {min_years} distinct years in further education activity data")
    if key and df.duplicated(subset=key).any():
        raise DfEValidationError(f"Duplicate rows for key {key}")
    for column in ("enrolments", "achievements"):
        if column in df.columns and (df[column].dropna() < 0).any():
            raise DfEValidationError("Negative counts in further education activity data")
    return True
