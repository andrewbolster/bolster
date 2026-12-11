"""Young Persons' Behaviour and Attitudes Survey 2025: smoking, e-cigarettes, alcohol and drugs (Department of Health).

Pupils in school years 8-12 (aged 11-16) in Northern Ireland answered questions on smoking, e-cigarettes, alcohol and
drugs in the 2025 Young Persons' Behaviour and Attitudes Survey (YPBAS; fieldwork September 2025 to February 2026;
8,875 pupils in all, this workbook being the responses to questionnaire version B). The Department of Health
publishes the workbook (52 sheets, ``Table 1`` to ``Table 50``, several holding stacked sub-tables such as
``Table 3 a-e``).

Every figure is the publisher's survey estimate of the percentage of pupils giving an answer (self-reported), carried
with the publisher's own weighted base, unweighted base where published, and 95% confidence interval. Nothing is
tested, ranked or recomputed here: describe differences between groups or years only where the published intervals
clearly separate them, and use no causal language.

Data Source:
    **Publication page**: https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-substance-use-data-tables
    (the Excel workbook link is read from this page, never constructed; the gov.uk survey pages link PDFs only).

Tables read (found by title; 49 of the 50): smoking 1-9, e-cigarettes 10-20, alcohol 21-33 (not 29), drugs 34-50 (see
:data:`THEMES`). **Not read: Table 29** (a follow-up for pupils who have ever been drunk), whose first answer
category has no label in the workbook, so its rows cannot be attributed; asking for it raises.
Tables 1, 21, 22 and 34 are trend tables (waves 2000-2025 for smoking and alcohol, 2003-2025 for drugs, 2016-2025 for
e-cigarettes). Those publish percentages only, with no intervals or bases, so ``ci_lower``, ``ci_upper`` and the bases
are NaN for them and year-to-year changes cannot be judged from the workbook alone. Table 34 is published rounded to
whole percent before 2025, and its notes say drug questions changed from 2016 and are not directly comparable earlier.

Notes from the workbook, applied here:
    - Percentages are published as fractions and returned as percent of pupils (0-100); the 95% limits are published
      in percentage points and returned as published (a lower limit can be below zero for a small estimate). The
      limits are Excel formulas whose cached values are read; a formula without a cached value raises rather than
      being recomputed. A published zero count carries no interval.
    - ``low_base_caution`` is ``True`` for every row of a sheet whose notes say the base is low and caution should be
      exercised when interpreting follow-up questions (e.g. Tables 3-7, 12, 15-19, 36, 39-46) or when the data are
      split into subgroups (Tables 8, 27).
    - Cells masked for disclosure control (``*``, ``<5``, ``-``) are NaN with ``suppressed`` ``True``, never zero.
    - A very young first age (the ``Under N`` categories of Tables 4, 24, 36, 39) may be a respondent error according
      to the notes; those rows have ``probable_respondent_error`` ``True`` and should not be read as real ages.
    - Pupils who answered "don't know" or refused are left out of the bases; the counts the notes give (for example
      95 for visitors smoking indoors, 39 for age of first drink) are in ``notes``.
    - Data are weighted by year group, sex and religion; deprivation quintile and urban/rural come from the pupil's
      postcode. The figures may differ from other departments' because of differences in methodology.

Support and reporting guidance: the workbook and its publication page contain no helpline, safeguarding or reporting
guidance, so none is given here and none is invented. (Table 47 lists "FRANK Helpline" only as one answer option to
the survey question on where a pupil would seek help.) These are aggregate survey results about pupils under 18 and
describe no individual.

Example:
    >>> from bolster.data_sources.health_ni import ypbas_substance_use
    >>> df = ypbas_substance_use.get_trends()  # doctest: +SKIP
    >>> {"percent", "survey_year"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import pandas as pd

from . import _ypbas
from ._ypbas import COLUMNS

#: Publication page, which links the workbook.
_PAGE_URL = "https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-substance-use-data-tables"
#: Neutral series label (logs).
_SERIES = "ypbas_a"

#: Table id -> phrase its published title must contain (a renumbered or retitled table raises).
TABLES = {
    "1": "smoking and e-cigarette trend",
    "2": "ever smoked tobacco",
    "3": "smoke cigarettes now",
    "4": "first cigarette",
    "5": "first smoked a cigarette",
    "6": "get your cigarettes",
    "7": "quit smoking",
    "8": "adults in your household smoke",
    "9": "visitors allowed to smoke",
    "10": "ever used e-cigarettes",
    "11": "use e-cigarettes now",
    "12": "both cigarettes and e-cigarettes",
    "13": "first time you ever tried an e-cigarette",
    "14": "first time you tried an e-cigarette",
    "15": "currently use e-cigarettes",
    "16": "get your e-cigarettes",
    "17": "type of e-cigarette",
    "18": "flavour",
    "19": "strength",
    "20": "adults in your household use e-cig",
    "21": "alcohol trend",
    "22": "alcohol trend",
    "23": "ever taken an alcoholic drink",
    "24": "first alcoholic drink",
    "25": "how did you get the alcoholic",
    "26": "how often do you drink",
    "27": "so much alcohol",
    "28": "deliberately tried to get drunk",
    "30": "bought alcohol",
    "31": "as a result of drinking alcohol",
    "32": "education on the use of alcohol",
    "33": "adults in your household drink",
    "34": "drug trend",
    "35": "offered any of the following",
    "36": "first time you were offered",
    "37": "used or taken any of the drugs",
    "38": "taken the following drugs",
    "39": "first time you used or took",
    "40": "how often do you usually take",
    "41": "who were you with",
    "42": "where were you the last time",
    "43": "also drinking alcohol",
    "44": "more than one type of drug",
    "45": "as a result of taking drugs",
    "46": "needed to get help or treatment",
    "47": "who/where would you go to",
    "48": "education on the use of drugs",
    "49": "adults in your household take drugs",
    "50": "ok for someone your age",
}

#: Tables of the workbook that are deliberately not read, with the reason.
SKIPPED = {"29": "its first answer category has no label in the workbook, so the rows cannot be attributed"}

#: Table ids by topic.
THEMES = {
    "smoking": [str(n) for n in range(1, 10)],
    "e-cigarettes": [str(n) for n in range(10, 21)],
    "alcohol": [str(n) for n in range(21, 34) if n != 29],
    "drugs": [str(n) for n in range(34, 51)],
}
_TRENDS = ["1", "21", "22", "34"]

__all__ = [
    "COLUMNS",
    "SKIPPED",
    "TABLES",
    "THEMES",
    "clear_cache",
    "get_table",
    "get_tables",
    "get_theme",
    "get_trends",
    "list_tables",
    "validate_data",
]


def list_tables(force_refresh: bool = False) -> pd.DataFrame:
    """List the workbook's tables: ``table``, ``sheet`` and published ``title`` (including any that are not read)."""
    return _ypbas.list_tables(_ypbas.open_workbook(_PAGE_URL, force_refresh=force_refresh))


def get_tables(
    tables: list[str] | None = None, survey_year: int | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Read tables of the substance use workbook as one long frame with the columns in ``COLUMNS``.

    Args:
        tables: Table ids, e.g. ``["2", "38"]`` (default: all 49 that are read).
        survey_year: Survey year wanted; only the year the workbook holds (2025) exists, any other raises.
        force_refresh: Bypass the page and download caches.

    Raises:
        NISRADataNotFoundError: Unknown or skipped table (see :data:`SKIPPED`), or a year that is not published.
        NISRAValidationError: A table's title or layout is not as expected, or an interval has no cached value.
    """
    return _ypbas.read_tables(_PAGE_URL, TABLES, SKIPPED, tables, survey_year, force_refresh, series=_SERIES)


def get_table(table: str, survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Read one table by id, e.g. ``get_table("2")`` (ever smoked tobacco)."""
    return get_tables([table], survey_year, force_refresh)


def get_theme(theme: str, survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Read every table of a topic: ``"smoking"``, ``"e-cigarettes"``, ``"alcohol"`` or ``"drugs"``.

    Raises:
        NISRADataNotFoundError: If the topic is unknown.
    """
    if theme not in THEMES:
        raise _ypbas.NISRADataNotFoundError(f"Unknown theme {theme!r}; available: {sorted(THEMES)}")
    return get_tables(THEMES[theme], survey_year, force_refresh)


def get_trends(survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The four trend tables (smoking and e-cigarettes, alcohol ever/drunk, drugs), percentages only (no intervals)."""
    return get_tables(_TRENDS, survey_year, force_refresh)


def validate_data(df: pd.DataFrame, min_records: int = 1) -> bool:
    """Validate a frame from this module; raises ``NISRAValidationError`` on a structural problem."""
    return _ypbas.validate_frame(df, min_records)


def clear_cache() -> int:
    """Clear cached workbook downloads; returns the number of files removed."""
    return _ypbas.clear_cache()
