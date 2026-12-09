"""ApprenticeshipsNI statistics (Department for the Economy), via NISRA PxStat and the Excel bulletin.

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

**The Excel bulletin** (``ApprenticeshipsNI statistics``, one workbook per quarterly edition) runs later than
the matrices. Five of its tables are read, located by title rather than sheet number: starts by level, starts
by level and type of provider (FE college or not), participants by level and sex for every quarter, and
participants by Local Government District and by parliamentary constituency at the latest quarter. The other
tables (age and gender, narrow STEM, framework, equality group, deprivation, leavers, qualifications) are not
read.

Update Frequency: Quarterly bulletin (January, April, July and October editions); PxStat lags it.
Geographic Coverage: Northern Ireland, 11 Local Government Districts, 18 Assembly Areas, 18 parliamentary
constituencies (bulletin only).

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
    - Bulletin participants are the workbook's occupancy: participants on provision on the last Friday of the
      quarter. The quarterly table is labelled by three-month span (``Feb-Apr 26``); the district and
      constituency tables are the latest quarter only, so they are a snapshot, not a series.
    - Bulletin starts tables mark the current academic year ``[p]``, "part year, until end" of the latest
      quarter; it is returned with ``part_year=True`` and is not comparable with a full year. The workbook
      labels no other figure provisional or revised. Its starts for 2024/25 equal the PxStat ``ALLAPPLGD``
      ApprenticeshipsNI start total for Northern Ireland; 2022/23 and 2023/24 differ slightly, so the workbook
      is a later vintage than the matrices for earlier years.
    - Constituencies carry no code in the workbook and the repository holds no constituency code list or
      constituency-to-district crosswalk: the constituency frame does not join to the district frames.
    - Suppressed bulletin cells (``-`` or ``#``) are ``NaN``, never zero.

Example:
    >>> from bolster.data_sources.dfe import apprenticeships_ni
    >>> df = apprenticeships_ni.get_occupancy_by_lgd()  # doctest: +SKIP
    >>> {"year", "lgd_code", "level_code", "occupancy"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, cast

import pandas as pd

from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import parse_sheet
from bolster.utils.geography import UnknownLGDError, lgd_code, lgd_name
from bolster.utils.text import clean_label
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import DfEDataNotFoundError, DfEValidationError

if TYPE_CHECKING:
    from bs4 import Tag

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


# ---------------------------------------------------------------------------
# Excel bulletin: latest starts and participants tables
# ---------------------------------------------------------------------------

_HUB_URL = "https://www.economy-ni.gov.uk/articles/apprenticeshipsni-statistics"
_PUBLICATION_HREF_RE = re.compile(r"apprenticeshipsni-statistics-([a-z]+)-(\d{4})-([a-z]+)-(\d{4})$")
_MONTH_NAMES = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_MONTHS = {name: number for number, name in enumerate(_MONTH_NAMES, start=1)}
_MONTH_ABBREVIATIONS = {name[:3].title(): number for name, number in _MONTHS.items()}

# Quarterly publication -- re-check weekly for a new edition.
_CACHE_TTL_HOURS = 24 * 7

_downloader = CachedDownloader("dfe_apprenticeships_ni", timeout=60)
download_file = bind_download_file(_downloader, DfEDataNotFoundError, _CACHE_TTL_HOURS)

_TITLE_PREFIX_RE = re.compile(r"^Table\s+\S+?:\s*", re.IGNORECASE)
_TITLE_NOTES_RE = re.compile(r"\s*,?\s*\[notes?[^\]]*\]\s*$", re.IGNORECASE)
_TITLE_PERIOD_RE = re.compile(r"\s*\([^()]*\)\s*$")
_TITLE_MONTH_RE = re.compile(r"\(([A-Za-z]+) (\d{4})\)")
_YEAR_RE = re.compile(r"^(\d{4})/(\d{2})( \[p\])?$")
_QUARTER_RE = re.compile(r"^([A-Z][a-z]{2})-([A-Z][a-z]{2}) (\d{2})$")
_PARTICIPANT_COLUMN_RE = re.compile(r"^(Overall|Level 2/3|Level 2|Level 3) (Total|Male|Female)$")
_PROVIDER_COLUMN_RE = re.compile(r"^(Level 2/3|Level 2|Level 3|Total) (Non-FE College|FE College|Total)$")

#: The publisher's cell markers for a withheld value.
_SUPPRESSED = {"-", "–", "#"}

# Table titles (without the "Table N:" prefix, notes or period), lower case.
_STARTS_LEVEL_TITLE = "apprenticeshipsni starts by level"
_STARTS_PROVIDER_TITLE = "apprenticeshipsni starts by level and type of provider"
_QUARTERLY_TITLE = "all participants on apprenticeshipsni by sex"
_LGD_TITLE = "all participants on apprenticeshipsni by local government district"
_CONSTITUENCY_TITLE = "all participants on apprenticeshipsni by parliamentary constituency"

#: Level code (as in the PxStat matrices) and label for each bulletin level heading.
_LEVELS = {
    "Level 2": ("Level2", "Level 2"),
    "Level 2/3": ("Level2-3", "Level 2/3"),
    "Level 3": ("Level3", "Level 3"),
    "Total": ("All", "All"),
    "Overall": ("All", "All"),
}
_SEX_CODES = {"Total": "ALL", "Male": "M", "Female": "F"}
_PROVIDER_CODES = {"Total": "ALL", "FE College": "FE", "Non-FE College": "NON_FE"}

#: Row label of the Northern Ireland total in the geography tables.
_TOTAL_LABEL = "Total"
#: Number of parliamentary constituencies in Northern Ireland.
_CONSTITUENCY_COUNT = 18
_GEOGRAPHY_LEVEL_COLUMNS = ["Level 2", "Level 2/3", "Level 3", "Total"]


def get_bulletin_url(force_refresh: bool = False) -> str:
    """Find the Excel tables of the latest ApprenticeshipsNI statistical bulletin.

    Reads the hub page, takes the publication whose slug ends at the latest month, and returns the first Excel
    file on it.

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
        raise DfEDataNotFoundError(f"Could not read the ApprenticeshipsNI statistics page: {exc}") from exc
    editions = {}
    for link in soup.find_all("a", href=True):
        href = str(cast("Tag", link)["href"])
        match = _PUBLICATION_HREF_RE.search(href.rstrip("/"))
        if match and match.group(3) in _MONTHS:
            editions[(int(match.group(4)), _MONTHS[match.group(3)])] = href
    if not editions:
        raise DfEDataNotFoundError(f"No ApprenticeshipsNI statistics publication is linked from {_HUB_URL}")
    publication = editions[max(editions)]
    page_url = publication if publication.startswith("http") else f"https://www.economy-ni.gov.uk{publication}"
    try:
        files = scrape_file_links(page_url, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as exc:
        raise DfEDataNotFoundError(f"Could not read the ApprenticeshipsNI publication page {page_url}: {exc}") from exc
    if not files:
        raise DfEDataNotFoundError(f"No Excel file on the ApprenticeshipsNI publication page {page_url}")
    return files[0]["url"]


def _normalise_title(title: object) -> str:
    """A sheet title without its ``Table N:`` prefix, notes and trailing period, lower case."""
    text = _TITLE_PREFIX_RE.sub("", clean_label(title))
    return _TITLE_PERIOD_RE.sub("", _TITLE_NOTES_RE.sub("", text)).lower()


def _sheet_titles(workbook: pd.ExcelFile) -> dict[str, str]:
    """Sheet name to table title as published, for every sheet whose first cell is a ``Table N:`` title."""
    titles = {}
    for sheet in workbook.sheet_names:
        first = parse_sheet(workbook, str(sheet), header=None, nrows=1, usecols=[0])
        text = clean_label(first.iat[0, 0]) if first.size else ""
        if _TITLE_PREFIX_RE.match(text):
            titles[str(sheet)] = text
    return titles


def _read_table(workbook: pd.ExcelFile, title: str) -> tuple[str, pd.DataFrame]:
    """The published title and raw cells of the one sheet whose table title matches ``title``.

    Raises:
        DfEDataNotFoundError: If no sheet, or more than one sheet, has that title.
    """
    matches = {sheet: found for sheet, found in _sheet_titles(workbook).items() if _normalise_title(found) == title}
    if not matches:
        raise DfEDataNotFoundError(f"No table titled {title!r} in the ApprenticeshipsNI workbook")
    if len(matches) > 1:
        raise DfEDataNotFoundError(f"Table title {title!r} matches several sheets: {list(matches)}")
    sheet, found = next(iter(matches.items()))
    return found, parse_sheet(workbook, sheet, header=None)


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
        raise DfEDataNotFoundError("The ApprenticeshipsNI workbook has no table sheets")
    return pd.DataFrame({"sheet": list(titles), "title": list(titles.values())})


def _count(value: object, where: str) -> float:
    """A published count; the publisher's withheld markers and blank cells become NaN, never zero.

    Raises:
        DfEValidationError: If the cell is neither a number nor a withheld marker, or is negative.
    """
    if isinstance(value, str):
        if value.strip() in _SUPPRESSED:
            return float("nan")
        raise DfEValidationError(f"Unexpected non-numeric value {value!r} in {where}")
    if pd.isna(value):
        return float("nan")
    number = float(cast("float", value))
    if number < 0:
        raise DfEValidationError(f"Negative value {value!r} in {where}")
    return number


def _header(sheet: pd.DataFrame, first_label: str, where: str) -> tuple[int, dict[int, str]]:
    """Index of the header row whose first cell is ``first_label``, and its column labels by column index."""
    for index in range(len(sheet)):
        if clean_label(sheet.iat[index, 0]) == first_label:
            labels = {col: clean_label(sheet.iat[index, col]) for col in range(1, sheet.shape[1])}
            return index, {col: label for col, label in labels.items() if label}
    raise DfEValidationError(f"Could not find the {first_label!r} header row in {where}")


def _body_rows(sheet: pd.DataFrame, header: int) -> Iterator[tuple[int, str]]:
    """Row index and first-cell label of each data row below the header, up to a blank row or a source line."""
    for index in range(header + 1, len(sheet)):
        label = clean_label(sheet.iat[index, 0])
        if not label or label.lower().startswith("source:"):
            return
        yield index, label


def _validate_bulletin(df: pd.DataFrame, key: list[str], where: str) -> pd.DataFrame:
    """Check a bulletin frame is non-empty with a unique key (cells are already checked non-negative)."""
    if df.empty:
        raise DfEValidationError(f"No data rows in {where}")
    if df.duplicated(subset=key).any():
        raise DfEValidationError(f"Duplicate rows for key {key} in {where}")
    return df.reset_index(drop=True)


def _parse_year(label: str, where: str) -> tuple[str, int, bool]:
    match = _YEAR_RE.match(label)
    if not match:
        raise DfEValidationError(f"Unrecognised academic year {label!r} in {where}")
    start = int(match.group(1))
    return f"{start}/{match.group(2)}", start, match.group(3) is not None


def _starts_frame(
    sheet: pd.DataFrame, where: str, column_keys: Callable[[str], dict[str, str]], expected: int
) -> pd.DataFrame:
    """Academic years down the side, one measure per column; returned long with the keys ``column_keys`` names."""
    header, labels = _header(sheet, "Academic Year", where)
    if len(labels) != expected:
        raise DfEValidationError(
            f"{where} has {len(labels)} data columns, expected {expected}: {list(labels.values())}"
        )
    columns = {col: column_keys(label) for col, label in labels.items()}
    records = []
    years: list[int] = []
    for index, label in _body_rows(sheet, header):
        academic_year, start, part = _parse_year(label, where)
        years.append(start)
        for col, keys in columns.items():
            records.append(
                {
                    "academic_year": academic_year,
                    "year_start": start,
                    "part_year": part,
                    **keys,
                    "starts": _count(sheet.iat[index, col], f"{where}, {label} {labels[col]}"),
                }
            )
    if any(later - earlier != 1 for earlier, later in zip(years, years[1:], strict=False)):
        raise DfEValidationError(f"Academic years are not consecutive in {where}: {years}")
    return pd.DataFrame(records)


def get_bulletin_starts_by_level(force_refresh: bool = False) -> pd.DataFrame:
    """ApprenticeshipsNI starts by level for each academic year, from the latest bulletin.

    A start is a participant starting ApprenticeshipsNI who is on provision for more than 28 days; rejoins are
    excluded.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year`` (``"2025/26"``), ``year_start``, ``part_year`` (True for the year the
        workbook marks ``[p]``, which is incomplete: it runs to the end of the latest quarter), ``level_code``
        (``Level2``, ``Level2-3``, ``Level3``, ``All`` as in the PxStat matrices), ``level`` and ``starts``.
        Suppressed cells are ``NaN``.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    found, sheet = _read_table(_open(force_refresh), _STARTS_LEVEL_TITLE)
    where = f"table {found!r}"

    def keys(label: str) -> dict[str, str]:
        if label not in _LEVELS or label == "Overall":
            raise DfEValidationError(f"Unrecognised level column {label!r} in {where}")
        code, name = _LEVELS[label]
        return {"level_code": code, "level": name}

    df = _starts_frame(sheet, where, keys, expected=4)
    return _validate_bulletin(df, ["academic_year", "level_code"], where)


def get_bulletin_starts_by_provider(force_refresh: bool = False) -> pd.DataFrame:
    """ApprenticeshipsNI starts by level and type of provider for each academic year, from the latest bulletin.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``part_year`` (as in
        :func:`get_bulletin_starts_by_level`), ``level_code`` (``Level2``, ``Level2-3``, ``Level3``, ``All``),
        ``level``, ``provider_code`` (``FE`` for FE college, ``NON_FE`` for any other provider, ``ALL`` for
        both) and ``starts``. The ``All`` level with ``ALL`` provider is the published overall total.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    found, sheet = _read_table(_open(force_refresh), _STARTS_PROVIDER_TITLE)
    where = f"table {found!r}"

    def keys(label: str) -> dict[str, str]:
        if label == "Overall Total":
            return {"level_code": "All", "level": "All", "provider_code": "ALL"}
        match = _PROVIDER_COLUMN_RE.match(label)
        if not match:
            raise DfEValidationError(f"Unrecognised level and provider column {label!r} in {where}")
        code, name = _LEVELS[match.group(1)]
        return {"level_code": code, "level": name, "provider_code": _PROVIDER_CODES[match.group(2)]}

    df = _starts_frame(sheet, where, keys, expected=12)
    return _validate_bulletin(df, ["academic_year", "level_code", "provider_code"], where)


def _quarter(label: str, where: str) -> str:
    """Month the quarter ends (``"2026-04"``) for a ``Feb-Apr 26`` label, which must span three months."""
    match = _QUARTER_RE.match(label)
    if not match or match.group(1) not in _MONTH_ABBREVIATIONS or match.group(2) not in _MONTH_ABBREVIATIONS:
        raise DfEValidationError(f"Unrecognised quarter {label!r} in {where}")
    first, last = _MONTH_ABBREVIATIONS[match.group(1)], _MONTH_ABBREVIATIONS[match.group(2)]
    if (last - first) % 12 != 2:
        raise DfEValidationError(f"Quarter {label!r} does not span three months in {where}")
    return f"{2000 + int(match.group(3))}-{last:02d}"


def get_participants_by_quarter(force_refresh: bool = False) -> pd.DataFrame:
    """All participants on ApprenticeshipsNI by level and sex for every quarter, from the latest bulletin.

    Participants are the workbook's occupancy: those on provision on the last Friday of the quarter. The
    workbook labels quarters by their three months (``Feb-Apr 26``); it carries no monthly series.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``quarter`` (as published), ``quarter_end_month`` (``"2026-04"``), ``level_code``
        (``Level2``, ``Level2-3``, ``Level3``, ``All``), ``level``, ``sex_code`` (``M``, ``F``, ``ALL``) and
        ``participants`` (``NaN`` where suppressed).

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected, or quarters are not consecutive.
    """
    found, sheet = _read_table(_open(force_refresh), _QUARTERLY_TITLE)
    where = f"table {found!r}"
    header, labels = _header(sheet, "Quarter", where)
    columns = {}
    for col, label in labels.items():
        match = _PARTICIPANT_COLUMN_RE.match(label)
        if not match:
            raise DfEValidationError(f"Unrecognised level and sex column {label!r} in {where}")
        code, name = _LEVELS[match.group(1)]
        columns[col] = {"level_code": code, "level": name, "sex_code": _SEX_CODES[match.group(2)]}
    if len(columns) != 12:
        raise DfEValidationError(f"{where} has {len(columns)} data columns, expected 12: {list(labels.values())}")
    records = []
    ends = []
    for index, label in _body_rows(sheet, header):
        end = _quarter(label, where)
        ends.append(int(end[:4]) * 12 + int(end[5:]))
        for col, keys in columns.items():
            records.append(
                {
                    "quarter": label,
                    "quarter_end_month": end,
                    **keys,
                    "participants": _count(sheet.iat[index, col], f"{where}, {label} {labels[col]}"),
                }
            )
    if any(later - earlier != 3 for earlier, later in zip(ends, ends[1:], strict=False)):
        raise DfEValidationError(f"Quarters are not consecutive in {where}")
    return _validate_bulletin(pd.DataFrame(records), ["quarter", "level_code", "sex_code"], where)


def _reference_month(title: str, where: str) -> str:
    """Month the snapshot refers to (``"2026-04"``), from the ``(April 2026)`` in the table title."""
    match = _TITLE_MONTH_RE.search(title)
    if not match or match.group(1).lower() not in _MONTHS:
        raise DfEValidationError(f"No reference month such as '(April 2026)' in the title of {where}")
    return f"{match.group(2)}-{_MONTHS[match.group(1).lower()]:02d}"


def _geography_table(
    title: str,
    first_label: str,
    id_columns: list[str],
    identify: Callable[[str, str], tuple[str, ...]],
    force_refresh: bool,
) -> pd.DataFrame:
    """Participants by a geography (rows) and level (columns) at the snapshot month in the table title.

    ``identify`` maps a row label to the values of ``id_columns`` for that row.
    """
    found, sheet = _read_table(_open(force_refresh), title)
    where = f"table {found!r}"
    month = _reference_month(found, where)
    header, labels = _header(sheet, first_label, where)
    if list(labels.values()) != _GEOGRAPHY_LEVEL_COLUMNS:
        raise DfEValidationError(f"{where} has columns {list(labels.values())}, expected {_GEOGRAPHY_LEVEL_COLUMNS}")
    records = []
    for index, label in _body_rows(sheet, header):
        ids = dict(zip(id_columns, identify(label, where), strict=True))
        for col, heading in labels.items():
            code, name = _LEVELS[heading]
            records.append(
                {
                    "reference_month": month,
                    **ids,
                    "level_code": code,
                    "level": name,
                    "participants": _count(sheet.iat[index, col], f"{where}, {label} {heading}"),
                }
            )
    return _validate_bulletin(pd.DataFrame(records), ["reference_month", id_columns[0], "level_code"], where)


def _lgd_identity(label: str, where: str) -> tuple[str, ...]:
    if label == _TOTAL_LABEL:
        return NI_CODE, "Northern Ireland"
    if label == "Unknown":
        return UNKNOWN_CODE, "Unknown"
    try:
        code = lgd_code(label)
    except UnknownLGDError as exc:
        raise DfEValidationError(f"Unrecognised district {label!r} in {where}") from exc
    return code, lgd_name(code)


def _constituency_identity(label: str, where: str) -> tuple[str, ...]:
    return ("Northern Ireland" if label == _TOTAL_LABEL else label,)


def get_participants_by_lgd(force_refresh: bool = False) -> pd.DataFrame:
    """All participants on ApprenticeshipsNI by Local Government District and level, latest quarter.

    A snapshot at the month in the table title (the last Friday of the quarter ending then). The district is
    where the participant lives, from their home postcode, which may differ from where they work.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``reference_month`` (``"2026-04"``), ``lgd_code`` (``N09000001``..``N09000011``, plus
        ``N92000002`` for Northern Ireland and ``Unknown`` for postcodes that could not be placed), ``lgd``,
        ``level_code`` (``Level2``, ``Level2-3``, ``Level3``, ``All``), ``level`` and ``participants``. The
        Northern Ireland total includes the ``Unknown`` row.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout, a district or a value is not as expected.
    """
    df = _geography_table(_LGD_TITLE, "Local Government District", ["lgd_code", "lgd"], _lgd_identity, force_refresh)
    districts = set(df["lgd_code"]) - {NI_CODE, UNKNOWN_CODE}
    if len(districts) != 11:
        raise DfEValidationError(f"Expected 11 districts in the participants by district table, found {len(districts)}")
    return df


def get_participants_by_constituency(force_refresh: bool = False) -> pd.DataFrame:
    """All participants on ApprenticeshipsNI by parliamentary constituency and level, latest quarter.

    Same snapshot as :func:`get_participants_by_lgd`. The workbook gives no constituency codes and this package
    holds no constituency-to-district crosswalk, so this frame does not join to the district frames.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``reference_month``, ``constituency`` (as published, so capitalisation such as
        ``"Belfast South And Mid Down"`` is the publisher's; ``"Unknown"`` for unplaced postcodes and
        ``"Northern Ireland"`` for the total), ``level_code``, ``level`` and ``participants``.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    df = _geography_table(
        _CONSTITUENCY_TITLE, "Parliamentary Constituency", ["constituency"], _constituency_identity, force_refresh
    )
    constituencies = set(df["constituency"]) - {"Northern Ireland", "Unknown"}
    if len(constituencies) != _CONSTITUENCY_COUNT:
        raise DfEValidationError(
            f"Expected {_CONSTITUENCY_COUNT} constituencies in the participants by constituency table, "
            f"found {len(constituencies)}"
        )
    return df
