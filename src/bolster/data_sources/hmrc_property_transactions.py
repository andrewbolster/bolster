"""HMRC monthly property transactions completed in the UK with a value of 40,000 pounds or above.

Wraps the monthly residential and non-residential transaction counts in the HMRC National Statistics release
*Monthly property transactions completed in the UK with value of GBP 40,000 or above*, for the UK, England,
Scotland, Wales and Northern Ireland, monthly from April 2005.

What the statistics count (HMRC's background and commentary pages):
    - The counts are property transactions *completed* in the month (recorded by date of completion, not
      offer or exchange; completions are on average 2 to 4 months after an initial offer), with a value of
      **above 40,000 pounds**. Purchasers do not have to notify HMRC of transactions below that value, and
      other transactions needing no return (for example transfers in connection with divorce and some grants
      of leases of less than 7 years) are also outside the counts.
    - **Northern Ireland is SDLT-based**: England and Northern Ireland statistics are built from the
      information taxpayers submit to the HMRC Stamp Duty Land Tax (SDLT) database on SDLT returns; Scotland
      comes from Land and Buildings Transaction Tax (LBTT) data provided by Revenue Scotland (since April
      2015) and Wales from Land Transaction Tax (LTT) data provided by the Welsh Revenue Authority (since
      April 2018). Because they count tax returns for completions above 40,000 pounds, the Northern Ireland
      counts differ from the Land and Property Services verified-sales counts in
      :mod:`bolster.data_sources.nisra.property_sales`.
    - *Residential* property is buildings used or suitable for use as a dwelling, or being built for use as a
      dwelling, including their gardens and grounds; *non-residential* is everything else.
    - Counts are rounded by HMRC to the nearest 10 and reported by month.
    - Seasonally adjusted counts (X-13ARIMA, with Easter and trading-day corrections) are published for the
      **UK only**; the nations are published non-seasonally adjusted.

Provisional status and revisions:
    The latest month is a provisional estimate based on a snapshot of the SDLT database taken in the second
    week of the month, with an upward grossing factor for returns not yet received (and, for Wales, estimated
    with a grossing factor from the Welsh Revenue Authority feed). Figures are marked provisional for the
    next two releases and "settle after approximately 3 months"; earlier months can also be revised when late
    returns arrive. The workbook labels such months ``[provisional]``, ``[provisional estimates]`` or
    ``[revised]``; the label is carried in the ``status`` column.

Workbook discovery:
    The tables file is an ``.ods`` attachment on the gov.uk page whose URL contains a hash that changes with
    every release (for example ``MPT_Tab_Nov_26.ods``). It is never constructed: the gov.uk content API for
    the statistics page is read and the ``UK monthly property transactions tables`` attachment is used.

Source:
    https://www.gov.uk/government/statistics/monthly-property-transactions-completed-in-the-uk-with-value-40000-or-above

Update Frequency: Monthly (about the fourth week of the month, for completions in the previous month)
Geography: UK, England, Scotland, Wales, Northern Ireland
Reference Period: April 2005 onward

Example:
    >>> from bolster.data_sources import hmrc_property_transactions
    >>> hmrc_property_transactions.NI_CODE
    'N92000002'
"""

import logging
import re

import pandas as pd

from bolster.utils.cache import CachedDownloader, DownloadError
from bolster.utils.excel import ExcelFile, header_row, parse_count, parse_sheet
from bolster.utils.web import is_url_host, session

logger = logging.getLogger(__name__)

PAGE_API_URL = (
    "https://www.gov.uk/api/content/government/statistics/"
    "monthly-property-transactions-completed-in-the-uk-with-value-40000-or-above"
)
ASSET_HOST = "assets.publishing.service.gov.uk"

UK_CODE = "K02000001"
ENGLAND_CODE = "E92000001"
SCOTLAND_CODE = "S92000003"
WALES_CODE = "W92000004"
NI_CODE = "N92000002"

#: Workbook column label -> ``(area_code, area)``.
AREAS = {
    "England": (ENGLAND_CODE, "England"),
    "Scotland": (SCOTLAND_CODE, "Scotland"),
    "Wales": (WALES_CODE, "Wales"),
    "Northern Ireland": (NI_CODE, "Northern Ireland"),
    "UK": (UK_CODE, "United Kingdom"),
}
_UK_SA_LABEL = "UK (seasonally adjusted)"

#: ``property_type`` -> workbook sheet name (lower case).
SHEETS = {"residential": "residential_monthly", "non_residential": "non-residential_monthly"}

COLUMNS = ["date", "period", "area_code", "area", "property_type", "seasonally_adjusted", "transactions", "status"]

_MONTH_LABEL = re.compile(r"^(?P<month>[A-Za-z]+ \d{4})\s*(?:\[(?P<note>[^\]]*)\])?\s*$")
_SUPPRESSED = frozenset({"", "[x]", "[z]", "[c]", "-", ".."})


class HMRCDataError(Exception):
    """Raised when the HMRC release cannot be found, fetched or is not in the expected layout."""


class HMRCDataNotFoundError(HMRCDataError):
    """Raised when a requested period, area or property type is not published."""


_downloader = CachedDownloader("hmrc", timeout=120)


def download_file(url: str, force_refresh: bool = False):
    """Download (or reuse the cached copy of) a release workbook."""
    try:
        return _downloader.download(url, cache_ttl_hours=24, force_refresh=force_refresh)
    except DownloadError as exc:
        raise HMRCDataError(str(exc)) from exc


def pick_tables_url(attachments: list[dict]) -> str:
    """The URL of the tables workbook among a gov.uk page's ``details.attachments``.

    Raises:
        HMRCDataError: If there is not exactly one ``.ods`` file attachment titled as the tables, or its URL
            is not on the gov.uk assets host.
    """
    files = [
        a
        for a in attachments
        if a.get("attachment_type") == "file"
        and str(a.get("filename", "")).lower().endswith(".ods")
        and "tables" in str(a.get("title", "")).lower()
    ]
    if len(files) != 1:
        found = [a.get("filename") or a.get("title") for a in attachments]
        raise HMRCDataError(f"Expected one tables .ods attachment on the HMRC page; attachments found: {found}")
    url = str(files[0].get("url", ""))
    if not is_url_host(url, ASSET_HOST):
        raise HMRCDataError(f"Tables attachment {url!r} is not hosted on {ASSET_HOST}")
    return url


def find_latest_tables_url(force_refresh: bool = False) -> str:
    """The URL of the latest release's tables workbook, from the gov.uk content API (never constructed).

    Raises:
        HMRCDataError: If the content API cannot be read or lists no tables workbook.
    """
    try:
        response = session.get(PAGE_API_URL, force_refresh=force_refresh)
        response.raise_for_status()
        attachments = response.json()["details"]["attachments"]
    except (OSError, ValueError, KeyError) as exc:  # requests errors are OSError subclasses
        raise HMRCDataError(f"Failed to read the HMRC property transactions page {PAGE_API_URL}: {exc}") from exc
    return pick_tables_url(attachments)


def _cell(value: object, where: str) -> float:
    return float(parse_count(value, where, suppressed=_SUPPRESSED, error_cls=HMRCDataError))


def parse_monthly_sheet(sheet: pd.DataFrame, property_type: str) -> pd.DataFrame:
    """Tidy one monthly table: one row per month, area and (UK only) seasonal adjustment.

    Raises:
        HMRCDataError: If the header, a month label or a count is not as expected.
    """
    head, labels = header_row(sheet, "Month and year", f"the {property_type} monthly table", error_cls=HMRCDataError)
    by_label = {label: col for col, label in labels.items()}
    missing = [label for label in (*AREAS, _UK_SA_LABEL) if label not in by_label]
    if missing:
        raise HMRCDataError(f"The {property_type} monthly table lacks columns {missing}; has {sorted(by_label)}")
    rows = []
    for index in range(head + 1, len(sheet)):
        label = sheet.iat[index, 0]
        if not isinstance(label, str) or label.strip().lower().startswith("end of worksheet"):
            break
        match = _MONTH_LABEL.match(label.strip())
        if match is None:
            raise HMRCDataError(f"Unrecognised month label {label!r} in the {property_type} monthly table")
        note = (match.group("note") or "").lower()
        status = "provisional" if "provisional" in note else "revised" if "revised" in note else "published"
        month = pd.to_datetime(match.group("month"), format="%B %Y")
        for column, (code, name) in AREAS.items():
            value = _cell(sheet.iat[index, by_label[column]], f"{label} {column}")
            rows.append((month, code, name, False, value, status))
        value = _cell(sheet.iat[index, by_label[_UK_SA_LABEL]], f"{label} {_UK_SA_LABEL}")
        rows.append((month, UK_CODE, AREAS["UK"][1], True, value, status))
    out = pd.DataFrame(rows, columns=["date", "area_code", "area", "seasonally_adjusted", "transactions", "status"])
    out["period"] = out["date"].dt.strftime("%Y-%m")
    out["property_type"] = property_type
    return out[COLUMNS]


def get_property_transactions(
    period: str | None = None,
    area_code: str | None = None,
    property_type: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Monthly residential and non-residential property transactions of 40,000 pounds or more, UK and nations.

    Args:
        period: Keep one month such as ``"2026-10"``; a month not published raises
            :class:`HMRCDataNotFoundError` listing the published months.
        area_code: Keep one area by ONS code (``NI_CODE``, ``ENGLAND_CODE``, ``SCOTLAND_CODE``,
            ``WALES_CODE``, ``UK_CODE``); another code raises, listing the published codes.
        property_type: ``"residential"`` or ``"non_residential"``; default both.
        force_refresh: Bypass the cache, re-read the gov.uk page and re-download the workbook.

    Returns:
        Tidy DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``area_code``, ``area``,
        ``property_type``, ``seasonally_adjusted`` (``True`` only for the UK seasonally adjusted series;
        the nations are published non-seasonally adjusted), ``transactions`` (count rounded by HMRC to the
        nearest 10; ``NaN`` for a blank cell) and ``status`` (``"published"``, ``"provisional"`` or
        ``"revised"`` as labelled in the workbook). ``df.attrs["source_url"]`` is the workbook URL.

    Raises:
        HMRCDataError: If the release cannot be found or the workbook is not in the expected layout.
        HMRCDataNotFoundError: If ``period``, ``area_code`` or ``property_type`` is not published.

    Example:
        >>> get_property_transactions(period="2026-10", area_code=NI_CODE)  # doctest: +SKIP
    """
    if property_type is not None and property_type not in SHEETS:
        raise HMRCDataNotFoundError(f"No property_type {property_type!r}; available: {sorted(SHEETS)}")
    url = find_latest_tables_url(force_refresh=force_refresh)
    workbook = ExcelFile(download_file(url, force_refresh=force_refresh))
    sheet_names = {str(name).lower(): name for name in workbook.sheet_names}
    frames = []
    for kind in [property_type] if property_type else SHEETS:
        wanted = SHEETS[kind]
        if wanted not in sheet_names:
            raise HMRCDataError(f"Workbook has no sheet {wanted!r}; sheets: {workbook.sheet_names}")
        frames.append(parse_monthly_sheet(parse_sheet(workbook, sheet_names[wanted], header=None), kind))
    out = pd.concat(frames, ignore_index=True)
    if area_code is not None:
        available = sorted(out["area_code"].unique().tolist())
        if area_code not in available:
            raise HMRCDataNotFoundError(f"No area_code {area_code!r}; available: {available}")
        out = out[out["area_code"] == area_code]
    if period is not None:
        available = sorted(out["period"].unique().tolist())
        if period not in available:
            raise HMRCDataNotFoundError(f"HMRC property transactions have no month {period!r}; published: {available}")
        out = out[out["period"] == period]
    out = out.sort_values(["property_type", "area_code", "seasonally_adjusted", "date"]).reset_index(drop=True)
    out.attrs["source_url"] = url
    return out
