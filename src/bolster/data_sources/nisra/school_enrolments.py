"""Annual School Enrolments at Grant-Aided Schools (NI).

Department of Education (DE) school census statistics: how many pupils are enrolled in primary,
post-primary and special schools in Northern Ireland, from the NISRA PxStat API, plus the
provisional headline figures for the newest school year from the DE bulletin.

Two views come from PxStat:

- **Enrolments by geography** (:func:`get_enrolments`): pupils by sex, year group, free school
  meal entitlement and special educational needs (SEN), for each of primary, post-primary and
  special schools, by Local Government District (LGD), Assembly Area (the Westminster/Assembly
  parliamentary geography), District Electoral Area (DEA) or Health and Social Care Trust (HSCT).
  One matrix per sector and geography, ``DESC{P|PP|S}{LGD|AA|DEA|HSCT}``.
- **Equality profile** (:func:`get_equality_profile`): the ``DESCEQ`` matrix, a Northern Ireland
  level cross-tabulation of all three sectors combined by age band, sex, religion and ethnic group
  against free school meal entitlement and SEN.

A third view comes from the bulletin page, not PxStat:

- **Provisional headline** (:func:`get_provisional_headlines`): pupils by type of establishment for
  the newest school year, read from the files embedded in the DE datavis bulletin. PxStat lags the
  bulletin, so this is returned as its own, labelled frame and is never spliced onto the PxStat series.

What is counted:
    Enrolment is the number of pupils (a headcount, not full-time equivalents) recorded on the
    school census taken in October. Only grant-aided primary, post-primary (secondary non-grammar
    and grammar) and special schools are in the PxStat matrices; nursery schools, voluntary and
    private pre-school centres and independent schools are not. The matrix notes say of the geography:
    "The data refers to the residence of the pupils" (Local Government District 2014 for the LGD
    matrices), and "Pupils with unknown/ missing/ invalid addresses are only included at NI level". So
    the geographies are where pupils live, not where the school is. The matrices do not break pupils
    down by school management type; that split exists only for the number of schools, in the bulletin.

Free school meal entitlement (``FSME``):
    The ``DESCEQ`` matrix note defines it only as "Pupils in primary, post primary and special schools
    entitled to free school meals"; none of the enrolment matrix notes gives the eligibility rule, an
    income threshold or a history of changes to it. For pupils in nursery schools, units and pre-schools
    the notes say the figure "include[s] parents who are entitled to receive Income Support, or
    Income-Based Jobseeker's Allowance, or Employment Support Allowance where an award of income-based
    job-seekers allowance has been converted; or Universal Credit", because "school meals are not
    universally available to children in pre-school education". The only change of eligibility the
    publisher mentions is in the school leavers matrices (see
    :func:`bolster.data_sources.nisra.school_leavers.get_latest_school_leavers`): an extension of the
    Working Tax Credit free school meal criterion "to post-primary pupils from September 2014". The
    enrolment matrices carry no such note, so whether and how their ``FSME`` series changes there is
    not stated by the publisher.

Gaps and suppression:
    Academic years are strings such as ``"2024/25"``. The geography matrices have **no 2023/24
    period** (the census that year was affected by industrial action short of strike), although
    ``DESCEQ`` carries 2023/24 for the Northern Ireland total only; requesting a year a matrix does
    not hold raises :class:`NISRADataNotFoundError` rather than returning a neighbouring year. Cells
    the publisher has not released are ``NaN``, never zero. Within a geography the districts do
    not add up to the Northern Ireland row (a small unallocated remainder is published only in the
    Northern Ireland total), so the Northern Ireland total is a separate row, not a sum.

Related modules:
    :mod:`~bolster.data_sources.nisra.teacher_workforce` (teachers and pupil:teacher ratios, same
    LGD geography), :mod:`~bolster.data_sources.nisra.teacher_vacancies_absence`,
    :mod:`~bolster.data_sources.nisra.school_leavers` (leavers, not enrolments) and
    :mod:`bolster.data_sources.dfi.school_travel` (survey of pupils in years 8-12).

Data Source:
    **Statistics**: https://www.education-ni.gov.uk/articles/school-enrolments
    **PxStat matrices**: DESCEQ and DESC{P,PP,S}{LGD,AA,DEA,HSCT}

Update Frequency: Annual (provisional bulletin in December, finalised tables February/March)
Geographic Coverage: Northern Ireland (LGD, Assembly Area, DEA, HSCT)

Example:
    >>> from bolster.data_sources.nisra import school_enrolments
    >>> df = school_enrolments.get_enrolments("primary", "lgd")  # doctest: +SKIP
    >>> {"academic_year", "geography_code", "statistic", "value"}.issubset(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from typing import Literal

import pandas as pd
from bs4 import BeautifulSoup

from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.embedded_downloads import clean_labels, coerce_numeric, read_tables
from bolster.utils.web import LinkNotFoundError, find_academic_year_publication_link, is_url_host, session

from ._base import NISRADataNotFoundError, NISRAValidationError

logger = logging.getLogger(__name__)

Sector = Literal["primary", "post_primary", "special", "all"]
Geography = Literal["lgd", "assembly_area", "dea", "hsct"]

NI_CODE = "N92000002"
"""Code of the Northern Ireland total row in every PxStat geography."""

_EQUALITY_MATRIX = "DESCEQ"

_SECTOR_PREFIX = {"primary": "DESCP", "post_primary": "DESCPP", "special": "DESCS"}
_GEOGRAPHY_SUFFIX = {"lgd": "LGD", "assembly_area": "AA", "dea": "DEA", "hsct": "HSCT"}
# (code column, label column) of the geography dimension in each matrix
_GEOGRAPHY_COLUMNS = {
    "lgd": ("LGD2014", "Local Government District"),
    "assembly_area": ("AA", "Assembly Area"),
    "dea": ("DEA2014", "District Electoral Area"),
    "hsct": ("HSCT", "Health and Social Care Trust"),
}
_YEAR_COLUMN = "TLIST(A1)"

_PUBLICATION_URL = "https://www.education-ni.gov.uk/publications/school-enrolments-{slug}-statistical-bulletins"
_LINK_TEXT = "enrolments at grant-aided schools"
_TABLE_TITLE_WORDS = ("number of pupils", "type of establishment")
_ACADEMIC_YEAR_RE = re.compile(r"\b(\d{4})/(\d{2})\b")
_PROVISIONAL_RE = re.compile(r"[^.]*\bprovisional and subject to change[^.]*\.", re.IGNORECASE)


def _matrix_code(sector: str, geography: str) -> str:
    if sector not in _SECTOR_PREFIX:
        raise ValueError(f"sector must be one of {[*_SECTOR_PREFIX, 'all']}, got {sector!r}")
    if geography not in _GEOGRAPHY_SUFFIX:
        raise ValueError(f"geography must be one of {list(_GEOGRAPHY_SUFFIX)}, got {geography!r}")
    return f"{_SECTOR_PREFIX[sector]}{_GEOGRAPHY_SUFFIX[geography]}"


def _select_year(df: pd.DataFrame, academic_year: str | None, matrix: str) -> pd.DataFrame:
    """Keep one academic year, or raise if the matrix does not hold it."""
    if academic_year is None:
        return df
    available = sorted(df["academic_year"].unique())
    if academic_year not in available:
        raise NISRADataNotFoundError(f"{matrix} has no data for {academic_year!r}; published years: {available}")
    return df[df["academic_year"] == academic_year].reset_index(drop=True)


def _fetch_enrolments(sector: str, geography: str, force_refresh: bool = False) -> pd.DataFrame:
    matrix = _matrix_code(sector, geography)
    code_col, label_col = _GEOGRAPHY_COLUMNS[geography]
    raw = read_dataset(matrix, force_refresh=force_refresh)
    return pd.DataFrame(
        {
            "sector": sector,
            "academic_year": raw[_YEAR_COLUMN],
            "year_start": raw[_YEAR_COLUMN].str.slice(0, 4).astype(int),
            "geography_code": raw[code_col],
            "geography": raw[label_col],
            "statistic": raw["STATISTIC"],
            "statistic_label": raw["Statistic Label"],
            "value": pd.to_numeric(raw["VALUE"], errors="coerce").astype("float64"),
        }
    )


def get_enrolments(
    sector: Sector = "primary",
    geography: Geography = "lgd",
    academic_year: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Pupils at grant-aided schools by sector and geography (school census, October).

    **There is no 2023/24 in these matrices, for any sector or geography.** The publisher's matrix note
    says the 2023/24 census was affected by industrial action (Action Short of Strike), so the
    Department was "unable to obtain all the information usually received via electronic census returns,
    for example pupil address. Therefore, this data is not available for 2023/24." Consecutive rows
    across that gap are two years apart (2022/23 then 2024/25), not one, so do not read the difference
    as a one-year change. Geography follows the pupil's residence (see the module notes), and
    ``FSME`` is the publisher's free school meal entitlement count (see "Free school meal entitlement"
    in the module notes for what the notes do and do not define).

    Args:
        sector: ``"primary"``, ``"post_primary"``, ``"special"``, or ``"all"`` to stack the three.
            Primary rows include the preparatory departments of grammar schools; nursery, pre-school
            and independent schools are not in these matrices.
        geography: ``"lgd"`` (Local Government District), ``"assembly_area"``, ``"dea"`` (District
            Electoral Area) or ``"hsct"`` (Health and Social Care Trust). Residence of the pupil.
        academic_year: Keep one school year such as ``"2024/25"``. A year the matrix does not hold
            (for instance 2023/24) raises rather than returning another year.
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Tidy DataFrame with ``sector``, ``academic_year``, ``year_start``, ``geography_code``,
        ``geography``, ``statistic`` (the PxStat code, e.g. ``"All"``, ``"Female"``, ``"FSME"``,
        ``"SENStatement"``, ``"Year3"``), ``statistic_label`` and ``value`` (pupil headcount; ``NaN``
        where the cell is not published). The ``"All"`` statistic is total enrolment; ``FSME`` and the
        SEN statistics overlap with each other and with sex and year-group counts, so only one
        breakdown at a time adds to ``"All"``. Includes a Northern Ireland row
        (``geography_code == "N92000002"``).

    Raises:
        ValueError: For an unknown ``sector`` or ``geography``.
        NISRADataNotFoundError: If ``academic_year`` is not in the matrix.
        PxStatError: If the PxStat API fails.

    Example:
        >>> get_enrolments("tertiary")
        Traceback (most recent call last):
            ...
        ValueError: sector must be one of ['primary', 'post_primary', 'special', 'all'], got 'tertiary'
    """
    if sector == "all":
        frames = [_fetch_enrolments(s, geography, force_refresh=force_refresh) for s in _SECTOR_PREFIX]
        df = pd.concat(frames, ignore_index=True)
        return _select_year(df, academic_year, f"DESC*{_GEOGRAPHY_SUFFIX[geography]}")
    df = _fetch_enrolments(sector, geography, force_refresh=force_refresh)
    return _select_year(df, academic_year, _matrix_code(sector, geography))


def get_equality_profile(
    measure: Literal["count", "percent"] = "count", academic_year: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Northern Ireland pupils by equality group against free school meals and SEN (``DESCEQ``).

    Covers primary, post-primary and special schools together. Each equality group (an age band,
    sex, religion or ethnic group) is cross-tabulated with free school meal entitlement (``FSME``),
    SEN with a statement (``SSEN``), SEN without a statement (``NONSSEN``) and total enrolment
    (``TE``).

    Args:
        measure: ``"count"`` for pupil numbers, ``"percent"`` for the publisher's percentages. For
            ``FSME``/``SSEN``/``NONSSEN`` a percentage is the share of that equality group; for
            ``TE`` it is the group's share of all pupils (``100`` for the Northern Ireland row).
        academic_year: Keep one school year such as ``"2024/25"``. Years the matrix does not hold
            raise :class:`NISRADataNotFoundError`.
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        DataFrame with ``academic_year``, ``year_start``, ``group_code``, ``group_type`` (``Age``,
        ``Sex``, ``Religion``, ``Ethnic group`` or ``Total``), ``group``, ``category_code``,
        ``category``, ``unit`` and ``value``. For 2023/24 only the Northern Ireland total is
        published; the equality-group cells are ``NaN``, not zero.

    Raises:
        ValueError: For an unknown ``measure``.
        NISRADataNotFoundError: If ``academic_year`` is not in the matrix.
        PxStatError: If the PxStat API fails.

    Example:
        >>> get_equality_profile("share")
        Traceback (most recent call last):
            ...
        ValueError: measure must be 'count' or 'percent', got 'share'
    """
    statistic = {"count": "NumPl", "percent": "PercPl"}.get(measure)
    if statistic is None:
        raise ValueError(f"measure must be 'count' or 'percent', got {measure!r}")
    raw = read_dataset(_EQUALITY_MATRIX, force_refresh=force_refresh)
    raw = raw[raw["STATISTIC"] == statistic]
    parts = raw["Equality group"].str.split(" - ", n=1, expand=True)
    two_part = parts[1].notna()
    df = pd.DataFrame(
        {
            "academic_year": raw[_YEAR_COLUMN],
            "year_start": raw[_YEAR_COLUMN].str.slice(0, 4).astype(int),
            "group_code": raw["EQGRP"],
            "group_type": parts[0].where(two_part, "Total"),
            "group": parts[1].where(two_part, parts[0]),
            "category_code": raw["FSMSEN"],
            "category": raw["SEN and free school meals"],
            "unit": raw["UNIT"],
            "value": pd.to_numeric(raw["VALUE"], errors="coerce").astype("float64"),
        }
    ).reset_index(drop=True)
    return _select_year(df, academic_year, _EQUALITY_MATRIX)


def get_provisional_headline_url(force_refresh: bool = False) -> str:
    """Find the newest annual enrolments bulletin (a NISRA datavis page with embedded downloads).

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        URL of the datavis bulletin.

    Raises:
        NISRADataNotFoundError: If no recent publication page links to the bulletin.
    """
    try:
        return find_academic_year_publication_link(
            _PUBLICATION_URL,
            lambda text, href: is_url_host(href, "datavis.nisra.gov.uk") and _LINK_TEXT in text.lower(),
            force_refresh=force_refresh,
        )
    except LinkNotFoundError as exc:
        raise NISRADataNotFoundError("Could not find an annual enrolments bulletin") from exc


def _page_text(html: str) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(html, "html.parser").get_text(" "))


def parse_provisional_headlines(html: str, url: str = "") -> pd.DataFrame:
    """Read the pupils-by-establishment table for the bulletin's newest year from the bulletin HTML.

    The table is found by its title, not its position, and only the newest year's column is kept.

    Args:
        html: The bulletin page HTML.
        url: Where the page came from, recorded in the ``source_url`` column.

    Returns:
        See :func:`get_provisional_headlines`.

    Raises:
        NISRADataNotFoundError: If the table, its newest-year column or the publisher's
            "provisional" statement is missing, since the figures could not be labelled.
        NISRAValidationError: If the table title carries no academic year.
    """
    tables = read_tables(html)
    table = next(
        (t for t in tables.values() if all(word in t.title.lower() for word in _TABLE_TITLE_WORDS)),
        None,
    )
    if table is None:
        raise NISRADataNotFoundError(f"No table with a title containing {_TABLE_TITLE_WORDS} in the bulletin")
    years = _ACADEMIC_YEAR_RE.findall(table.title)
    if not years:
        raise NISRAValidationError(f"No academic year in table title: {table.title!r}")
    start, end = years[-1]
    academic_year = f"{start}/{end}"
    column = f"{start}_{end}"
    data = table.data
    if column not in data.columns:
        raise NISRADataNotFoundError(f"Table {table.label!r} has no {column!r} column; columns: {list(data.columns)}")
    note = _PROVISIONAL_RE.search(_page_text(html))
    if note is None:
        raise NISRADataNotFoundError("The bulletin carries no 'provisional and subject to change' statement")
    return pd.DataFrame(
        {
            "school_type": clean_labels(data.iloc[:, 0]),
            "academic_year": academic_year,
            "year_start": int(start),
            "pupils": coerce_numeric(data[column]),
            "status": "provisional",
            "publisher_note": note.group(0).strip(),
            "source_url": url,
        }
    )


def get_provisional_headlines(force_refresh: bool = False) -> pd.DataFrame:
    """Provisional pupils by type of establishment for the newest school year.

    Read from the DE bulletin, which is published before PxStat is updated, so the year here is
    usually later than any in :func:`get_enrolments`. It is a separate frame on purpose: it counts
    establishments PxStat leaves out (pre-school centres, nursery schools, independent schools),
    its figures are provisional and may be revised, and it must not be appended to the PxStat series.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        DataFrame with ``school_type`` (e.g. ``"Primary and preparatory depts - Years 1-7 - Total"``),
        ``academic_year``, ``year_start``, ``pupils`` (``NaN`` if not published), ``status``
        (always ``"provisional"``), ``publisher_note`` (the publisher's own wording) and ``source_url``.

    Raises:
        NISRADataNotFoundError: If the bulletin, its table or its provisional statement cannot be found.
    """
    url = get_provisional_headline_url(force_refresh=force_refresh)
    response = session.get(url, timeout=90, force_refresh=force_refresh)
    return parse_provisional_headlines(response.text, url)


def validate_data(df: pd.DataFrame) -> bool:
    """Validate a :func:`get_enrolments` frame.

    Args:
        df: Output of :func:`get_enrolments`.

    Returns:
        ``True`` if valid.

    Raises:
        NISRAValidationError: If columns are missing, the frame is empty, a count is negative,
            the Northern Ireland row is absent, or a year's districts add up to more than the
            Northern Ireland total for the ``All`` statistic.
    """
    required = {"sector", "academic_year", "geography_code", "geography", "statistic", "value"}
    missing = required - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing expected columns: {sorted(missing)}")
    if df.empty:
        raise NISRAValidationError("No enrolment rows")
    if (df["value"] < 0).any():
        raise NISRAValidationError("Enrolment counts must be non-negative")
    if NI_CODE not in set(df["geography_code"]):
        raise NISRAValidationError("No Northern Ireland total row")
    total = df[df["statistic"] == "All"]
    ni = total[total["geography_code"] == NI_CODE].groupby(["sector", "academic_year"])["value"].sum()
    parts = total[total["geography_code"] != NI_CODE].groupby(["sector", "academic_year"])["value"].sum()
    excess = (parts - ni.reindex(parts.index)) > 0
    if excess.any():
        raise NISRAValidationError(f"Districts exceed the Northern Ireland total for {list(excess[excess].index)}")
    return True


def validate_equality_profile(df: pd.DataFrame) -> bool:
    """Validate a count frame from :func:`get_equality_profile`.

    Checks that, for every year with published equality-group cells, each of age, sex, religion and
    ethnic group adds up to the Northern Ireland total enrolment.

    Args:
        df: Output of :func:`get_equality_profile` with ``measure="count"``.

    Returns:
        ``True`` if valid.

    Raises:
        NISRAValidationError: If columns are missing, a count is negative, there is no Northern
            Ireland total, or a group type does not add up to it.
    """
    required = {"academic_year", "group_type", "group", "category_code", "unit", "value"}
    missing = required - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing expected columns: {sorted(missing)}")
    if set(df["unit"]) != {"Number"}:
        raise NISRAValidationError("validate_equality_profile expects count rows (unit 'Number')")
    if (df["value"] < 0).any():
        raise NISRAValidationError("Counts must be non-negative")
    enrolment = df[df["category_code"] == "TE"]
    ni = enrolment[enrolment["group_type"] == "Total"].set_index("academic_year")["value"]
    if ni.empty or ni.isna().any():
        raise NISRAValidationError("Missing Northern Ireland total enrolment")
    for (year, group_type), rows in enrolment[enrolment["group_type"] != "Total"].groupby(
        ["academic_year", "group_type"]
    ):
        if rows["value"].notna().any() and rows["value"].sum() != ni[year]:
            raise NISRAValidationError(f"{group_type} groups do not add up to the total for {year}")
    return True
