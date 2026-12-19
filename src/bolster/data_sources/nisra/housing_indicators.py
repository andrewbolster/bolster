"""District-level housing affordability and pressure indicators (NI Programme for Government).

Three Programme for Government (PfG) "Better homes" indicator cubes from the NISRA PxStat API, each
by Local Government District (LGD). They measure different things from different sources and must
not be pooled or compared as if they were one family of estimates:

Housing costs as a proportion of household income (``INDHOUSCTLGD``): :func:`get_housing_cost_burden`
    The percentage of households spending 30 per cent or more of household income on housing costs,
    from the Family Resources Survey (FRS, Department for Communities), "based on the head of the
    household". It is a **survey estimate**, published as a whole number of per cent with no
    confidence interval. Because of small district samples the district values are **rolling
    three-year averages** (the cube's period labels such as ``"2021/22 - 2023/24"`` are three
    financial years pooled; the publisher notes that the ``2018/19 - 2021/22`` and
    ``2019/20 - 2022/23`` windows span four years because 2020/21 is omitted, its sample being
    greatly reduced by Covid-19). Overlapping windows share survey years, so consecutive periods
    are not independent. "Some figures are not available due to small sample sizes": those cells
    are ``NaN``. The cube has no Northern Ireland row; :func:`get_housing_cost_burden_ni` returns
    the all-household Northern Ireland figure for single financial years, taken from the
    equality-group cube ``INDHOUSCTEQ`` (its ``Northern Ireland`` group), which is not directly
    comparable to a three-year district window.

Housing stress (``INDHOUSTRSLGD``): :func:`get_housing_stress`
    The *number* of households in housing stress, where the publisher defines "housing stress" as
    "an applicant on the waiting list (with no existing NIHE/Housing Association tenancy) having 30
    or more points under the Common Selection Scheme" (Northern Ireland Housing Statistics,
    Department for Communities). It is an **administrative count of social-housing waiting-list
    applicants**, not a survey estimate and not a share of households: it is not an affordability
    measure in the income sense and has no confidence interval. The publisher notes that LGD data
    exist only from 2013/14. A Northern Ireland row is added from the equality-group cube
    ``INDHOUSTRSEQ``.

Availability of suitable housing (``INDSUITHOUSLGD``): :func:`get_suitable_housing`
    Despite its title, the measure is the percentage of households "who report being either 'very
    satisfied' or 'fairly satisfied' with their house or flat", from the Continuous Household
    Survey (CHS). It is a **survey estimate** published with a 95 per cent confidence interval
    (``ci_lower_pct``, ``ci_upper_pct``, one decimal place) while the estimate itself is a whole
    number of per cent; intervals are wide for small districts and overlap between most districts.
    The publisher warns that data collection moved to telephone interviewing for 2020/21 and
    2021/22, which "is likely to impact on the comparability" of those years with later ones. A
    Northern Ireland row (with its interval) is added from ``INDSUITHOUSEQ``.

For all three, the publishing body is the Executive Office PfG Analytics team (contact
pfganalytics@executiveoffice-ni.gov.uk), with the Department for Communities as data owner. The
equality-group (``...EQ``) cubes are otherwise not wrapped: only their Northern Ireland row is used.

Original data source:
    https://data.nisra.gov.uk/ (PfG indicator matrices) and
    https://www.communities-ni.gov.uk/topics/housing-statistics

PxStat matrices used:
    INDHOUSCTLGD, INDHOUSCTEQ, INDHOUSTRSLGD, INDHOUSTRSEQ, INDSUITHOUSLGD, INDSUITHOUSEQ

Update Frequency: Annual
Geography: 11 LGDs (2014 boundaries), plus Northern Ireland where noted
Reference Period: financial years (April to March); see each loader

Example:
    >>> from bolster.data_sources.nisra import housing_indicators
    >>> housing_indicators.parse_period("2021/22 - 2023/24")
    (2021, 2024)
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.geography import with_lgd_code

logger = logging.getLogger(__name__)

NI_NAME = "Northern Ireland"
NI_CODE = "N92000002"

_PERIOD = "TLIST(A1)"
_FINANCIAL_YEAR = re.compile(r"(\d{4})/(\d{2})")


def parse_period(label: str) -> tuple[int, int]:
    """Parse a financial-year label, or a pooled range of them, to ``(year_start, year_ending)``.

    ``year_start`` is the calendar year in which the first financial year begins and ``year_ending``
    the calendar year in which the last one ends, so ``"2013/14"`` is ``(2013, 2014)`` and
    ``"2009/10 - 2011/12"`` is ``(2009, 2012)``. Separators of the form ``" - "`` and ``"-"`` are both read.

    Args:
        label: A period label as published.

    Returns:
        ``(year_start, year_ending)``.

    Raises:
        NISRAValidationError: If the label holds no financial year, or a financial year whose two
            halves are not consecutive.

    Example:
        >>> parse_period("2018/19 - 2021/22")
        (2018, 2022)
    """
    found = _FINANCIAL_YEAR.findall(label)
    if not found:
        raise NISRAValidationError(f"Cannot read a financial year from period label {label!r}")
    for start, tail in found:
        if (int(start) + 1) % 100 != int(tail):
            raise NISRAValidationError(f"Period label {label!r} has a non-consecutive financial year {start}/{tail}")
    return int(found[0][0]), int(found[-1][0]) + 1


def _require_period(df: pd.DataFrame, period: str | None, matrix: str) -> pd.DataFrame:
    """Keep rows of one period, or raise listing the periods the matrix holds."""
    if period is None:
        return df
    available = list(dict.fromkeys(df["period"]))
    if period not in available:
        raise NISRADataNotFoundError(f"{matrix} has no data for {period!r}; published: {available}")
    return df[df["period"] == period].reset_index(drop=True)


def _periods(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``year_start`` and ``year_ending`` parsed from the ``period`` column."""
    bounds = {label: parse_period(label) for label in df["period"].unique()}
    df["year_start"] = df["period"].map(lambda label: bounds[label][0]).astype("int64")
    df["year_ending"] = df["period"].map(lambda label: bounds[label][1]).astype("int64")
    return df


def _district_rows(raw: pd.DataFrame, matrix: str) -> pd.DataFrame:
    """Reduce a district cube to ``period``, ``lgd``, ``STATISTIC`` and ``VALUE`` (11 districts per period)."""
    frame = raw.rename(columns={_PERIOD: "period", "Local Government District": "lgd"})
    per_period = frame.groupby("period")["lgd"].nunique()
    if (per_period != 11).any():
        raise NISRAValidationError(f"{matrix} does not hold 11 districts in every period: {per_period.to_dict()}")
    return frame[["period", "lgd", "STATISTIC", "VALUE"]]


def _ni_rows(matrix: str, force_refresh: bool) -> pd.DataFrame:
    """The Northern Ireland rows of an equality-group cube, as ``period``, ``STATISTIC``, ``VALUE``."""
    raw = read_dataset(matrix, force_refresh=force_refresh)
    ni = raw[raw["EQUALGROUPS"] == NI_CODE]
    if ni.empty:
        raise NISRAValidationError(f"{matrix} has no {NI_CODE} ({NI_NAME}) row")
    return ni.rename(columns={_PERIOD: "period"})[["period", "STATISTIC", "VALUE"]]


def get_housing_cost_burden(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Share of households spending 30 per cent or more of income on housing, by district (``INDHOUSCTLGD``).

    A Family Resources Survey estimate on rolling three-year pooled windows; see the module notes.
    Withheld small-sample cells are ``NaN``. There is no Northern Ireland row (see
    :func:`get_housing_cost_burden_ni`).

    Args:
        period: Keep one pooled window such as ``"2021/22 - 2023/24"``. A window the cube does not
            hold raises :class:`NISRADataNotFoundError` listing the published windows.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period`` (as published), ``year_start``, ``year_ending``, ``lgd``,
        ``households_30pct_income_pct`` (float, per cent of households), ``is_total`` (always False)
        and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.
        NISRAValidationError: If the cube no longer holds 11 districts per period.

    Example:
        >>> get_housing_cost_burden(period="2021/22 - 2023/24")  # doctest: +SKIP
    """
    raw = read_dataset("INDHOUSCTLGD", force_refresh=force_refresh)
    df = _district_rows(raw, "INDHOUSCTLGD")
    df = df.assign(households_30pct_income_pct=pd.to_numeric(df["VALUE"], errors="coerce").astype("float64"))
    df = _periods(_require_period(df, period, "INDHOUSCTLGD"))
    df["is_total"] = False
    df = df.sort_values(["year_start", "year_ending", "lgd"]).reset_index(drop=True)
    columns = ["period", "year_start", "year_ending", "lgd", "households_30pct_income_pct", "is_total"]
    return with_lgd_code(df[columns], "lgd")


def get_housing_cost_burden_ni(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland share of households spending 30 per cent or more of income on housing, by single year.

    The all-household Northern Ireland row of the equality-group cube ``INDHOUSCTEQ`` (same measure and
    survey as :func:`get_housing_cost_burden`, but single financial years and no districts).

    Args:
        period: Keep one financial year such as ``"2023/24"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period``, ``year_start``, ``year_ending`` and
        ``households_30pct_income_pct`` (float, per cent), one row per financial year.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_housing_cost_burden_ni(period="2023/24")  # doctest: +SKIP
    """
    df = _ni_rows("INDHOUSCTEQ", force_refresh)
    df = df.assign(households_30pct_income_pct=pd.to_numeric(df["VALUE"], errors="coerce").astype("float64"))
    df = _periods(_require_period(df, period, "INDHOUSCTEQ"))
    df = df.sort_values("year_start").reset_index(drop=True)
    return df[["period", "year_start", "year_ending", "households_30pct_income_pct"]]


def get_housing_stress(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Households in housing stress by district, with a Northern Ireland row (``INDHOUSTRSLGD``).

    A count of waiting-list applicants with 30 or more Common Selection Scheme points (an
    administrative count, not a survey estimate); see the module notes. The Northern Ireland row
    comes from ``INDHOUSTRSEQ``, and is not the sum of the published districts when some applicants
    cannot be assigned to a district.

    Args:
        period: Keep one financial year such as ``"2025/26"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period`` (``"2013/14"``), ``year_start``, ``year_ending``, ``lgd``,
        ``households_in_housing_stress`` (nullable integer count), ``is_total`` (the Northern
        Ireland row, whose ``lgd_code`` is NaN) and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_housing_stress(period="2025/26")  # doctest: +SKIP
    """
    districts = _district_rows(read_dataset("INDHOUSTRSLGD", force_refresh=force_refresh), "INDHOUSTRSLGD")
    ni = _ni_rows("INDHOUSTRSEQ", force_refresh)
    ni = ni[ni["period"].isin(districts["period"])].assign(lgd=NI_NAME)
    df = pd.concat([districts, ni[districts.columns]], ignore_index=True)
    df["households_in_housing_stress"] = pd.to_numeric(df["VALUE"], errors="coerce").round().astype("Int64")
    df = _periods(_require_period(df, period, "INDHOUSTRSLGD"))
    df["is_total"] = df["lgd"] == NI_NAME
    df = df.sort_values(["year_start", "is_total", "lgd"]).reset_index(drop=True)
    columns = ["period", "year_start", "year_ending", "lgd", "households_in_housing_stress", "is_total"]
    return with_lgd_code(df[columns], "lgd")


def get_suitable_housing(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Households satisfied with their home, by district, with 95% intervals (``INDSUITHOUSLGD``).

    A Continuous Household Survey estimate (see the module notes: "availability of suitable
    housing" is measured by satisfaction). The Northern Ireland row and its interval come from
    ``INDSUITHOUSEQ``.

    Args:
        period: Keep one financial year such as ``"2025/26"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download the PxStat data.

    Returns:
        DataFrame with columns ``period``, ``year_start``, ``year_ending``, ``lgd``,
        ``households_satisfied_pct`` (float, per cent), ``ci_lower_pct`` and ``ci_upper_pct`` (the 95
        per cent confidence interval, float), ``is_total`` (the Northern Ireland row, whose
        ``lgd_code`` is NaN) and ``lgd_code``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.
        NISRAValidationError: If a statistic (estimate, lower or upper bound) is missing.

    Example:
        >>> get_suitable_housing(period="2025/26")  # doctest: +SKIP
    """
    districts = _district_rows(read_dataset("INDSUITHOUSLGD", force_refresh=force_refresh), "INDSUITHOUSLGD")
    ni = _ni_rows("INDSUITHOUSEQ", force_refresh)
    ni = ni[ni["period"].isin(districts["period"])].assign(lgd=NI_NAME)
    long = pd.concat([districts, ni[districts.columns]], ignore_index=True)
    names = {"INDSUITHOUS": "households_satisfied_pct", "LCI": "ci_lower_pct", "UCI": "ci_upper_pct"}
    absent = set(names) - set(long["STATISTIC"])
    unknown = set(long["STATISTIC"]) - set(names)
    if absent or unknown:
        raise NISRAValidationError(
            f"INDSUITHOUSLGD statistics changed: unexpected {sorted(unknown)}, missing {sorted(absent)}"
        )
    long["VALUE"] = pd.to_numeric(long["VALUE"], errors="coerce").astype("float64")
    df = long.pivot(index=["period", "lgd"], columns="STATISTIC", values="VALUE").rename(columns=names).reset_index()
    df.columns.name = None
    df = _periods(_require_period(df, period, "INDSUITHOUSLGD"))
    df["is_total"] = df["lgd"] == NI_NAME
    df = df.sort_values(["year_start", "is_total", "lgd"]).reset_index(drop=True)
    columns = ["period", "year_start", "year_ending", "lgd", *names.values(), "is_total"]
    return with_lgd_code(df[columns], "lgd")
