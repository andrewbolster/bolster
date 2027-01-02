"""NISRA Cancer Waiting Times Module.

Provides access to Northern Ireland's cancer waiting times statistics,
measuring performance against key cancer treatment targets.

Cancer Waiting Time Targets:
    - 14-day: Urgent breast cancer referrals seen within 14 days
    - 31-day: Treatment started within 31 days of decision to treat
    - 62-day: Treatment started within 62 days of urgent GP referral

Data Coverage (monthly):
    - 31-day and 62-day by HSC Trust: from April 2008
    - 31-day and 62-day by Tumour Site: from December 2008
    - 14-day Breast by HSC Trust: April 2008 to March 2025. Later months are
      published for the regional breast service only, with ``trust`` set to
      "Northern Ireland" or "Northern Ireland excl. Southern and Western"
    - Breast Cancer Referrals: from April 2016

    Months without validated data (encompass rollout) are NaN.

HSC Trusts:
    - Belfast, Northern, South Eastern, Southern, Western

Tumour Sites:
    - Brain/Central Nervous System, Breast Cancer, Gynaecological Cancers,
    - Haematological Cancers, Head/Neck Cancer, Lower Gastrointestinal Cancer,
    - Lung Cancer, Other, Sarcomas, Skin Cancers, Upper Gastrointestinal Cancer,
    - Urological Cancer, Leukaemia, Penile, Thyroid

Original data source:
    https://www.health-ni.gov.uk/articles/cancer-waiting-times

Data is read from the latest quarterly Excel workbook published by the
Department of Health, found through the page above.

Example:
    >>> from bolster.data_sources.health_ni import cancer_waiting_times as cwt
    >>> df = cwt.get_latest_31_day_by_trust()
    >>> sorted(df.columns.tolist())
    ['date', 'month', 'over_target', 'performance_rate', 'total', 'trust', 'within_target', 'year']

    >>> df_tumour = cwt.get_latest_62_day_by_tumour()
    >>> 'tumour_site' in df_tumour.columns
    True
"""

import logging

import pandas as pd

from bolster.utils.excel import ExcelFile, parse_sheet

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file, find_latest_xlsx

logger = logging.getLogger(__name__)

ARTICLE_URL = "https://www.health-ni.gov.uk/articles/cancer-waiting-times"
_PUBLICATION_KEYWORD = "waiting-time-statistics-cancer"

# Labels the workbook uses for a category it also lists under another spelling
_CATEGORY_ALIASES = {"Leuk": "Leukaemia"}


def _read_tables(sheets: list[str], columns: dict[str, str], category: str, force_refresh: bool) -> pd.DataFrame:
    """Read monthly tables from the latest workbook.

    Rows sharing a month and category are added together.

    Args:
        sheets: Worksheet names, all with the same layout.
        columns: Workbook count column to output column name.
        category: Output name for the second column (trust or tumour site).
        force_refresh: Bypass the cache and re-download the workbook.

    Returns:
        DataFrame with columns: date, year, month, ``category`` and the counts.

    Raises:
        NISRADataNotFoundError: If the workbook cannot be found or downloaded.
        NISRAValidationError: If a sheet or column is missing.
    """
    url = find_latest_xlsx(ARTICLE_URL, keyword=_PUBLICATION_KEYWORD)
    path = download_file(url, force_refresh=force_refresh)

    frames = []
    with ExcelFile(path) as workbook:
        for sheet in sheets:
            if sheet not in workbook.sheet_names:
                raise NISRAValidationError(f"No sheet {sheet!r} in {url}")
            raw = parse_sheet(workbook, sheet)
            date_col, category_col = raw.columns[:2]
            if missing := set(columns) - set(raw.columns):
                raise NISRAValidationError(f"Missing columns {sorted(missing)} on {sheet!r} in {url}")
            frame = raw.dropna(subset=[date_col, category_col])
            counts = frame[list(columns)].apply(pd.to_numeric, errors="coerce").rename(columns=columns)
            counts.insert(0, "date", pd.to_datetime(frame[date_col]).dt.to_period("M").dt.to_timestamp())
            names = frame[category_col].astype(str).str.strip()
            counts.insert(1, category, names.replace(_CATEGORY_ALIASES))
            frames.append(counts)

    data = (
        pd.concat(frames)
        .groupby(["date", category], as_index=False)
        .agg({name: lambda s: s.sum(skipna=False) for name in columns.values()})
    )
    data.insert(1, "year", data["date"].dt.year)
    data.insert(2, "month", data["date"].dt.strftime("%B"))
    return data.sort_values(["date", category]).reset_index(drop=True)


def _performance(sheets: list[str], verb: str, days: int, category: str, force_refresh: bool) -> pd.DataFrame:
    """Read within/over/total counts and add ``performance_rate``."""
    columns = {
        f"Patients {verb} Within {days} Days": "within_target",
        f"Patients {verb} Over {days} Days": "over_target",
        f"Total Patients {verb}": "total",
    }
    data = _read_tables(sheets, columns, category, force_refresh)
    data["performance_rate"] = data["within_target"] / data["total"]
    return data


# ---------------------------------------------------------------------------
# Public data-fetching functions
# ---------------------------------------------------------------------------


def get_latest_31_day_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """Get 31-day waiting times by HSC Trust.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, trust, within_target,
        over_target, total, performance_rate.
    """
    return _performance(["Table 2"], "Treated", 31, "trust", force_refresh)


def get_latest_31_day_by_tumour(force_refresh: bool = False) -> pd.DataFrame:
    """Get 31-day waiting times by Tumour Site.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, tumour_site, within_target,
        over_target, total, performance_rate.
    """
    return _performance(["Table 3"], "Treated", 31, "tumour_site", force_refresh)


def get_latest_62_day_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """Get 62-day waiting times by HSC Trust.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, trust, within_target,
        over_target, total, performance_rate.

    Note:
        62-day data may contain fractional patient counts due to shared care
        arrangements between trusts.
    """
    return _performance(["Table 4"], "Treated", 62, "trust", force_refresh)


def get_latest_62_day_by_tumour(force_refresh: bool = False) -> pd.DataFrame:
    """Get 62-day waiting times by Tumour Site.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, tumour_site, within_target,
        over_target, total, performance_rate.
    """
    return _performance(["Table 5"], "Treated", 62, "tumour_site", force_refresh)


def get_latest_14_day_breast(force_refresh: bool = False) -> pd.DataFrame:
    """Get 14-day breast cancer waiting times by HSC Trust.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, trust, within_target,
        over_target, total, performance_rate. From April 2025 ``trust`` holds a
        regional label rather than an HSC Trust.
    """
    return _performance(["Table 6", "Table 7"], "Seen", 14, "trust", force_refresh)


def get_latest_breast_referrals(force_refresh: bool = False) -> pd.DataFrame:
    """Get breast cancer referrals by HSC Trust.

    Args:
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with columns: date, year, month, trust, total_referrals,
        urgent_referrals, urgent_rate.
    """
    columns = {"Total New Referrals": "total_referrals", "Urgent Referrals": "urgent_referrals"}
    data = _read_tables(["Table 8"], columns, "trust", force_refresh)
    data["urgent_rate"] = data["urgent_referrals"] / data["total_referrals"]
    return data


# ---------------------------------------------------------------------------
# Public combined function (named in the task brief)
# ---------------------------------------------------------------------------


def get_latest_cancer_waiting_times(
    target: str = "31-day",
    dimension: str = "trust",
    year: int | None = None,
    summary: bool = False,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Get cancer waiting times data for a given target and dimension.

    Args:
        target: Waiting time target — '31-day', '62-day', or '14-day'.
        dimension: Breakdown dimension — 'trust' or 'tumour' (tumour not
            available for 14-day).
        year: Optional year filter.  If None all years are returned.
        summary: If True return an annual performance summary aggregated
            across all groups instead of the full monthly series.
        force_refresh: Bypass the on-disk cache and re-download.

    Returns:
        DataFrame with wait-time performance data.

    Raises:
        ValueError: If an unsupported target / dimension combination is given.
        NISRADataNotFoundError: If there is no data for ``year``.
    """
    if target == "31-day" and dimension == "trust":
        df = get_latest_31_day_by_trust(force_refresh=force_refresh)
    elif target == "31-day" and dimension == "tumour":
        df = get_latest_31_day_by_tumour(force_refresh=force_refresh)
    elif target == "62-day" and dimension == "trust":
        df = get_latest_62_day_by_trust(force_refresh=force_refresh)
    elif target == "62-day" and dimension == "tumour":
        df = get_latest_62_day_by_tumour(force_refresh=force_refresh)
    elif target == "14-day" and dimension == "trust":
        df = get_latest_14_day_breast(force_refresh=force_refresh)
    else:
        raise ValueError(f"Unsupported combination: target={target!r}, dimension={dimension!r}")

    if year is not None:
        available = sorted(df["year"].unique().tolist())
        if year not in available:
            raise NISRADataNotFoundError(f"No {target} data for {year}; available: {available[0]}-{available[-1]}")
        df = df[df["year"] == year].reset_index(drop=True)

    if summary:
        group_col = "trust" if "trust" in df.columns else "tumour_site"
        df = get_performance_summary_by_year(df, group_col)

    return df


# ---------------------------------------------------------------------------
# Helper / analysis functions (preserved from previous implementation)
# ---------------------------------------------------------------------------


def get_data_by_year(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """Filter data for a specific year.

    Args:
        df: DataFrame with 'year' column.
        year: Year to filter for.

    Returns:
        Filtered DataFrame.
    """
    return df[df["year"] == year].reset_index(drop=True)


def get_performance_summary_by_year(df: pd.DataFrame, group_col: str = "trust") -> pd.DataFrame:
    """Calculate annual performance summary.

    Args:
        df: DataFrame with performance data.
        group_col: Column to group by ('trust' or 'tumour_site').

    Returns:
        DataFrame with annual summary statistics.
    """
    summary = (
        df.groupby(["year", group_col])
        .agg(
            total_patients=("total", "sum"),
            within_target=("within_target", "sum"),
            over_target=("over_target", "sum"),
            months_reported=("total", "count"),
        )
        .reset_index()
    )
    summary["performance_rate"] = summary["within_target"] / summary["total_patients"]
    return summary


def get_ni_wide_performance(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate NI-wide performance (aggregated across all trusts/sites).

    Args:
        df: DataFrame with performance data.

    Returns:
        DataFrame with NI-wide monthly performance.
    """
    ni_wide = (
        df.groupby(["date", "year", "month"])
        .agg(
            within_target=("within_target", "sum"),
            over_target=("over_target", "sum"),
            total=("total", "sum"),
        )
        .reset_index()
    )
    ni_wide["performance_rate"] = ni_wide["within_target"] / ni_wide["total"]
    return ni_wide


def get_performance_trend(df: pd.DataFrame, window: int = 12) -> pd.DataFrame:
    """Calculate rolling performance trend.

    Args:
        df: DataFrame with NI-wide performance data.
        window: Rolling window size in months (default: 12).

    Returns:
        DataFrame with rolling average performance.
    """
    df = df.sort_values("date").copy()
    df["rolling_performance"] = df["performance_rate"].rolling(window=window, min_periods=1).mean()
    return df


def get_tumour_site_ranking(df: pd.DataFrame, year: int | None = None) -> pd.DataFrame:
    """Rank tumour sites by performance.

    Args:
        df: DataFrame with tumour site data.
        year: Optional year to filter (default: all years).

    Returns:
        DataFrame ranked by performance (worst to best).
    """
    if year:
        df = df[df["year"] == year]

    ranking = (
        df.groupby("tumour_site")
        .agg(
            total_patients=("total", "sum"),
            within_target=("within_target", "sum"),
        )
        .reset_index()
    )
    ranking["performance_rate"] = ranking["within_target"] / ranking["total_patients"]
    ranking = ranking.sort_values("performance_rate", ascending=True)
    ranking["rank"] = range(1, len(ranking) + 1)
    return ranking


def validate_performance_data(df: pd.DataFrame) -> bool:  # pragma: no cover
    """Validate that performance data is internally consistent.

    Args:
        df: DataFrame with performance columns.

    Returns:
        True if validation passes.

    Raises:
        ValueError: If validation fails.

    Note:
        Rows with NaN values or zero totals are excluded from validation checks.
    """
    valid_df = df.dropna(subset=["within_target", "over_target", "total"])
    valid_df = valid_df[valid_df["total"] > 0]

    if len(valid_df) == 0:
        return True

    # Check within + over = total (with tolerance for fractional patients)
    total_check = abs(valid_df["within_target"] + valid_df["over_target"] - valid_df["total"]) < 1.0
    if not total_check.all():
        raise ValueError("within_target + over_target != total for some rows")

    # Check performance rate calculation
    expected_rate = valid_df["within_target"] / valid_df["total"]
    rate_check = abs(valid_df["performance_rate"] - expected_rate) < 0.001
    if not rate_check.all():
        raise ValueError("Performance rate calculation is incorrect")

    # Check performance rate is between 0 and 1
    valid_rates = valid_df["performance_rate"].replace([float("inf"), float("-inf")], float("nan")).dropna()
    if len(valid_rates) > 0 and not ((valid_rates >= 0) & (valid_rates <= 1)).all():
        raise ValueError("Performance rate outside 0-1 range")

    return True
