"""Eurostat housing indicators for the EU, euro area, Ireland and the large member states.

Wraps the Eurostat dissemination API (JSON-stat 2.0)::

    https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/<dataset>?format=JSON&lang=EN&<dim>=<code>...

Dimension codes and labels are read from the API's own dimension metadata and checked on every download (the unit
and item labels must be the ones documented below, otherwise the loader raises), never assumed. Every observation
carries Eurostat's flag in a ``flag`` column (see :data:`FLAGS`); a cell with no value is ``NaN``, never zero.

House price index (``prc_hpi_q``)
    Quarterly, from 2005Q1. Price changes of residential properties purchased by households, for all dwellings
    (``TOTAL``), newly built dwellings (``DW_NEW``) and existing dwellings (``DW_EXST``). Four measures, in the
    ``measure`` column: ``index_2015_100`` (unit ``I15_Q`` "Quarterly index, 2015=100"), ``index_2025_100``
    (``I25_Q``, 2025=100), ``change_q_pct`` (``RCH_Q`` "Quarterly rate of change") and ``change_a_pct`` (``RCH_A``
    "Annual rate of change"). Metadata: https://ec.europa.eu/eurostat/cache/metadata/en/prc_hpi_esms.htm

HICP actual rental payments for housing (``prc_hicp_minr``, item ``CP041``)
    Monthly, from 1996-01. The HICP item "Actual rental payments made for housing" (COICOP 2018 class 04.1; the
    API labels ``CP041`` that way). It replaces ``prc_hicp_midx`` / ``prc_hicp_manr``, which the API labels "no
    longer updated" (they stop at 2025-12 and use the previous classification). Measures ``index_2015_100``
    (``I15``), ``index_2025_100`` (``I25``) and ``change_a_pct`` (``RCH_A``, annual rate of change).
    Metadata: https://ec.europa.eu/eurostat/cache/metadata/en/prc_hicp_esms.htm

Housing cost overburden rate (``ilc_lvho07a``)
    Annual, from 2003 (EU aggregates from 2010). The percentage of the population living in a household where total
    housing costs ("net of housing allowances") are more than 40 % of disposable income (EU-SILC), here for the
    total population (``age=TOTAL``, ``sex=T``, ``rskpovth=TOTAL``). Metadata:
    https://ec.europa.eu/eurostat/cache/metadata/en/ilc_sieusilc.htm

There is **no house-price-to-income indicator in the Eurostat dissemination API**: the candidate datasets
(``prc_hpi_inc``, ``prc_hpi_hpti``, ``prc_hpi_pti``) are answered with "not available for dissemination", so none
is wrapped. Affordability ratios for Europe come from the OECD.

Areas: Eurostat publishes the United Kingdom only up to 2020Q3 (house prices) and 2018 (overburden) and not at all
in the HICP table; those rows are ``NaN`` (no value) outside the published range. ``EA`` is the euro area in its
current composition (EA21 from 2026) and ``EU27_2020`` the 27 current members.

Source:
    https://ec.europa.eu/eurostat/web/main/data/database

Update Frequency: HPI quarterly (about 3 months after the quarter); HICP monthly; overburden annual
Geography: EU, euro area and selected member states (and the UK for the historic series)

Example:
    >>> from bolster.data_sources import eurostat_housing
    >>> eurostat_housing.AREAS["IE"]
    'Ireland'
"""

import json
import logging

import pandas as pd

from bolster.data_sources._jsonstat import JsonStatError, available, parse_jsonstat, period_to_date
from bolster.utils.cache import CachedDownloader, DownloadError

logger = logging.getLogger(__name__)

API_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"

#: Areas supported by this module: Eurostat ``geo`` code to short name.
AREAS = {
    "EU27_2020": "European Union (27 countries)",
    "EA": "Euro area (current composition)",
    "IE": "Ireland",
    "DE": "Germany",
    "FR": "France",
    "ES": "Spain",
    "IT": "Italy",
    "NL": "Netherlands",
    "PL": "Poland",
    "UK": "United Kingdom",
}

#: House price index purchase types: code to the Eurostat label.
PURCHASES = {
    "TOTAL": "Total",
    "DW_NEW": "Purchases of newly built dwellings",
    "DW_EXST": "Purchases of existing dwellings",
}

#: Eurostat observation flags carried in the ``flag`` column.
FLAGS = {
    "p": "provisional",
    "e": "estimated",
    "b": "break in time series",
    "d": "definition differs (see metadata)",
    "u": "low reliability",
    "bu": "break in time series, low reliability",
    "|N": "not for publication",
}

#: Measure slug and the exact unit label Eurostat must publish for each unit code, per dataset.
HPI_UNITS = {
    "I15_Q": ("index_2015_100", "Quarterly index, 2015=100"),
    "I25_Q": ("index_2025_100", "Quarterly index, 2025=100"),
    "RCH_Q": ("change_q_pct", "Quarterly rate of change"),
    "RCH_A": ("change_a_pct", "Annual rate of change"),
}
RENT_UNITS = {
    "I15": ("index_2015_100", "Index, 2015=100"),
    "I25": ("index_2025_100", "Index, 2025=100"),
    "RCH_A": ("change_a_pct", "Annual rate of change"),
}
RENT_ITEM = ("CP041", "Actual rental payments made for housing")

HPI_COLUMNS = ["date", "period", "area_code", "area", "purchase_code", "purchase", "measure", "unit", "value", "flag"]
RENT_COLUMNS = ["date", "period", "area_code", "area", "measure", "unit", "value", "flag"]
OVERBURDEN_COLUMNS = ["date", "period", "area_code", "area", "overburden_rate_pct", "flag"]


class EurostatError(Exception):
    """Raised when Eurostat data cannot be fetched or is not in the expected layout."""


class EurostatNotFoundError(EurostatError):
    """Raised when a requested area, purchase type or period is not published."""


_downloader = CachedDownloader("eurostat", timeout=60)


def download_file(url: str, force_refresh: bool = False):
    """Download (or reuse the cached copy of) a Eurostat API response."""
    try:
        return _downloader.download(url, cache_ttl_hours=12, force_refresh=force_refresh)
    except DownloadError as exc:
        raise EurostatError(str(exc)) from exc


def _areas(areas: tuple[str, ...] | list[str] | None) -> list[str]:
    chosen = list(AREAS) if areas is None else list(areas)
    unknown = [a for a in chosen if a not in AREAS]
    if unknown:
        raise EurostatNotFoundError(f"Unsupported area(s) {unknown}; supported: {sorted(AREAS)}")
    return chosen


def _fetch(dataset: str, filters: dict[str, list[str]], areas: list[str], force_refresh: bool) -> dict:
    """Fetch one dataset restricted by ``filters`` (dimension to codes) and ``areas`` and decode the JSON."""
    terms = sorted(f"{dim}={code}" for dim, codes in {**filters, "geo": areas}.items() for code in codes)
    url = f"{API_URL}/{dataset}?format=JSON&lang=EN&{'&'.join(terms)}"
    path = download_file(url, force_refresh=force_refresh)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise EurostatError(f"Eurostat {dataset} response is not JSON: {path}") from exc
    if "error" in payload:
        raise EurostatError(f"Eurostat {dataset} returned an error: {payload['error']}")
    return payload


def _frame(payload: dict, dataset: str, areas: list[str], units: dict, item: tuple | None) -> pd.DataFrame:
    """Parse a payload, verify the requested areas, units and item are as documented, and add area and period."""
    try:
        frame = parse_jsonstat(payload)
    except JsonStatError as exc:
        raise EurostatError(f"Eurostat {dataset}: {exc}") from exc
    published = set(frame["geo"])
    missing = [a for a in areas if a not in published]
    if missing:
        raise EurostatNotFoundError(f"Eurostat {dataset} has no area(s) {missing}; published: {sorted(published)}")
    seen = dict(zip(frame["unit"], frame["unit_label"], strict=True))
    for code, (_, label) in units.items():
        if seen.get(code) != label:
            raise EurostatError(f"Eurostat {dataset} unit {code} is {seen.get(code)!r}, expected {label!r}")
    if item is not None:
        seen_items = dict(zip(frame["coicop18"], frame["coicop18_label"], strict=True))
        if seen_items.get(item[0]) != item[1]:
            raise EurostatError(
                f"Eurostat {dataset} item {item[0]} is {seen_items.get(item[0])!r}, expected {item[1]!r}"
            )
    frame = frame[frame["geo"].isin(areas)].copy()
    frame["area_code"] = frame["geo"]
    frame["area"] = frame["geo"].map(AREAS)
    frame["period"] = frame["time"].str.replace("-Q", "Q", regex=False)
    frame["date"] = period_to_date(frame["period"])
    return frame


def _keep_period(frame: pd.DataFrame, period: str | None, what: str) -> pd.DataFrame:
    if period is None:
        return frame
    published = sorted(frame["period"].unique().tolist())
    if period not in published:
        raise EurostatNotFoundError(f"{what} has no period {period!r}; published: {available(published)}")
    return frame[frame["period"] == period]


def get_house_price_index(
    areas: tuple[str, ...] | list[str] | None = None,
    purchases: tuple[str, ...] | list[str] | None = None,
    period: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Quarterly house price index and rates of change (Eurostat ``prc_hpi_q``).

    Args:
        areas: Eurostat ``geo`` codes from :data:`AREAS` (default all). Anything else raises
            :class:`EurostatNotFoundError` listing the supported codes.
        purchases: ``"TOTAL"``, ``"DW_NEW"`` (new dwellings) and ``"DW_EXST"`` (existing dwellings); default all three.
        period: Keep one quarter such as ``"2026Q2"``; one not published raises :class:`EurostatNotFoundError`
            listing the published quarters.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Long DataFrame with ``date`` (quarter start), ``period`` (``"2026Q2"``), ``area_code``, ``area``,
        ``purchase_code``, ``purchase``, ``measure`` (``index_2015_100``, ``index_2025_100``, ``change_q_pct``,
        ``change_a_pct``), ``unit`` (Eurostat label), ``value`` (``NaN`` where Eurostat has no value) and ``flag``
        (``p`` provisional, ``e`` estimated, ``b`` break, ``d`` definition differs, ``|N`` not for publication;
        ``None`` for an unflagged value). The rates of change are Eurostat's own and are not recomputed.

    Raises:
        EurostatError: If the download fails or the response is not as documented.
        EurostatNotFoundError: If an area, purchase type or ``period`` is not available.

    Example:
        >>> get_house_price_index(["IE", "EU27_2020"], ["TOTAL"], period="2026Q2")  # doctest: +SKIP
    """
    chosen = _areas(areas)
    kinds = list(PURCHASES) if purchases is None else list(purchases)
    unknown = [p for p in kinds if p not in PURCHASES]
    if unknown:
        raise EurostatNotFoundError(f"Unsupported purchase type(s) {unknown}; supported: {sorted(PURCHASES)}")
    payload = _fetch("prc_hpi_q", {"purchase": kinds, "unit": list(HPI_UNITS)}, chosen, force_refresh)
    frame = _frame(payload, "prc_hpi_q", chosen, HPI_UNITS, None)
    frame["measure"] = frame["unit"].map({code: slug for code, (slug, _) in HPI_UNITS.items()})
    frame["unit"] = frame["unit_label"]
    frame = frame[frame["purchase"].isin(kinds)].copy()
    frame["purchase_code"] = frame["purchase"]
    frame["purchase"] = frame["purchase_label"]
    frame = _keep_period(frame, period, "Eurostat prc_hpi_q")
    return frame.sort_values(["area_code", "purchase_code", "measure", "date"]).reset_index(drop=True)[HPI_COLUMNS]


def get_rental_hicp(
    areas: tuple[str, ...] | list[str] | None = None, period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Monthly HICP for actual rental payments made for housing, index and annual rate of change (``prc_hicp_minr``).

    Args:
        areas: Eurostat ``geo`` codes from :data:`AREAS` (default all). Eurostat has no United Kingdom series in this
            table: asking for ``"UK"`` returns an all-``NaN`` series.
        period: Keep one month such as ``"2026-11"``; one not published raises :class:`EurostatNotFoundError`
            listing the published months.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Long DataFrame with ``date``, ``period`` (``"YYYY-MM"``), ``area_code``, ``area``, ``measure``
        (``index_2015_100``, ``index_2025_100``, ``change_a_pct``), ``unit``, ``value`` and ``flag`` (``e``
        estimated). The annual rate is Eurostat's own and is not recomputed.

    Raises:
        EurostatError: If the download fails or the item or unit labels are not as documented.
        EurostatNotFoundError: If an area or ``period`` is not available.

    Example:
        >>> get_rental_hicp(["IE", "EA"], period="2026-11")  # doctest: +SKIP
    """
    chosen = _areas(areas)
    payload = _fetch("prc_hicp_minr", {"coicop18": [RENT_ITEM[0]], "unit": list(RENT_UNITS)}, chosen, force_refresh)
    frame = _frame(payload, "prc_hicp_minr", chosen, RENT_UNITS, RENT_ITEM)
    frame["measure"] = frame["unit"].map({code: slug for code, (slug, _) in RENT_UNITS.items()})
    frame["unit"] = frame["unit_label"]
    frame = _keep_period(frame, period, "Eurostat prc_hicp_minr")
    return frame.sort_values(["area_code", "measure", "date"]).reset_index(drop=True)[RENT_COLUMNS]


def get_housing_cost_overburden(
    areas: tuple[str, ...] | list[str] | None = None, period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Annual housing cost overburden rate, total population (Eurostat ``ilc_lvho07a``, EU-SILC).

    Args:
        areas: Eurostat ``geo`` codes from :data:`AREAS` (default all).
        period: Keep one year such as ``"2025"``; one not published raises :class:`EurostatNotFoundError`
            listing the published years.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``date`` (1 January), ``period`` (``"2025"``), ``area_code``, ``area``,
        ``overburden_rate_pct`` (per cent of the population; ``NaN`` where Eurostat has no value) and ``flag``
        (``b`` break in series, ``e`` estimated, ``p`` provisional, ``u`` low reliability, ``bu`` both).

    Raises:
        EurostatError: If the download fails or the unit is not ``Percentage``.
        EurostatNotFoundError: If an area or ``period`` is not available.

    Example:
        >>> get_housing_cost_overburden(["IE", "EU27_2020"], period="2025")  # doctest: +SKIP
    """
    chosen = _areas(areas)
    filters = {"age": ["TOTAL"], "sex": ["T"], "rskpovth": ["TOTAL"]}
    payload = _fetch("ilc_lvho07a", filters, chosen, force_refresh)
    frame = _frame(payload, "ilc_lvho07a", chosen, {"PC": ("pc", "Percentage")}, None)
    frame = frame.rename(columns={"value": "overburden_rate_pct"})
    frame = _keep_period(frame, period, "Eurostat ilc_lvho07a")
    return frame.sort_values(["area_code", "date"]).reset_index(drop=True)[OVERBURDEN_COLUMNS]
