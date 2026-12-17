"""PSNI anti-social behaviour (ASB) incidents recorded by the police.

Two sources, never spliced, each with its own ``period_type``:

* **PSNI workbook** (``get_rolling_year``, ``get_financial_year_to_date``, ``get_monthly_total``,
  ``get_monthly_by_district``): the monthly *ASB Tables* release, which counts the latest 12 months
  to the end of a month (``rolling_12_months``; ``financial_year`` when that month is March), the
  financial year to date, the monthly Northern Ireland total and a month by policing district panel
  for the latest 24 months. Each call reads exactly one edition (``period`` is its end date).
* **NISRA PxStat** (``get_annual``): annual financial-year counts (``financial_year``, 2008/09 to
  2025/26) by Local Government District, District Electoral Area, Assembly Area, Health and Social
  Care Trust, urban/rural and ward (matrices ``ASBLGD``, ``ASBDEA``, ``ASBAA``, ``ASBHSCT``,
  ``ASBUR``, ``ASBWARD``). The workbook's own financial-year pivot repeats these figures, so it is
  not read.

Every frame carries ``period_start``, ``period_end``, ``period_type``, ``year_start`` and
``year_ending`` (the calendar years the period starts and ends in). A rolling 12 months ending in
November is not a financial year, so the two are different ``period_type`` values and must not be
joined on year.

Workbook tables read (found by their published title, never by sheet name or table number, which
differ between editions and are not always right: the monthly table is sheet ``Table 3`` but titled
``Table 2``):

* ``Latest 12 months ... by policing district`` (Table 1): this period and the same period a year
  earlier.
* ``Financial year to date ... by policing district`` (Table 2, spreadsheet only): present in the
  November 2026 edition and not in the March 2026 edition, where the 12 months already are the
  financial year; asking for it there raises :class:`PSNIDataNotFoundError`.
* ``Total number of anti-social behaviour incidents each month`` (the monthly Northern Ireland table,
  April 2021 on in the November 2026 edition, April 2020 on in March 2026), with the Covid-19 coded
  incidents shown separately.
* ``Anti-social behaviour by month and policing district, latest 24 months`` (pivot table).

Not read: the ``financial years 2008/09 to 2025/26`` pivot (the same annual figures as PxStat), Figures
1 to 7 (charts of the same numbers; Figure 2 repeats the Safe Community Survey perception percentages
which belong to that survey), and the ``change`` and ``% change`` columns (derived from the counts).

What the figures count (publisher's *Background and Data Quality* notes in the workbook):

* Incidents are **calls for service** recorded on the police command and control system under the
  National Standard for Incident Recording (NSIR), not victims, offenders or levels of victimisation.
  Incidents reported to other agencies (for example councils) are not included, so the figures
  indicate only the extent of *reported* ASB.
* An ASB incident may include circumstances that would be an offence in law but not severe enough
  for a crime to be recorded. ASB incidents are a **separate series from police recorded crime** and
  are not included in it.
* ASB is classed as Personal, Nuisance or Environmental. Between April 2006 and March 2011 fourteen
  incident types were used; from 1 April 2011 national guidance changed the types, and the publisher
  judges the series sufficiently comparable. Figures before 1 April 2011 exclude the incident type
  "Hoax Calls to Emergency Services".
* Incident data are extracted from an operational system on a stated day (14 December 2026 for the
  November 2026 edition), are not individually checked for NSIR compliance by Statistics Branch and
  are subject to change. Crime mapper (street-level) figures are extracted on other dates and differ.
* The 11 policing districts are aligned to the Local Government Districts (``lgd_code``).
  Belfast City district has four local policing teams (East, North, South, West) which sum to Belfast
  City and are returned with ``level == "belfast_local_policing_team"`` and no ``lgd_code``. Incidents
  not allocated to a district (for example on a motorway or with an unrecognised address) are
  ``No district assigned``; districts plus that row sum to the Northern Ireland total (``is_total``).
* The workbook spells some districts differently in different sheets (``Newry, Mourne & Down`` and
  ``Newry Mourne & Down``); both map to the same ``lgd_code`` and the same ``district`` name.
* A published ``-`` or blank cell is ``NaN``, never zero.

Data Source:
    **Publisher**: PSNI Statistics Branch, Lisnasharragh (statistics@psni.police.uk). The workbook URL
    changes with every edition, so the publication page is scraped for links and the period end is
    read from each file name. The page lists only the latest edition and the March edition; the 24-month
    pivot and the annual PxStat series carry the history. The ``gov.uk`` release page is a stub that
    links to the PSNI page. The PSNI site is behind Cloudflare; the shared
    ``bolster.utils.web.session`` is used and a block surfaces as :class:`PSNIDataNotFoundError`.

Update Frequency: Monthly (workbook); annual (PxStat). The edition ending 31 December 2026 follows on
    28 January 2027.

Geographic Coverage: Northern Ireland; the 11 policing districts (workbook); LGD, DEA, Assembly Area,
    HSCT, urban/rural and ward (PxStat, 2014 boundaries).

Reference Period: Workbook editions read cleanly for 12 months to 30 November 2026 and to 31 March
    2026. PxStat: financial years 2008/09 to 2025/26.

Example:
    >>> from bolster.data_sources.psni import anti_social_behaviour
    >>> df = anti_social_behaviour.get_rolling_year()  # doctest: +SKIP
    >>> df[df.is_total][["period_start", "period_end", "incidents"]]  # doctest: +SKIP
"""

import datetime as dt
import logging
import re
from typing import NamedTuple, cast
from urllib.parse import unquote, urljoin

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.data_sources.nisra.pxstat import read_dataset
from bolster.utils.excel import ExcelFile, body_rows, parse_count, read_table_by_title, sheet_titles
from bolster.utils.geography import lgd_code, lgd_name
from bolster.utils.text import clean_label, month_number, parse_financial_year
from bolster.utils.timestamps import as_timestamp
from bolster.utils.web import fetch_soup

from ._base import PSNIDataNotFoundError, PSNIValidationError, download_file

logger = logging.getLogger(__name__)

_PAGE_URL = "https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/anti-social-behaviour-statistics"
_SERIES = "psni_police_recorded_anti_social_behaviour"
_CACHE_TTL_HOURS = 24 * 7

_FORMAT_RANK = {".xlsx": 0, ".ods": 1}
_END_RE = re.compile(r"Period Ending\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", re.IGNORECASE)
_TITLE_RE = re.compile(r"^(?:Table\s+\d+|Pivot Table)\s")
_TITLE_PREFIX_RE = re.compile(r"^(?:Table\s+\d+|Pivot Table)\s+")
_TITLE_RANGE_RE = re.compile(r"\s+[A-Za-z]+\s+\d{4}\s+to\s+[A-Za-z]+\s+\d{4}$")
_COLUMN_PERIOD_RE = re.compile(r"^([A-Za-z]{3,9})\s*['’]\s*(\d{2})\s*-\s*([A-Za-z]{3,9})\s*['’]\s*(\d{2})$")
_NOTE_RE = re.compile(r"(?<=[A-Za-z])\d+(?:,\d+)*$")
_UNASSIGNED_RE = re.compile(r"^no (?:policing )?district assigned$", re.IGNORECASE)
_SUPPRESSED = frozenset({"-", "*", "[x]", ".", ".."})

_TABLE_ROLLING = "latest 12 months, anti-social behaviour incidents recorded by police by policing district"
_TABLE_FYTD = "financial year to date, anti-social behaviour incidents recorded by police by policing district"
_TABLE_MONTHLY = "total number of anti-social behaviour incidents each month"
_TABLE_PIVOT = "anti-social behaviour by month and policing district, latest 24 months"

_NI = "Northern Ireland"
_UNASSIGNED = "No district assigned"
_BELFAST_TEAMS = {"East": "Belfast East", "North": "Belfast North", "South": "Belfast South", "West": "Belfast West"}
_BELFAST_CODE = "N09000003"
NI_CODE = "N92000002"

_PX_PERIOD, _PX_STATISTIC, _PX_VALUE = "TLIST(A1)", "STATISTIC", "VALUE"
_PX_STATISTIC_CODE = "allasbinc"


class _Edition(NamedTuple):
    end: dt.date
    url: str
    suffix: str


class _TableAbsent(PSNIDataNotFoundError):
    """The edition does not publish the requested table."""


class Geography(NamedTuple):
    """One PxStat matrix: its cube name and the columns holding the area code and label."""

    cube: str
    title: str
    code_column: str
    label_column: str


#: Short geography name -> PxStat matrix definition (all hold ``allasbinc``, financial years 2008/09 on).
GEOGRAPHIES: dict[str, Geography] = {
    "lgd": Geography("ASBLGD", "Local Government District (2014)", "LGD2014", "Local Government District"),
    "dea": Geography("ASBDEA", "District Electoral Area (2014)", "DEA2014", "District Electoral Area"),
    "assembly_area": Geography("ASBAA", "Assembly Area", "AA", "Assembly Area"),
    "health_trust": Geography("ASBHSCT", "Health and Social Care Trust", "HSCT", "Health and Social Care Trust"),
    "urban_rural": Geography("ASBUR", "Urban/Rural", "UR2015", "Urban Rural"),
    "ward": Geography("ASBWARD", "Ward (2014)", "Ward2014", "Ward"),
}


def _month_end(year: int, month: int) -> dt.date:
    return as_timestamp(pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)).date()


def _months_between(start: dt.date, end: dt.date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month + 1


def _period_type(start: dt.date, end: dt.date) -> str:
    """``rolling_12_months``, ``financial_year`` or ``financial_year_to_date`` for a run of whole months."""
    months = _months_between(start, end)
    if months == 12:
        return "financial_year" if start.month == 4 else "rolling_12_months"
    if start.month == 4 and months < 12:
        return "financial_year_to_date"
    raise PSNIValidationError(f"Unrecognised period {start} to {end}: not 12 months or a financial year to date")


def _edition_start(end: dt.date) -> dt.date:
    months = end.year * 12 + end.month - 1 - 11
    return dt.date(months // 12, months % 12 + 1, 1)


def _discover(force_refresh: bool = False) -> list[_Edition]:
    """Every workbook linked from the publication page, newest first (``.xlsx`` preferred to ``.ods``)."""
    try:
        soup = fetch_soup(_PAGE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise PSNIDataNotFoundError(f"Could not fetch the publication page: {e}") from e

    best: dict[dt.date, _Edition] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(cast("Tag", anchor)["href"])
        suffix = next((s for s in _FORMAT_RANK if href.lower().endswith(s)), None)
        match = _END_RE.search(unquote(href.rsplit("/", 1)[-1])) if suffix else None
        if suffix is None or match is None:
            continue
        day, month, year = match.groups()
        try:
            end = dt.date(int(year), month_number(month), int(day))
        except ValueError:
            continue
        current = best.get(end)
        if current is None or _FORMAT_RANK[suffix] < _FORMAT_RANK[current.suffix]:
            best[end] = _Edition(end, urljoin(_PAGE_URL, href), suffix)

    if not best:
        raise PSNIDataNotFoundError("No workbook links found on the publication page")
    return sorted(best.values(), key=lambda e: e.end, reverse=True)


def list_editions(force_refresh: bool = False) -> pd.DataFrame:
    """The workbook editions published on the PSNI page, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Columns ``period_start``, ``period_end``, ``period_type``, ``format`` and ``url``.

    Raises:
        PSNIDataNotFoundError: If the page cannot be fetched or lists no workbook.
    """
    editions = _discover(force_refresh)
    starts = [_edition_start(e.end) for e in editions]
    return pd.DataFrame(
        {
            "period_start": pd.to_datetime(starts),
            "period_end": pd.to_datetime([e.end for e in editions]),
            "period_type": [_period_type(s, e.end) for s, e in zip(starts, editions, strict=True)],
            "format": [e.suffix.lstrip(".") for e in editions],
            "url": [e.url for e in editions],
        }
    )


def _select(editions: list[_Edition], period: str | dt.date | None) -> _Edition:
    if period is None:
        return editions[0]
    wanted = period if isinstance(period, dt.date) else dt.date.fromisoformat(str(period))
    for edition in editions:
        if edition.end == wanted:
            return edition
    available = ", ".join(e.end.isoformat() for e in editions)
    raise PSNIDataNotFoundError(
        f"No edition ending {wanted.isoformat()} is published; period ends available: {available}"
    )


def _normalise_title(title: object) -> str:
    text = _TITLE_PREFIX_RE.sub("", clean_label(title))
    return _TITLE_RANGE_RE.sub("", text).lower()


def _table(workbook: pd.ExcelFile, wanted: str, end: dt.date) -> tuple[str, pd.DataFrame]:
    """``(published title, raw sheet)`` of the one sheet with the normalised title ``wanted``."""
    titles = sheet_titles(workbook, title_re=_TITLE_RE)
    present = sorted(_normalise_title(t) for t in titles.values())
    if wanted not in present:
        raise _TableAbsent(f"The edition ending {end.isoformat()} has no table titled {wanted!r}; it has {present}")
    return read_table_by_title(
        workbook,
        wanted,
        title_re=_TITLE_RE,
        normalise=_normalise_title,
        error_cls=PSNIValidationError,
        workbook_name="anti-social behaviour",
    )


def _open(period: str | dt.date | None, force_refresh: bool) -> tuple[pd.ExcelFile, dt.date]:
    edition = _select(_discover(force_refresh), period)
    path = download_file(edition.url, cache_ttl_hours=_CACHE_TTL_HOURS, force_refresh=force_refresh)
    logger.debug("Reading %s edition ending %s", _SERIES, edition.end)
    return ExcelFile(path), edition.end


def _count(value: object, where: str) -> float:
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=PSNIValidationError)


def _stamp(df: pd.DataFrame, starts: list[dt.date], ends: list[dt.date], types: list[str]) -> pd.DataFrame:
    """Lead the frame with the period columns (one start, end and type per row)."""
    head = pd.DataFrame(
        {
            "period_start": pd.to_datetime(starts),
            "period_end": pd.to_datetime(ends),
            "period_type": types,
            "year_start": [s.year for s in starts],
            "year_ending": [e.year for e in ends],
        },
        index=df.index,
    )
    return pd.concat([head, df], axis=1)


class _Area(NamedTuple):
    label: str
    level: str
    code: str | None
    counts: dict[int, float]


def _classify(raw_label: str) -> tuple[str, str, str | None]:
    """``(district, level, lgd_code)`` for a published row label, spelling and footnote digits normalised."""
    label = _NOTE_RE.sub("", clean_label(raw_label)).strip()
    if label.lower() == _NI.lower():
        return _NI, "northern_ireland", None
    if _UNASSIGNED_RE.match(label):
        return _UNASSIGNED, "unassigned", None
    if label in _BELFAST_TEAMS:
        return _BELFAST_TEAMS[label], "belfast_local_policing_team", None
    code = lgd_code(label)
    return lgd_name(code), "district", code


def _areas(sheet: pd.DataFrame, header: int, columns: list[int], where: str) -> list[_Area]:
    areas = []
    for index, raw_label in body_rows(sheet, header):
        label, level, code = _classify(raw_label)
        counts = {col: _count(sheet.iat[index, col], f"{where} row {index + 1}") for col in columns}
        areas.append(_Area(label, level, code, counts))
    if not any(a.level == "northern_ireland" for a in areas):
        raise PSNIValidationError(f"No Northern Ireland row in {where}")
    return areas


def _check_sums(areas: list[_Area], where: str) -> None:
    """Districts plus unassigned must sum to Northern Ireland, and Belfast's teams to Belfast (where none is NaN)."""
    ni = next(a for a in areas if a.level == "northern_ireland")
    belfast = next((a for a in areas if a.code == _BELFAST_CODE), None)
    for col, ni_count in ni.counts.items():
        parts = [a.counts[col] for a in areas if a.level in {"district", "unassigned"}]
        if not any(pd.isna(p) for p in [ni_count, *parts]) and sum(parts) != ni_count:
            raise PSNIValidationError(f"Districts of {where} do not sum to Northern Ireland")
        teams = [a.counts[col] for a in areas if a.level == "belfast_local_policing_team"]
        known = belfast is not None and teams and not any(pd.isna(p) for p in [belfast.counts[col], *teams])
        if known and sum(teams) != belfast.counts[col]:
            raise PSNIValidationError(f"Belfast teams of {where} do not sum to Belfast City")


def _area_records(areas: list[_Area], col: int) -> list[dict]:
    return [
        {
            "district": a.label,
            "level": a.level,
            "lgd_code": a.code,
            "incidents": a.counts[col],
            "is_total": a.level == "northern_ireland",
        }
        for a in areas
    ]


def _column_period(label: str, where: str) -> tuple[dt.date, dt.date]:
    match = _COLUMN_PERIOD_RE.match(clean_label(label))
    if match is None:
        raise PSNIValidationError(f"Unrecognised period column {label!r} in {where}")
    m1, y1, m2, y2 = match.groups()
    return dt.date(2000 + int(y1), month_number(m1), 1), _month_end(2000 + int(y2), month_number(m2))


def _district_table(wanted: str, period: str | dt.date | None, force_refresh: bool) -> pd.DataFrame:
    workbook, end = _open(period, force_refresh)
    title, sheet = _table(workbook, wanted, end)
    header = next((i for i in range(len(sheet)) if clean_label(sheet.iat[i, 0]) == "Policing district"), None)
    if header is None:
        raise PSNIValidationError(f"Could not find the 'Policing district' header row in {title}")
    periods = {
        col: _column_period(sheet.iat[header + 1, col], title)
        for col in range(1, sheet.shape[1])
        if _COLUMN_PERIOD_RE.match(clean_label(sheet.iat[header + 1, col]))
    }
    if len(periods) != 2:
        raise PSNIValidationError(f"Expected two period columns in {title}, found {len(periods)}")
    if max(p[1] for p in periods.values()) != end:
        raise PSNIValidationError(f"{title} ends {max(p[1] for p in periods.values())}, not the edition end {end}")
    areas = _areas(sheet, header + 1, list(periods), title)
    _check_sums(areas, title)
    frames, starts, ends, types = [], [], [], []
    for col, (start, stop) in periods.items():
        records = _area_records(areas, col)
        frames.append(pd.DataFrame(records))
        starts += [start] * len(records)
        ends += [stop] * len(records)
        types += [_period_type(start, stop)] * len(records)
    return _stamp(pd.concat(frames, ignore_index=True), starts, ends, types)


def get_rolling_year(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """ASB incidents in the edition's latest 12 months and the previous 12 months, by policing district.

    Both periods come from one workbook table and share one period definition (the column
    headers name them); ``period_start``, ``period_end`` and ``period_type`` are per row. The
    ``change`` and ``% change`` columns are derived from the counts and are not carried.

    Args:
        period: End date of the edition (``"2026-11-30"``); latest when None.
        force_refresh: Bypass the caches.

    Returns:
        Columns ``period_start``, ``period_end``, ``period_type``, ``year_start``, ``year_ending``,
        ``district``, ``level`` (``district``, ``belfast_local_policing_team``, ``unassigned`` or
        ``northern_ireland``), ``lgd_code`` (districts only), ``incidents``, ``is_total`` (the Northern
        Ireland row). Filter to ``level == "district"`` before summing.

    Raises:
        PSNIDataNotFoundError: No such edition, or the site cannot be read.
        PSNIValidationError: The workbook layout is not the one verified.
    """
    return _district_table(_TABLE_ROLLING, period, force_refresh)


def get_financial_year_to_date(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """ASB incidents in the financial year to date and the same months a year earlier, by policing district.

    Columns as :func:`get_rolling_year` with ``period_type`` ``financial_year_to_date``. The March
    edition has no such table (its 12 months already are the financial year).

    The periods are read from the table's own column headers ("Apr'25-Nov'25" and "Apr'26-Nov'26" in the
    November 2026 edition). In that edition the Northern Ireland values (28,020 and 29,170) match the
    :func:`get_monthly_total` sums for April to October (28,020 and 29,149), not for April to November
    (30,977 and 32,216), so the table and the monthly series disagree about its last month. The rolling
    12-month totals do reconcile to the monthly series; check which months the year-to-date table covers
    before comparing it with monthly figures.

    Raises:
        PSNIDataNotFoundError: No such edition, the site cannot be read, or the edition has no such table.
        PSNIValidationError: The workbook layout is not the one verified.
    """
    return _district_table(_TABLE_FYTD, period, force_refresh)


def _check_end(last: dt.date, end: dt.date, where: str) -> None:
    if (last.year, last.month) != (end.year, end.month):
        raise PSNIValidationError(f"{where} ends {last:%B %Y}, not the edition end {end:%B %Y}")


def get_monthly_total(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Monthly Northern Ireland ASB incidents, with the Covid-19 coded incidents shown separately.

    The series starts April 2021 in the November 2026 edition and April 2020 in the March 2026
    edition; the Covid-19 code column is 0 in 2026. The published total is checked to equal the Covid-coded
    plus the other incidents.

    Returns:
        One row per month: ``period_start`` (first of the month), ``period_end``, ``period_type``
        (``month``), ``year_start``, ``year_ending``, ``district`` (``Northern Ireland``),
        ``incidents``, ``covid_coded_incidents``, ``incidents_excluding_covid``, ``is_total``.

    Raises:
        PSNIDataNotFoundError: No such edition, or the site cannot be read.
        PSNIValidationError: The workbook layout is not the one verified, or the parts do not add up.
    """
    workbook, end = _open(period, force_refresh)
    title, sheet = _table(workbook, _TABLE_MONTHLY, end)
    header = next((i for i in range(len(sheet)) if clean_label(sheet.iat[i, 0]) == "Month"), None)
    if header is None:
        raise PSNIValidationError(f"Could not find the 'Month' header row in {title}")
    labels = {col: clean_label(sheet.iat[header, col]).lower() for col in range(1, sheet.shape[1])}
    names = {}
    for col, label in labels.items():
        if "covid" in label:
            names["incidents_excluding_covid" if "excluding" in label else "covid_coded_incidents"] = col
        elif label:
            names["incidents"] = col
    if len(names) != 3:
        raise PSNIValidationError(f"Expected total, Covid-19 coded and excluding columns in {title}")
    starts: list[dt.date] = []
    records = []
    for index in range(header + 1, len(sheet)):
        cell = sheet.iat[index, 0]
        if pd.isna(cell):
            break
        try:
            month = dt.date.fromisoformat(pd.Timestamp(cell).date().isoformat())
        except (ValueError, TypeError, AttributeError) as e:
            raise PSNIValidationError(f"Unrecognised month {cell!r} in {title} row {index + 1}") from e
        row = {name: _count(sheet.iat[index, col], f"{title} row {index + 1}") for name, col in names.items()}
        if (
            not any(pd.isna(v) for v in row.values())
            and row["covid_coded_incidents"] + row["incidents_excluding_covid"] != row["incidents"]
        ):
            raise PSNIValidationError(f"{month:%B %Y} of {title} does not sum to its total")
        starts.append(month)
        records.append(row)
    if not records:
        raise PSNIValidationError(f"No months in {title}")
    _check_end(starts[-1], end, title)
    df = pd.DataFrame(records)
    ends = [_month_end(s.year, s.month) for s in starts]
    df.insert(0, "district", _NI)
    df["is_total"] = True
    return _stamp(df, starts, ends, ["month"] * len(df))


def get_monthly_by_district(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Monthly ASB incidents by policing district for the edition's latest 24 months.

    Tidied from the workbook's pivot table (a month by district grid with calendar year and month
    header rows). Districts plus ``No district assigned`` sum to the Northern Ireland row each month.

    Returns:
        One row per month and area: ``period_start``, ``period_end``, ``period_type`` (``month``),
        ``year_start``, ``year_ending``, ``district``, ``level``, ``lgd_code``, ``incidents``, ``is_total``.

    Raises:
        PSNIDataNotFoundError: No such edition, or the site cannot be read.
        PSNIValidationError: The workbook layout is not the one verified, or the districts do not sum.
    """
    workbook, end = _open(period, force_refresh)
    title, sheet = _table(workbook, _TABLE_PIVOT, end)
    header = next((i for i in range(1, len(sheet)) if clean_label(sheet.iat[i, 0]) == "Policing_District"), None)
    if header is None:
        raise PSNIValidationError(f"Could not find the 'Policing_District' header row in {title}")
    year: int | None = None
    months: dict[int, dt.date] = {}
    for col in range(1, sheet.shape[1]):
        month_label = clean_label(sheet.iat[header, col])
        if not month_label:
            continue
        cell = sheet.iat[header - 1, col]
        if pd.notna(cell):
            year = int(cell)
        if year is None:
            raise PSNIValidationError(f"No calendar year above the first month of {title}")
        months[col] = dt.date(year, month_number(month_label), 1)
    ordered = list(months.values())
    if not ordered or any(_months_between(a, b) != 2 for a, b in zip(ordered, ordered[1:], strict=False)):
        raise PSNIValidationError(f"Months of {title} are not consecutive")
    _check_end(ordered[-1], end, title)
    areas = _areas(sheet, header, list(months), title)
    _check_sums(areas, title)
    frames, starts = [], []
    for col, month in months.items():
        records = _area_records(areas, col)
        frames.append(pd.DataFrame(records))
        starts += [month] * len(records)
    ends = [_month_end(s.year, s.month) for s in starts]
    return _stamp(pd.concat(frames, ignore_index=True), starts, ends, ["month"] * len(starts))


def get_annual(geography: str = "lgd", force_refresh: bool = False) -> pd.DataFrame:
    """Annual financial-year ASB incidents by area, read from the NISRA PxStat ``ASB*`` matrices.

    Financial years run April to March (``period_type`` ``financial_year``), 2008/09 to 2025/26. This is
    a different period definition from the workbook's rolling 12 months and is never combined with it;
    the March edition's 12 months to March does coincide with the financial year. The PSNI figures
    before 1 April 2011 exclude "Hoax Calls to Emergency Services". Area boundaries are the 2014
    boundaries; every matrix carries a Northern Ireland row (``is_total``).

    Args:
        geography: ``lgd``, ``dea``, ``assembly_area``, ``health_trust``, ``urban_rural`` or ``ward``.
        force_refresh: Bypass the on-disk PxStat cache.

    Returns:
        Columns ``period_start``, ``period_end``, ``period_type``, ``year_start``, ``year_ending``,
        ``geography_level``, ``cube``, ``geography_code``, ``geography``, ``lgd_code`` (``lgd`` level
        only; the published code), ``is_total``, ``period`` (``2025/26``), ``incidents``.

    Raises:
        ValueError: Unknown ``geography``.
        PSNIDataNotFoundError: The matrix lacks an expected column.
        PSNIValidationError: The matrix holds a statistic or period label this module does not know.
    """
    if geography not in GEOGRAPHIES:
        raise ValueError(f"geography must be one of {sorted(GEOGRAPHIES)}, got {geography!r}")
    spec = GEOGRAPHIES[geography]
    raw = read_dataset(spec.cube, force_refresh=force_refresh)
    missing = [c for c in (_PX_PERIOD, _PX_STATISTIC, _PX_VALUE, spec.code_column, spec.label_column) if c not in raw]
    if missing:
        raise PSNIDataNotFoundError(f"PxStat {spec.cube} lacks column(s) {missing}; it has {list(raw.columns)}")
    unknown = sorted(set(raw[_PX_STATISTIC]) - {_PX_STATISTIC_CODE})
    if unknown:
        raise PSNIValidationError(
            f"PxStat {spec.cube} has statistic code(s) {unknown}, expected {_PX_STATISTIC_CODE!r}"
        )
    try:
        parsed = [parse_financial_year(p) for p in raw[_PX_PERIOD]]
    except ValueError as e:
        raise PSNIValidationError(f"PxStat {spec.cube} has a period label that is not a financial year: {e}") from e
    code = raw[spec.code_column].astype(str)
    df = pd.DataFrame(
        {
            "geography_level": geography,
            "cube": spec.cube,
            "geography_code": code,
            "geography": raw[spec.label_column].astype(str).str.replace(r"\s+", " ", regex=True).str.strip(),
            "lgd_code": code.where((code != NI_CODE) & (geography == "lgd")),
            "is_total": code == NI_CODE,
            "period": [label for label, _ in parsed],
            "incidents": pd.to_numeric(raw[_PX_VALUE], errors="coerce"),
        }
    ).reset_index(drop=True)
    starts = [dt.date(year, 4, 1) for _, year in parsed]
    ends = [dt.date(year + 1, 3, 31) for _, year in parsed]
    return _stamp(df, starts, ends, ["financial_year"] * len(df))


def get_all_data(period: str | dt.date | None = None, force_refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Every workbook table this module reads for one edition, keyed by loader name.

    ``financial_year_to_date`` is left out of an edition that does not publish it. The PxStat annual
    series is a separate source and is fetched with :func:`get_annual`.
    """
    data = {
        "rolling_year": get_rolling_year(period, force_refresh),
        "monthly_total": get_monthly_total(period, force_refresh),
        "monthly_by_district": get_monthly_by_district(period, force_refresh),
    }
    try:
        data["financial_year_to_date"] = get_financial_year_to_date(period, force_refresh)
    except _TableAbsent:
        logger.debug("%s edition %s has no financial-year-to-date table", _SERIES, period)
    return data


def validate_data(df: pd.DataFrame) -> bool:
    """Check a frame from this module: period columns present and ordered, counts non-negative.

    Raises:
        PSNIValidationError: If the frame is empty, lacks the period columns, has a period ending before
            it starts or a negative count.
    """
    missing = {"period_start", "period_end", "period_type", "is_total", "incidents"} - set(df.columns)
    if df.empty or missing:
        raise PSNIValidationError(f"Empty frame or missing columns: {sorted(missing)}")
    if (df.period_end < df.period_start).any():
        raise PSNIValidationError("period_end precedes period_start")
    if (df.incidents < 0).any():
        raise PSNIValidationError("Negative values in incidents")
    return True
