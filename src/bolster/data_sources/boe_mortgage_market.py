"""Bank of England mortgage market statistics: quoted mortgage rates and mortgage approvals (UK).

Wraps a small, verified set of series from the Bank of England Interactive Statistical Database (IADB).
Every series is monthly, UK-wide and published by the Bank under the code carried in the ``series_code``
column; the Bank's own description of the series is carried in the ``description`` column.

Northern Ireland has no separate mortgage-rate or mortgage-approvals series: these are UK aggregates of
UK-resident monetary financial institutions, and no regional breakdown is published. Use them as the UK
borrowing-cost backdrop to Northern Ireland house-price and sales statistics (see
:mod:`bolster.data_sources.nisra.property_sales` and :mod:`bolster.data_sources.ni_house_price_index`).

Quoted household mortgage rates (:func:`get_quoted_mortgage_rates`):
    The monthly interest rate of UK monetary financial institutions (excluding the central bank) on a
    sterling fixed-rate mortgage to households, by length of the fixed period and loan-to-value (LTV)
    ratio, not seasonally adjusted, in per cent. These are *quoted* rates (the rate lenders advertise
    for a standard product at that LTV), not the effective rate paid on new or outstanding lending.
    The series are ``IUMBV34`` (2 year, 75% LTV), ``IUMB482`` (2 year, 90% LTV), ``IUMZICQ`` (2 year, 60% LTV)
    and ``IUMBV42`` (5 year, 75% LTV). The Bank notes that the methodology for the quoted-rate series changed
    from January 2008 (applied back to January 2005) and from January 2016.

Mortgage approvals (:func:`get_mortgage_approvals`):
    The monthly number of total sterling approvals to individuals, seasonally adjusted: ``LPMVTVX`` for house
    purchase and ``LPMB4B3`` for remortgaging. Approvals are an indicator of borrowing for house purchase
    and of switching of existing mortgages, not completed lending.

Values are as published (rates in per cent with ``_pct`` in the column name, approvals as counts). A month
for which the Bank has published no value for a series (a blank or ``..`` cell, such as a series that reports with
a lag) is ``NaN``, never zero. The CSV is requested from the IADB ``fromshowcolumns.asp`` endpoint, which answers only requests that
carry a browser-like ``User-Agent``.

Relation to :mod:`bolster.data_sources.boe_base_rate`:
    ``boe_base_rate`` carries the Bank Rate (the policy rate). This module carries the market rates and
    approvals it feeds through to; there is no overlapping series.

Source:
    https://www.bankofengland.co.uk/boeapps/database/
    https://www.bankofengland.co.uk/statistics/money-and-credit

Update Frequency: Monthly (Money and Credit release, around the start of the second month after the reference month)
Geography: UK (no Northern Ireland breakdown)

Example:
    >>> from bolster.data_sources import boe_mortgage_market
    >>> sorted(boe_mortgage_market.QUOTED_RATE_SERIES)
    ['IUMB482', 'IUMBV34', 'IUMBV42', 'IUMZICQ']
"""

import io
import logging
import re

import pandas as pd

from bolster.utils.cache import CachedDownloader, DownloadError

logger = logging.getLogger(__name__)

IADB_URL = "https://www.bankofengland.co.uk/boeapps/iadb/fromshowcolumns.asp"

#: Browser-like User-Agent: the IADB endpoint rejects the library's own user agent.
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}

_PREFIX = "Monthly interest rate of UK monetary financial institutions (excl. Central Bank) sterling "
_SUFFIX = " mortgage to households (in percent) not seasonally adjusted"

#: Quoted fixed-rate household mortgage series: code -> (fixation_years, ltv_pct, Bank of England description).
QUOTED_RATE_SERIES: dict[str, tuple[int, int, str]] = {
    "IUMBV34": (2, 75, f"{_PREFIX}2 year (75% LTV) fixed rate{_SUFFIX}"),
    "IUMB482": (2, 90, f"{_PREFIX}2 year (90% LTV) fixed rate{_SUFFIX}"),
    "IUMZICQ": (2, 60, f"{_PREFIX}2 year (60% LTV) fixed rate{_SUFFIX}"),
    "IUMBV42": (5, 75, f"{_PREFIX}5 year (75% LTV) fixed rate{_SUFFIX}"),
}

#: Mortgage approvals series: code -> (purpose, Bank of England description).
APPROVALS_SERIES: dict[str, tuple[str, str]] = {
    "LPMVTVX": (
        "house_purchase",
        "Monthly number of total sterling approvals for house purchase to individuals seasonally adjusted",
    ),
    "LPMB4B3": (
        "remortgaging",
        "Monthly number of total sterling approvals for remortgaging to individuals seasonally adjusted",
    ),
}

QUOTED_RATE_COLUMNS = ["date", "period", "series_code", "fixation_years", "ltv_pct", "rate_pct", "description"]
APPROVALS_COLUMNS = ["date", "period", "series_code", "purpose", "approvals", "description"]


#: Cells the Bank leaves blank or marks ``..`` when a series has no value for a month.
_NOT_AVAILABLE = ("", "..")


class BoEDataError(Exception):
    """Raised when Bank of England data cannot be fetched or is not in the expected layout."""


class BoEDataNotFoundError(BoEDataError):
    """Raised when a requested series or period is not published."""


_downloader = CachedDownloader("boe", timeout=60)


def download_file(url: str, force_refresh: bool = False):
    """Download (or reuse the cached copy of) an IADB CSV, sending browser-like headers."""
    try:
        return _downloader.download(url, cache_ttl_hours=12, force_refresh=force_refresh, headers=BROWSER_HEADERS)
    except DownloadError as exc:
        raise BoEDataError(str(exc)) from exc


def _csv_url(codes: list[str], start_year: int) -> str:
    return (
        f"{IADB_URL}?csv.x=yes&Datefrom=01/Jan/{start_year}&Dateto=now&SeriesCodes={','.join(codes)}"
        "&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
    )


def _fetch(codes: list[str], start_year: int, force_refresh: bool) -> pd.DataFrame:
    """Download the IADB CSV for ``codes`` and return one row per month, one column per series (float, NaN blank)."""
    path = download_file(_csv_url(codes, start_year), force_refresh=force_refresh)
    return parse_iadb_csv(path.read_bytes().decode("utf-8-sig"), codes)


def parse_iadb_csv(text: str, codes: list[str]) -> pd.DataFrame:
    """Parse an IADB ``CSVF=TN`` response into a frame indexed by month-end ``date`` with one column per code.

    Raises:
        BoEDataError: If the response is not a CSV with a ``DATE`` column and every requested series, or has
            an unparseable date or value.
    """
    if not re.match(r"\s*DATE\s*,", text):
        raise BoEDataError(f"Unexpected Bank of England response (not an IADB CSV): {text[:120]!r}")
    frame = pd.read_csv(io.StringIO(text), dtype=str)
    frame.columns = [str(c).strip() for c in frame.columns]
    missing = [c for c in codes if c not in frame.columns]
    if missing:
        raise BoEDataError(f"Bank of England CSV lacks series {missing}; has {list(frame.columns)}")
    dates = pd.to_datetime(frame["DATE"].str.strip(), format="%d %b %Y", errors="coerce")
    if dates.isna().any():
        raise BoEDataError(f"Unparseable dates in Bank of England CSV: {frame['DATE'][dates.isna()].tolist()[:5]}")
    values = frame[codes].apply(
        lambda col: pd.to_numeric(col.str.strip().replace(list(_NOT_AVAILABLE), pd.NA), errors="raise")
    )
    values.index = dates
    values.index.name = "date"
    return values.astype("float64").sort_index()


def _long(values: pd.DataFrame, period: str | None) -> pd.DataFrame:
    """Melt the wide frame to ``date``, ``period``, ``series_code``, ``value`` and apply the period filter."""
    out = values.reset_index().melt(id_vars="date", var_name="series_code", value_name="value")
    out["period"] = out["date"].dt.strftime("%Y-%m")
    out["date"] = out["date"].dt.to_period("M").dt.to_timestamp()
    if period is not None:
        available = sorted(out["period"].unique().tolist())
        if period not in available:
            raise BoEDataNotFoundError(f"Bank of England data has no month {period!r}; published: {available}")
        out = out[out["period"] == period]
    return out


def get_quoted_mortgage_rates(
    period: str | None = None, start_year: int = 2000, force_refresh: bool = False
) -> pd.DataFrame:
    """Quoted household fixed-rate mortgage rates by fixation length and LTV, monthly (UK, not seasonally adjusted).

    Args:
        period: Keep one month such as ``"2026-10"``; a month not published raises
            :class:`BoEDataNotFoundError` listing the published months.
        start_year: First calendar year requested from the IADB.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``series_code``,
        ``fixation_years``, ``ltv_pct``, ``rate_pct`` (per cent as published; ``NaN`` where not published)
        and the Bank's ``description``, sorted by series and date.

    Raises:
        BoEDataError: If the download fails or the CSV is not in the expected layout.
        BoEDataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_quoted_mortgage_rates(period="2026-10")  # doctest: +SKIP
    """
    codes = list(QUOTED_RATE_SERIES)
    out = _long(_fetch(codes, start_year, force_refresh), period)
    out["fixation_years"] = out["series_code"].map(lambda c: QUOTED_RATE_SERIES[c][0])
    out["ltv_pct"] = out["series_code"].map(lambda c: QUOTED_RATE_SERIES[c][1])
    out["description"] = out["series_code"].map(lambda c: QUOTED_RATE_SERIES[c][2])
    out = out.rename(columns={"value": "rate_pct"})[QUOTED_RATE_COLUMNS]
    return out.sort_values(["series_code", "date"]).reset_index(drop=True)


def get_mortgage_approvals(
    period: str | None = None, start_year: int = 2000, force_refresh: bool = False
) -> pd.DataFrame:
    """Monthly mortgage approvals to individuals for house purchase and for remortgaging (UK, seasonally adjusted).

    Args:
        period: Keep one month such as ``"2026-10"``; a month not published raises
            :class:`BoEDataNotFoundError` listing the published months.
        start_year: First calendar year requested from the IADB.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``series_code``, ``purpose``
        (``"house_purchase"`` or ``"remortgaging"``), ``approvals`` (number; ``NaN`` where the Bank has not
        yet published a value) and the Bank's ``description``.

    Raises:
        BoEDataError: If the download fails or the CSV is not in the expected layout.
        BoEDataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_mortgage_approvals(period="2026-10")  # doctest: +SKIP
    """
    codes = list(APPROVALS_SERIES)
    out = _long(_fetch(codes, start_year, force_refresh), period)
    out["purpose"] = out["series_code"].map(lambda c: APPROVALS_SERIES[c][0])
    out["description"] = out["series_code"].map(lambda c: APPROVALS_SERIES[c][1])
    out = out.rename(columns={"value": "approvals"})[APPROVALS_COLUMNS]
    return out.sort_values(["series_code", "date"]).reset_index(drop=True)
