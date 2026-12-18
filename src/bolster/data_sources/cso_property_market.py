"""Ireland (Republic) housing context from the Central Statistics Office (CSO): prices, rents and building activity.

Northern Ireland's neighbour is a different statistical system and currency (EUR), so these series are context for
comparison with the NISRA, LPS and ONS series in this package, not substitutes for them. All loaders read CSO
PxStat cubes through :mod:`bolster.data_sources.cso_pxstat` and return tidy long frames with the unit in the value
column name. Blank cells are ``NaN``, never zero.

Residential Property Price Index (RPPI)
    Compiled by the CSO from Revenue Commissioners stamp-duty returns and Eircode-based dwelling attributes
    (mix-adjusted, based on all market-based household purchases; contact ``rppi@cso.ie``). Monthly, January 2005
    onwards, with a release around the middle of the following month.

    ``HPM09``
        National, Dublin, National excluding Dublin, four Dublin local authorities and the eight regions, by dwelling
        type; **Base 2015=100**; the index and its 1-month, 3-month and 12-month percentage changes as published.
    ``HPM06``
        The same breakdown re-based to **Base Jan 2005 = 100** (and with the older regional definitions: Border
        excluding Louth, Mid-East including Louth, and so on).
    ``HPQ01``
        National, by dwelling status (all, new, existing); quarterly from 2010Q1; Base 2015=100; 1-quarter and
        4-quarter changes. Blank cells where the CSO does not publish a value are ``NaN``.

RTB Average Monthly Rent Report
    The Residential Tenancies Board (RTB) registers every private tenancy in Ireland; the CSO hosts the RTB's
    average **new-tenancy** monthly rent (EUR per month) by location (counties, local electoral areas, towns and
    Eircode areas: 446 locations), property type and number of bedrooms. ``RIA02`` is annual, ``RIH02``
    half-yearly and ``RIQ02`` quarterly (from 2007Q4). It is registered new tenancies in the period, not the rent
    in existing tenancies; compare with the ONS Price Index of Private Rents (all tenancies, an index) only for
    direction and with care.

CSO New Dwelling Completions
    Dwellings completed, derived from ESB Networks new connections. ``NDQ01`` national quarterly by house type with
    a seasonally adjusted series; ``NDQ06`` quarterly by local authority and house type; ``NDA01`` annual by Eircode
    routing key (``All`` is the national total). Compare with :mod:`bolster.data_sources.nisra.new_dwellings`.

Source:
    https://www.cso.ie/en/statistics/prices/residentialpropertypriceindex/
    https://www.cso.ie/en/statistics/housingandconstruction/
    https://www.rtb.ie/

Update Frequency: RPPI monthly; RTB rents quarterly with a lag of several months; completions quarterly.
Geography: Republic of Ireland (national, regions, local authorities, counties and small areas)

Example:
    >>> from bolster.data_sources import cso_property_market
    >>> sorted(cso_property_market.RTB_CUBES)
    ['annual', 'half-yearly', 'quarterly']
"""

import pandas as pd

from bolster.data_sources._jsonstat import available, period_to_date
from bolster.data_sources.cso_pxstat import CSONotFoundError, read_cube, require_units

#: RPPI cube by base year of the index.
RPPI_CUBES = {"2015": "HPM09", "2005": "HPM06"}
_RPPI_INDEX_COLUMN = {"2015": "index_2015_100", "2005": "index_jan2005_100"}
_RPPI_UNITS = {"2015": "Base 2015=100", "2005": "Base Jan 2005 = 100"}

#: RTB average rent cube by frequency.
RTB_CUBES = {"annual": "RIA02", "half-yearly": "RIH02", "quarterly": "RIQ02"}

RPPI_COLUMNS = [
    "date",
    "period",
    "area_code",
    "area",
    "index_2015_100",
    "change_1m_pct",
    "change_3m_pct",
    "change_12m_pct",
]
DWELLING_STATUS_COLUMNS = [
    "date",
    "period",
    "status_code",
    "status",
    "index_2015_100",
    "change_1q_pct",
    "change_4q_pct",
]
RTB_COLUMNS = ["date", "period", "location_code", "location", "bedrooms", "property_type", "rent_eur_per_month"]
COMPLETIONS_COLUMNS = ["date", "period", "house_type_code", "house_type", "adjustment", "completions"]
LOCAL_AUTHORITY_COLUMNS = ["date", "period", "local_authority_code", "local_authority", "house_type", "completions"]
ANNUAL_COMPLETIONS_COLUMNS = ["date", "period", "eircode_code", "eircode_output", "completions"]


def _keep_period(frame: pd.DataFrame, period: str | None, what: str) -> pd.DataFrame:
    """Restrict to one period, or raise listing the periods published."""
    if period is None:
        return frame
    published = sorted(frame["period"].unique().tolist())
    if period not in published:
        raise CSONotFoundError(f"{what} has no period {period!r}; published: {available(published)}")
    return frame[frame["period"] == period]


def _finish(frame: pd.DataFrame, sort: list[str], columns: list[str]) -> pd.DataFrame:
    frame = frame.assign(date=period_to_date(frame["period"]))
    return frame.sort_values(sort).reset_index(drop=True)[columns]


def _measures(frame: pd.DataFrame, keys: list[str], names: dict[str, str]) -> pd.DataFrame:
    """Pivot the statistic dimension into one column per measure (``names`` maps statistic code to column)."""
    wide = frame.pivot(index=keys, columns="statistic", values="value").reset_index()
    wide.columns.name = None
    return wide.rename(columns=names)


def get_residential_property_price_index(
    base: str = "2015",
    area: str | list[str] | None = None,
    period: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Monthly Residential Property Price Index for Ireland (CSO ``HPM09``, or ``HPM06`` for base January 2005).

    Args:
        base: ``"2015"`` for ``HPM09`` (Base 2015=100, the default) or ``"2005"`` for ``HPM06`` (Base Jan 2005 = 100).
            The index column is named for its base (``index_2015_100`` or ``index_jan2005_100``).
        area: One or more categories of the CSO's ``Type of Residential Property`` dimension, by name or code, for
            example ``"National - all residential properties"``, ``"Dublin - houses"`` or ``"National excluding
            Dublin - all residential properties"``. Default all 20. An unknown category raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the available ones.
        period: Keep one month such as ``"2026-10"``; a month not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published months.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (month start), ``period`` (``"YYYY-MM"``), ``area_code`` (the CSO category
        code, ``"-"`` for national all properties), ``area``, the index and ``change_1m_pct``, ``change_3m_pct`` and
        ``change_12m_pct`` (percentage changes over 1, 3 and 12 months, as published by the CSO and not
        recomputed). Series that start later than 2005 (for example the regional house series) have ``NaN`` for the
        months before they start.

    Raises:
        CSOError: If the download fails or the units are not those documented here.
        CSONotFoundError: If ``area`` or ``period`` is not in the cube.

    Example:
        >>> get_residential_property_price_index(area="Dublin - houses", period="2026-10")  # doctest: +SKIP
    """
    if base not in RPPI_CUBES:
        raise CSONotFoundError(f"Unsupported base {base!r}; supported: {sorted(RPPI_CUBES)}")
    matrix = RPPI_CUBES[base]
    select = None if area is None else {"Type of Residential Property": area}
    frame = read_cube(matrix, select, force_refresh=force_refresh)
    code = f"{matrix}C0"
    require_units(frame, {f"{code}1": _RPPI_UNITS[base], f"{code}2": "%", f"{code}3": "%", f"{code}4": "%"}, matrix)
    frame = frame.rename(
        columns={"type_of_residential_property_code": "area_code", "type_of_residential_property": "area"}
    )
    wide = _measures(
        frame,
        ["period", "area_code", "area"],
        {
            f"{code}1": _RPPI_INDEX_COLUMN[base],
            f"{code}2": "change_1m_pct",
            f"{code}3": "change_3m_pct",
            f"{code}4": "change_12m_pct",
        },
    )
    wide = _keep_period(wide, period, f"CSO {matrix} RPPI")
    columns = [c if c != "index_2015_100" else _RPPI_INDEX_COLUMN[base] for c in RPPI_COLUMNS]
    return _finish(wide, ["area_code", "period"], columns)


def get_rppi_by_dwelling_status(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly national Residential Property Price Index by dwelling status: all, new and existing (CSO ``HPQ01``).

    Args:
        period: Keep one quarter such as ``"2026Q3"``; one not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (quarter start), ``period`` (``"2026Q3"``), ``status_code`` (``"-"`` all,
        ``"01"`` new, ``"02"`` existing), ``status``, ``index_2015_100`` (Base 2015=100), ``change_1q_pct`` and
        ``change_4q_pct`` (as published). The CSO leaves some early new-dwelling cells blank: they are ``NaN``.

    Raises:
        CSOError: If the download fails or the units are not those documented here.
        CSONotFoundError: If ``period`` is not published.

    Example:
        >>> get_rppi_by_dwelling_status(period="2026Q3")  # doctest: +SKIP
    """
    frame = read_cube("HPQ01", force_refresh=force_refresh)
    require_units(frame, {"HPQ01C01": "Base 2015=100", "HPQ01C02": "%", "HPQ01C03": "%"}, "HPQ01")
    frame = frame.rename(columns={"dwelling_status_code": "status_code", "dwelling_status": "status"})
    wide = _measures(
        frame,
        ["period", "status_code", "status"],
        {"HPQ01C01": "index_2015_100", "HPQ01C02": "change_1q_pct", "HPQ01C03": "change_4q_pct"},
    )
    wide = _keep_period(wide, period, "CSO HPQ01 RPPI by dwelling status")
    return _finish(wide, ["status_code", "period"], DWELLING_STATUS_COLUMNS)


def get_rtb_average_rents(
    frequency: str = "annual",
    location: str | list[str] | None = None,
    bedrooms: str | list[str] | None = "All bedrooms",
    property_type: str | list[str] | None = "All property types",
    period: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """RTB average monthly rent of new tenancies, EUR per month (CSO ``RIA02``, ``RIH02`` or ``RIQ02``).

    Args:
        frequency: ``"annual"`` (``RIA02``, default), ``"half-yearly"`` (``RIH02``, ``"2025H1"``) or ``"quarterly"``
            (``RIQ02``, ``"2025Q4"``, from 2007Q4). ``RIQ02`` is only served as JSON-stat (its CSV is refused with
            HTTP 403 by the CSO), which is the route used here.
        location: One or more of the 446 RTB locations (counties such as ``"Dublin"``, towns, local electoral areas),
            by name or code. Default all. An unknown location raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError`.
        bedrooms: Category of ``Number of Bedrooms`` (``"All bedrooms"`` default, ``"One bed"`` and so on), or
            ``None`` for every category.
        property_type: Category of ``Property Type`` (``"All property types"`` default, ``"Apartment"`` and so on), or
            ``None`` for every category.
        period: Keep one period (format follows ``frequency``); one not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published periods.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (period start), ``period``, ``location_code``, ``location``, ``bedrooms``,
        ``property_type`` and ``rent_eur_per_month``. Combinations the RTB does not publish (small areas with few
        tenancies) are ``NaN``, not zero.

    Raises:
        CSOError: If the download fails or the unit is not ``Euro``.
        CSONotFoundError: If ``frequency``, a category or ``period`` is not available.

    Example:
        >>> get_rtb_average_rents("quarterly", location="Dublin", period="2025Q4")  # doctest: +SKIP
    """
    if frequency not in RTB_CUBES:
        raise CSONotFoundError(f"Unsupported frequency {frequency!r}; supported: {sorted(RTB_CUBES)}")
    matrix = RTB_CUBES[frequency]
    select = {
        name: wanted
        for name, wanted in (("Location", location), ("Number of Bedrooms", bedrooms), ("Property Type", property_type))
        if wanted is not None
    }
    frame = read_cube(matrix, select, force_refresh=force_refresh)
    require_units(frame, {matrix: "Euro"}, matrix)
    frame = frame.rename(columns={"number_of_bedrooms": "bedrooms", "value": "rent_eur_per_month"})
    frame = _keep_period(frame, period, f"CSO {matrix} RTB rents")
    return _finish(frame, ["location_code", "bedrooms", "property_type", "period"], RTB_COLUMNS)


def get_new_dwelling_completions(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """National quarterly new dwelling completions by house type, original and seasonally adjusted (CSO ``NDQ01``).

    Args:
        period: Keep one quarter such as ``"2026Q3"``; one not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date`` (quarter start), ``period``, ``house_type_code`` (``"-"`` all house types),
        ``house_type``, ``adjustment`` (``"original"`` or ``"seasonally_adjusted"``) and ``completions`` (number of
        dwellings). Cells the CSO does not publish (for example the seasonally adjusted figure for the latest
        quarter, which it adds a release later) are ``NaN``.

    Raises:
        CSOError: If the download fails or the unit is not ``Number``.
        CSONotFoundError: If ``period`` is not published.

    Example:
        >>> get_new_dwelling_completions(period="2026Q3")  # doctest: +SKIP
    """
    frame = read_cube("NDQ01", force_refresh=force_refresh)
    require_units(frame, {"NDQ01": "Number", "NDQ01C02": "Number"}, "NDQ01")
    frame["adjustment"] = frame["statistic"].map({"NDQ01": "original", "NDQ01C02": "seasonally_adjusted"})
    frame = frame.rename(
        columns={"type_of_house_code": "house_type_code", "type_of_house": "house_type", "value": "completions"}
    )
    frame = _keep_period(frame, period, "CSO NDQ01 new dwelling completions")
    return _finish(frame, ["adjustment", "house_type_code", "period"], COMPLETIONS_COLUMNS)


def get_new_dwelling_completions_by_local_authority(
    local_authority: str | list[str] | None = None,
    house_type: str | list[str] | None = "All house types",
    period: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Quarterly new dwelling completions by local authority and house type (CSO ``NDQ06``).

    Args:
        local_authority: One or more local authorities by name (``"Dublin City Council"``) or code (the CSO uses
            opaque identifiers); default all 31. An unknown one raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the available ones.
        house_type: ``"All house types"`` (default), ``"Single house"``, ``"Scheme house"`` or ``"Apartment"``, or
            ``None`` for every type.
        period: Keep one quarter; one not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date``, ``period``, ``local_authority_code``, ``local_authority``, ``house_type`` and
        ``completions`` (number of dwellings; ``NaN`` where blank).

    Raises:
        CSOError: If the download fails or the unit is not ``Number``.
        CSONotFoundError: If a category or ``period`` is not available.

    Example:
        >>> get_new_dwelling_completions_by_local_authority("Fingal County Council", period="2026Q3")  # doctest: +SKIP
    """
    select = {
        name: wanted
        for name, wanted in (("Local Authority", local_authority), ("Type of House", house_type))
        if wanted is not None
    }
    frame = read_cube("NDQ06", select, force_refresh=force_refresh)
    require_units(frame, {"NDQ06": "Number"}, "NDQ06")
    frame = frame.rename(columns={"type_of_house": "house_type", "value": "completions"})
    frame = _keep_period(frame, period, "CSO NDQ06 new dwelling completions by local authority")
    return _finish(frame, ["local_authority_code", "house_type", "period"], LOCAL_AUTHORITY_COLUMNS)


def get_new_dwelling_completions_annual(
    eircode_output: str | list[str] | None = "All", period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Annual new dwelling completions by Eircode routing key, 2012 onwards (CSO ``NDA01``).

    Args:
        eircode_output: Eircode routing key categories (``"A41"`` or ``"A41: Ballyboughal"``); ``"All"`` (default)
            is the national total; ``None`` returns every routing key (140). Unknown ones raise
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError`.
        period: Keep one year such as ``"2025"``; one not published raises
            :class:`~bolster.data_sources.cso_pxstat.CSONotFoundError` listing the published years.
        force_refresh: Bypass the cache and re-download.

    Returns:
        Tidy DataFrame with ``date``, ``period`` (``"2025"``), ``eircode_code``, ``eircode_output`` and
        ``completions`` (number of dwellings). The CSO notes that routing-key attribution is by electricity
        substation and some observations are missing; the national total is unaffected.

    Raises:
        CSOError: If the download fails or the unit is not ``Number``.
        CSONotFoundError: If a category or ``period`` is not available.

    Example:
        >>> get_new_dwelling_completions_annual(period="2025")  # doctest: +SKIP
    """
    select = None if eircode_output is None else {"Eircode Output": eircode_output}
    frame = read_cube("NDA01", select, force_refresh=force_refresh)
    require_units(frame, {"NDA01": "Number"}, "NDA01")
    frame = frame.rename(columns={"eircode_output_code": "eircode_code", "value": "completions"})
    frame = _keep_period(frame, period, "CSO NDA01 new dwelling completions")
    return _finish(frame, ["eircode_code", "period"], ANNUAL_COMPLETIONS_COLUMNS)
