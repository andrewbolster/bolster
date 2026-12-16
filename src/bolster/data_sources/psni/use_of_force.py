"""PSNI police use of force statistics (accompanying workbooks to the PSNI use of force reports).

The PSNI Statistics Branch publishes a report and an accompanying workbook (``.xlsx`` and
``.ods``) on its official statistics page. The newest edition covers a **rolling year from
1 October to 30 September** (``1 October 2025 - 30 September 2026``); editions up to the one
for ``1 April 2024 - 31 March 2025`` cover **April to March financial years**. The two period
definitions are never combined: every row carries ``period_start``, ``period_end`` and
``period_type`` and each loader reads exactly one edition.

Tables read (found by their published title, never by sheet name or table number):

* ``get_summary``: use of force by type of force, for the edition's period and the same period a
  year earlier (workbook Table 1).
* ``get_by_district``: by policing district (Table 2; district names mapped to ``lgd_code``).
* ``get_by_location``, ``get_by_incident_type``, ``get_by_officer_duty_type``: Tables 5, 6 and 7.
* ``get_subject_gender_and_age``: gender by age group (Figure 13).
* ``get_subject_profile``: share of each type of force by gender, age group or ethnicity
  (Tables 8, 9 and 10), with the published number of records behind each row.

Not read: the reason and impact-factor tables (3 and 4: officers may give several answers, so
columns are not shares of a whole), Table 1a (sub-categories of police dog and CED), the
long-term financial-year trend figures (a different period definition from the rolling year), the
percentage-change column and the rate and percentage-of-total rows (derived from the counts, and
the rate denominators are not in the workbook).

What the figures count (publisher's notes in the workbook and its *Use of Force User Guide*):

* Counts are **uses of force recorded by officers**, not people, incidents or arrests. An officer
  may use force on more than one person in one occasion; more than one officer may report force on
  one person; one person may appear in several reports.
* Types of force are not mutually exclusive; ``is_total`` rows and columns are sums of other rows
  or columns, so summing a column that includes them double counts. "CED drawn" includes aimed,
  arced and red-dot; "CED fired" includes drive stun. Unarmed physical tactics (blocks, strikes,
  take downs, pressure points, physical restraint and others) are counted by tactic.
* Location is the primary location recorded; the system does not allow several for one incident.
* Gender, age and ethnicity of the person are **as perceived by the reporting officer** and are not
  self-reported. They are counts of recorded uses of force on a person, not counts of people.
  Shares are rounded by the publisher to whole percent and may not sum to 100%.
* Published ``<1%`` shares are a bound, not a value, and are ``NaN`` here; withheld or blank cells
  are ``NaN``, never zero.
* This module is descriptive: the workbook makes no statement about the reasons for, or the
  appropriateness of, any use of force and neither does this module.

Data Source:
    **Publisher**: PSNI Statistics Branch, Lisnasharragh (statistics@psni.police.uk).
    The workbook URL changes with every edition and the file names are irregular, so the
    publication page is scraped and the period is read from each file name (and checked
    against the table titles inside the workbook).
    The ``gov.uk`` statistics release page is a stub that links to the PSNI page. Not in PxStat.

    The site is behind Cloudflare. The shared ``bolster.utils.web.session`` is used, as in the
    other PSNI modules; a block surfaces as :class:`PSNIDataNotFoundError`.

Update Frequency: Annual (first published December 2026 for the rolling year to September 2026)

Geographic Coverage: Northern Ireland; the 11 policing districts (aligned to Local Government
    Districts) for ``get_by_district``.

Reference Period: Read cleanly for ``1 October 2025 - 30 September 2026``,
    ``1 April 2024 - 31 March 2025``, ``1 April 2022 - 31 March 2023`` and ``1 April 2021 - 31
    March 2022``. The editions for 2023/24 and 2017/18 to 2020/21 do not carry the same table
    titles and raise :class:`PSNIValidationError`; they are not read.

Example:
    >>> from bolster.data_sources.psni import use_of_force
    >>> df = use_of_force.get_summary()  # doctest: +SKIP
    >>> df[df.is_total & (df.force_type == "Total")][["period_start", "period_end", "uses"]]  # doctest: +SKIP
"""

import calendar
import datetime as dt
import logging
import re
from collections.abc import Callable, Sequence
from typing import Literal, NamedTuple, cast
from urllib.parse import unquote

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.excel import ExcelFile, body_rows, header_row, parse_count, parse_sheet
from bolster.utils.geography import lgd_code
from bolster.utils.text import clean_label, month_number
from bolster.utils.web import fetch_soup, make_absolute_url

from ._base import PSNIDataNotFoundError, PSNIValidationError, download_file

logger = logging.getLogger(__name__)

_PAGE_URL = (
    "https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/statistics-police-use-force"
)
_SERIES = "psni_police_recorded_use_of_force"
_CACHE_TTL_HOURS = 24 * 7

_FORMAT_RANK = {".xlsx": 0, ".ods": 1}
_PERIOD_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*(?:-|–|and|to)\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})")
_SHEET_TITLE_RE = re.compile(r"^(?:Table|Figure)\s+\d+[a-z]?\s*:")
_TITLE_PREFIX_RE = re.compile(r"^(?:Table|Figure)\s+\d+[a-z]?\s*:\s*")
_TITLE_NOTES_RE = re.compile(r"\s*\(\d+(?:\s*,\s*\d+)*\)\s*$")
_TITLE_PERIOD_RE = re.compile(
    r"(?:\s+between)?,?\s+\d{1,2}\s+[A-Za-z]+\s+\d{4}\s*(?:-|–|and|to)\s*\d{1,2}\s+[A-Za-z]+\s+\d{4}.*$"
)
_FOOTNOTE_RE = re.compile(r"\s*\(\d+(?:\s*,\s*\d+)*\)\s*$")
_NUMBER_RE = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
_COLUMN_PERIOD_RE = re.compile(r"^([A-Za-z]{3,9})\s*(\d{2})\s*-\s*([A-Za-z]{3,9})\s*(\d{2})$")
_SUPPRESSED = frozenset({"-", "*", "[x]", ".", "..", "<1%"})

_TABLE_SUMMARY = "police use of force"
_TABLE_DISTRICT = "use of force by policing district"
_TABLE_LOCATION = "use of force by location"
_TABLE_INCIDENT = "use of force by type of incident"
_TABLE_DUTY = "use of force by officer duty type"
_TABLE_GENDER_AGE = "gender and age of those individuals on whom force was used"
_TABLE_PROFILES = {
    "gender": "gender of those individuals on whom force was used by type of force",
    "age_group": "age of those individuals on whom force was used by type of force",
    "ethnicity": "ethnicity of those individuals on whom force was used",
}

Dimension = Literal["gender", "age_group", "ethnicity"]
_DIMENSIONS: tuple[Dimension, ...] = ("gender", "age_group", "ethnicity")


class _Edition(NamedTuple):
    start: dt.date
    end: dt.date
    url: str
    suffix: str


def _period_from_text(text: str) -> tuple[dt.date, dt.date] | None:
    """The first ``D Month YYYY - D Month YYYY`` period in ``text``, or None."""
    for match in _PERIOD_RE.finditer(text):
        d1, m1, y1, d2, m2, y2 = match.groups()
        try:
            return dt.date(int(y1), month_number(m1), int(d1)), dt.date(int(y2), month_number(m2), int(d2))
        except ValueError:
            continue
    return None


def _period_type(start: dt.date, end: dt.date) -> str:
    if (start.month, end.month) == (4, 3):
        return "financial_year"
    return f"rolling_{start:%b}_{end:%b}".lower()


def _discover(force_refresh: bool = False) -> list[_Edition]:
    """Every workbook linked from the publication page, newest first (``.xlsx`` preferred to ``.ods``)."""
    try:
        soup = fetch_soup(_PAGE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise PSNIDataNotFoundError(f"Could not fetch the publication page: {e}") from e

    best: dict[tuple[dt.date, dt.date], _Edition] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(cast("Tag", anchor)["href"])
        suffix = next((s for s in _FORMAT_RANK if href.lower().endswith(s)), None)
        period = _period_from_text(unquote(href.rsplit("/", 1)[-1])) if suffix else None
        if suffix is None or period is None:
            continue
        edition = _Edition(*period, make_absolute_url(href, _PAGE_URL), suffix)
        current = best.get(period)
        if current is None or _FORMAT_RANK[suffix] < _FORMAT_RANK[current.suffix]:
            best[period] = edition

    if not best:
        raise PSNIDataNotFoundError("No workbook links found on the publication page")
    return sorted(best.values(), key=lambda e: e.end, reverse=True)


def list_editions(force_refresh: bool = False) -> pd.DataFrame:
    """The editions published on the PSNI page, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Columns ``period_start``, ``period_end``, ``period_type``, ``format`` and ``url``.

    Raises:
        PSNIDataNotFoundError: If the page cannot be fetched or lists no workbook.
    """
    editions = _discover(force_refresh)
    return pd.DataFrame(
        {
            "period_start": pd.to_datetime([e.start for e in editions]),
            "period_end": pd.to_datetime([e.end for e in editions]),
            "period_type": [_period_type(e.start, e.end) for e in editions],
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


def _normalise_title(title: str) -> str:
    text = _TITLE_PREFIX_RE.sub("", clean_label(title))
    text = _TITLE_NOTES_RE.sub("", text)
    return _TITLE_PERIOD_RE.sub("", text).strip().lower()


def _find_table(workbook: pd.ExcelFile, wanted: str) -> tuple[str, pd.DataFrame]:
    """``(published title, raw sheet)`` of the one sheet whose normalised title is ``wanted``."""
    found: list[tuple[str, pd.DataFrame]] = []
    for sheet in workbook.sheet_names:
        raw = parse_sheet(workbook, str(sheet), header=None)
        for index in range(min(10, len(raw))):
            text = clean_label(raw.iat[index, 0])
            if _SHEET_TITLE_RE.match(text):
                if _normalise_title(text) == wanted:
                    found.append((text, raw))
                break
    if len(found) != 1:
        raise PSNIValidationError(f"Expected one table titled {wanted!r}, found {len(found)}")
    return found[0]


def _open(period: str | dt.date | None, force_refresh: bool) -> tuple[pd.ExcelFile, dt.date, dt.date]:
    edition = _select(_discover(force_refresh), period)
    path = download_file(edition.url, cache_ttl_hours=_CACHE_TTL_HOURS, force_refresh=force_refresh)
    workbook = ExcelFile(path)
    logger.debug("Reading %s edition ending %s", _SERIES, edition.end)
    title, _ = _find_table(workbook, _TABLE_SUMMARY)
    if _period_from_text(title) != (edition.start, edition.end):
        raise PSNIValidationError(f"Workbook period {_period_from_text(title)} differs from the file name period")
    return workbook, edition.start, edition.end


def _label(value: object) -> str:
    return _FOOTNOTE_RE.sub("", clean_label(value)).strip()


def _count(value: object, where: str) -> float:
    """A published number: footnote markers dropped, text digits read, withheld markers NaN."""
    if isinstance(value, str):
        text = _FOOTNOTE_RE.sub("", value.strip().replace("\xa0", " ")).strip()
        value = float(text.replace(",", "")) if _NUMBER_RE.match(text) else text
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=PSNIValidationError)


def _is_total(label: str) -> bool:
    return label.lower().endswith("total")


def _stamp(df: pd.DataFrame, starts: Sequence[dt.date], ends: Sequence[dt.date]) -> pd.DataFrame:
    """Lead the frame with the period columns (one start and end per row)."""
    head = pd.DataFrame(
        {
            "period_start": pd.to_datetime(list(starts)),
            "period_end": pd.to_datetime(list(ends)),
            "period_type": [_period_type(s, e) for s, e in zip(starts, ends, strict=True)],
            "year_start": [s.year for s in starts],
            "year_ending": [e.year for e in ends],
        },
        index=df.index,
    )
    return pd.concat([head, df], axis=1)


def _matrix(
    sheet: pd.DataFrame, where: str, keep: Callable[[str], bool] = lambda _: True
) -> tuple[dict[int, str], list[tuple[str, dict[int, float]]]]:
    """Header labels by column and ``(force type, {column: count})`` rows, up to and including ``Total``."""
    header, columns = header_row(sheet, "Use of Force", where, error_cls=PSNIValidationError)
    columns = {col: name for col, label in columns.items() if keep(name := _label(label))}
    rows = []
    for index, raw_label in body_rows(sheet, header):
        label = _label(raw_label)
        rows.append((label, {col: _count(sheet.iat[index, col], f"{where} row {index + 1}") for col in columns}))
        if label.lower() == "total":
            return columns, rows
    raise PSNIValidationError(f"No Total row in {where}")


def _check_row_sums(columns: dict[int, str], rows: list[tuple[str, dict[int, float]]], where: str) -> None:
    total_col = next((c for c, name in columns.items() if name.lower() == "total"), None)
    parts = [c for c in columns if c != total_col]
    for label, values in rows:
        if total_col is None or any(pd.isna(values[c]) for c in [*parts, total_col]):
            continue
        if sum(values[c] for c in parts) != values[total_col]:
            raise PSNIValidationError(f"Row {label!r} of {where} does not sum to its total")


def _count_matrix(
    wanted: str, category: str, period: str | dt.date | None, force_refresh: bool, *, districts: bool = False
) -> pd.DataFrame:
    workbook, start, end = _open(period, force_refresh)
    title, sheet = _find_table(workbook, wanted)
    columns, rows = _matrix(sheet, title)
    _check_row_sums(columns, rows, title)
    records = []
    for force_type, values in rows:
        for col, name in columns.items():
            total_col = name.lower() == "total"
            records.append(
                {
                    "force_type": force_type,
                    category: "Northern Ireland" if districts and total_col else name,
                    "uses": values[col],
                    "is_total": _is_total(force_type) or total_col,
                }
            )
    df = pd.DataFrame(records)
    if districts:
        df["lgd_code"] = [None if d == "Northern Ireland" else lgd_code(d) for d in df[category]]
    return _stamp(df, [start] * len(df), [end] * len(df))


def get_summary(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Recorded uses of force by type of force, for the edition's period and the same period a year earlier.

    Both periods come from one workbook and use the same period definition (the
    column headers name them); ``period_start``/``period_end`` are per row. The publisher's
    ``Total`` row is carried as published, not recomputed (in the April 2023 - March 2024
    column the types of force sum to one more than it).

    Args:
        period: End date of the edition (``"2026-09-30"``); latest when None.
        force_refresh: Bypass the caches.

    Returns:
        Columns ``period_start``, ``period_end``, ``period_type``, ``year_start``, ``year_ending``,
        ``force_type``, ``uses``, ``is_total``.

    Raises:
        PSNIDataNotFoundError: No such edition, or the site cannot be read.
        PSNIValidationError: The workbook layout is not the one verified.
    """
    workbook, _, _ = _open(period, force_refresh)
    title, sheet = _find_table(workbook, _TABLE_SUMMARY)
    columns, rows = _matrix(sheet, title, lambda name: bool(_COLUMN_PERIOD_RE.match(name)))
    periods = {}
    for col, name in columns.items():
        m1, y1, m2, y2 = cast("re.Match[str]", _COLUMN_PERIOD_RE.match(name)).groups()
        end_year, end_month = 2000 + int(y2), month_number(m2)
        periods[col] = (
            dt.date(2000 + int(y1), month_number(m1), 1),
            dt.date(end_year, end_month, calendar.monthrange(end_year, end_month)[1]),
        )
    if not periods:
        raise PSNIValidationError(f"No period columns in {title}")
    records = []
    for col, (start, end) in periods.items():
        for force_type, values in rows:
            records.append(
                {
                    "period_start": start,
                    "period_end": end,
                    "force_type": force_type,
                    "uses": values[col],
                    "is_total": _is_total(force_type),
                }
            )
    df = pd.DataFrame(records)
    starts, ends = list(df.pop("period_start")), list(df.pop("period_end"))
    return _stamp(df, starts, ends)


def get_by_district(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Recorded uses of force by type of force and policing district.

    The 11 policing districts match the Local Government Districts (``lgd_code``); the
    ``Northern Ireland`` rows are totals (``is_total``, no ``lgd_code``). The workbook's own
    per-1,000 rates and percentage rows are not carried.

    Returns:
        Columns ``period_*``, ``year_*``, ``force_type``, ``district``, ``uses``, ``is_total``, ``lgd_code``.
    """
    return _count_matrix(_TABLE_DISTRICT, "district", period, force_refresh, districts=True)


def get_by_location(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Recorded uses of force by type of force and primary location (one location per incident)."""
    return _count_matrix(_TABLE_LOCATION, "location", period, force_refresh)


def get_by_incident_type(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Recorded uses of force by type of force and type of incident."""
    return _count_matrix(_TABLE_INCIDENT, "incident_type", period, force_refresh)


def get_by_officer_duty_type(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Recorded uses of force by type of force and the reporting officer's duty type."""
    return _count_matrix(_TABLE_DUTY, "duty_type", period, force_refresh)


def _blank_lead_header(sheet: pd.DataFrame, where: str) -> int:
    for index in range(len(sheet)):
        if not clean_label(sheet.iat[index, 0]) and sum(bool(clean_label(v)) for v in sheet.iloc[index, 1:]) >= 3:
            return index
    raise PSNIValidationError(f"No header row in {where}")


def get_subject_gender_and_age(period: str | dt.date | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Records of force used on a person, by gender and age group, both as perceived by the reporting officer.

    Counts are records, not people: one person can have several records and one report can
    cover one person once per type of force.

    Returns:
        Columns ``period_*``, ``year_*``, ``gender``, ``age_group``, ``subject_records``, ``is_total``.
    """
    workbook, start, end = _open(period, force_refresh)
    title, sheet = _find_table(workbook, _TABLE_GENDER_AGE)
    header = _blank_lead_header(sheet, title)
    ages = {
        col: _label(sheet.iat[header, col]) for col in range(1, sheet.shape[1]) if clean_label(sheet.iat[header, col])
    }
    rows = []
    for index, raw_label in body_rows(sheet, header):
        label = _label(raw_label)
        rows.append((label, {col: _count(sheet.iat[index, col], f"{title} row {index + 1}") for col in ages}))
        if label.lower() == "total":
            break
    else:
        raise PSNIValidationError(f"No Total row in {title}")
    _check_row_sums(ages, rows, title)
    df = pd.DataFrame(
        [
            {
                "gender": gender,
                "age_group": name,
                "subject_records": values[col],
                "is_total": gender.lower() == "total" or name.lower() == "total",
            }
            for gender, values in rows
            for col, name in ages.items()
        ]
    )
    return _stamp(df, [start] * len(df), [end] * len(df))


def get_subject_profile(
    dimension: Dimension = "gender", period: str | dt.date | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Share of each type of force by the person's gender, age group or ethnicity, as perceived by the officer.

    Shares are fractions (0.93 is 93%) as published, rounded to whole percent; a published
    ``<1%`` is ``NaN``. ``total_records`` is the published number of records behind each row.
    The ``Total`` row is all types of force; the workbook's ``Total`` column (always 100%) is not carried.

    Args:
        dimension: ``"gender"``, ``"age_group"`` or ``"ethnicity"``.
        period: End date of the edition (``"2026-09-30"``); latest when None.
        force_refresh: Bypass the caches.

    Returns:
        Columns ``period_*``, ``year_*``, ``force_type``, ``<dimension>``, ``share``, ``total_records``, ``is_total``.

    Raises:
        ValueError: Unknown ``dimension``.
    """
    if dimension not in _TABLE_PROFILES:
        raise ValueError(f"dimension must be one of {sorted(_TABLE_PROFILES)}, got {dimension!r}")
    workbook, start, end = _open(period, force_refresh)
    title, sheet = _find_table(workbook, _TABLE_PROFILES[dimension])
    columns, rows = _matrix(sheet, title)
    names = {name.lower(): col for col, name in columns.items()}
    if "total number" not in names or "total" not in names:
        raise PSNIValidationError(f"Missing Total columns in {title}")
    categories = {c: n for c, n in columns.items() if n.lower() not in {"total", "total number"}}
    df = pd.DataFrame(
        [
            {
                "force_type": force_type,
                dimension: name,
                "share": values[col],
                "total_records": values[names["total number"]],
                "is_total": force_type.lower() == "total",
            }
            for force_type, values in rows
            for col, name in categories.items()
        ]
    )
    return _stamp(df, [start] * len(df), [end] * len(df))


def get_all_data(period: str | dt.date | None = None, force_refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Every table this module reads for one edition, keyed by loader name."""
    return {
        "summary": get_summary(period, force_refresh),
        "district": get_by_district(period, force_refresh),
        "location": get_by_location(period, force_refresh),
        "incident_type": get_by_incident_type(period, force_refresh),
        "officer_duty_type": get_by_officer_duty_type(period, force_refresh),
        "gender_and_age": get_subject_gender_and_age(period, force_refresh),
        **{f"profile_{d}": get_subject_profile(d, period, force_refresh) for d in _DIMENSIONS},
    }


def validate_data(df: pd.DataFrame) -> bool:
    """Check a frame from this module: period columns present and ordered, counts and shares in range.

    Raises:
        PSNIValidationError: If the frame is empty, lacks the period columns, has a period ending
            before it starts, a negative count or a share outside 0-1.
    """
    missing = {"period_start", "period_end", "period_type", "is_total"} - set(df.columns)
    if df.empty or missing:
        raise PSNIValidationError(f"Empty frame or missing columns: {sorted(missing)}")
    if (df.period_end < df.period_start).any():
        raise PSNIValidationError("period_end precedes period_start")
    for col in ("uses", "subject_records", "total_records"):
        if col in df and (df[col] < 0).any():
            raise PSNIValidationError(f"Negative values in {col}")
    if "share" in df and ((df.share < 0) | (df.share > 1)).any():
        raise PSNIValidationError("share outside 0-1")
    return True
