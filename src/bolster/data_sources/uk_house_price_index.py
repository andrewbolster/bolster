"""ONS UK House Price Index (UK HPI): UK, countries and regions, with Northern Ireland coverage.

The UK HPI is produced by the Office for National Statistics (ONS), HM Land Registry (HMLR) and the
other national agencies; its monthly price statistics are published as one ONS workbook. This module wraps
the monthly series by country and region and the Northern Ireland district (LGD) values:

- :func:`get_house_price_index`: monthly index (January 2023 = 100), average price in pounds sterling
  (GBP), annual change and seasonally adjusted monthly change for the UK, Great Britain, the four
  countries and the nine English regions, from January 2011 (the seasonally adjusted monthly change from
  January 2010).
- :func:`get_ni_district_prices`: average price and annual change for the 11 Northern Ireland districts
  in the latest quarter, from the workbook's Northern Ireland local-authority sheet.

Workbook URLs are never constructed (ONS file URLs are versioned by release date): the dataset page is
scraped for the newest dated release, sheets are found by title and columns by header label.

Where the Northern Ireland figures come from (read this before comparing):
    The UK HPI cover sheet gives HMRC Stamp Duty Land Tax data as the source of the Northern Ireland HPI,
    and the ONS bulletin says "Land and Property Services Northern Ireland publish Northern Ireland HPI
    reports", so the Northern Ireland series here is the same quarterly LPS house price index that
    :mod:`bolster.data_sources.ni_house_price_index` wraps, not an independent series. The workbook notes
    state "Northern Ireland data is only available on a quarterly basis. Northern Ireland data is copied
    forward until the next quarter's data is available": every month of a quarter carries that quarter's
    value (and the months after the latest published quarter repeat it), and NI has no seasonally adjusted
    monthly change (blank). ``quarterly_source`` is True on all Northern Ireland rows to make this explicit.
    The cover sheet gives January 2023 as the base period (index 100) and the LPS index is based on Q1 2023, so
    the Northern Ireland index levels line up (see the tests). The UK HPI does not carry sales volumes in this
    workbook, and the Land Registry linked-data endpoints add no Northern Ireland sales volumes either.

Revisions:
    Months flagged ``[r]`` (revised) or ``[p]`` (provisional, the latest month) in the workbook are returned
    in the ``status`` column as ``"revised"`` / ``"provisional"``; older months are ``"published"``.
    The bulletin states the UK HPI estimates for the latest 12 months are provisional and subject to revision.

Source:
    https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/ukhousepriceindexmonthlypricestatistics

Update Frequency: Monthly (Northern Ireland quarterly, copied forward)
Geography: UK, Great Britain, countries, English regions; Northern Ireland districts (latest quarter)
Reference Period: January 2011 onward

Example:
    >>> from bolster.data_sources import uk_house_price_index
    >>> uk_house_price_index.AREAS["Northern Ireland"]
    ('N92000002', 'Northern Ireland', 'country')
"""

import logging
import re

import pandas as pd

from bolster.data_sources._ons_datasets import (
    ONSDataError,
    ONSDataNotFoundError,
    numeric,
    open_latest_workbook,
    require_period,
)
from bolster.utils.excel import header_row, normalise_title, read_table_by_title
from bolster.utils.text import clean_label

logger = logging.getLogger(__name__)

NI_CODE = "N92000002"

DATASET_URL = "https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/ukhousepriceindexmonthlypricestatistics"

#: Header label (as published, without note references) to ONS area code, area name and area type.
AREAS = {
    "United Kingdom": ("K02000001", "United Kingdom", "uk"),
    "Great Britain": ("K03000001", "Great Britain", "great_britain"),
    "England": ("E92000001", "England", "country"),
    "Wales": ("W92000004", "Wales", "country"),
    "Scotland": ("S92000003", "Scotland", "country"),
    "Northern Ireland": (NI_CODE, "Northern Ireland", "country"),
    "North East": ("E12000001", "North East", "english_region"),
    "North West": ("E12000002", "North West", "english_region"),
    "Yorkshire and The Humber": ("E12000003", "Yorkshire and The Humber", "english_region"),
    "East Midlands": ("E12000004", "East Midlands", "english_region"),
    "West Midlands": ("E12000005", "West Midlands", "english_region"),
    "East": ("E12000006", "East of England", "english_region"),
    "London": ("E12000007", "London", "english_region"),
    "South East": ("E12000008", "South East", "english_region"),
    "South West": ("E12000009", "South West", "english_region"),
}

#: Workbook table (normalised title) to the output measure column.
_TABLES = {
    "uk house price index - indices, countries and regions": "index",
    "uk house price index - average price (£s), countries and regions": "average_price_gbp",
    "uk house price index - annual percentage change, countries and regions": "annual_change_pct",
    "uk house price index - monthly percentage change, seasonally adjusted, countries and regions": (
        "monthly_change_sa_pct"
    ),
}
MEASURE_COLUMNS = ["index", "average_price_gbp", "annual_change_pct", "monthly_change_sa_pct"]

_NOTES = re.compile(r"\s*(\[note[^\]]*\]\s*)+$")
_ANY = re.compile(r".+")
_MONTH = re.compile(r"^([A-Z][a-z]{2}) (\d{4})(?: \[([a-z])\])?$")
_STATUS = {None: "published", "r": "revised", "p": "provisional"}
_QUARTER = re.compile(r"quarter (\d) (\d{4})", re.IGNORECASE)


def _title(raw: object) -> str:
    """A table title without its ``[note n]`` references, lower case."""
    return normalise_title(raw, prefix_re=re.compile(r"^"), notes_re=_NOTES)


def _parse_month(cell: object) -> tuple[pd.Timestamp, str] | None:
    """``"Oct 2026 [p]"`` to month start and status; ``None`` for a cell that is not a month label.

    Raises:
        ONSDataError: If the cell has a status flag other than ``[r]`` or ``[p]``.
    """
    match = _MONTH.match(clean_label(cell))
    if match is None:
        return None
    flag = match.group(3)
    if flag not in _STATUS:
        raise ONSDataError(f"Unknown status flag [{flag}] on {clean_label(cell)!r}")
    try:
        month = pd.to_datetime(f"{match.group(1)} {match.group(2)}", format="%b %Y")
    except ValueError:
        return None
    return month, _STATUS[flag]


def _tidy_area_table(sheet: pd.DataFrame, measure: str) -> pd.DataFrame:
    """One country/region table (months down, areas across) as a long frame of one measure."""
    head, labels = header_row(sheet, "Time period", f"the {measure} table", error_cls=ONSDataError)
    columns = {}
    for col, label in labels.items():
        name = _NOTES.sub("", label).strip()
        if name not in AREAS:
            raise ONSDataError(f"Unrecognised area {label!r} in the {measure} table; known: {sorted(AREAS)}")
        columns[col] = name
    parsed = [(_parse_month(v), i) for i, v in zip(range(head + 1, len(sheet)), sheet.iloc[head + 1 :, 0], strict=True)]
    rows = [(i, p) for p, i in parsed if p is not None]
    if not rows:
        raise ONSDataError(f"No month rows found in the {measure} table")
    index = [i for i, _ in rows]
    frames = []
    for col, name in columns.items():
        code, area, kind = AREAS[name]
        frames.append(
            pd.DataFrame(
                {
                    "date": [p[0] for _, p in rows],
                    "status": [p[1] for _, p in rows],
                    "area_code": code,
                    "area": area,
                    "area_type": kind,
                    measure: numeric(sheet.iloc[index, col].reset_index(drop=True), f"{measure} {name}"),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def get_house_price_index(
    period: str | None = None, area_type: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Monthly UK HPI index, average price and changes by country and region (ONS).

    Args:
        period: Keep one month such as ``"2026-09"``; a month the workbook does not hold raises
            :class:`ONSDataNotFoundError` listing the published months.
        area_type: Keep one kind of area: ``"uk"``, ``"great_britain"``, ``"country"`` or ``"english_region"``.
        force_refresh: Bypass the cache, re-scrape the dataset page and re-download the workbook.

    Returns:
        DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``area_code``, ``area``,
        ``area_type``, ``status`` (``"published"``, ``"revised"`` or ``"provisional"``), ``quarterly_source``
        (True for Northern Ireland, see the module notes), ``index`` (January 2023 = 100),
        ``average_price_gbp``, ``annual_change_pct`` and ``monthly_change_sa_pct`` (seasonally adjusted;
        blank for Northern Ireland; the table starts in January 2010, a year before the others). Blank cells are ``NaN``.
        ``df.attrs["source_url"]`` is the workbook URL.

    Raises:
        ONSDataNotFoundError: If a table, ``period`` or ``area_type`` is not found.
        ONSDataError: If the workbook layout is not as expected.

    Example:
        >>> get_house_price_index(period="2026-09", area_type="country")  # doctest: +SKIP
    """
    workbook, url = open_latest_workbook(DATASET_URL, force_refresh=force_refresh)
    key = ["date", "area_code", "area", "area_type"]
    merged = None
    for wanted, measure in _TABLES.items():
        _, sheet = read_table_by_title(
            workbook,
            wanted,
            title_re=_ANY,
            normalise=_title,
            error_cls=ONSDataNotFoundError,
            workbook_name="ONS UK house price index",
        )
        table = _tidy_area_table(sheet, measure)
        if merged is None:
            merged = table
            continue
        merged = merged.merge(table, on=key, how="outer", suffixes=("", "_other"))
        merged["status"] = merged["status"].fillna(merged.pop("status_other"))
    assert merged is not None
    merged["period"] = merged["date"].dt.strftime("%Y-%m")
    merged["quarterly_source"] = merged["area_code"] == NI_CODE
    columns = ["date", "period", "area_code", "area", "area_type", "status", "quarterly_source", *MEASURE_COLUMNS]
    out = merged[columns].sort_values(["date", "area_code"]).reset_index(drop=True)
    if area_type is not None:
        available = sorted(out["area_type"].unique().tolist())
        if area_type not in available:
            raise ONSDataNotFoundError(f"No area_type {area_type!r} in the workbook; available: {available}")
        out = out[out["area_type"] == area_type].reset_index(drop=True)
    out = require_period(out, period, "ONS UK house price index")
    out.attrs["source_url"] = url
    return out


def get_ni_district_prices(force_refresh: bool = False) -> pd.DataFrame:
    """Average price and annual change for the 11 Northern Ireland districts in the latest quarter.

    From the workbook's "Northern Ireland LA values - Quarter n yyyy" sheet. Only the latest quarter is
    published there; for district history use :func:`bolster.data_sources.ni_house_price_index.get_hpi_by_lgd_long`
    (the same LPS series).

    Args:
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``period`` (``"2026Q3"``), ``lgd_code``, ``lgd``, ``average_price_gbp`` and
        ``annual_change_pct``. ``df.attrs["source_url"]`` is the workbook URL.

    Raises:
        ONSDataNotFoundError: If the sheet is not found.
        ONSDataError: If the title has no quarter or the layout is not as expected.
    """
    workbook, url = open_latest_workbook(DATASET_URL, force_refresh=force_refresh)
    published, sheet = read_table_by_title(
        workbook,
        "northern ireland la values",
        title_re=_ANY,
        normalise=lambda raw: _QUARTER.sub("", _title(raw)).rstrip(" -").strip(),
        error_cls=ONSDataNotFoundError,
        workbook_name="ONS UK house price index",
    )
    quarter = _QUARTER.search(published)
    if quarter is None:
        raise ONSDataError(f"No quarter in the Northern Ireland district sheet title {published!r}")
    head, labels = header_row(sheet, "AreaCode", "the Northern Ireland district sheet", error_cls=ONSDataError)
    by_name = {label: col for col, label in labels.items()}
    wanted = ["RegionName", "Average Price (£)", "Annual percentage change"]
    if any(name not in by_name for name in wanted):
        raise ONSDataError(f"Northern Ireland district sheet lacks columns among {wanted}; has {sorted(by_name)}")
    body = sheet.iloc[head + 1 :]
    body = body[body.iloc[:, 0].map(clean_label) != ""]
    out = pd.DataFrame(
        {
            "period": f"{quarter.group(2)}Q{quarter.group(1)}",
            "lgd_code": body.iloc[:, 0].map(clean_label).to_numpy(),
            "lgd": body.iloc[:, by_name["RegionName"]].map(clean_label).to_numpy(),
            "average_price_gbp": numeric(body.iloc[:, by_name["Average Price (£)"]], "average price").to_numpy(),
            "annual_change_pct": numeric(body.iloc[:, by_name["Annual percentage change"]], "annual change").to_numpy(),
        }
    )
    out = out.sort_values("lgd_code").reset_index(drop=True)
    out.attrs["source_url"] = url
    return out
