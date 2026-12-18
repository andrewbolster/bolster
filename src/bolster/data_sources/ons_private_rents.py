"""ONS Price Index of Private Rents (PIPR), UK, with Northern Ireland coverage.

The Office for National Statistics (ONS) publishes private rent levels and rent inflation for the UK,
its countries, the English regions, local authorities in England and Wales, and Broad Rental Market
Areas (BRMAs) in Scotland and Northern Ireland. This module wraps the two PIPR workbooks:

- :func:`get_private_rents`: *Price Index of Private Rents, UK: monthly price statistics*, monthly from
  January 2015, one workbook table of every area, with breakdowns by bedrooms and by dwelling type.
- :func:`get_historical_rents`: *Price Index of Private Rents, UK: historical series*, monthly from 2005
  for the UK, Great Britain, the countries and the English regions, chain-linking the ONS Index of
  Private Housing Rental Prices (IPHRP) before 2015 to PIPR from January 2015. It was last published in
  March 2025 (data to February 2025).
- :func:`get_long_run_rents`: the two joined at the January 2015 methodology break.

Workbook URLs are never constructed (ONS file URLs are versioned by release date): the dataset page is
scraped for the newest dated release. Sheets are read by title and columns by header label.

Measures (all as published, none computed here):
    ``index``
        Rent price index, January 2023 = 100, not seasonally adjusted.
    ``monthly_change_pct`` / ``annual_change_pct``
        Percentage change on the previous month / the same month a year earlier. Annual change is blank
        for 2015 (there is no 2014 PIPR month to compare with).
    ``average_rent_gbp``
        The published average monthly private rent in pounds sterling, rounded by ONS to the nearest
        pound. Rents in the ONS bulletin text (for example "Northern Ireland ... 874 pounds") are these values.

What the statistics measure:
    PIPR is built from administrative data on rents that are collected for other purposes and covers
    new and existing tenancies. ONS describes its strength as measuring "the price change of the entire
    privately rented stock", and notes that price changes for small areas "can be influenced by the type
    and number of properties collected in any given period", so longer-term trends should be preferred to
    monthly movements for local areas. The first workbook's notes state the data are not seasonally
    adjusted. PIPR became official statistics on 20 May 2026.

Data sources and Northern Ireland:
    In England and Wales, achieved rents are collected for new and existing tenancies. "In Northern
    Ireland, rents data are for newly advertised lets", so the NI average is an advertised-new-let rent,
    not an achieved rent across the stock, and ONS advises caution comparing Scotland and Northern Ireland
    with other UK countries.

    Northern Ireland data lag the other nations: they are not available for the latest two months of the
    workbook. Those NI rows (and the NI BRMA rows) are blank (``NaN``). ONS imputes the NI index for those
    two months only inside the UK and Great Britain aggregates, so the *UK* values for the latest two months
    are provisional and are revised as NI data arrive (a two-month revision policy). The workbook itself
    does not flag which months are provisional.

Areas (``area_type``):
    ``uk``, ``great_britain``, ``country`` (``E92000001``, ``W92000004``, ``S92000003``, ``N92000002``),
    ``english_region``, ``local_authority`` (England and Wales) and ``brma`` (Scotland and Northern
    Ireland). The eight Northern Ireland BRMAs (Belfast, Lough Neagh Lower, Lough Neagh Upper, North,
    North West, South East, South, South West) have no ONS area code in the workbook, so ``area_code`` is
    ``NaN`` for them and ``area`` names them.

Relation to :mod:`bolster.data_sources.ons_cpi`:
    ``ons_cpi`` carries only the headline UK CPIH, CPI and RPI aggregates; it has no rents component or
    geographic breakdown, so there is no overlap in series. This module follows the same conventions
    (``date`` is the period start, ``period`` the ``"YYYY-MM"`` label).

Source:
    https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics
    https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukhistoricalseries
    https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/privaterentandhousepricesuk/latest

Update Frequency: Monthly (mid-month; Northern Ireland two months behind the other nations)
Geography: UK, countries, English regions, local authorities (E&W), BRMAs (Scotland, NI)
Reference Period: January 2015 onward (monthly workbook), January 2005 onward (historical series)

Example:
    >>> from bolster.data_sources import ons_private_rents
    >>> ons_private_rents.NI_CODE
    'N92000002'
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
UK_CODE = "K02000001"

DATASET_URL = (
    "https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics"
)
HISTORICAL_URL = (
    "https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukhistoricalseries"
)

#: First month of PIPR methodology; earlier months of the historical series use IPHRP methodology.
PIPR_START = pd.Timestamp("2015-01-01")

RENT_COLUMNS = ["index", "monthly_change_pct", "annual_change_pct", "average_rent_gbp"]

#: Breakdown label (as in the workbook headers) to the ``breakdown`` value.
BREAKDOWNS = {
    "": "all",
    "one bed": "one_bed",
    "two bed": "two_bed",
    "three bed": "three_bed",
    "four or more bed": "four_or_more_bed",
    "detached": "detached",
    "semidetached": "semidetached",
    "terraced": "terraced",
    "flat maisonette": "flat_maisonette",
}

_MEASURES = {
    "Index": "index",
    "Monthly change": "monthly_change_pct",
    "Annual change": "annual_change_pct",
    "Rental price": "average_rent_gbp",
}
_HEADER = re.compile(r"^(Index|Monthly change|Annual change|Rental price)(?: (.+))?$")
_NOTES = re.compile(r"\s*(\[note[^\]]*\]\s*)+$")
_ANY = re.compile(r".+")
_COUNTRIES = {"E92000001", "W92000004", "S92000003", NI_CODE}
_AREA_ID_COLUMNS = ["date", "period", "area_code", "area", "area_type", "region"]


def _title(raw: object) -> str:
    """A table title without its ``[note n]`` references, lower case."""
    return normalise_title(raw, prefix_re=re.compile(r"^"), notes_re=_NOTES)


def area_type_of(code: object, region: object) -> str:
    """Classify a workbook row by ONS area code and the ``Region or country name`` column.

    Raises:
        ONSDataError: If the row matches no known kind of area.
    """
    code = "" if pd.isna(code) else str(code)
    region = "" if pd.isna(region) else str(region)
    kinds = {"K02": "uk", "K03": "great_britain", "E12": "english_region"}
    if code in _COUNTRIES:
        return "country"
    if code[:3] in kinds:
        return kinds[code[:3]]
    if code[:3] in ("E06", "E07", "E08", "E09", "W06"):
        return "local_authority"
    if (code[:3] == "S33" and region == "Scotland") or (not code and region == "Northern Ireland"):
        return "brma"
    raise ONSDataError(f"Unrecognised area in the private rents workbook: code {code!r}, region {region!r}")


def _period_frame(dates: pd.Series) -> pd.DataFrame:
    """``date`` (period start) and ``period`` (``"YYYY-MM"``) columns for a series of month starts."""
    return pd.DataFrame({"date": dates, "period": dates.dt.strftime("%Y-%m")})


def _breakdown_columns(labels: dict[int, str], breakdown: str | None) -> dict[str, dict[str, int]]:
    """Column index of each measure for each wanted breakdown, found by header label."""
    found: dict[str, dict[str, int]] = {}
    for col, label in labels.items():
        match = _HEADER.match(label)
        if match is None:
            continue
        key = BREAKDOWNS.get(match.group(2) or "")
        if key is None:
            raise ONSDataError(f"Unrecognised breakdown {match.group(2)!r} in column {label!r}")
        found.setdefault(key, {})[_MEASURES[match.group(1)]] = col
    complete = {key: cols for key, cols in found.items() if set(cols) == set(RENT_COLUMNS)}
    if breakdown is not None:
        if breakdown not in complete:
            raise ONSDataNotFoundError(f"No breakdown {breakdown!r} in the workbook; available: {sorted(complete)}")
        return {breakdown: complete[breakdown]}
    return complete


def get_private_rents(
    period: str | None = None,
    area_type: str | None = None,
    breakdown: str | None = "all",
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Monthly private rent index, changes and average rent by area (ONS PIPR, from January 2015).

    Args:
        period: Keep one month such as ``"2026-09"``. A month the workbook does not hold raises
            :class:`ONSDataNotFoundError` listing the published months.
        area_type: Keep one kind of area (``"uk"``, ``"great_britain"``, ``"country"``,
            ``"english_region"``, ``"local_authority"`` or ``"brma"``).
        breakdown: ``"all"`` (all properties, default), a bedroom or dwelling-type breakdown (see
            :data:`BREAKDOWNS`), or ``None`` for every breakdown.
        force_refresh: Bypass the cache, re-scrape the dataset page and re-download the workbook.

    Returns:
        Tidy DataFrame with columns ``date`` (month start), ``period`` (``"YYYY-MM"``), ``area_code``
        (``NaN`` for BRMAs), ``area``, ``area_type``, ``region`` (the workbook's region or country
        column; ``NaN`` where it does not apply), ``breakdown``, and the :data:`RENT_COLUMNS`.
        Cells the publisher marks not available (such as Northern Ireland's latest two months) are ``NaN``.
        ``df.attrs["source_url"]`` is the workbook URL.

    Raises:
        ONSDataNotFoundError: If the dataset page or table cannot be found, or ``period`` / ``area_type``
            / ``breakdown`` is not published.
        ONSDataError: If the workbook layout is not as expected.

    Example:
        >>> get_private_rents(period="2026-09", area_type="country")  # doctest: +SKIP
    """
    workbook, url = open_latest_workbook(DATASET_URL, force_refresh=force_refresh)
    _, sheet = read_table_by_title(
        workbook,
        "price index of private rents, uk: monthly price statistics",
        title_re=_ANY,
        normalise=_title,
        error_cls=ONSDataNotFoundError,
        workbook_name="ONS monthly private rents",
    )
    df = _tidy_monthly(sheet, breakdown)
    df.attrs["source_url"] = url
    if area_type is not None:
        available = sorted(df["area_type"].unique().tolist())
        if area_type not in available:
            raise ONSDataNotFoundError(f"No area_type {area_type!r} in the workbook; available: {available}")
        df = df[df["area_type"] == area_type]
    out = require_period(df.reset_index(drop=True), period, "ONS monthly private rents")
    out.attrs["source_url"] = url
    return out


def _tidy_monthly(sheet: pd.DataFrame, breakdown: str | None) -> pd.DataFrame:
    """Reshape the monthly workbook table to one row per month, area and breakdown."""
    head, labels = header_row(sheet, "Time period", "the monthly private rents table", error_cls=ONSDataError)
    by_name = {label: col for col, label in labels.items()}
    missing = [n for n in ("Area code", "Area name", "Region or country name") if n not in by_name]
    if missing:
        raise ONSDataError(f"Monthly private rents table lacks columns {missing}; has {sorted(by_name)}")
    body = sheet.iloc[head + 1 :]
    dates = pd.to_datetime(body.iloc[:, 0], errors="coerce")
    body = body[dates.notna()]
    dates = dates[dates.notna()].dt.to_period("M").dt.to_timestamp()
    ids = _period_frame(dates)
    code = body.iloc[:, by_name["Area code"]].map(clean_label).replace({"[z]": pd.NA, "": pd.NA})
    region = body.iloc[:, by_name["Region or country name"]].map(clean_label).replace({"[z]": pd.NA, "": pd.NA})
    ids["area_code"] = code
    ids["area"] = body.iloc[:, by_name["Area name"]].map(clean_label)
    ids["region"] = region
    ids["area_type"] = [area_type_of(c, r) for c, r in zip(code, region, strict=True)]
    frames = []
    for key, cols in _breakdown_columns(labels, breakdown).items():
        part = ids.copy()
        part["breakdown"] = key
        for name, col in cols.items():
            part[name] = numeric(body.iloc[:, col], f"{key} {name}")
        frames.append(part)
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"])
    out = out[[*_AREA_ID_COLUMNS, "breakdown", *RENT_COLUMNS]]
    return out.sort_values(["date", "area_type", "area", "breakdown"], kind="stable").reset_index(drop=True)


_HISTORICAL_TABLES = {
    "index": "indices by countries and regions",
    "annual_change_pct": "annual percentage change by countries and regions",
    "average_rent_gbp": "rent price (£) by countries and regions",
}
_HISTORICAL_PREFIX = (
    "price index of private rents: historical series chain-linked to index of private housing rental prices - "
)


def _historical_table(workbook: pd.ExcelFile, suffix: str, name: str) -> pd.DataFrame:
    """One historical table (wide: one column per area) as a long frame of ``period``, ``area_code``, value."""
    _, sheet = read_table_by_title(
        workbook,
        _HISTORICAL_PREFIX + suffix,
        title_re=_ANY,
        normalise=_title,
        error_cls=ONSDataNotFoundError,
        workbook_name="ONS historical private rents",
    )
    head, names = header_row(sheet, "Time period and Region Code", f"the {name} table", error_cls=ONSDataError)
    code_row, codes = header_row(sheet, "Region Code", f"the {name} table", error_cls=ONSDataError)
    body = sheet.iloc[max(head, code_row) + 1 :]
    dates = pd.to_datetime(body.iloc[:, 0], errors="coerce")
    body, dates = body[dates.notna()], dates[dates.notna()].dt.to_period("M").dt.to_timestamp()
    frames = []
    for col, code in codes.items():
        part = _period_frame(dates)
        part["area_code"] = code
        part["area"] = names[col]
        part[name] = numeric(body.iloc[:, col], f"{name} {names[col]}")
        frames.append(part)
    return pd.concat(frames, ignore_index=True)


def get_historical_rents(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Chain-linked private rent index, annual change and average rent, monthly from 2005 (ONS historical series).

    Covers the UK, Great Britain, the four countries and the nine English regions. Before January 2015 the
    series follow the IPHRP methodology and from January 2015 the PIPR methodology; ONS advises caution
    comparing across that break, and the rent levels carry the break too (the chain-linked index is applied
    to the January 2023 PIPR rent). Areas begin when their data begin: England and the regions in 2005, Wales
    in 2009, Great Britain and Scotland in 2011, the UK and Northern Ireland in 2015 (earlier months are
    blank). This dataset was last published in March 2025 (data to February 2025); the monthly workbook is
    the current source from 2015.

    Args:
        period: Keep one month such as ``"2014-06"``; an unpublished month raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``date``, ``period``, ``area_code``, ``area``, ``methodology`` (``"IPHRP"`` before
        2015-01, ``"PIPR"`` from it), ``index`` (January 2023 = 100), ``annual_change_pct`` and
        ``average_rent_gbp``. Unavailable cells are ``NaN``. ``df.attrs["source_url"]`` is the workbook URL.

    Raises:
        ONSDataNotFoundError: If a table or ``period`` is not found.
    """
    workbook, url = open_latest_workbook(HISTORICAL_URL, force_refresh=force_refresh)
    tables = [_historical_table(workbook, suffix, name) for name, suffix in _HISTORICAL_TABLES.items()]
    merged = tables[0]
    for table in tables[1:]:
        merged = merged.merge(table, on=["date", "period", "area_code", "area"], how="outer")
    merged["methodology"] = merged["date"].map(lambda d: "PIPR" if d >= PIPR_START else "IPHRP")
    columns = ["date", "period", "area_code", "area", "methodology", "index", "annual_change_pct", "average_rent_gbp"]
    out = merged[columns].sort_values(["date", "area_code"]).reset_index(drop=True)
    out = require_period(out, period, "ONS historical private rents")
    out.attrs["source_url"] = url
    return out


def get_long_run_rents(force_refresh: bool = False) -> pd.DataFrame:
    """The historical series before 2015 joined to the monthly workbook from January 2015, for the nations and regions.

    Months before 2015-01 come from :func:`get_historical_rents` and months from 2015-01 from
    :func:`get_private_rents` (all-properties breakdown), restricted to the areas the historical series
    covers. In the overlap the two workbooks agree (see the tests); the monthly workbook is used because it
    is the current release. The join is at the published methodology break (IPHRP to PIPR), so ``methodology``
    is kept, and area names are the monthly workbook's. ``monthly_change_pct`` is blank before 2015-02 (the historical series has none) and
    ``annual_change_pct`` is blank for 2015 in the monthly workbook.

    Args:
        force_refresh: Bypass the cache and re-download both workbooks.

    Returns:
        DataFrame with ``date``, ``period``, ``area_code``, ``area``, ``methodology``, ``source``
        (``"historical"`` or ``"monthly"``) and the :data:`RENT_COLUMNS`.
    """
    history = get_historical_rents(force_refresh=force_refresh)
    monthly = get_private_rents(breakdown="all", force_refresh=force_refresh)
    names = monthly.drop_duplicates("area_code").set_index("area_code")["area"]
    areas = set(history["area_code"])
    old = history[history["date"] < PIPR_START].assign(monthly_change_pct=float("nan"), source="historical")
    old["area"] = old["area_code"].map(names)
    new = monthly[monthly["area_code"].isin(areas) & (monthly["date"] >= PIPR_START)].assign(
        methodology="PIPR", source="monthly"
    )
    columns = ["date", "period", "area_code", "area", "methodology", "source", *RENT_COLUMNS]
    out = pd.concat([old[columns], new[columns]], ignore_index=True)
    return out.sort_values(["area_code", "date"]).reset_index(drop=True)
