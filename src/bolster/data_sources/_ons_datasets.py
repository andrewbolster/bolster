"""Shared helpers for ONS statistical datasets published as Excel workbooks.

ONS publishes each dataset on a page of its own (``.../datasets/<name>``) that lists every release's
workbook, newest first, under a versioned URL that contains the release date
(``.../datasets/<name>/16december2026/<name>.xlsx``). File URLs are therefore never constructed: the
dataset page is scraped and the link of the newest dated release is used. A page with no dated
workbook link raises, listing the links it did hold, instead of guessing.

Cells the publisher marks ``[x]`` (not available) or ``[z]`` (not applicable) are blank, never zero.
"""

import logging
import re
from datetime import date, datetime

import pandas as pd

from bolster.data_sources.ons_cpi import ONSDataError
from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.excel import ExcelFile
from bolster.utils.web import scrape_file_links

logger = logging.getLogger(__name__)

ONS_ORIGIN = "https://www.ons.gov.uk"

#: Markers the publisher uses for a blank cell: ``[x]`` not available, ``[z]`` not applicable.
BLANK_MARKERS = frozenset({"[x]", "[z]"})

_RELEASE_FOLDER = re.compile(r"/(\d{1,2})([a-z]+)(\d{4})/")


class ONSDataNotFoundError(ONSDataError):
    """Raised when an ONS dataset page, workbook or requested period cannot be found."""


_downloader = CachedDownloader("ons", timeout=120)
download_file = bind_download_file(_downloader, ONSDataNotFoundError, 24)


def release_date(url: str) -> date | None:
    """The release date in an ONS file URL's version folder (``/16december2026/``), if it has one.

    Example:
        >>> release_date("https://www.ons.gov.uk/file?uri=/x/16december2026/x.xlsx")
        datetime.date(2026, 12, 16)
        >>> release_date("https://www.ons.gov.uk/file?uri=/x/latest/x.xlsx") is None
        True
    """
    match = _RELEASE_FOLDER.search(url.lower())
    if match is None:
        return None
    try:
        return datetime.strptime(" ".join(match.groups()), "%d %B %Y").date()
    except ValueError:
        return None


def find_latest_workbook_url(page_url: str, force_refresh: bool = False) -> str:
    """The workbook link of the newest dated release on an ONS dataset page.

    Args:
        page_url: The dataset page.
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the newest release's ``.xlsx``.

    Raises:
        ONSDataNotFoundError: If the page cannot be fetched or has no dated workbook link.
    """
    try:
        links = scrape_file_links(page_url, ".xlsx", base_url=ONS_ORIGIN, force_refresh=force_refresh)
    except Exception as exc:  # noqa: BLE001 - re-wrapped as a domain error
        raise ONSDataNotFoundError(f"Failed to read ONS dataset page {page_url}: {exc}") from exc
    dated = [(released, link["url"]) for link in links if (released := release_date(link["url"])) is not None]
    if not dated:
        raise ONSDataNotFoundError(
            f"No dated .xlsx release link on {page_url}; links found: {[x['url'] for x in links]}"
        )
    return max(dated)[1]


def open_latest_workbook(page_url: str, force_refresh: bool = False) -> tuple[pd.ExcelFile, str]:
    """Download the newest release of an ONS dataset and open it.

    Returns:
        ``(workbook, url)``: the open workbook and the URL it came from.
    """
    url = find_latest_workbook_url(page_url, force_refresh=force_refresh)
    path = download_file(url, force_refresh=force_refresh)
    return ExcelFile(path), url


def numeric(values: pd.Series, what: str) -> pd.Series:
    """Parse published numbers to floats; ``[x]``/``[z]`` and blank cells become NaN, never zero.

    Raises:
        ONSDataError: If a cell is neither a number nor a blank marker.
    """
    text = values.map(lambda v: v.strip() if isinstance(v, str) else v)
    blank = text.isin(BLANK_MARKERS) | text.isna() | (text == "")
    parsed = pd.to_numeric(text.mask(blank), errors="coerce")
    bad = text[parsed.isna() & ~blank]
    if len(bad):
        raise ONSDataError(f"{what}: unparseable cells {sorted({str(v) for v in bad})[:5]}")
    return parsed.astype("float64")


def require_period(df: pd.DataFrame, period: str | None, what: str) -> pd.DataFrame:
    """Keep one ``period`` (``"2026-09"``) or raise listing the published periods."""
    if period is None:
        return df
    available = sorted(df["period"].unique().tolist())
    if period not in available:
        raise ONSDataNotFoundError(f"{what} has no data for {period!r}; published: {available}")
    return df[df["period"] == period].reset_index(drop=True)
