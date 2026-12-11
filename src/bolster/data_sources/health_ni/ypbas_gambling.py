"""Young Persons' Behaviour and Attitudes Survey 2025: gambling module (Department of Health).

Pupils in school years 8-12 (aged 11-16) in Northern Ireland answered gambling questions in the 2025 Young Persons'
Behaviour and Attitudes Survey (YPBAS; fieldwork September 2025 to February 2026; 8,875 pupils in all, this workbook
being the responses to questionnaire version B). The gambling module was commissioned jointly by the Department for
Communities and the Department of Health, which publishes the workbook (one table per sheet: 11 tables plus four
2022 vs 2025 ``comparison`` sheets).

Every figure is the publisher's survey estimate of the percentage of pupils giving an answer (self-reported), carried
with the publisher's own weighted base, unweighted base where published, and 95% confidence interval. Differences
between groups or years are only as meaningful as those intervals allow; ``published_change`` repeats the publisher's
own 2022-vs-2025 marker and nothing is tested, ranked or recomputed here.

Data Source:
    **Publication page**: https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-gambling-data-tables
    (the Excel workbook link is read from this page, never constructed; the gov.uk survey pages link PDFs only).

Tables read: all 15 sheets, each located by title. 1 and 1 comparison: types of gambling in the last 12 months;
2-4: gambled in the last 12 months by sex, school year and deprivation quintile; 5, 5 comparison, 6: how often pupils
who had gambled did so to help with problems or feel better (overall, 2022 vs 2025, by sex); 7, 7 comparison, 8:
reasons for gambling; 9-10: parents'/carers' gambling spending and perceived approval, overall and split by whether
the pupil gambled; 11, 11 comparison: feelings pupils report from a family member's gambling.

Notes from the workbook, applied here:
    - Percentages are published as fractions and returned as percent of pupils (0-100); the 95% limits are published
      in percentage points and returned as published. The limits are Excel formulas whose cached values are read; a
      formula without a cached value raises rather than being recomputed.
    - Pupils who answered "don't know" or refused are left out of the bases (1.8% in 2025 for Table 1); where the
      publisher shows a "Don't know" answer (Tables 10 and 11) it is kept as published.
    - Data are weighted by year group, sex and religion; deprivation quintile comes from the pupil's postcode. The
      figures may differ from other departments' because of differences in methodology.
    - Tables 5-8 are asked only of pupils who had gambled in the last 12 months, so their bases are small; read each
      figure with its ``weighted_base`` and interval and do not treat a gap between groups as real unless the
      intervals clearly separate. The workbook carries no explicit low-base caution for gambling, so
      ``low_base_caution`` is ``False`` throughout; that is the publisher's silence, not a finding.
    - A cell the publisher masks would be NaN with ``suppressed`` ``True``, never zero (none is masked in this workbook).

Support and reporting guidance: the workbook and its publication page contain no helpline, safeguarding or reporting
guidance, so none is given here and none is invented. These are aggregate survey results about pupils under 18 and
describe no individual.

Example:
    >>> from bolster.data_sources.health_ni import ypbas_gambling
    >>> df = ypbas_gambling.get_participation()  # doctest: +SKIP
    >>> {"percent", "ci_lower", "ci_upper", "weighted_base"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import pandas as pd

from . import _ypbas
from ._ypbas import COLUMNS

#: Publication page, which links the workbook.
_PAGE_URL = (
    "https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-gambling-data-tables"
)
#: Neutral series label (logs).
_SERIES = "ypbas_b"

#: Table id -> phrase its published title must contain (a renumbered or retitled table raises).
TABLES = {
    "1": "types of gambling",
    "1 comparison": "types of gambling",
    "2": "by sex of the pupil",
    "3": "by school year",
    "4": "deprivation quintile",
    "5": "how often have you gambled to",
    "5 comparison": "how often have you gambled to",
    "6": "how often have you gambled to",
    "7": "why did you do this",
    "7 comparison": "why did you do this",
    "8": "why did you do this",
    "9": "spend money on gambling",
    "10": "would find it",
    "11": "gambling led to you",
    "11 comparison": "gambling led to you",
}
_PARTICIPATION = ["1", "2", "3", "4"]
_COMPARISON = [t for t in TABLES if t.endswith("comparison")]

__all__ = [
    "COLUMNS",
    "TABLES",
    "clear_cache",
    "get_comparison",
    "get_participation",
    "get_table",
    "get_tables",
    "list_tables",
    "validate_data",
]


def list_tables(force_refresh: bool = False) -> pd.DataFrame:
    """List the workbook's tables: ``table``, ``sheet`` and published ``title``."""
    return _ypbas.list_tables(_ypbas.open_workbook(_PAGE_URL, force_refresh=force_refresh))


def get_tables(
    tables: list[str] | None = None, survey_year: int | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Read tables of the gambling workbook as one long frame with the columns in ``COLUMNS``.

    Args:
        tables: Table ids, e.g. ``["2", "3"]`` or ``["1 comparison"]`` (default: all 15).
        survey_year: Survey year wanted; only the year the workbook holds (2025) exists, any other raises.
        force_refresh: Bypass the page and download caches.

    Raises:
        NISRADataNotFoundError: Unknown table, or a year that is not published.
        NISRAValidationError: A table's title or layout is not as expected, or an interval has no cached value.
    """
    return _ypbas.read_tables(_PAGE_URL, TABLES, {}, tables, survey_year, force_refresh, series=_SERIES)


def get_table(table: str, survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Read one table by id, e.g. ``get_table("2")`` (gambled in the last 12 months, by sex)."""
    return get_tables([table], survey_year, force_refresh)


def get_participation(survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Types of gambling, and gambling in the last 12 months by sex, school year and deprivation quintile (tables 1-4)."""
    return get_tables(_PARTICIPATION, survey_year, force_refresh)


def get_comparison(survey_year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The four 2022 vs 2025 comparison sheets, with the publisher's ``published_change`` marker."""
    return get_tables(_COMPARISON, survey_year, force_refresh)


def validate_data(df: pd.DataFrame, min_records: int = 1) -> bool:
    """Validate a frame from this module; raises ``NISRAValidationError`` on a structural problem."""
    return _ypbas.validate_frame(df, min_records)


def clear_cache() -> int:
    """Clear cached workbook downloads; returns the number of files removed."""
    return _ypbas.clear_cache()
