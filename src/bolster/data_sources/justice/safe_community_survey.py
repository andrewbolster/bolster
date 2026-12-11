"""Northern Ireland Safe Community Survey (NISCS) findings from the Department of Justice.

The Department of Justice publishes the findings of the Northern Ireland Safe
Community Survey as a data-tables workbook (47 worksheets for the 2024/25
release). Experience and perceptions of crime are reported for Northern
Ireland as a whole; the workbook has no district breakdown (the PxStat
``NISCS*LGD`` matrices that carry one end at 2019/20, so they are not read
here), and it publishes no breakdown by age, sex or area type. Thirteen tables
are parsed, each located through the workbook's own table of contents by its
title, never by table number or worksheet position:

``get_victimisation_with_ci``
    Households or adults victimised once or more by crime type for the latest
    interview year, with the 95% confidence interval and unweighted bases.
``get_victimisation_series``
    The same prevalence rates for 2020/21 to 2024/25, with the published
    significance of the change between the last two years.
``get_reporting_rate``
    Proportion of crimes reported to the police by crime type, 2021/22 to 2024/25.
``get_worry_about_crime``
    High worry about crime and feeling very unsafe, 2020/21 to 2024/25.
``get_confidence_in_police``
    Confidence in the police and police accountability bodies, 2020/21 to 2024/25.
``get_perceived_change_in_crime`` / ``get_perceived_change_in_local_crime``
    Perceived change in overall (Table 10) and local (Table 11) crime levels, 2020/21 to 2024/25.
``get_antisocial_behaviour_perceptions``
    Anti-social behaviour types seen as very or fairly big problems (Table 12), 2020/21 to 2024/25.
``get_fear_of_crime_impact``
    Effect of fear of crime on quality of life (Table 14), 2020/21 to 2024/25.
``get_police_performance_rating``
    How good a job the local police are doing (Table 16), 2020/21 to 2024/25.
``get_confidence_in_local_police``
    Agreement with statements about the local police (Table 17), 2020/21 to 2024/25.
``get_confidence_in_police_partnerships``
    Confidence in the local police and partner agencies on anti-social behaviour and crime (Table 18).
``get_confidence_in_justice_system``
    Confidence in the fairness and effectiveness of the criminal justice system (Table 19).

Update Frequency: Annual (the 2024/25 findings were published 9 October 2026)
Geographic Coverage: Northern Ireland only
Reference Period: Financial years 2020/21 to 2024/25 interviews

Data Source:
    **Publication Page**:
    https://www.justice-ni.gov.uk/publications/experience-crime-and-perceptions-crime-policing-and-justice-and-organised-crime-findings-202425-northern-ireland-safe-community-survey-niscs

    The ``.xlsx`` data tables are resolved by scraping the publication page.
    Pass ``publication_url`` to read another release's page.

Notes:
    - The survey is a sample: every rate is an estimate. Table 1 publishes the
      95% confidence interval (``ci_lower``/``ci_upper``) and the other tables
      publish the unweighted base, which is kept in ``unweighted_base``. Cells
      the publisher marks ``x`` (not available) are NaN, never zero.
    - ``survey`` is ``"NISCTS"`` for the years the workbook attributes to the
      Northern Ireland Safe Community Telephone Surveys and ``"NISCS"`` for the
      other years. The workbook publishes ``latest_change_significant`` only
      for the change between the last two years, and the flag is set on the
      latest year's row.
    - Indicator labels carry no published code, so ``indicator_code`` is the
      label lower-cased with survey names normalised to ``niscs`` and every run
      of non-alphanumerics replaced by ``_``. Join on it rather than the label.
    - Table 13's single base row refers to worry about burglary; the workbook's
      notes say other bases are similar, except car crime, which is based on
      vehicle owners only. Table 15's base refers to the day-to-day service
      question and is lower for the Policing Board and Police Ombudsman items.
    - Table 8 publishes no per-crime-type base, only the household/personal
      crime base, so reporting rates for individual crime types rest on
      smaller, unpublished numbers of victims.
    - Years are financial years of interview (April to March).
    - Series break. The workbook's ``Cover_sheet`` states: "From 2020/21, interviews moved to telephone mode,
      remaining that way until 2023/24. This has resulted in a break in the time series and these four survey
      years will be referred to as the Northern Ireland Safe Community Telephone Survey (NISCTS)", that data for
      2020/21 to 2023/24 "are not directly comparable with previous years", and that "For 2024/25, the survey
      moved to a mixed-mode methodology whereby respondents could opt for either a telephone or a face-to-face
      interview. While the findings for 2024/25 are considered to be broadly comparable with the telephone
      survey years, the change should still be borne in mind when comparing the findings." It points to the
      main report for the methodology. Neither the ``Cover_sheet`` nor the ``Notes`` worksheet quantifies the
      effect of the change, and neither mentions the achieved sample size. This module has not established
      comparability across the 2023/24 to 2024/25 boundary; the ``survey`` column only marks which side of it a
      year falls on.
    - Only Table 1 publishes a confidence interval. The other tables, including every perception table, carry an
      estimate, an unweighted base and the significance flag for the latest change, and no interval, so
      differences between years that the flag does not cover cannot be judged from them.
    - The publisher does not routinely publish estimates with an unweighted base under 100 (shown as ``n<100``)
      and marks other unavailable cells ``x``; both are NaN here, never zero, and the base is kept. The
      Table 10 and Table 11 "A lot more" and "A little more" rows are the two components of the "More crime"
      row. Table 17's base row cites a note that does not say which question it counts, so it is the table's
      single published base. No table title in the contents sheet names a subgroup split.

Example:
    >>> from bolster.data_sources.justice import safe_community_survey
    >>> df = safe_community_survey.get_victimisation_with_ci()  # doctest: +SKIP
    >>> {"pct", "ci_lower", "ci_upper"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import math
import re
from typing import Any

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import read_excel
from bolster.utils.text import collapse_whitespace
from bolster.utils.web import scrape_file_links

from ._base import _strip_note_refs

logger = logging.getLogger(__name__)

BASE_URL = "https://www.justice-ni.gov.uk"
PUBLICATION_URL = (
    f"{BASE_URL}/publications/experience-crime-and-perceptions-crime-policing-and-justice-and-organised-crime-"
    "findings-202425-northern-ireland-safe-community-survey-niscs"
)

#: Geography code of the Northern Ireland total, the only geography published.
NI_CODE = "N92000002"

_TOC_SHEET = "Table_of_contents"

# Table-of-contents title patterns (matched case-insensitively against the start of the title)
_TABLE_TITLES = {
    "victimisation_ci": r"households/adults victims of crime once or more by crime type and confidence interval",
    "victimisation_series": r"households/adults victims of crime once or more by crime type \(%\)",
    "reporting": r"proportion of crimes reported to the police",
    "worry": r"worry about crime and personal safety",
    "confidence": r"confidence in the police and police accountability",
    "change_overall": r"perceptions of change in overall crime levels",
    "change_local": r"perceptions of change in local crime levels",
    "asb": r"perceptions of different types of anti-social behaviour",
    "fear_effect": r"perceptions of the effect of .fear of crime. on quality of life",
    "police_job": r"perceptions of how good a job the local police are doing",
    "local_police": r"confidence in the local police \(%\)",
    "partnership": r"confidence in the local police and other agencies",
    "justice": r"confidence in the fairness and effectiveness of the criminal justice system",
}

_YEAR_RE = re.compile(r"^(\d{4})/(\d{2})$")
_INTERVIEW_YEAR_RE = re.compile(r"(\d{4}/\d{2}) interviews", re.IGNORECASE)
_TELEPHONE_RE = re.compile(r"(\d{4}/\d{2}) to (\d{4}/\d{2}) Northern Ireland Safe Community Telephone", re.IGNORECASE)
_NOT_AVAILABLE = {"", "x", "n<100", "[x]", "[c]", "[z]", "z", "c", ":", "-", "n/a"}

# Annual publication: a long cache is safe
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("doj_safe_community_survey", timeout=60)


class SafeCommunitySurveyError(Exception):
    """Base exception for Safe Community Survey data errors."""


class SafeCommunitySurveyNotFoundError(SafeCommunitySurveyError):
    """Raised when a publication, workbook or table cannot be located."""


class SafeCommunitySurveyValidationError(SafeCommunitySurveyError):
    """Raised when parsed data fails validation."""


download_file = bind_download_file(_downloader, SafeCommunitySurveyNotFoundError, _CACHE_TTL_HOURS)


def get_data_file_url(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> str:
    """Find the ``.xlsx`` data tables attached to a publication page.

    Args:
        publication_url: Publication page URL.
        force_refresh: Bypass the cached copy of the page.

    Returns:
        Absolute URL of the data tables workbook.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page cannot be fetched or has no data tables workbook.
    """
    try:
        links = scrape_file_links(publication_url, ".xlsx", base_url=BASE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise SafeCommunitySurveyNotFoundError(f"Failed to fetch publication page {publication_url}: {e}") from e

    urls = [link["url"] for link in links]
    tables = [url for url in urls if "data%20tables" in url.lower() or "data tables" in url.lower()]
    if len(tables) == 1:
        return tables[0]
    if not tables and len(urls) == 1:
        return urls[0]
    raise SafeCommunitySurveyNotFoundError(
        f"Expected exactly one data tables .xlsx on {publication_url}, found {len(tables) or len(urls)}"
    )


def _load(publication_url: str, force_refresh: bool) -> pd.ExcelFile:
    url = get_data_file_url(publication_url, force_refresh=force_refresh)
    try:
        return load_workbook(url, download_file, force_refresh=force_refresh)
    except SafeCommunitySurveyNotFoundError:
        raise
    except Exception as e:
        raise SafeCommunitySurveyNotFoundError(f"Could not open workbook {url}: {e}") from e


def _text(value: Any) -> str:
    """Cell as clean text: whitespace collapsed, ``[Note N]`` markers removed, NaN as ``""``."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return _strip_note_refs(collapse_whitespace(str(value)))


def _number(value: Any) -> float:
    """Convert a cell to a float, NaN for an empty or not-available marker.

    Raises:
        SafeCommunitySurveyValidationError: If the cell is neither a number nor a not-available marker.
    """
    if isinstance(value, bool):
        raise SafeCommunitySurveyValidationError(f"Unexpected boolean cell {value!r}")
    if isinstance(value, int | float):
        return float(value)
    text = _text(value)
    if text.lower() in _NOT_AVAILABLE:
        return float("nan")
    try:
        return float(text.replace(",", ""))
    except ValueError as e:
        raise SafeCommunitySurveyValidationError(f"Unrecognised cell value {text!r}") from e


def indicator_code(label: str) -> str:
    """Derive a stable join code from an indicator label.

    Example:
        >>> indicator_code("Any NISCTS/NISCS crime [Note 3]")
        'any_niscs_crime'
        >>> indicator_code("Bicycle theft: bicycle owners only")
        'bicycle_theft_bicycle_owners_only'
    """
    text = _text(label).lower().replace("niscts/niscs", "niscs").replace("niscts", "niscs")
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _find_table(xl: pd.ExcelFile, key: str) -> tuple[str, str]:
    """Locate a table by its title in the table of contents.

    Returns:
        ``(worksheet name, table of contents title)``. Variants whose number carries a letter suffix (the
        pre-2020/21 histories, such as ``2a``) are ignored.

    Raises:
        SafeCommunitySurveyNotFoundError: If the contents sheet is absent, or no or several tables match.
    """
    if _TOC_SHEET not in xl.sheet_names:
        raise SafeCommunitySurveyNotFoundError(f"Workbook has no {_TOC_SHEET} worksheet")
    toc = read_excel(xl, sheet_name=_TOC_SHEET, header=None, dtype=object)
    pattern = re.compile(_TABLE_TITLES[key], re.IGNORECASE)
    matches: list[tuple[str, str]] = []
    for row in toc.itertuples(index=False):
        number_text = _text(row[0])
        title = _text(row[1]) if len(row) > 1 else ""
        if number_text.isdigit() and pattern.match(title):
            matches.append((number_text, title))
    if not matches:
        raise SafeCommunitySurveyNotFoundError(f"No table titled like '{_TABLE_TITLES[key]}' in the workbook contents")
    if len(matches) > 1:
        raise SafeCommunitySurveyNotFoundError(f"Several tables match '{_TABLE_TITLES[key]}': {matches}")
    sheet, title = matches[0]
    if sheet not in xl.sheet_names:
        raise SafeCommunitySurveyNotFoundError(f"Contents list table {sheet} but the workbook has no such worksheet")
    return sheet, title


def _read_table(xl: pd.ExcelFile, key: str) -> tuple[str, str, list[str], list[list[Any]]]:
    """Read one table.

    Returns:
        ``(title, source line, header cells, body rows)``; the body ends at the first row without a label.

    Raises:
        SafeCommunitySurveyNotFoundError: If the table cannot be located.
        SafeCommunitySurveyValidationError: If the worksheet has no header row or no data.
    """
    sheet, _ = _find_table(xl, key)
    rows = read_excel(xl, sheet_name=sheet, header=None, dtype=object).values.tolist()
    title = _text(rows[0][0]) if rows else ""
    source = next((_text(r[0]) for r in rows if _text(r[0]).lower().startswith("source:")), "")

    def is_header(row: list[Any]) -> bool:
        cells = [_text(c) for c in row[1:]]
        return bool(_text(row[0])) and any(_YEAR_RE.match(c) or c == "BE" for c in cells)

    start = next((i for i, row in enumerate(rows) if is_header(row)), None)
    if start is None:
        raise SafeCommunitySurveyValidationError(f"Table {key} (worksheet {sheet}) has no header row")
    header = [_text(c) for c in rows[start]]
    body: list[list[Any]] = []
    for row in rows[start + 1 :]:
        if not _text(row[0]):
            break
        body.append(row)
    if not body:
        raise SafeCommunitySurveyValidationError(f"Table {key} (worksheet {sheet}) has no data rows")
    return title, source, header, body


def _is_base(label: str) -> bool:
    return label.lower().startswith("unweighted base")


def _base_for(label: str, bases: dict[str, tuple[str, float]]) -> tuple[str, float]:
    """Pick the unweighted base that applies to an indicator row (the published label and value)."""
    lowered = label.lower()
    for owners in ("vehicle owners", "bicycle owners"):
        if owners in lowered:
            return next(((name, v) for key, (name, v) in bases.items() if owners in key), ("", float("nan")))
    return next(
        ((name, v) for key, (name, v) in bases.items() if "owners" not in key),
        next(iter(bases.values()), ("", float("nan"))),
    )


def _bases(body: list[list[Any]], column: int) -> dict[str, tuple[str, float]]:
    out: dict[str, tuple[str, float]] = {}
    for row in body:
        label = _text(row[0])
        if _is_base(label):
            out[label.lower()] = (label, _number(row[column]))
    return out


def _period_table(key: str, publication_url: str, force_refresh: bool) -> pd.DataFrame:
    """Parse a table with one column per financial year into a long frame."""
    xl = _load(publication_url, force_refresh)
    _, source, header, body = _read_table(xl, key)
    years = [(i, h) for i, h in enumerate(header) if i and _YEAR_RE.match(h)]
    if not years:
        raise SafeCommunitySurveyValidationError(f"Table {key} has no financial year columns")
    if not source:
        raise SafeCommunitySurveyValidationError(f"Table {key} has no source line, so the survey cannot be identified")
    sig_col = next((i for i, h in enumerate(header) if h.lower().startswith("statistically significant")), None)
    telephone = _TELEPHONE_RE.search(source)
    telephone_years = (telephone.group(1), telephone.group(2)) if telephone else None
    latest = years[-1][1]
    bases_by_column = {col: _bases(body, col) for col, _ in years}

    records = []
    for row in body:
        label = _text(row[0])
        if _is_base(label):
            continue
        flag = _text(row[sig_col]).lower() if sig_col is not None and sig_col < len(row) else ""
        significant = {"s": True, "ns": False}.get(flag, pd.NA)
        for col, year in years:
            base_label, base = _base_for(label, bases_by_column[col])
            survey = "NISCTS" if telephone_years and telephone_years[0] <= year <= telephone_years[1] else "NISCS"
            records.append(
                {
                    "indicator_code": indicator_code(label),
                    "indicator": label.replace("NISCTS/NISCS", "NISCS"),
                    "financial_year": year,
                    "year_start": int(year[:4]),
                    "survey": survey,
                    "geography_code": NI_CODE,
                    "pct": _number(row[col]),
                    "unweighted_base": base,
                    "base_population": base_label,
                    "latest_change_significant": significant if year == latest else pd.NA,
                }
            )
    df = pd.DataFrame(records)
    df["latest_change_significant"] = df["latest_change_significant"].astype("boolean")
    df = df.sort_values(["indicator_code", "year_start"]).reset_index(drop=True)
    validate_data(df, key=["indicator_code", "financial_year"])
    return df


def get_victimisation_series(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Percentage of households or adults victimised once or more, by crime type and year.

    Args:
        publication_url: Publication page to read.
        force_refresh: Bypass cached pages and downloads.

    Returns:
        Long DataFrame with ``indicator_code``, ``indicator``, ``financial_year``, ``year_start``, ``survey``,
        ``geography_code`` (``N92000002``), ``pct`` (NaN where the publisher marks it not available, e.g.
        vehicle and bicycle owners in 2020/21), ``unweighted_base`` and ``base_population`` (the published base
        row used), and ``latest_change_significant`` (``True`` for the published ``s``, ``False`` for ``ns``,
        set on the latest year's row only). Household crime types are percentages of households; violent and
        personal crime are percentages of adults.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("victimisation_series", publication_url, force_refresh)


def get_reporting_rate(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Proportion of crimes reported to the police, by crime type and year.

    Same columns as :func:`get_victimisation_series`; ``pct`` is the percentage of incidents reported. The
    workbook publishes no significance column for this table (``latest_change_significant`` is NA) and only
    the household/personal crime base, so ``unweighted_base`` is that table-level base for every crime type.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("reporting", publication_url, force_refresh)


def get_worry_about_crime(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Percentage with a high level of worry about crime, or feeling very unsafe, by year.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` is the table's single base row, which
    refers to worry about burglary (car crime is based on vehicle owners only and is not separately published).

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("worry", publication_url, force_refresh)


def get_confidence_in_police(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Confidence in the police and police accountability arrangements, by year.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` is the table's single base row (the
    day-to-day service question); bases are lower for the Policing Board and Police Ombudsman items.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("confidence", publication_url, force_refresh)


def get_perceived_change_in_crime(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Perceived change in overall crime levels in Northern Ireland, by year.

    Same columns as :func:`get_victimisation_series`; ``pct`` is the percentage giving each answer. "A lot more"
    and "A little more" crime are the two components of "More crime".

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("change_overall", publication_url, force_refresh)


def get_perceived_change_in_local_crime(
    publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Perceived change in crime levels in the respondent's local area, by year.

    Same columns as :func:`get_victimisation_series`. The workbook restricts this table to respondents who had
    lived in their area for more than three years.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("change_local", publication_url, force_refresh)


def get_antisocial_behaviour_perceptions(
    publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Percentage seeing each type of anti-social behaviour as a very or fairly big problem, by year.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` is the table's single base row, which
    refers to rubbish or litter lying around; the workbook says other bases will be similar.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("asb", publication_url, force_refresh)


def get_fear_of_crime_impact(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Perceived effect of fear of crime on quality of life (minimal, moderate, great), by year.

    Same columns as :func:`get_victimisation_series`.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("fear_effect", publication_url, force_refresh)


def get_police_performance_rating(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """How good a job respondents think the local police are doing, by year.

    Same columns as :func:`get_victimisation_series`; ``pct`` is the percentage giving each rating.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("police_job", publication_url, force_refresh)


def get_confidence_in_local_police(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Percentage agreeing with statements about the local police, by year.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` is the table's single published base
    row.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("local_police", publication_url, force_refresh)


def get_confidence_in_police_partnerships(
    publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Confidence that the local police and partner agencies engage on and deal with anti-social behaviour and crime.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` refers to the "seeking people's views"
    item; the workbook says the base for "dealing with" is similar.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("partnership", publication_url, force_refresh)


def get_confidence_in_justice_system(
    publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Confidence in the fairness and effectiveness of the criminal justice system as a whole, by year.

    Same columns as :func:`get_victimisation_series`. ``unweighted_base`` refers to the fairness rating; the
    workbook says the base for effectiveness is similar.

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected.
    """
    return _period_table("justice", publication_url, force_refresh)


def get_victimisation_with_ci(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> pd.DataFrame:
    """Latest-year victimisation rates with the published 95% confidence interval.

    Args:
        publication_url: Publication page to read.
        force_refresh: Bypass cached pages and downloads.

    Returns:
        DataFrame with ``indicator_code``, ``indicator``, ``financial_year`` (taken from the table title),
        ``year_start``, ``geography_code``, ``pct`` (best estimate), ``ci_lower``, ``ci_upper``,
        ``unweighted_base`` and ``base_population`` (the base row that applies to the indicator).

    Raises:
        SafeCommunitySurveyNotFoundError: If the page, workbook or table cannot be found.
        SafeCommunitySurveyValidationError: If the table is not shaped as expected or a confidence interval
            does not bracket its estimate.
    """
    xl = _load(publication_url, force_refresh)
    title, _, header, body = _read_table(xl, "victimisation_ci")
    columns = {h: i for i, h in enumerate(header) if h in {"BE", "LE", "HE"}}
    if set(columns) != {"BE", "LE", "HE"}:
        raise SafeCommunitySurveyValidationError(f"Confidence interval table has columns {sorted(columns)}")
    match = _INTERVIEW_YEAR_RE.search(title)
    if not match:
        raise SafeCommunitySurveyValidationError(f"Cannot read the interview year from title {title!r}")
    year = match.group(1)
    bases = _bases(body, columns["BE"])
    if not bases:
        raise SafeCommunitySurveyValidationError("Confidence interval table has no unweighted base rows")
    records = []
    for row in body:
        label = _text(row[0])
        if _is_base(label):
            continue
        base_label, base = _base_for(label, bases)
        records.append(
            {
                "indicator_code": indicator_code(label),
                "indicator": label,
                "financial_year": year,
                "year_start": int(year[:4]),
                "geography_code": NI_CODE,
                "pct": _number(row[columns["BE"]]),
                "ci_lower": _number(row[columns["LE"]]),
                "ci_upper": _number(row[columns["HE"]]),
                "unweighted_base": base,
                "base_population": base_label,
            }
        )
    df = pd.DataFrame(records)
    validate_data(df, key=["indicator_code", "financial_year"])
    return df


def validate_data(df: pd.DataFrame, key: list[str] | None = None) -> bool:
    """Validate a frame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.

    Returns:
        True when the data is valid.

    Raises:
        SafeCommunitySurveyValidationError: If the frame is empty, duplicates a key, has a percentage outside
            0-100, a non-positive base, or a confidence interval that does not bracket the estimate.

    Example:
        >>> validate_data(pd.DataFrame({"pct": [4.4], "ci_lower": [3.6], "ci_upper": [5.1], "unweighted_base": [3407.0]}))
        True
    """
    if df.empty:
        raise SafeCommunitySurveyValidationError("Safe Community Survey data is empty")
    if key and df.duplicated(subset=key).any():
        raise SafeCommunitySurveyValidationError(f"Duplicate rows for key {key}")
    for column in ("pct", "ci_lower", "ci_upper"):
        if column in df and ((df[column].dropna() < 0) | (df[column].dropna() > 100)).any():
            raise SafeCommunitySurveyValidationError(f"Percentage outside 0-100 in column {column}")
    if "unweighted_base" in df and (df["unweighted_base"].dropna() <= 0).any():
        raise SafeCommunitySurveyValidationError("Non-positive unweighted base")
    if {"ci_lower", "ci_upper", "pct"} <= set(df.columns):
        bad = (df["ci_lower"] > df["pct"]) | (df["pct"] > df["ci_upper"])
        if bad.any():
            raise SafeCommunitySurveyValidationError("Confidence interval does not bracket the estimate")
    return True
