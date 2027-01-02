"""Traineeships (Level 2) in Northern Ireland, from the Department for the Economy's Excel tables.

Traineeships (Level 2) are the Department for the Economy's work-based pathway for 16 to 24 year olds,
delivered by the six Further Education colleges. The department publishes one workbook of tables per academic
year (33 sheets). The data is not in NISRA PxStat, so the workbook is the source; its link is discovered from
the publication hub page and never guessed.

Twenty-one of the workbook's tables are read, each located by its title rather than its sheet name:

``Starts`` (A tables, five academic years)
    by FE college, sex, age group, STEM indicator, deprivation quintile, Local Government District and
    expected programme length.
``Participants`` (B tables, four academic years)
    by sex and by Local Government District, and (S tables, five academic years) by dependants, disability,
    ethnicity, marital status, religion brought up in, religious belief and sexual orientation.
``Leavers`` (B9)
    grouped reasons for leaving the programme.
``Performance`` (C1)
    retention, achievement and success rates of final year students on the Traineeship qualification, its
    vocational main component (C2) and Essential Skills literacy and numeracy by level (C3, C4).

Not read: framework (A4, B4; 38 framework names that change between years), parliamentary constituency (A8,
B8; the 2025/26 columns use revised boundaries and the workbook gives no constituency codes), participants by
age, STEM and deprivation (B3, B5, B6; the same cuts as the starts tables) and participants by college and year
on programme (B1; 2025/26 only).

Update Frequency: Annual (December, for the academic year that has just ended).
Geographic Coverage: Northern Ireland; the district table covers NI-domiciled students only.

Data Source:
    **Publication hub**: https://www.economy-ni.gov.uk/articles/traineeships-level-2-ni-statistics

    **Technical notes**: https://datavis.nisra.gov.uk/economy/TraineeshipsNI-tech-notes.html

Notes:
    - A start is a student who started a Traineeship in the academic year; a participant is a student enrolled
      on a Traineeship during it (starts plus those continuing into a second year). Counts are of students,
      not enrolments.
    - Counts are rounded to the nearest 5 (0, 1 and 2 become 0), so rows and columns may not sum to the
      published total. Percentages (``share_pct``) are the publisher's, calculated on unrounded data.
    - The workbook marks no year provisional: the data is "correct as at October" after the year ends. The
      latest year in every table must be the year the publication page names, otherwise
      :class:`~bolster.data_sources.dfe._base.DfEValidationError` is raised.
    - Cells the publisher withholds (``-``, ``#``) come through as ``NaN``, never zero. The edition read at
      the time of writing has none.
    - Academic years (August to July) do not reconcile with the financial or calendar years used by other
      series, and starts here are students, not the enrolments counted by
      :mod:`~bolster.data_sources.dfe.further_education_activity` nor the apprenticeship starts in
      :mod:`~bolster.data_sources.dfe.apprenticeships_ni`.

Example:
    >>> from bolster.data_sources.dfe import traineeships_ni
    >>> df = traineeships_ni.get_starts_by("sex")  # doctest: +SKIP
    >>> {"academic_year", "sex_code", "starts", "share_pct"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, cast

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import (
    body_rows,
    header_row,
    normalise_title,
    parse_count,
    read_table_by_title,
    sheet_titles,
)
from bolster.utils.geography import UnknownLGDError, lgd_code, lgd_name
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import DfEDataNotFoundError, DfEValidationError

if TYPE_CHECKING:
    from bs4 import Tag

logger = logging.getLogger(__name__)

_HUB_URL = "https://www.economy-ni.gov.uk/articles/traineeships-level-2-ni-statistics"
_SITE = "https://www.economy-ni.gov.uk"
_PUBLICATION_HREF_RE = re.compile(r"traineeships?-[a-z0-9-]*academic-year-(\d{4})(\d{2})$")

# Annual publication -- re-check weekly for a new edition.
_CACHE_TTL_HOURS = 24 * 7

_downloader = CachedDownloader("dfe_traineeships_ni", timeout=60)
download_file = bind_download_file(_downloader, DfEDataNotFoundError, _CACHE_TTL_HOURS)

#: Geography code of the Northern Ireland total row.
NI_CODE = "N92000002"
_DISTRICT_COUNT = 11
_TOTAL_LABEL = "Total"
#: The publisher's cell markers for a withheld value.
_SUPPRESSED = {"-", "–", "#"}

_TITLE_PREFIX_RE = re.compile(r"^Table\s+\S+?:\s*", re.IGNORECASE)
_TITLE_NOTES_RE = re.compile(r"\s*,?\s*\[notes?[^\]]*\]\s*$", re.IGNORECASE)
_TITLE_PERIOD_RE = re.compile(r"\s*,?\s*academic years?\s+[\d/]+(?:\s+to\s+[\d/]+)?\s*$", re.IGNORECASE)
_YEAR_COLUMN_RE = re.compile(r"^(\d{4})/(\d{2}) \((No\.|%)\)$")

_SEX_CODES = {"Total": "ALL", "Male": "M", "Female": "F"}


def _identify_label(column: str) -> Callable[[str, str], dict[str, str]]:
    return lambda label, where: {column: label}


def _identify_sex(label: str, where: str) -> dict[str, str]:
    if label not in _SEX_CODES:
        raise DfEValidationError(f"Unrecognised sex {label!r} in {where}")
    return {"sex_code": _SEX_CODES[label], "sex": label}


def _identify_lgd(label: str, where: str) -> dict[str, str]:
    if label == _TOTAL_LABEL:
        return {"lgd_code": NI_CODE, "lgd": "Northern Ireland"}
    try:
        code = lgd_code(label)
    except UnknownLGDError as exc:
        raise DfEValidationError(f"Unrecognised district {label!r} in {where}") from exc
    return {"lgd_code": code, "lgd": lgd_name(code)}


#: Dimension -> (table title, label of the first header cell, identifier of a row's label).
_STARTS: dict[str, tuple[str, str, Callable[[str, str], dict[str, str]]]] = {
    "college": ("traineeship starts by further education (fe) college", "FE College", _identify_label("college")),
    "sex": ("traineeship starts by sex", "Sex", _identify_sex),
    "age_group": ("traineeship starts by age group", "Age Group", _identify_label("age_group")),
    "stem": ("traineeship starts by stem indicator", "STEM Indicator", _identify_label("stem_indicator")),
    "deprivation": (
        "northern ireland domiciled traineeship starts by deprivation quintile",
        "Deprivation Quintile",
        _identify_label("deprivation_quintile"),
    ),
    "lgd": (
        "northern ireland domiciled traineeship starts by local government district",
        "Local Government District",
        _identify_lgd,
    ),
    "programme_length": (
        "traineeship starts by programme length",
        "Expected Length",
        _identify_label("expected_length"),
    ),
}
_PARTICIPANTS: dict[str, tuple[str, str, Callable[[str, str], dict[str, str]]]] = {
    "sex": ("traineeship participants by sex", "Sex", _identify_sex),
    "lgd": (
        "northern ireland domiciled traineeship participants by local government district",
        "Local Government District",
        _identify_lgd,
    ),
    **{
        dimension: (title, header, _identify_label(dimension))
        for dimension, title, header in (
            ("dependants", "traineeship participants by dependents", "Dependants"),
            ("disability", "self-reported disability status of traineeship participants", "Disability Status"),
            ("ethnicity", "ethnicity of traineeship participants", "Ethnicity"),
            ("marital_status", "marital status of traineeship participants", "Marital Status"),
            ("religion_brought_up", "religion brought up of traineeship participants", "Religion Brought Up In"),
            ("religious_belief", "religious belief of traineeship participants", "Religious Belief"),
            ("sexual_orientation", "sexual orientation of traineeship participants", "Sexual Orientation"),
        )
    },
}
_LEAVERS_TITLE = "grouped reasons for leaving the traineeship programme"
_PERFORMANCE_TITLE = "performance rates for traineeship qualification of final year traineeship students"
_PERFORMANCE_COLUMNS = {
    "Final Year Students (No.)": "final_year_students",
    "Final Year Completers (No.)": "final_year_completers",
    "Final Year Diploma (No.)": "final_year_diploma",
    "Final Year Certificate (No.)": "final_year_certificate",
    "Final Year Award (No.)": "final_year_award",
    "Final Year Components (No.)": "final_year_components",
    "Retention Rate (%)": "retention_rate_pct",
    "Achievement Rate (%)": "achievement_rate_pct",
    "Success Rate (%)": "success_rate_pct",
}

_VOCATIONAL_TITLE = "performance rates for vocational qualification (main component) of final year traineeship students"
_VOCATIONAL_COLUMNS = {
    "Final Year Students (No.)": "final_year_students",
    "Final Year Completers (No.)": "final_year_completers",
    "Final Year Full Achievement (No.)": "final_year_full_achievement",
    "Final Year Partial Achievement (No.)": "final_year_partial_achievement",
    "Retention Rate (%)": "retention_rate_pct",
    "Achievement Rate (%)": "achievement_rate_pct",
    "Success Rate (%)": "success_rate_pct",
}
_ESSENTIAL_SKILLS_TITLE = "performance rates of final year essential skills {} traineeship enrolments by level"
_ESSENTIAL_SKILLS_COLUMNS = {
    "Final year Enrolments (No.)": "final_year_enrolments",
    "Final year Completions (No.)": "final_year_completions",
    "Qualifications - Full (No.)": "full_qualifications",
    "Qualifications - Partial (No.)": "partial_qualifications",
    "Retention rate (%)": "retention_rate_pct",
    "Achievement rate (%)": "achievement_rate_pct",
    "Success rate (%)": "success_rate_pct",
}

#: Dimensions accepted by :func:`get_starts_by`.
STARTS_DIMENSIONS = tuple(_STARTS)
#: Dimensions accepted by :func:`get_participants_by`.
PARTICIPANTS_DIMENSIONS = tuple(_PARTICIPANTS)


def _locate(force_refresh: bool = False) -> tuple[str, str]:
    """URL of the latest workbook and the academic year (``"2025/26"``) its publication page is for.

    Raises:
        DfEDataNotFoundError: If no publication, or no Excel file on it, can be found.
    """
    try:
        soup = fetch_soup(_HUB_URL, force_refresh=force_refresh)
    except Exception as exc:
        raise DfEDataNotFoundError(f"Could not read the Traineeships statistics page: {exc}") from exc
    editions: dict[int, str] = {}
    for link in soup.find_all("a", href=True):
        href = str(cast("Tag", link)["href"])
        match = _PUBLICATION_HREF_RE.search(href.rstrip("/"))
        if match and int(match.group(2)) == (int(match.group(1)) + 1) % 100:
            editions[int(match.group(1))] = href
    if not editions:
        raise DfEDataNotFoundError(f"No Traineeships publication is linked from {_HUB_URL}")
    start = max(editions)
    href = editions[start]
    page_url = href if href.startswith("http") else f"{_SITE}{href}"
    try:
        files = scrape_file_links(page_url, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as exc:
        raise DfEDataNotFoundError(f"Could not read the Traineeships publication page {page_url}: {exc}") from exc
    if not files:
        raise DfEDataNotFoundError(f"No Excel file on the Traineeships publication page {page_url}")
    return files[0]["url"], f"{start}/{(start + 1) % 100:02d}"


def get_workbook_url(force_refresh: bool = False) -> str:
    """Find the Excel tables of the latest Traineeships (Level 2) publication.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the workbook.

    Raises:
        DfEDataNotFoundError: If no publication or no Excel file can be found.
    """
    return _locate(force_refresh)[0]


def _normalise_title(title: object) -> str:
    """A sheet title without its ``Table N:`` prefix, notes and period, lower case."""
    return normalise_title(title, prefix_re=_TITLE_PREFIX_RE, notes_re=_TITLE_NOTES_RE, period_re=_TITLE_PERIOD_RE)


def _sheet_titles(workbook: pd.ExcelFile) -> dict[str, str]:
    """Sheet name to table title as published, for every sheet whose first cell is a ``Table N:`` title."""
    return sheet_titles(workbook, title_re=_TITLE_PREFIX_RE)


def _open(force_refresh: bool) -> tuple[pd.ExcelFile, str]:
    url, edition = _locate(force_refresh)
    return load_workbook(url, download_file, force_refresh=force_refresh), edition


def _read_table(workbook: pd.ExcelFile, title: str) -> tuple[str, pd.DataFrame]:
    """The published title and raw cells of the one sheet whose table title matches ``title``.

    Raises:
        DfEDataNotFoundError: If no sheet, or more than one sheet, has that title.
    """
    return read_table_by_title(
        workbook,
        title,
        title_re=_TITLE_PREFIX_RE,
        normalise=_normalise_title,
        error_cls=DfEDataNotFoundError,
        workbook_name="Traineeships",
        # "None" is a published religion category, not a blank cell
        keep_default_na=False,
        na_values=[""],
    )


def list_tables(force_refresh: bool = False) -> pd.DataFrame:
    """Every table in the latest Traineeships workbook.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``sheet`` (the sheet name) and ``title`` (the table title as published).

    Raises:
        DfEDataNotFoundError: If the workbook cannot be found or has no table sheets.
    """
    titles = _sheet_titles(_open(force_refresh)[0])
    if not titles:
        raise DfEDataNotFoundError("The Traineeships workbook has no table sheets")
    return pd.DataFrame({"sheet": list(titles), "title": list(titles.values())})


def _count(value: object, where: str) -> float:
    """A published number; the publisher's withheld markers and blank cells become NaN, never zero.

    Raises:
        DfEValidationError: If the cell is neither a number nor a withheld marker, or is negative.
    """
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=DfEValidationError)


def _header(sheet: pd.DataFrame, first_label: str, where: str) -> tuple[int, dict[int, str]]:
    """Index of the header row whose first cell is ``first_label``, and its column labels by column index."""
    return header_row(sheet, first_label, where, error_cls=DfEValidationError)


def _body_rows(sheet: pd.DataFrame, header: int) -> Iterator[tuple[int, str]]:
    """Row index and first-cell label of each data row below the header, up to a blank row or a source line."""
    return body_rows(sheet, header)


def _year_columns(labels: dict[int, str], edition: str, where: str) -> dict[str, tuple[int, int]]:
    """Academic year to its (number column, percentage column) from ``2024/25 (No.)`` / ``2024/25 (%)`` headers.

    Raises:
        DfEValidationError: If a header is not of that form, a year lacks one of the pair, years are not
            consecutive, or the last year is not ``edition``.
    """
    found: dict[str, dict[str, int]] = {}
    for col, label in labels.items():
        match = _YEAR_COLUMN_RE.match(label)
        if not match:
            raise DfEValidationError(f"Unrecognised column {label!r} in {where}")
        found.setdefault(f"{match.group(1)}/{match.group(2)}", {})[match.group(3)] = col
    if any(set(pair) != {"No.", "%"} for pair in found.values()):
        raise DfEValidationError(
            f"{where} needs a number and a percentage column for each year: {list(labels.values())}"
        )
    starts = [int(year[:4]) for year in found]
    if any(later - earlier != 1 for earlier, later in zip(starts, starts[1:], strict=False)):
        raise DfEValidationError(f"Academic years are not consecutive in {where}: {list(found)}")
    if list(found)[-1] != edition:
        raise DfEValidationError(
            f"The latest year in {where} is {list(found)[-1]}, but the publication is for {edition}"
        )
    return {year: (pair["No."], pair["%"]) for year, pair in found.items()}


def _validated(df: pd.DataFrame, key: list[str], where: str) -> pd.DataFrame:
    """Check a frame is non-empty with a unique key."""
    if df.empty:
        raise DfEValidationError(f"No data rows in {where}")
    if df.duplicated(subset=key).any():
        raise DfEValidationError(f"Duplicate rows for key {key} in {where}")
    return df.reset_index(drop=True)


def _yearly_table(
    workbook: pd.ExcelFile,
    edition: str,
    title: str,
    first_label: str,
    identify: Callable[[str, str], dict[str, str]],
    value_name: str,
) -> pd.DataFrame:
    """A table with one row per category and a number/percentage column pair per academic year, long."""
    found, sheet = _read_table(workbook, title)
    where = f"table {found!r}"
    header, labels = _header(sheet, first_label, where)
    years = _year_columns(labels, edition, where)
    records = []
    totals = 0
    for index, label in _body_rows(sheet, header):
        ids = identify(label, where)
        totals += label == _TOTAL_LABEL
        for year, (number, share) in years.items():
            records.append(
                {
                    "academic_year": year,
                    "year_start": int(year[:4]),
                    **ids,
                    value_name: _count(sheet.iat[index, number], f"{where}, {label} {year}"),
                    "share_pct": _count(sheet.iat[index, share], f"{where}, {label} {year} (%)"),
                }
            )
    if totals != 1:
        raise DfEValidationError(f"{where} has {totals} {_TOTAL_LABEL!r} rows, expected 1")
    df = pd.DataFrame(records)
    columns = list(df.columns)
    key = [c for c in columns[: columns.index(value_name)] if c != "year_start"]
    return _validated(df, key, where)


def _select(df: pd.DataFrame, academic_year: str | None, by: str) -> pd.DataFrame:
    """Rows of ``academic_year`` only, or all rows when it is None.

    Raises:
        DfEDataNotFoundError: If ``academic_year`` is not in the table; no other year is substituted.
    """
    if academic_year is None:
        return df
    selected = df[df["academic_year"] == academic_year]
    if selected.empty:
        raise DfEDataNotFoundError(
            f"Academic year {academic_year!r} is not published for {by!r}; available: {sorted(set(df['academic_year']))}"
        )
    return selected.reset_index(drop=True)


def _district_check(df: pd.DataFrame, where: str) -> None:
    districts = set(df["lgd_code"]) - {NI_CODE}
    if len(districts) != _DISTRICT_COUNT:
        raise DfEValidationError(f"Expected {_DISTRICT_COUNT} districts in {where}, found {len(districts)}")


def get_starts_by(by: str, academic_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Traineeship starts by one dimension for every published academic year, from the latest workbook.

    Args:
        by: One of :data:`STARTS_DIMENSIONS`: ``college`` (FE college), ``sex``, ``age_group`` (age on 1 July
            of the previous academic year), ``stem`` (broad STEM, narrow STEM and non-STEM; narrow is a subset
            of broad), ``deprivation`` (NIMDM 2017 quintile), ``lgd`` (Local Government District, NI domiciles
            only) or ``programme_length`` (expected length, one or two years).
        academic_year: Return only this year (``"2025/26"``); an unpublished year raises.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year`` (``"2025/26"``), ``year_start``, the category columns (``college``;
        ``sex_code`` ``M``/``F``/``ALL`` and ``sex``; ``age_group``; ``stem_indicator``;
        ``deprivation_quintile``; ``lgd_code`` and ``lgd``, as in :mod:`~bolster.data_sources.dfe.apprenticeships_ni`,
        with ``N92000002`` the NI-domiciled total; or ``expected_length``), ``starts`` (rounded to 5, ``NaN``
        if withheld) and ``share_pct`` (the publisher's percentage of the year's total). Each table's own
        ``Total`` row is kept (``All`` / ``ALL`` / ``N92000002`` / ``Total``).

    Raises:
        ValueError: If ``by`` is not a known dimension.
        DfEDataNotFoundError: If the workbook or table cannot be found, or ``academic_year`` is not published.
        DfEValidationError: If the table layout, a district or a value is not as expected.
    """
    return _dimension(_STARTS, "starts", by, academic_year, force_refresh)


def get_participants_by(by: str, academic_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Traineeship participants (students enrolled during the year) by one dimension, latest workbook.

    Sex and district cover four academic years; the equality dimensions cover five.

    Args:
        by: One of :data:`PARTICIPANTS_DIMENSIONS`: ``sex``, ``lgd`` (NI domiciles only), ``dependants``,
            ``disability``, ``ethnicity``, ``marital_status``, ``religion_brought_up``, ``religious_belief`` or
            ``sexual_orientation``. The category column of an equality dimension is named after it.
        academic_year: Return only this year; an unpublished year raises.
        force_refresh: Bypass the page and download caches.

    Returns:
        As :func:`get_starts_by` with a ``participants`` column in place of ``starts``.

    Raises:
        ValueError: If ``by`` is not a known dimension.
        DfEDataNotFoundError: If the workbook or table cannot be found, or ``academic_year`` is not published.
        DfEValidationError: If the table layout, a district or a value is not as expected.
    """
    return _dimension(_PARTICIPANTS, "participants", by, academic_year, force_refresh)


def _dimension(
    specs: dict[str, tuple[str, str, Callable[[str, str], dict[str, str]]]],
    value_name: str,
    by: str,
    academic_year: str | None,
    force_refresh: bool,
) -> pd.DataFrame:
    if by not in specs:
        raise ValueError(f"Unknown dimension {by!r}; choose from {list(specs)}")
    title, first_label, identify = specs[by]
    workbook, edition = _open(force_refresh)
    df = _yearly_table(workbook, edition, title, first_label, identify, value_name)
    if by == "lgd":
        _district_check(df, f"the {value_name} by district table")
    return _select(df, academic_year, by)


def get_leaving_reasons(academic_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Grouped reasons students left the Traineeship programme, for every published academic year.

    Args:
        academic_year: Return only this year; an unpublished year raises.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``reason`` (``College Terminated``, ``Student
        Educational Reasons``, ``Employment Reasons``, ``Student Personal Reasons``, ``Other``, ``Unknown``
        and the table's ``Total``), ``leavers`` and ``share_pct``.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found, or ``academic_year`` is not published.
        DfEValidationError: If the table layout or a value is not as expected.
    """
    workbook, edition = _open(force_refresh)
    df = _yearly_table(workbook, edition, _LEAVERS_TITLE, "Reason for Leaving", _identify_label("reason"), "leavers")
    return _select(df, academic_year, "leaving reasons")


def get_performance_rates(force_refresh: bool = False) -> pd.DataFrame:
    """Performance of final year students on the Traineeship qualification, for the latest year.

    Retention is the share of final year students who complete, achievement the share of completers who gain
    the qualification, and success the share of final year students who complete and gain it. Students who
    transferred are excluded by the publisher. The workbook carries the latest academic year only.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``final_year_students``, ``final_year_completers``,
        ``final_year_diploma``, ``final_year_certificate``, ``final_year_award``, ``final_year_components``
        (counts rounded to 5) and ``retention_rate_pct``, ``achievement_rate_pct``, ``success_rate_pct``
        (the publisher's percentages).

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected, or its year is not the
            publication's year.
    """
    workbook, edition = _open(force_refresh)
    return _performance_table(workbook, edition, _PERFORMANCE_TITLE, _PERFORMANCE_COLUMNS)


def get_vocational_performance_rates(force_refresh: bool = False) -> pd.DataFrame:
    """Performance of final year Traineeship students on the vocational qualification (main component).

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        As :func:`get_performance_rates`, with ``final_year_full_achievement`` and
        ``final_year_partial_achievement`` in place of the diploma, certificate, award and component counts.

    Raises:
        DfEDataNotFoundError: If the workbook or table cannot be found.
        DfEValidationError: If the table layout or a value is not as expected, or its year is not the
            publication's year.
    """
    workbook, edition = _open(force_refresh)
    return _performance_table(workbook, edition, _VOCATIONAL_TITLE, _VOCATIONAL_COLUMNS)


def _performance_table(workbook: pd.ExcelFile, edition: str, title: str, columns: dict[str, str]) -> pd.DataFrame:
    """A single-year table whose one data row is labelled with the academic year."""
    found, sheet = _read_table(workbook, title)
    where = f"table {found!r}"
    header, labels = _header(sheet, "Academic Year", where)
    records = []
    for index, label in _body_rows(sheet, header):
        if label != edition:
            raise DfEValidationError(f"{where} is for {label!r}, but the publication is for {edition}")
        records.append(
            {"academic_year": label, "year_start": int(label[:4]), **_rates(sheet, index, labels, columns, where)}
        )
    return _validated(pd.DataFrame(records), ["academic_year"], where)


def _rates(
    sheet: pd.DataFrame, index: int, labels: dict[int, str], columns: dict[str, str], where: str
) -> dict[str, float]:
    """The values of one row, keyed by output column name.

    Raises:
        DfEValidationError: If the table's columns are not exactly ``columns``.
    """
    if sorted(labels.values()) != sorted(columns):
        raise DfEValidationError(f"{where} has columns {list(labels.values())}, expected {list(columns)}")
    return {columns[name]: _count(sheet.iat[index, col], f"{where}, {name}") for col, name in labels.items()}


def get_essential_skills_performance(force_refresh: bool = False) -> pd.DataFrame:
    """Performance of final year Traineeship enrolments in Essential Skills literacy and numeracy, by level.

    Counts are of enrolments, not students. The workbook carries the latest academic year only.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``subject`` (``literacy`` or ``numeracy``),
        ``level`` (``Entry Level``, ``Level 1``, ``Level 2`` and the table's ``Total``),
        ``final_year_enrolments``, ``final_year_completions``, ``full_qualifications``,
        ``partial_qualifications`` and ``retention_rate_pct``, ``achievement_rate_pct``, ``success_rate_pct``.

    Raises:
        DfEDataNotFoundError: If the workbook or a table cannot be found.
        DfEValidationError: If a table layout or a value is not as expected, or its title is not for the
            publication's year.
    """
    workbook, edition = _open(force_refresh)
    records = []
    for subject in ("literacy", "numeracy"):
        found, sheet = _read_table(workbook, _ESSENTIAL_SKILLS_TITLE.format(subject))
        where = f"table {found!r}"
        if edition not in found:
            raise DfEValidationError(f"{where} is not for the publication's year {edition}")
        header, labels = _header(sheet, "Level", where)
        for index, level in _body_rows(sheet, header):
            records.append(
                {
                    "academic_year": edition,
                    "year_start": int(edition[:4]),
                    "subject": subject,
                    "level": level,
                    **_rates(sheet, index, labels, _ESSENTIAL_SKILLS_COLUMNS, where),
                }
            )
    return _validated(pd.DataFrame(records), ["subject", "level"], "the Essential Skills tables")


def validate_data(df: pd.DataFrame, key: list[str] | None = None) -> bool:
    """Validate a DataFrame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.

    Returns:
        True when the data is valid.

    Raises:
        DfEValidationError: If the frame is empty, duplicates a key or has negative numbers.

    Example:
        >>> validate_data(pd.DataFrame({"academic_year": ["2024/25"], "starts": [5.0]}))
        True
    """
    if df.empty:
        raise DfEValidationError("Traineeships data is empty")
    if key and df.duplicated(subset=key).any():
        raise DfEValidationError(f"Duplicate rows for key {key}")
    numeric = df.select_dtypes("number").drop(columns=["year_start"], errors="ignore")
    if (numeric < 0).any().any():
        raise DfEValidationError("Negative values in Traineeships data")
    return True
