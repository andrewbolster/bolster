"""NISRA Gender-Based Violence Statistics Data Source.

Fourteen PxStat cubes published by The Executive Office and NISRA for the
Gender-Based Violence dashboard, read directly and grouped into five themes
that each return one tidy long format:

- :func:`get_police_recorded_victims` - victims of police recorded crime and
  of homicide, by gender (and age for homicide).
- :func:`get_domestic_abuse_recorded` - police recorded domestic abuse crimes,
  domestic abuse homicides and the relationship of offender to victim.
- :func:`get_survey_experience` - adults (Northern Ireland Life and Times
  Survey) and 16-year-olds (Young Life and Times Survey) who report having
  experienced gender-based violence.
- :func:`get_domestic_abuse_survey` - the 2018/19 Northern Ireland Safe
  Community Survey module on domestic abuse: prevalence, who the perpetrator
  was and whether the police came to know.
- :func:`get_case_processing_times` - median days from an offence being
  reported to the court case completing, for sexual offence and domestic abuse
  cases against all criminal cases.

Data Source:
    The NISRA PxStat API (https://data.nisra.gov.uk/), subject "Gender-Based
    Violence". Dashboard: https://www.executiveoffice-ni.gov.uk/publications/gender-based-violence-dashboard

    PxStat matrices used (see :data:`SERIES` for the short name of each):
    ``PRCVCTM``, ``PRCHOM``, ``DOMACVG``, ``DOMACVAC``, ``DAHVAG``,
    ``DAHVGR``, ``EXPGBVAG``, ``EXPVLADEQ``, ``EXPVLYTHEQ``, ``EXPDA``,
    ``DARPV``, ``LDARPG``, ``CPTALCRM``, ``CPTDAC``.

Update Frequency: Annual (recorded and case-processing cubes follow the PSNI
    and Department of Justice releases; the survey cubes follow each survey).

Geographic Coverage: Northern Ireland only. None of the cubes has an area
    breakdown, so they do not join to local government district or policing
    district data.

Reference Period: Mixed. Recorded and case-processing cubes use financial
    years (``2024/25``); the Life and Times survey cubes use calendar years;
    the Safe Community Survey cubes are a single survey year (``2018/19``).
    ``period_basis`` says which, and ``year`` is the first calendar year of
    the period, so a ``year`` is only comparable within one ``period_basis``.

Note:
    Recorded counts and survey percentages measure different things and are
    not interchangeable. Police recorded figures count offences or victims
    that were reported to, and recorded by, the police under the Home Office
    counting rules; they move with reporting and recording practice.
    Survey figures are the percentage of respondents who say they
    experienced something, whether or not it was reported, over a stated
    recall period (five years for adults in the Life and Times Survey, the
    last year for 16-year-olds, lifetime or the previous three years in the
    Safe Community Survey) and carry sampling error that the cubes do not
    publish. Domestic abuse is a flag applied to crimes and incidents that
    meet the PSNI definition (behaviour by a current or former partner or
    family member), not an offence type. Homicides are recorded in the year
    they are established as homicide, which can be later than the death.

    ``value`` is ``NaN`` where the cube has no figure: cells suppressed for
    small sample sizes in the survey cubes, and combinations the cube does not
    publish. It is never filled with zero.

Example:
    >>> from bolster.data_sources.nisra import gender_based_violence as gbv
    >>> df = gbv.get_domestic_abuse_recorded("crimes_all_ages")
    >>> sorted(df.columns.tolist())[:4]
    ['age', 'age_code', 'category', 'category_code']
"""

import logging
import re
from typing import NamedTuple

import pandas as pd

from bolster.utils.text import collapse_whitespace as _clean_label

from ._base import NISRADataNotFoundError, NISRAValidationError
from .pxstat import read_dataset

logger = logging.getLogger(__name__)

_PERIOD_COLUMN = "TLIST(A1)"
_STATISTIC_COLUMN = "STATISTIC"
_UNIT_COLUMN = "UNIT"
_VALUE_COLUMN = "VALUE"
# The label column for the statistic is called either of these, by cube.
_MEASURE_COLUMNS = ("Statistic Label", "STATISTIC Label")
# The period label column names the time base of the cube.
_PERIOD_BASES = {"Financial year": "financial", "Year": "calendar"}
_PERIOD_PATTERNS = {"financial": re.compile(r"^(\d{4})/\d{2}$"), "calendar": re.compile(r"^(\d{4})$")}
_UNITS = ("Number", "%")

#: Breakdown fields carried by each theme, in output order. A field a series
#: does not have is ``NaN``.
THEME_FIELDS: dict[str, tuple[str, ...]] = {
    "police_recorded_victims": ("crime_type", "age", "gender"),
    "domestic_abuse_recorded": ("gender", "age", "category"),
    "survey_experience": ("violence_type", "group", "sex"),
    "domestic_abuse_survey": ("category", "timeframe", "gender"),
    "case_processing_times": ("case_type",),
}

_HEAD_COLUMNS = ["theme", "series", "cube", "statistic", "measure", "period", "period_basis", "year"]
_TAIL_COLUMNS = ["unit", "value"]


def output_columns(theme: str) -> list[str]:
    """Return the columns of the tidy frame for a theme, in order.

    Args:
        theme: A key of :data:`THEME_FIELDS`.

    Returns:
        Column names: identifying columns, then ``<field>_code`` / ``<field>``
        for each of the theme's fields, then ``unit`` and ``value``.

    Raises:
        ValueError: If ``theme`` is not known.

    Example:
        >>> output_columns("case_processing_times")[-4:]
        ['case_type_code', 'case_type', 'unit', 'value']
    """
    if theme not in THEME_FIELDS:
        raise ValueError(f"theme must be one of {sorted(THEME_FIELDS)}, got {theme!r}")
    fields = [name for field in THEME_FIELDS[theme] for name in (f"{field}_code", field)]
    return [*_HEAD_COLUMNS, *fields, *_TAIL_COLUMNS]


class Series(NamedTuple):
    """How one PxStat cube maps onto a theme's tidy frame.

    ``dims`` maps a theme field to the ``(code column, label column)`` of the
    cube dimension that fills it.
    """

    theme: str
    cube: str
    title: str
    dims: dict[str, tuple[str, str]]


_GENDER = ("VCTM_GENDER", "Victim gender")
_AGE = ("VCTM_AGE", "Victim age")
_EQUALITY_GROUP = ("EQGRP", "Equality group")
_VIOLENCE_TYPE = ("VIOLENCETYPE", "Violence type")
_CASE_TYPE = ("CASETYPE", "Case type")

#: Short series name -> cube definition.
SERIES: dict[str, Series] = {
    "victims_of_crime": Series(
        "police_recorded_victims",
        "PRCVCTM",
        "Police recorded crime: victims of crime, by crime type and victim gender",
        {"crime_type": ("CRMTYPE", "Crime type"), "age": _AGE, "gender": _GENDER},
    ),
    "victims_of_homicide": Series(
        "police_recorded_victims",
        "PRCHOM",
        "Police recorded crime: victims of homicide, by victim age and gender",
        {"age": _AGE, "gender": _GENDER},
    ),
    "crimes_all_ages": Series(
        "domestic_abuse_recorded",
        "DOMACVG",
        "Police recorded domestic abuse crimes, victims of all ages, by victim gender",
        {"gender": _GENDER},
    ),
    "crimes_by_offence_18plus": Series(
        "domestic_abuse_recorded",
        "DOMACVAC",
        "Police recorded domestic abuse crimes, victims aged 18+, by offence type and victim gender",
        {"gender": _GENDER, "category": ("OFFENCETYPE", "Offence type")},
    ),
    "homicides": Series(
        "domestic_abuse_recorded",
        "DAHVAG",
        "Police recorded domestic abuse homicide victims, by victim age and gender",
        {"gender": _GENDER, "age": _AGE},
    ),
    "homicide_relationship": Series(
        "domestic_abuse_recorded",
        "DAHVGR",
        "Police recorded domestic abuse homicide victims, by relationship to the offender and victim gender",
        {"gender": _GENDER, "category": ("RELATIONSHIPVO", "Relationship of victim to offender")},
    ),
    "adults_by_age_sex": Series(
        "survey_experience",
        "EXPGBVAG",
        "Adults who experienced gender-based violence in the last five years, by age group and sex",
        {"group": ("VCTM_AGE", "Victim age"), "sex": ("VCTM_SEX", "Victim sex")},
    ),
    "adults_by_group": Series(
        "survey_experience",
        "EXPVLADEQ",
        "Adults who experienced gender-based violence in the last five years, by violence type and equality group",
        {"violence_type": _VIOLENCE_TYPE, "group": _EQUALITY_GROUP},
    ),
    "age_16_by_group": Series(
        "survey_experience",
        "EXPVLYTHEQ",
        "16-year-olds who experienced gender-based violence in the last year, by violence type and equality group",
        {"violence_type": _VIOLENCE_TYPE, "group": _EQUALITY_GROUP},
    ),
    "prevalence": Series(
        "domestic_abuse_survey",
        "EXPDA",
        "Adults who experienced domestic abuse (Safe Community Survey 2018/19), by type, timeframe and gender",
        {"category": ("OFFENCETYPE", "Offence type"), "timeframe": ("TIMEFRAME", "Timeframe Label"), "gender": _GENDER},
    ),
    "perpetrator_relationship": Series(
        "domestic_abuse_survey",
        "DARPV",
        "Relationship of perpetrator to victim in the worst incident of domestic abuse (Safe Community Survey 2018/19)",
        {"category": ("RELATIONSHIPPV", "Relationship of perpetrator to victim")},
    ),
    "reported_to_police": Series(
        "domestic_abuse_survey",
        "LDARPG",
        "Lifetime domestic abuse victims who said the police came to know of at least one incident, by gender",
        {"gender": _GENDER},
    ),
    "sexual_offence_cases": Series(
        "case_processing_times",
        "CPTALCRM",
        "Median days to process sexual offence cases and all criminal cases",
        {"case_type": _CASE_TYPE},
    ),
    "domestic_abuse_cases": Series(
        "case_processing_times",
        "CPTDAC",
        "Median days to process domestic abuse cases and all criminal cases",
        {"case_type": _CASE_TYPE},
    ),
}


def list_series() -> pd.DataFrame:
    """List the available series.

    Returns:
        DataFrame with columns ``theme``, ``series``, ``cube`` and ``title``.

    Example:
        >>> "victims_of_crime" in set(list_series()["series"])
        True
    """
    return pd.DataFrame(
        [{"theme": spec.theme, "series": name, "cube": spec.cube, "title": spec.title} for name, spec in SERIES.items()]
    )


def _dimension(df: pd.DataFrame, columns: tuple[str, str] | None, cube: str) -> tuple[pd.Series, pd.Series]:
    """Return ``(code, label)`` series for a dimension, or empty values when the cube has none."""
    if columns is None:
        empty = pd.Series([pd.NA] * len(df), index=df.index, dtype="object")
        return empty, empty
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise NISRADataNotFoundError(
            f"PxStat cube {cube} has no column(s) {missing}; its columns are {list(df.columns)}"
        )
    return df[columns[0]].astype(str), df[columns[1]].map(_clean_label)


def _period(df: pd.DataFrame, cube: str) -> tuple[pd.Series, str, pd.Series]:
    """Return ``(period, basis, start year)`` for a cube, checking the period format."""
    label_column = next((c for c in _PERIOD_BASES if c in df.columns), None)
    if _PERIOD_COLUMN not in df.columns or label_column is None:
        raise NISRADataNotFoundError(
            f"PxStat cube {cube} has no period column {_PERIOD_COLUMN!r} with one of {list(_PERIOD_BASES)}; "
            f"its columns are {list(df.columns)}"
        )
    basis = _PERIOD_BASES[label_column]
    period = df[_PERIOD_COLUMN].astype(str)
    years = period.str.extract(_PERIOD_PATTERNS[basis], expand=False)
    if years.isna().any():
        bad = sorted(period[years.isna()].unique())[:5]
        raise NISRADataNotFoundError(f"PxStat cube {cube} has {basis}-year periods in an unexpected format: {bad}")
    return period, basis, years.astype("Int64")


def tidy_cube(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Reshape one raw PxStat cube into its theme's tidy long format.

    Args:
        name: Short series name, a key of :data:`SERIES`.
        df: Raw frame from :func:`bolster.data_sources.nisra.pxstat.read_dataset`
            for that series' cube.

    Returns:
        DataFrame with the columns of :func:`output_columns` for the series' theme.

    Raises:
        ValueError: If ``name`` is not a series.
        NISRADataNotFoundError: If the cube lacks a column the series needs, has
            a period in an unexpected format or a unit other than ``Number`` or ``%``.

    Example:
        >>> raw = pd.DataFrame(
        ...     {
        ...         "STATISTIC": ["MEDIAN_DAYS_PROCESS"],
        ...         "Statistic Label": ["Median days taken to process"],
        ...         "TLIST(A1)": ["2025/26"],
        ...         "Financial year": ["2025/26"],
        ...         "CASETYPE": ["ALLDAC"],
        ...         "Case type": ["All domestic abuse cases"],
        ...         "UNIT": ["Number"],
        ...         "VALUE": [100],
        ...     }
        ... )
        >>> tidy_cube("domestic_abuse_cases", raw)[["period_basis", "year", "value"]].values.tolist()
        [['financial', 2025, 100]]
    """
    if name not in SERIES:
        raise ValueError(f"series must be one of {sorted(SERIES)}, got {name!r}")
    spec = SERIES[name]

    measure_column = next((c for c in _MEASURE_COLUMNS if c in df.columns), None)
    required = [_STATISTIC_COLUMN, _UNIT_COLUMN, _VALUE_COLUMN]
    missing = [c for c in required if c not in df.columns]
    if missing or measure_column is None:
        raise NISRADataNotFoundError(
            f"PxStat cube {spec.cube} lacks expected column(s) {missing or list(_MEASURE_COLUMNS)}; "
            f"its columns are {list(df.columns)}"
        )
    unexpected = sorted(set(df[_UNIT_COLUMN].astype(str)) - set(_UNITS))
    if unexpected:
        raise NISRADataNotFoundError(f"PxStat cube {spec.cube} has unexpected units {unexpected}; expected {_UNITS}")

    period, basis, year = _period(df, spec.cube)
    columns: dict[str, pd.Series | str] = {
        "theme": spec.theme,
        "series": name,
        "cube": spec.cube,
        "statistic": df[_STATISTIC_COLUMN],
        "measure": df[measure_column].map(_clean_label),
        "period": period,
        "period_basis": basis,
        "year": year,
    }
    for field in THEME_FIELDS[spec.theme]:
        columns[f"{field}_code"], columns[field] = _dimension(df, spec.dims.get(field), spec.cube)
    columns["unit"] = df[_UNIT_COLUMN]
    columns["value"] = pd.to_numeric(df[_VALUE_COLUMN], errors="coerce")

    tidy = pd.DataFrame(columns)
    return tidy[output_columns(spec.theme)].reset_index(drop=True)


def _get_theme(theme: str, series: str | None, force_refresh: bool = False) -> pd.DataFrame:
    """Read and tidy the cubes of one theme, optionally restricted to one series."""
    names = [name for name, spec in SERIES.items() if spec.theme == theme]
    if series is not None:
        if series not in names:
            raise ValueError(f"series must be one of {names}, got {series!r}")
        names = [series]

    frames = []
    for name in names:
        cube = SERIES[name].cube
        frame = tidy_cube(name, read_dataset(cube, force_refresh=force_refresh))
        logger.info("Read cube %s: %d rows", cube, len(frame))
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def get_police_recorded_victims(series: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Get police recorded victims of crime and of homicide, Northern Ireland.

    Source: Police Recorded Crime Statistics, PSNI, financial years from 2007/08.
    ``victims_of_crime`` counts victims by crime type (violence with injury,
    violence without injury, stalking and harassment, sexual offences, and all
    police recorded crime) and gender, including gender unknown.
    ``victims_of_homicide`` counts homicide victims by age (under 18, 18+) and
    gender; homicide covers murder, manslaughter, corporate manslaughter and
    infanticide, counted in the year it is established as homicide. Combinations
    the cube does not publish (for example age by "all persons" in some years)
    are ``NaN``.

    Args:
        series: ``"victims_of_crime"``, ``"victims_of_homicide"`` or ``None``
            for both (two PxStat requests).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with the columns of
        ``output_columns("police_recorded_victims")``; ``unit`` is ``Number``.

    Raises:
        ValueError: If ``series`` is not one of that theme's series.
        NISRADataNotFoundError: If a cube's columns are not the expected ones.
        bolster.data_sources.nisra.pxstat.PxStatError: If PxStat returns an error.

    Example:
        >>> df = get_police_recorded_victims("victims_of_homicide")  # doctest: +SKIP
        >>> df["cube"].unique().tolist()  # doctest: +SKIP
        ['PRCHOM']
    """
    return _get_theme("police_recorded_victims", series, force_refresh=force_refresh)


def get_domestic_abuse_recorded(series: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Get police recorded domestic abuse figures, Northern Ireland.

    Source: Domestic Abuse Statistics, PSNI, financial years. Domestic abuse is
    a flag on crimes and incidents meeting the PSNI definition, not an offence
    type. Series: ``crimes_all_ages`` (from 2004/05, by victim gender, all
    victim ages), ``crimes_by_offence_18plus`` (2024/25 onward, victims aged
    18 and over, by offence type), ``homicides`` (from 2007/08, by victim age
    and gender) and ``homicide_relationship`` (from 2021/22, partner or
    ex-partner versus other family relationship). ``category`` holds the
    offence type or the relationship, ``NaN`` for the other series.

    Args:
        series: One of the four series above, or ``None`` for all (four requests).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with the columns of
        ``output_columns("domestic_abuse_recorded")``; ``unit`` is ``Number``.

    Raises:
        ValueError: If ``series`` is not one of that theme's series.
        NISRADataNotFoundError: If a cube's columns are not the expected ones.
        bolster.data_sources.nisra.pxstat.PxStatError: If PxStat returns an error.

    Example:
        >>> df = get_domestic_abuse_recorded("crimes_all_ages")  # doctest: +SKIP
        >>> df["period_basis"].unique().tolist()  # doctest: +SKIP
        ['financial']
    """
    return _get_theme("domestic_abuse_recorded", series, force_refresh=force_refresh)


def get_survey_experience(series: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Get survey figures on experiences of gender-based violence, Northern Ireland.

    Percentages of respondents who say they experienced it, whether or not it
    was reported. Respondents were given a definition of gender-based violence
    as violence directed against a person because of their gender or that
    affects people of a particular gender disproportionately. Series:
    ``adults_by_age_sex`` and ``adults_by_group`` (Northern Ireland Life and
    Times Survey, adults 18+, experience in the last five years, calendar
    years 2022-2024) and ``age_16_by_group`` (Young Life and Times Survey,
    experience in the last year because of their gender, 2023-2024). Cells
    suppressed for small samples are ``NaN``. ``group`` is an age band (for
    ``adults_by_age_sex``) or an equality group (age, sex, religion or
    disability for adults; gender, religion, disability or sexual orientation
    for 16-year-olds); group codes are not shared between series.

    Args:
        series: One of the three series above, or ``None`` for all (three requests).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with the columns of
        ``output_columns("survey_experience")``; ``unit`` is ``%``.

    Raises:
        ValueError: If ``series`` is not one of that theme's series.
        NISRADataNotFoundError: If a cube's columns are not the expected ones.
        bolster.data_sources.nisra.pxstat.PxStatError: If PxStat returns an error.

    Example:
        >>> df = get_survey_experience("age_16_by_group")  # doctest: +SKIP
        >>> df["period_basis"].unique().tolist()  # doctest: +SKIP
        ['calendar']
    """
    return _get_theme("survey_experience", series, force_refresh=force_refresh)


def get_domestic_abuse_survey(series: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Get the 2018/19 Safe Community Survey domestic abuse module, Northern Ireland.

    Northern Ireland Safe Community Survey (Department of Justice), adults
    16-74, single survey year ``2018/19``. Series: ``prevalence`` (percentage
    of adults who experienced each type of domestic abuse, over a lifetime
    since age 16 or in the previous three years, by gender),
    ``perpetrator_relationship`` (percentage of perpetrators by relationship to
    the victim, for the single worst incident) and ``reported_to_police``
    (percentage of lifetime victims who said the police came to know about at
    least one incident, by gender). ``category`` is the abuse type or the
    relationship, ``NaN`` for ``reported_to_police``; ``timeframe`` is
    ``NaN`` except for ``prevalence``.

    Args:
        series: One of the three series above, or ``None`` for all (three requests).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with the columns of
        ``output_columns("domestic_abuse_survey")``; ``unit`` is ``%``.

    Raises:
        ValueError: If ``series`` is not one of that theme's series.
        NISRADataNotFoundError: If a cube's columns are not the expected ones.
        bolster.data_sources.nisra.pxstat.PxStatError: If PxStat returns an error.

    Example:
        >>> df = get_domestic_abuse_survey("reported_to_police")  # doctest: +SKIP
        >>> df["period"].unique().tolist()  # doctest: +SKIP
        ['2018/19']
    """
    return _get_theme("domestic_abuse_survey", series, force_refresh=force_refresh)


def get_case_processing_times(series: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Get court case processing times for sexual offence and domestic abuse cases.

    Source: Prosecution and Conviction Statistics, Department of Justice,
    financial years. The value is the median number of calendar days from the
    offence being reported to the case being completed at court (Crown Court,
    adult magistrates' and youth magistrates' courts; court recess excluded),
    for cases dealt with in the year. ``sexual_offence_cases`` runs from
    2013/14; ``domestic_abuse_cases`` from 2022/23 and covers cases with at
    least one offence prosecuted under the Domestic Abuse and Civil
    Proceedings Act (Northern Ireland) 2021. Each carries the all-criminal-cases
    median for comparison. Cases ending in an out-of-court disposal are not
    included.

    Args:
        series: ``"sexual_offence_cases"``, ``"domestic_abuse_cases"`` or ``None``
            for both (two requests).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with the columns of
        ``output_columns("case_processing_times")``; ``unit`` is ``Number`` (days).

    Raises:
        ValueError: If ``series`` is not one of that theme's series.
        NISRADataNotFoundError: If a cube's columns are not the expected ones.
        bolster.data_sources.nisra.pxstat.PxStatError: If PxStat returns an error.

    Example:
        >>> df = get_case_processing_times("domestic_abuse_cases")  # doctest: +SKIP
        >>> sorted(df["case_type_code"].unique())  # doctest: +SKIP
        ['ALLCRMC', 'ALLDAC']
    """
    return _get_theme("case_processing_times", series, force_refresh=force_refresh)


def get_all(force_refresh: bool = False) -> pd.DataFrame:
    """Get every series as one long frame (fourteen PxStat requests).

    The themes have different breakdown columns, so the result carries all of
    them; fields a series does not have are ``NaN``. Prefer the theme
    accessors, and do not compare ``value`` across ``unit`` or ``period_basis``.

    Args:
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with the columns of every theme, ``theme`` and ``series`` first.

    Example:
        >>> df = get_all()  # doctest: +SKIP
        >>> sorted(df["theme"].unique())[:2]  # doctest: +SKIP
        ['case_processing_times', 'domestic_abuse_recorded']
    """
    frames = [_get_theme(theme, None, force_refresh=force_refresh) for theme in THEME_FIELDS]
    return pd.concat(frames, ignore_index=True)


def validate_data(df: pd.DataFrame) -> bool:
    """Validate a frame from one of the ``get_*`` accessors.

    Checks that the identifying columns, ``unit`` and ``value`` are present, the
    frame is not empty, no value is negative, percentages do not exceed 100, no
    observation appears twice, every series has the same breakdown cells for
    every one of its periods, and each series' start years are consecutive
    (the single-period survey series trivially are). Missing values are
    allowed: they are suppressed or unpublished cells.

    Args:
        df: DataFrame from any ``get_*`` accessor (or a concatenation).

    Returns:
        True if validation passes.

    Raises:
        NISRAValidationError: If any check fails.

    Example:
        >>> try:
        ...     validate_data(pd.DataFrame(columns=output_columns("case_processing_times")))
        ... except NISRAValidationError as error:
        ...     print(error)
        DataFrame is empty
    """
    missing = set(_HEAD_COLUMNS + _TAIL_COLUMNS) - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing required columns: {sorted(missing)}")
    if df.empty:
        raise NISRAValidationError("DataFrame is empty")

    if (df["value"].dropna() < 0).any():
        raise NISRAValidationError("Negative values found")
    over = df[(df["unit"] == "%") & (df["value"] > 100)]
    if not over.empty:
        raise NISRAValidationError(f"Percentages above 100 found for {sorted(over['series'].unique())}")

    breakdown = [c for c in df.columns if c.endswith("_code")]
    key = ["series", "statistic", *breakdown, "period"]
    duplicated = df.duplicated(subset=key, keep=False)
    if duplicated.any():
        raise NISRAValidationError(f"Duplicate observations for {sorted(df[duplicated]['series'].unique())}")

    for name, frame in df.groupby("series"):
        periods = frame["period"].nunique()
        per_cell = frame.groupby(["statistic", *breakdown], dropna=False)["period"].nunique()
        short = per_cell[per_cell != periods]
        if not short.empty:
            raise NISRAValidationError(
                f"Series {name!r}: {len(short)} breakdown cells lack observations for some of its {periods} periods"
            )
        years = sorted(frame["year"].dropna().unique())
        if years and years != list(range(years[0], years[-1] + 1)):
            raise NISRAValidationError(f"Series {name!r}: years are not consecutive: {years}")

    logger.info("Validation passed: %d rows across %d series", len(df), df["series"].nunique())
    return True


class _Additive(NamedTuple):
    """A published total and the parts that should add up to it."""

    series: str
    field: str
    total: str
    parts: tuple[str, ...]


_ADDITIVE_RULES = (
    _Additive("victims_of_crime", "gender", "All", ("1", "2", "Unknown")),
    _Additive("victims_of_homicide", "gender", "All", ("1", "2")),
    _Additive("victims_of_homicide", "age", "ALL", ("1", "2")),
    _Additive("crimes_all_ages", "gender", "All", ("1", "2", "3")),
    _Additive("crimes_by_offence_18plus", "category", "ALL", ("1", "2", "3", "4", "5", "6")),
    _Additive("homicides", "gender", "All", ("1", "2")),
    _Additive("homicides", "age", "ALL", ("1", "2")),
    _Additive("homicide_relationship", "gender", "All", ("1", "2")),
)


def validate_additivity(df: pd.DataFrame) -> bool:
    """Validate that published parts add up to published totals.

    For the recorded-count series present in ``df`` (for example male, female
    and unknown victims against all persons), the parts must sum to the total
    wherever the total and every part are published. Cells with a missing value
    are skipped, never treated as zero.

    Args:
        df: DataFrame from a ``get_*`` accessor (or a concatenation).

    Returns:
        True if every check passes.

    Raises:
        NISRAValidationError: If required columns are missing or a total differs
            from the sum of its parts.

    Example:
        >>> frame = pd.DataFrame(columns=output_columns("police_recorded_victims"))
        >>> validate_additivity(frame)
        True
    """
    needed = {"series", "period", "statistic", "value"}
    if needed - set(df.columns):
        raise NISRAValidationError(f"Missing required columns: {sorted(needed - set(df.columns))}")

    for rule in _ADDITIVE_RULES:
        frame = df[df["series"] == rule.series]
        code = f"{rule.field}_code"
        if frame.empty:
            continue
        if code not in frame.columns:
            raise NISRAValidationError(f"Series {rule.series!r} has no column {code!r}")
        others = [c for c in frame.columns if c.endswith("_code") and c != code and frame[c].notna().any()]
        wide = frame.set_index(["statistic", "period", *others, code])["value"].unstack(code)
        absent = [c for c in (rule.total, *rule.parts) if c not in wide.columns]
        if absent:
            raise NISRAValidationError(f"Series {rule.series!r} has no {rule.field} code(s) {absent}")
        complete = wide[[rule.total, *rule.parts]].dropna()
        gap = complete[rule.total] - complete[list(rule.parts)].sum(axis=1)
        if (gap != 0).any():
            raise NISRAValidationError(
                f"Series {rule.series!r}: {rule.field} parts do not add up to the total in {int((gap != 0).sum())} cells"
            )
    return True
