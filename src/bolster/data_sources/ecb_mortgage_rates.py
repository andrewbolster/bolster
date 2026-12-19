"""ECB MFI interest rate statistics (MIR): new-business house-purchase lending rates and volumes, Ireland and euro area.

Wraps the European Central Bank (ECB) Data Portal SDMX CSV API for the ``MIR`` (MFI interest rates) dataflow.
Series keys follow the dataflow's ten dimensions, in order::

    FREQ . REF_AREA . BS_REP_SECTOR . BS_ITEM . MATURITY_NOT_IRATE . DATA_TYPE_MIR . AMOUNT_CAT
         . BS_COUNT_SECTOR . CURRENCY_TRANS . IR_BUS_COV

The house-purchase rate is ``M.<area>.B.A2C.AM.R.A.2250.EUR.N`` and the new-business volume
``M.<area>.B.A2C.A.B.A.2250.EUR.N``, where:

``FREQ=M``
    monthly.
``REF_AREA``
    ``IE`` Ireland, ``U2`` euro area (changing composition).
``BS_REP_SECTOR=B``
    deposit-taking corporations except the central bank (S.122), the reporting sector.
``BS_ITEM=A2C``
    lending for house purchase excluding revolving loans and overdrafts, convenience and extended credit
    card debt.
``MATURITY_NOT_IRATE``
    ``AM`` for rates (all maturities, as the ECB's series title puts it: "Total calculated by weighting the
    volumes with a moving average (defined for cost of borrowing purposes)"); ``A`` for volumes (total
    initial rate fixation).
``DATA_TYPE_MIR``
    ``R`` annualised agreed rate (AAR) / narrowly defined effective rate (NDER); ``B`` business volume.
``BS_COUNT_SECTOR=2250``
    households and non-profit institutions serving households (S.14 and S.15).
``CURRENCY_TRANS=EUR`` and ``IR_BUS_COV=N``
    denominated in euro; *new business* coverage (as opposed to outstanding amounts).

The ECB titles the rate series "Cost of borrowing for households for house purchase" and the volume series
"Bank business volumes on loans to households for house purchase (new business)"; the full ECB series
description is carried in the ``description`` column. Rates are in per cent per annum as published
(``rate_pct``); volumes are in millions of euro (``volume_eur_million``, checked against the published
``UNIT`` and ``UNIT_MULT`` attributes on every download). ``obs_status`` is the ECB observation status (``A``
normal value, ``P`` provisional).

Northern Ireland has no euro mortgage statistics: it is in the UK and uses sterling. Ireland (the Republic)
is the euro-area neighbour for comparison with the Bank of England series in
:mod:`bolster.data_sources.boe_mortgage_market`; the two are different statistics (the ECB rate is the
average new-business rate actually agreed, the Bank of England series are quoted product rates), so compare
direction and broad level rather than exact differences.

Relation to :mod:`bolster.data_sources.ecb_interest_rates`:
    ``ecb_interest_rates`` carries the ECB policy rates (MRR, DFR, MLFR); this module carries the bank
    lending rates and volumes they feed through to. No series overlap.

Source:
    https://data.ecb.europa.eu/data/datasets/MIR/
    https://data-api.ecb.europa.eu/service/data/MIR/

Update Frequency: Monthly (around the 23rd working day after the end of the reference month)
Geography: Ireland (``IE``) and the euro area (``U2``)

Example:
    >>> from bolster.data_sources import ecb_mortgage_rates
    >>> ecb_mortgage_rates.AREAS
    {'IE': 'Ireland', 'U2': 'Euro area (changing composition)'}
"""

import io
import logging

import pandas as pd

from bolster.utils.cache import CachedDownloader, DownloadError

logger = logging.getLogger(__name__)

API_URL = "https://data-api.ecb.europa.eu/service/data/MIR"

#: Reference areas supported by this module: code -> ECB name.
AREAS = {"IE": "Ireland", "U2": "Euro area (changing composition)"}

#: Series key template (``{area}``) for the new-business house-purchase rate and volume.
RATE_KEY = "M.{area}.B.A2C.AM.R.A.2250.EUR.N"
VOLUME_KEY = "M.{area}.B.A2C.A.B.A.2250.EUR.N"

RATE_COLUMNS = ["date", "period", "area_code", "area", "rate_pct", "obs_status", "series_key", "description"]
VOLUME_COLUMNS = [
    "date",
    "period",
    "area_code",
    "area",
    "volume_eur_million",
    "obs_status",
    "series_key",
    "description",
]

_REQUIRED = ["KEY", "REF_AREA", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "TITLE_COMPL", "UNIT", "UNIT_MULT"]


class ECBDataError(Exception):
    """Raised when ECB data cannot be fetched or is not in the expected layout."""


class ECBDataNotFoundError(ECBDataError):
    """Raised when a requested area or period is not published."""


_downloader = CachedDownloader("ecb", timeout=60)


def download_file(url: str, force_refresh: bool = False):
    """Download (or reuse the cached copy of) an ECB Data Portal CSV."""
    try:
        return _downloader.download(url, cache_ttl_hours=12, force_refresh=force_refresh)
    except DownloadError as exc:
        raise ECBDataError(str(exc)) from exc


def _areas(areas: tuple[str, ...] | list[str] | None) -> list[str]:
    chosen = list(AREAS) if areas is None else list(areas)
    unknown = [a for a in chosen if a not in AREAS]
    if unknown:
        raise ECBDataNotFoundError(f"Unsupported area(s) {unknown}; supported: {sorted(AREAS)}")
    return chosen


def parse_mir_csv(text: str, areas: list[str], key_template: str, unit_ok: tuple[str, str], what: str) -> pd.DataFrame:
    """Parse an SDMX ``csvdata`` response for one series per area into a tidy frame.

    Args:
        text: The CSV body.
        areas: The areas requested; every one must be present.
        key_template: The series key template (``{area}``) expected for each area.
        unit_ok: The ``(UNIT, UNIT_MULT)`` pair the series must carry.
        what: Name used in error messages.

    Raises:
        ECBDataError: If columns, series, units or values are not as expected.
    """
    frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, na_values=[""])
    missing = [c for c in _REQUIRED if c not in frame.columns]
    if missing:
        raise ECBDataError(f"ECB {what} CSV lacks columns {missing}; has {list(frame.columns)}")
    expected = {a: "MIR." + key_template.format(area=a) for a in areas}
    for area, key in expected.items():
        if key not in set(frame["KEY"]):
            raise ECBDataNotFoundError(f"ECB {what} has no series {key} for {AREAS[area]}")
    frame = frame[frame["KEY"].isin(expected.values())]
    units = set(zip(frame["UNIT"], frame["UNIT_MULT"], strict=True))
    if units != {unit_ok}:
        raise ECBDataError(f"ECB {what} units {sorted(units)} differ from the expected {unit_ok}")
    values = pd.to_numeric(frame["OBS_VALUE"], errors="coerce")
    bad = frame["OBS_VALUE"][values.isna() & frame["OBS_VALUE"].notna()]
    if len(bad):
        raise ECBDataError(f"ECB {what} has unparseable values {bad.tolist()[:5]}")
    dates = pd.to_datetime(frame["TIME_PERIOD"], format="%Y-%m", errors="coerce")
    if dates.isna().any():
        raise ECBDataError(f"ECB {what} has unparseable periods {frame['TIME_PERIOD'][dates.isna()].tolist()[:5]}")
    return pd.DataFrame(
        {
            "date": dates.to_numpy(),
            "period": frame["TIME_PERIOD"].to_numpy(),
            "area_code": frame["REF_AREA"].to_numpy(),
            "area": frame["REF_AREA"].map(AREAS).to_numpy(),
            "value": values.astype("float64").to_numpy(),
            "obs_status": frame["OBS_STATUS"].to_numpy(),
            "series_key": frame["KEY"].to_numpy(),
            "description": frame["TITLE_COMPL"].to_numpy(),
        }
    )


def _load(
    key_template: str,
    unit_ok: tuple[str, str],
    what: str,
    areas: tuple[str, ...] | list[str] | None,
    period: str | None,
    force_refresh: bool,
) -> pd.DataFrame:
    chosen = _areas(areas)
    key = key_template.format(area="+".join(chosen))
    path = download_file(f"{API_URL}/{key}?format=csvdata", force_refresh=force_refresh)
    out = parse_mir_csv(path.read_text(encoding="utf-8-sig"), chosen, key_template, unit_ok, what)
    if period is not None:
        available = sorted(out["period"].unique().tolist())
        if period not in available:
            raise ECBDataNotFoundError(f"ECB {what} has no month {period!r}; published: {available}")
        out = out[out["period"] == period]
    return out.sort_values(["area_code", "date"]).reset_index(drop=True)


def get_house_purchase_rates(
    areas: tuple[str, ...] | list[str] | None = None, period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """New-business interest rate on loans to households for house purchase, monthly (ECB MIR).

    Args:
        areas: ECB reference-area codes (``"IE"`` Ireland, ``"U2"`` euro area); default both. Anything else
            raises :class:`ECBDataNotFoundError` listing the supported codes.
        period: Keep one month such as ``"2026-10"``; a month not published raises
            :class:`ECBDataNotFoundError` listing the published months.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``area_code``, ``area``,
        ``rate_pct`` (per cent per annum, annualised agreed rate), ``obs_status`` (``A`` normal, ``P``
        provisional), ``series_key`` and the ECB ``description``.

    Raises:
        ECBDataError: If the download fails or the response is not as expected.
        ECBDataNotFoundError: If an area, series or ``period`` is not published.

    Example:
        >>> get_house_purchase_rates(["IE"], period="2026-10")  # doctest: +SKIP
    """
    out = _load(RATE_KEY, ("PCPA", "0"), "house-purchase rates", areas, period, force_refresh)
    return out.rename(columns={"value": "rate_pct"})[RATE_COLUMNS]


def get_house_purchase_volumes(
    areas: tuple[str, ...] | list[str] | None = None, period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """New-business volume of loans to households for house purchase, monthly, millions of euro (ECB MIR).

    Arguments and errors are as for :func:`get_house_purchase_rates`.

    Returns:
        Tidy DataFrame with ``date``, ``period``, ``area_code``, ``area``, ``volume_eur_million``,
        ``obs_status``, ``series_key`` and ``description``.

    Example:
        >>> get_house_purchase_volumes(["U2"], period="2026-10")  # doctest: +SKIP
    """
    out = _load(VOLUME_KEY, ("EUR", "6"), "house-purchase volumes", areas, period, force_refresh)
    return out.rename(columns={"value": "volume_eur_million"})[VOLUME_COLUMNS]
