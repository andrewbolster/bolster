"""Further Education sector activity (Department for the Economy), via NISRA PxStat and the Excel bulletin.

**PxStat matrices** carry regulated Further Education (FE) college activity by where the student lives, for
academic years 2017/18-2024/25:

``FEENROLLGD`` / ``FEENROLAA`` / ``FEENROLDEA`` / ``FEENROLHSCT``
    Number of regulated enrolments at FE colleges by Local Government District, NI Assembly Area (18 areas),
    District Electoral Area (80) and Health and Social Care Trust (5).
``FEACHMLGD`` / ``FEACHMAA`` / ``FEACHMDEA`` / ``FEACHMHSCT``
    Number of achievements in FE colleges by the same four geographies.

**The Excel bulletin** (``Further Education Sector Activity in Northern Ireland``) adds the latest academic year
and counts by college (where the student studies, not where they live). Six of its tables are read, located by
title rather than sheet number: all enrolments, all students, students on regulated courses and qualifications
achieved by college, enrolments and students by regulated status, and performance rates (retention,
achievement, success) of final year regulated enrolments by college. The other tables (age band, sex, mode,
provision area, level, subject, deprivation, equality and the rest) are not read.

Enrolments are regulated enrolments only in the PxStat matrices (a student can hold several in a year), so they
exceed the number of students. An achievement is a qualification gained in the year.

Update Frequency: Annual (PxStat lags the bulletin by at least one academic year).
Geographic Coverage: Northern Ireland, 11 Local Government Districts, 18 Assembly Areas, 80 District Electoral
Areas, 5 Health and Social Care Trusts, 6 FE colleges.

Data Source:
    **Publication hub**: https://www.economy-ni.gov.uk/articles/further-education-college-statistics

    **PxStat**: https://data.nisra.gov.uk/ (matrices listed above)

Notes:
    - Each PxStat matrix carries the Northern Ireland total (``N92000002``) as a row beside the geographies.
    - The Northern Ireland total exceeds the sum of the districts (and of the areas): it includes students whose
      residence is not placed in a district. In 2024/25 enrolments, NI is 92,160 against 90,240 across the areas.
    - Counts are published rounded to the nearest 5 (0, 1 and 2 round to 0). Bulletin percentages are published
      as proportions rounded to whole percentages and are not recomputed here; the publisher withholds
      performance rates that rest on fewer than 22.5 enrolments (read as NaN, never 0).
    - Bulletin figures are for the academic year as recorded by each college, with enrolment information
      correct as at the date stated in the workbook metadata. The workbook does not label any year as provisional.
      For 2021/22-2024/25 its regulated enrolment and achievement totals equal the PxStat Northern Ireland rows.
    - Join PxStat frames on the ``*_code`` columns, never the labels: labels change letter case between
      re-publications (district electoral area labels, for example).
    - Values are academic-year counts and are not directly comparable with calendar-year series.

Example:
    >>> from bolster.data_sources.dfe import further_education_activity
    >>> df = further_education_activity.get_enrolments_by_lgd()  # doctest: +SKIP
    >>> {"academic_year", "lgd_code", "enrolments"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import normalise_title, parse_count, read_table_by_title, sheet_titles
from bolster.utils.geography import UnknownLGDError, lgd_name
from bolster.utils.text import clean_label
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import DfEDataNotFoundError, DfEValidationError

if TYPE_CHECKING:
    from bs4 import Tag

logger = logging.getLogger(__name__)

_ENROL_LGD_MATRIX = "FEENROLLGD"
_ENROL_AA_MATRIX = "FEENROLAA"
_ACHIEVE_LGD_MATRIX = "FEACHMLGD"
_ACHIEVE_AA_MATRIX = "FEACHMAA"
_ENROL_DEA_MATRIX = "FEENROLDEA"
_ENROL_HSCT_MATRIX = "FEENROLHSCT"
_ACHIEVE_DEA_MATRIX = "FEACHMDEA"
_ACHIEVE_HSCT_MATRIX = "FEACHMHSCT"

#: Geography code of the Northern Ireland total row in every matrix.
NI_CODE = "N92000002"

_BASE_COLUMNS = {"TLIST(A1)", "VALUE"}

#: Health and Social Care Trust names, keyed by the PxStat trust code.
_HSCT_NAMES = {
    "BHSCT": "Belfast",
    "NHSCT": "Northern",
    "SEHSCT": "South Eastern",
    "SHSCT": "Southern",
    "WHSCT": "Western",
}

#: Name of the label column each geography prefix produces.
_LABEL_COLUMN = {"lgd": "lgd", "aa": "assembly_area", "dea": "dea", "hsct": "hsct"}


def _fetch(matrix: str, required: set[str], force_refresh: bool = False) -> pd.DataFrame:
    """Read a matrix, raising a clear error if it is missing, empty or restructured.

    Raises:
        DfEDataNotFoundError: If the matrix is unknown, unreachable or has no rows.
        DfEValidationError: If an expected column is absent or a value is negative.
    """
    try:
        raw = read_dataset(matrix, force_refresh=force_refresh)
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


def _coded_frame(
    matrix: str,
    value_name: str,
    code_column: str,
    label_column: str,
    prefix: str,
    label_for: Callable[[str, str], str],
    force_refresh: bool = False,
) -> pd.DataFrame:
    """One matrix as a tidy frame: academic year, geography code, geography label and the measure."""
    raw = _fetch(matrix, {code_column, label_column}, force_refresh=force_refresh)
    df = pd.DataFrame(
        {
            "academic_year": raw["TLIST(A1)"].astype(str),
            "year_start": raw["TLIST(A1)"].astype(str).str.slice(0, 4).astype(int),
            f"{prefix}_code": raw[code_column].astype(str),
            _LABEL_COLUMN[prefix]: [label_for(c, n) for c, n in zip(raw[code_column], raw[label_column], strict=True)],
            value_name: raw["VALUE"].astype(float),
        }
    )
    validate_data(df, key=["academic_year", f"{prefix}_code"])
    return df


def _published_label(code: str, source_label: str) -> str:
    """The label as published (used where no canonical name list exists)."""
    return str(source_label)


def _hsct_label(code: str, source_label: str) -> str:
    """Short trust name for a trust code; the source label for the NI total row."""
    return _HSCT_NAMES.get(code, str(source_label))


def _lgd_frame(matrix: str, value_name: str, force_refresh: bool = False) -> pd.DataFrame:
    return _coded_frame(
        matrix, value_name, "LGD2014", "Local Government District", "lgd", _geography_label, force_refresh=force_refresh
    )


def _aa_frame(matrix: str, value_name: str, force_refresh: bool = False) -> pd.DataFrame:
    return _coded_frame(matrix, value_name, "AA", "Assembly Area", "aa", _published_label, force_refresh=force_refresh)


def _dea_frame(matrix: str, value_name: str, force_refresh: bool = False) -> pd.DataFrame:
    return _coded_frame(
        matrix, value_name, "DEA2014", "District Electoral Area", "dea", _published_label, force_refresh=force_refresh
    )


def _hsct_frame(matrix: str, value_name: str, force_refresh: bool = False) -> pd.DataFrame:
    return _coded_frame(
        matrix, value_name, "HSCT", "Health and Social Care Trust", "hsct", _hsct_label, force_refresh=force_refresh
    )


def get_enrolments_by_lgd(force_refresh: bool = False) -> pd.DataFrame:
    """Regulated FE enrolments by Local Government District of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year`` (``"2024/25"``), ``year_start`` (``2024``), ``lgd_code``
        (``N09000001``..``N09000011``, plus ``N92000002`` for Northern Ireland), ``lgd`` (canonical district
        name) and ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _lgd_frame(_ENROL_LGD_MATRIX, "enrolments", force_refresh=force_refresh)


def get_enrolments_by_assembly_area(force_refresh: bool = False) -> pd.DataFrame:
    """Regulated FE enrolments by Assembly Area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``aa_code`` (``N06000001``..``N06000018``, plus
        ``N92000002`` for Northern Ireland), ``assembly_area`` (the published label) and ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _aa_frame(_ENROL_AA_MATRIX, "enrolments", force_refresh=force_refresh)


def get_achievements_by_lgd(force_refresh: bool = False) -> pd.DataFrame:
    """FE achievements by Local Government District of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_lgd` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _lgd_frame(_ACHIEVE_LGD_MATRIX, "achievements", force_refresh=force_refresh)


def get_achievements_by_assembly_area(force_refresh: bool = False) -> pd.DataFrame:
    """FE achievements by Assembly Area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_assembly_area` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _aa_frame(_ACHIEVE_AA_MATRIX, "achievements", force_refresh=force_refresh)


def get_enrolments_by_dea(force_refresh: bool = False) -> pd.DataFrame:
    """Regulated FE enrolments by District Electoral Area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``dea_code`` (``N10000101``.., plus ``N92000002`` for
        Northern Ireland), ``dea`` (the published label, whose letter case differs between matrices) and
        ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _dea_frame(_ENROL_DEA_MATRIX, "enrolments", force_refresh=force_refresh)


def get_achievements_by_dea(force_refresh: bool = False) -> pd.DataFrame:
    """FE achievements by District Electoral Area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_dea` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _dea_frame(_ACHIEVE_DEA_MATRIX, "achievements", force_refresh=force_refresh)


def get_enrolments_by_hsct(force_refresh: bool = False) -> pd.DataFrame:
    """Regulated FE enrolments by Health and Social Care Trust area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``hsct_code`` (``BHSCT``, ``NHSCT``, ``SEHSCT``,
        ``SHSCT``, ``WHSCT``, plus ``N92000002`` for Northern Ireland), ``hsct`` (short trust name, e.g.
        ``"Belfast"``) and ``enrolments``.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _hsct_frame(_ENROL_HSCT_MATRIX, "enrolments", force_refresh=force_refresh)


def get_achievements_by_hsct(force_refresh: bool = False) -> pd.DataFrame:
    """FE achievements by Health and Social Care Trust area of residence.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame shaped like :func:`get_enrolments_by_hsct` with an ``achievements`` column.

    Raises:
        DfEDataNotFoundError: If the matrix is missing or empty.
        DfEValidationError: If the matrix structure is not as expected.
    """
    return _hsct_frame(_ACHIEVE_HSCT_MATRIX, "achievements", force_refresh=force_refresh)


def get_activity_by_dea(force_refresh: bool = False) -> pd.DataFrame:
    """Enrolments and achievements by District Electoral Area, joined on year and area code.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``dea_code``, ``dea``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment``.

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their keys differ.
    """
    return _combine(
        get_enrolments_by_dea(force_refresh=force_refresh),
        get_achievements_by_dea(force_refresh=force_refresh),
        ["academic_year", "year_start", "dea_code"],
    )


def get_activity_by_hsct(force_refresh: bool = False) -> pd.DataFrame:
    """Enrolments and achievements by Health and Social Care Trust, joined on year and trust code.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``hsct_code``, ``hsct``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment``.

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their keys differ.
    """
    return _combine(
        get_enrolments_by_hsct(force_refresh=force_refresh),
        get_achievements_by_hsct(force_refresh=force_refresh),
        ["academic_year", "year_start", "hsct_code"],
    )


def get_activity_by_lgd(force_refresh: bool = False) -> pd.DataFrame:
    """Enrolments and achievements by district, joined on year and district code.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``lgd_code``, ``lgd``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment`` (achievements divided by enrolments; a ratio of
        two counts, not a pass rate, since they are not the same cohort).

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their
            year-district keys differ.
    """
    return _combine(
        get_enrolments_by_lgd(force_refresh=force_refresh),
        get_achievements_by_lgd(force_refresh=force_refresh),
        ["academic_year", "year_start", "lgd_code"],
    )


def get_activity_by_assembly_area(force_refresh: bool = False) -> pd.DataFrame:
    """Enrolments and achievements by Assembly Area, joined on year and area code.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``aa_code``, ``assembly_area``, ``enrolments``,
        ``achievements`` and ``achievements_per_enrolment``.

    Raises:
        DfEDataNotFoundError: If either matrix is missing or empty.
        DfEValidationError: If either matrix structure is not as expected, or their
            year-area keys differ.
    """
    return _combine(
        get_enrolments_by_assembly_area(force_refresh=force_refresh),
        get_achievements_by_assembly_area(force_refresh=force_refresh),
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


# ---------------------------------------------------------------------------
# Excel bulletin: college-level tables, including the latest academic year
# ---------------------------------------------------------------------------

_HUB_URL = "https://www.economy-ni.gov.uk/articles/further-education-college-statistics"
_PUBLICATION_HREF_RE = re.compile(r"further-education-sector-activity-northern-ireland-(\d{6})-(\d{6})$")

# Annual publication -- re-check monthly for a new edition.
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("dfe_further_education_activity", timeout=60)
download_file = bind_download_file(_downloader, DfEDataNotFoundError, _CACHE_TTL_HOURS)

_YEAR_RE = re.compile(r"^\d{4}/\d{2}$")
_TITLE_PREFIX_RE = re.compile(r"^Table\s+\S+?:\s*", re.IGNORECASE)
_TITLE_PERIOD_RE = re.compile(r"\s*\(\d{4}/\d{2} to \d{4}/\d{2}\)\s*$")

#: The publisher's cell marker for a withheld value.
_SUPPRESSED = {"-", "–"}

#: The six colleges, keyed by the abbreviation the college-level tables use.
COLLEGES = {
    "BMC": "Belfast Metropolitan College",
    "NRC": "Northern Regional College",
    "NWRC": "North West Regional College",
    "SERC": "South Eastern Regional College",
    "SRC": "Southern Regional College",
    "SWC": "South West College",
}
#: ``college_code`` of the FE sector total row.
TOTAL_CODE = "TOTAL"
_TOTAL_LABELS = {"FE Sector Total", "Total"}
_COLLEGE_BY_NAME = {name: code for code, name in COLLEGES.items()}

# Table titles (without the "Table N:" prefix or the trailing period), lower case.
_ENROLMENTS_TITLE = "all enrolments by fe college"
_STUDENTS_TITLE = "all students enrolled by fe college"
_REGULATED_STUDENTS_TITLE = "students enrolled on regulated courses by fe college"
_ACHIEVEMENTS_TITLE = "number of qualifications achieved by fe college"
_REGULATED_STATUS_TITLE = "number of enrolments and students by regulated status"
_PERFORMANCE_TITLE = "performance rates of final year regulated enrolments by fe college"

_PERFORMANCE_COLUMNS = {
    "Final Year Enrolments": "final_year_enrolments",
    "Final Year Completers": "final_year_completers",
    "Retention Rate": "retention_rate",
    "Achievements": "achievements",
    "Achievement Rate": "achievement_rate",
    "Success Rate": "success_rate",
}
_STATUS_LABELS = {"Non-regulated": "non_regulated", "Regulated": "regulated", "Total": "total"}
_STATUS_METRICS = {
    "Number of enrolments": "enrolments",
    "Number of students": "students",
    "Enrolments per student": "enrolments_per_student",
}


def get_bulletin_url(force_refresh: bool = False) -> str:
    """Find the Excel tables of the latest FE Sector Activity bulletin.

    Reads the hub page, takes the publication whose slug spans the latest academic years, and returns the first
    Excel file on it.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the workbook.

    Raises:
        DfEDataNotFoundError: If no publication or no Excel file can be found.
    """
    try:
        soup = fetch_soup(_HUB_URL, force_refresh=force_refresh)
    except Exception as exc:
        raise DfEDataNotFoundError(f"Could not read the FE college statistics page: {exc}") from exc
    editions = {}
    for link in soup.find_all("a", href=True):
        href = str(cast("Tag", link)["href"])
        match = _PUBLICATION_HREF_RE.search(href.rstrip("/"))
        if match:
            editions[int(match.group(2))] = href
    if not editions:
        raise DfEDataNotFoundError(f"No FE Sector Activity publication is linked from {_HUB_URL}")
    publication = editions[max(editions)]
    page_url = publication if publication.startswith("http") else f"https://www.economy-ni.gov.uk{publication}"
    try:
        files = scrape_file_links(page_url, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as exc:
        raise DfEDataNotFoundError(f"Could not read the FE Sector Activity publication page {page_url}: {exc}") from exc
    if not files:
        raise DfEDataNotFoundError(f"No Excel file on the FE Sector Activity publication page {page_url}")
    return files[0]["url"]


def _normalise_title(title: object) -> str:
    """A sheet title without its ``Table N:`` prefix and period, lower case."""
    return normalise_title(title, prefix_re=_TITLE_PREFIX_RE, period_re=_TITLE_PERIOD_RE)


def _sheet_titles(workbook: pd.ExcelFile) -> dict[str, str]:
    """Sheet name to table title as published, for every sheet whose first cell is a ``Table N:`` title."""
    return sheet_titles(workbook, title_re=_TITLE_PREFIX_RE)


def _read_table(workbook: pd.ExcelFile, title: str) -> pd.DataFrame:
    """The raw cells of the one sheet whose table title matches ``title``.

    Raises:
        DfEDataNotFoundError: If no sheet, or more than one sheet, has that title.
    """
    return read_table_by_title(
        workbook,
        title,
        title_re=_TITLE_PREFIX_RE,
        normalise=_normalise_title,
        error_cls=DfEDataNotFoundError,
        workbook_name="FE Sector Activity",
    )[1]


def _open(force_refresh: bool) -> pd.ExcelFile:
    return load_workbook(get_bulletin_url(force_refresh=force_refresh), download_file, force_refresh=force_refresh)


def list_bulletin_tables(force_refresh: bool = False) -> pd.DataFrame:
    """Every table in the latest bulletin workbook.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``sheet`` (the sheet name) and ``title`` (the table title as published).

    Raises:
        DfEDataNotFoundError: If the workbook cannot be found or has no table sheets.
    """
    titles = _sheet_titles(_open(force_refresh))
    if not titles:
        raise DfEDataNotFoundError("The FE Sector Activity workbook has no table sheets")
    return pd.DataFrame({"sheet": list(titles), "title": list(titles.values())})


def _count(value: object, where: str) -> float:
    """A published number; the publisher's withheld markers and blank cells become NaN, never zero.

    Raises:
        DfEValidationError: If the cell is neither a number nor a withheld marker, or is negative.
    """
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=DfEValidationError)


def _year_columns(row: pd.Series, first: int, where: str) -> dict[int, str]:
    """Column index to academic year for the consecutive year labels starting at column ``first``."""
    years: dict[int, str] = {}
    for col in range(first, len(row)):
        label = clean_label(row.iloc[col])
        if not _YEAR_RE.match(label):
            break
        years[col] = label
    if not years:
        raise DfEValidationError(f"No academic-year columns in {where}")
    starts = [int(label[:4]) for label in years.values()]
    if starts != list(range(starts[0], starts[0] + len(starts))):
        raise DfEValidationError(f"Academic years are not consecutive in {where}: {list(years.values())}")
    return years


def _find_row(sheet: pd.DataFrame, predicate: Callable[[pd.Series], bool], what: str, where: str) -> int:
    for index in range(len(sheet)):
        if predicate(sheet.iloc[index]):
            return index
    raise DfEValidationError(f"Could not find the {what} row in {where}")


def _is_source_row(label: str) -> bool:
    return label.lower().startswith("source:")


def _college_label(label: str, where: str) -> tuple[str, str]:
    """College code and name for a row label (an abbreviation, a full name or a total label)."""
    if label in _TOTAL_LABELS:
        return TOTAL_CODE, "FE Sector Total"
    if label in COLLEGES:
        return label, COLLEGES[label]
    if label in _COLLEGE_BY_NAME:
        return _COLLEGE_BY_NAME[label], label
    raise DfEValidationError(f"Unrecognised FE college {label!r} in {where}")


def _college_year_table(sheet: pd.DataFrame, value_name: str, where: str) -> pd.DataFrame:
    """Parse a colleges-by-year table: ``FE College`` / ``Academic Year`` headers, then one row per college."""
    header = _find_row(
        sheet,
        lambda r: clean_label(r.iloc[0]) == "FE College" and clean_label(r.iloc[1]) == "Academic Year",
        "'FE College / Academic Year' header",
        where,
    )
    if header + 1 >= len(sheet):
        raise DfEValidationError(f"No year row below the header in {where}")
    years = _year_columns(sheet.iloc[header + 1], 1, where)
    records = []
    for index in range(header + 2, len(sheet)):
        label = clean_label(sheet.iat[index, 0])
        if _is_source_row(label):
            break
        if not label:
            continue
        code, name = _college_label(label, where)
        for col, year in years.items():
            records.append(
                {
                    "academic_year": year,
                    "year_start": int(year[:4]),
                    "college_code": code,
                    "college": name,
                    value_name: _count(sheet.iat[index, col], f"{where}, {label} {year}"),
                }
            )
    return _validated_colleges(pd.DataFrame(records), where)


def _validated_colleges(df: pd.DataFrame, where: str) -> pd.DataFrame:
    """Check that every college and the sector total are present for each year, then validate the frame."""
    expected = {*COLLEGES, TOTAL_CODE}
    if df.empty or set(df["college_code"]) != expected:
        found = sorted(set(df["college_code"])) if not df.empty else []
        raise DfEValidationError(f"{where} does not cover the six colleges and the total: found {found}")
    validate_data(df, key=["academic_year", "college_code"])
    return df.sort_values(["year_start", "college_code"], kind="stable").reset_index(drop=True)


def _college_table(title: str, value_name: str, force_refresh: bool) -> pd.DataFrame:
    sheet = _read_table(_open(force_refresh), title)
    return _college_year_table(sheet, value_name, f"table {title!r}")


def get_college_enrolments(force_refresh: bool = False) -> pd.DataFrame:
    """All enrolments (regulated and non-regulated) by FE college, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``college_code`` (``BMC``, ``NRC``, ``NWRC``, ``SERC``,
        ``SRC``, ``SWC``, and ``TOTAL`` for the FE sector), ``college`` and ``enrolments``. Counts are rounded
        to the nearest 5 by the publisher.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    return _college_table(_ENROLMENTS_TITLE, "enrolments", force_refresh)


def get_college_students(force_refresh: bool = False) -> pd.DataFrame:
    """All students enrolled (regulated and non-regulated) by FE college, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame shaped like :func:`get_college_enrolments` with a ``students`` column. A student enrolled at
        two colleges counts at each, so college rows can sum to more than the sector total.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    return _college_table(_STUDENTS_TITLE, "students", force_refresh)


def get_college_regulated_students(force_refresh: bool = False) -> pd.DataFrame:
    """Students enrolled on regulated courses by FE college, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame shaped like :func:`get_college_enrolments` with a ``regulated_students`` column.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    return _college_table(_REGULATED_STUDENTS_TITLE, "regulated_students", force_refresh)


def get_college_achievements(force_refresh: bool = False) -> pd.DataFrame:
    """Qualifications achieved by FE college, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame shaped like :func:`get_college_enrolments` with an ``achievements`` column (the bulletin's
        "number of qualifications achieved"; the sector total equals the PxStat Northern Ireland achievements
        row for the years both cover).

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    return _college_table(_ACHIEVEMENTS_TITLE, "achievements", force_refresh)


def get_enrolments_and_students_by_regulated_status(force_refresh: bool = False) -> pd.DataFrame:
    """Enrolments, students and enrolments per student by regulated status, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``regulated_status`` (``non_regulated``, ``regulated``,
        ``total``), ``enrolments``, ``students`` and ``enrolments_per_student`` (as published, to one decimal).
        The regulated ``enrolments`` row equals the PxStat Northern Ireland enrolments row for the years both
        cover. A student with both kinds of enrolment is counted under each status, so ``students`` for the two
        statuses can exceed the ``total`` row.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    sheet = _read_table(_open(force_refresh), _REGULATED_STATUS_TITLE)
    return _parse_regulated_status(sheet, "table 'number of enrolments and students by regulated status'")


def _parse_regulated_status(sheet: pd.DataFrame, where: str) -> pd.DataFrame:
    header = _find_row(
        sheet,
        lambda r: clean_label(r.iloc[1]) == "Regulated Status" and clean_label(r.iloc[2]) == "Academic Year",
        "'Regulated Status / Academic Year' header",
        where,
    )
    if header + 1 >= len(sheet):
        raise DfEValidationError(f"No year row below the header in {where}")
    years = _year_columns(sheet.iloc[header + 1], 2, where)
    metric = ""
    records = []
    for index in range(header + 2, len(sheet)):
        first = clean_label(sheet.iat[index, 0])
        if _is_source_row(first):
            break
        metric = first or metric
        status = clean_label(sheet.iat[index, 1])
        if not status:
            continue
        if metric not in _STATUS_METRICS or status not in _STATUS_LABELS:
            raise DfEValidationError(f"Unrecognised row {metric!r} / {status!r} in {where}")
        for col, year in years.items():
            records.append(
                {
                    "academic_year": year,
                    "regulated_status": _STATUS_LABELS[status],
                    "metric": _STATUS_METRICS[metric],
                    "value": _count(sheet.iat[index, col], f"{where}, {metric} {status} {year}"),
                }
            )
    long = pd.DataFrame(records)
    if long.empty or set(long["metric"]) != set(_STATUS_METRICS.values()):
        raise DfEValidationError(f"{where} does not carry enrolments, students and enrolments per student")
    if long.duplicated(["academic_year", "regulated_status", "metric"]).any():
        raise DfEValidationError(f"Duplicate rows in {where}")
    wide = long.pivot(index=["academic_year", "regulated_status"], columns="metric", values="value").reset_index()
    wide.columns.name = None
    wide.insert(1, "year_start", wide["academic_year"].str.slice(0, 4).astype(int))
    validate_data(wide, key=["academic_year", "regulated_status"])
    wide = wide.sort_values(["year_start", "regulated_status"], kind="stable").reset_index(drop=True)
    return wide[["academic_year", "year_start", "regulated_status", "enrolments", "students", "enrolments_per_student"]]


def get_college_performance(force_refresh: bool = False) -> pd.DataFrame:
    """Performance of final year regulated enrolments by FE college, from the latest bulletin.

    Retention, achievement and success rates are the publisher's own, as proportions rounded to whole
    percentages (``0.91`` is 91%); none is recomputed here. Where the publisher withholds a rate (fewer than
    22.5 enrolments) it is NaN and the counts are kept.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``college_code``, ``college``,
        ``final_year_enrolments``, ``final_year_completers``, ``retention_rate``, ``achievements``,
        ``achievement_rate`` and ``success_rate``.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    sheet = _read_table(_open(force_refresh), _PERFORMANCE_TITLE)
    return _parse_performance(sheet, f"table {_PERFORMANCE_TITLE!r}")


def _parse_performance(sheet: pd.DataFrame, where: str) -> pd.DataFrame:
    header = _find_row(
        sheet,
        lambda r: clean_label(r.iloc[0]) == "Academic Year" and clean_label(r.iloc[1]) == "FE College",
        "'Academic Year / FE College' header",
        where,
    )
    labels = {clean_label(sheet.iat[header, col]): col for col in range(2, sheet.shape[1])}
    missing = sorted(set(_PERFORMANCE_COLUMNS) - set(labels))
    if missing:
        raise DfEValidationError(f"{where} is missing columns {missing}")
    year = ""
    records = []
    for index in range(header + 1, len(sheet)):
        first = clean_label(sheet.iat[index, 0])
        if _is_source_row(first):
            break
        if first:
            if not _YEAR_RE.match(first):
                raise DfEValidationError(f"Unrecognised academic year {first!r} in {where}")
            year = first
        label = clean_label(sheet.iat[index, 1])
        if not label:
            continue
        if not year:
            raise DfEValidationError(f"Row {label!r} has no academic year in {where}")
        code, name = _college_label(label, where)
        record = {"academic_year": year, "year_start": int(year[:4]), "college_code": code, "college": name}
        for source, target in _PERFORMANCE_COLUMNS.items():
            record[target] = _count(sheet.iat[index, labels[source]], f"{where}, {label} {year} {source}")
        records.append(record)
    return _validated_colleges(pd.DataFrame(records), where)
