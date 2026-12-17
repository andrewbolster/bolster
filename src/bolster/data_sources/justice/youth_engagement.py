"""Youth Engagement statistics for Northern Ireland (Department of Justice).

The Department of Justice (DoJ) publishes an annual bulletin on cases relating to young people aged 10 to 17 who come
into formal contact with the criminal justice system, and on the Youth Engagement process that some of those cases are
referred into. The bulletin is an OpenDocument workbook of thirteen numbered tables; this module reads the tables that
parse as one coherent set:

- Table 1: cases by outcome of the referral decision, with the five most recent financial years.
- Tables 2 and 3: the latest year's cases by gender and by age at the date of offence.
- Table 4: the reasons cases were assessed for other outcomes (latest year).
- Tables 5 to 8: outcomes of Youth Engagement clinics, by year, gender and age, and the reasons a case was removed after
  its clinic.
- Table 9: days taken by each stage of the process (median, 80th percentile, minimum, maximum).
- Tables 10 and 11: legal representation at clinics, and victim involvement in cases that ended in a restorative caution.
- Tables 12 and 13: the Youth Justice Agency (YJA) clinic satisfaction survey (young person and parent/carer).

Tables are found by their published worksheet titles, never by sheet number or name. Each call reads one edition (the
latest listed unless ``year`` names another listed edition) and raises
:class:`YouthEngagementNotFoundError` when the requested edition is not listed; a different edition is never returned
instead.

What the publisher counts (from the workbook's own notes):

* **Cases, not people.** Tables 1 to 9 count cases where the date of charge, or date the accused was informed, falls in
  the financial year (1 April to 31 March) and the case was prosecuted by the Public Prosecution Service (PPS) on behalf
  of the PSNI, Harbour Police, Airport Constabulary or the National Crime Agency. A young person can have more than one
  case: the bulletin's infographic gives 1,730 young people in 2,714 cases for 2025/26. All tables relate to people
  under 18 at the time of the offence.
* **Principal offence.** Where several offences are charged on the same occasion only the principal offence, generally
  the most serious in terms of potential penalties and set when the file is submitted to the PPS, is counted.
* **What is not included.** Cases dealt with by an informal out of court community resolution (a Community Resolution
  Notice, available for ten year olds and over since 30 June 2016) are excluded, so the cases are not all police
  contact with young people.
* **Referral decision categories.** Cases are ``Referred for Youth Engagement`` (these go to a clinic, and are what
  Tables 5 to 9 describe), ``Other Outcomes`` (assessed as not suited to Youth Engagement; Table 4 gives the reasons:
  prosecution or no further action) or ``Awaiting PPS decision``. ``Other Outcomes`` is an outcome category, not a
  conviction or a finding. The 2024/25 edition called the first two ``Suitable for Youth Engagement`` and ``Not suitable
  for Youth Engagement``; both editions publish identical counts for the years they share (2020/21 is the only year
  only the older edition carries), so the labels are mapped to the newer names.
* **The latest year is incomplete.** Cases awaiting a PPS decision have no outcome yet; they were 195 of 2,714 cases in
  2025/26 (7.2%) against 113 of 2,712 (4.2%) in 2024/25, so shares of the latest year's outcomes are not final and
  are not like for like with earlier years.
* **Clinic year basis.** Tables 10 to 13 are based on clinics that took place within the year rather than on cases
  charged within it, and Tables 10 and 11 are supplied by the PSNI; their totals do not reconcile to Tables 1 to 9
  (for instance Table 10's three categories total 618 cases in 2025/26 and Table 11 covers restorative cautions
  only), so they are never combined with the case tables here.
* **Gender and age.** Gender is self-reported; ``Male`` includes a small number of cases where gender was unknown or the
  person identified as transgender (separate listing would risk disclosure). Age includes a small number of unknown
  ages. The age groups are 10 to 13, 14, 15, 16 and 17.
* **Accuracy.** The statistics are Official Statistics that are not accredited (``Accredited Official Statistics Data:
  No``). They come from the Causeway Data Sharing Mechanism and Criminal Records Viewer, matched to YJA clinic dates and
  outcomes, and the DoJ cautions against comparisons with previous years. The 2024/25 edition's Table 1b shows the
  2020/21 percentages as a copy of the 2021/22 ones; only counts are read here, and each table's counts are checked
  against its own published totals.
* Counts are cases as published and small numbers are not rounded. A cell the publisher marks as withheld or not
  applicable (``-``, ``*``, ``[z]``, ``z``) is ``NaN``, never zero. A published zero stays zero.

The bulletin is Northern Ireland only (no district or area breakdown), so there is no ``lgd_code``.

Data Source:
    **Series page**: https://www.justice-ni.gov.uk/topics/statistics-and-research/youth-justice-statistics

    The publication pages are scraped from that page, and the workbook link from each publication page; no URL is built
    from a pattern. Not in the NISRA PxStat API. Editions verified to parse: 2024/25 and 2025/26.

Update Frequency: Annual (December)

Geographic Coverage: Northern Ireland

Reference Period: Financial years (April to March); five years in the latest edition's trend tables.

Example:
    >>> from bolster.data_sources.justice import youth_engagement
    >>> df = youth_engagement.get_referral_outcomes()  # doctest: +SKIP
    >>> df[df.is_total][["financial_year", "cases"]].tail(1)  # doctest: +SKIP
      financial_year   cases
    19        2025/26  2714.0
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urljoin

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.excel import ExcelFile, parse_count, parse_sheet
from bolster.utils.text import clean_label, parse_financial_year
from bolster.utils.web import fetch_soup, scrape_file_links

logger = logging.getLogger(__name__)

_SITE_URL = "https://www.justice-ni.gov.uk"
_PAGE_URL = f"{_SITE_URL}/topics/statistics-and-research/youth-justice-statistics"
_SERIES_HREF_RE = re.compile(r"/publications/youth-engagement-statistics-northern-ireland-(\d{4})-(\d{2})/?$")

_WORKSHEET_RE = re.compile(r"^worksheet\s+\d+:\s*", re.IGNORECASE)
_TABLE_REF_RE = re.compile(r"^tables?\s+\d+[a-d]?(?:\s*(?:,|and)\s*\d+[a-d]?)*\s+[-–]\s+", re.IGNORECASE)
_NOTE_RE = re.compile(r"\s*\[\s*note\s+\d+\s*\]", re.IGNORECASE)
_SEE_TABLE_RE = re.compile(r"\s*\(see table \d+\)", re.IGNORECASE)
_PERIOD_RE = re.compile(r"\s*(\d{4}-\d{2})(?:\s+to\s+(\d{4}-\d{2}))?\s*$")
_YEAR_HEADER_RE = re.compile(r"^\d{4}-\d{2}$")
_AGE_RE = re.compile(r"^(\d+)(?:\s*-\s*(\d+))?$")

_SUPPRESSED = frozenset({"-", "*", "x", "[x]", "[c]", "z", "[z]", ":"})
_TOTAL = "Total"
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("doj_ye_series", timeout=60)

_REFERRED = "Referred for Youth Engagement"
_OTHER = "Other Outcomes"
_AWAITING = "Awaiting PPS decision"
_CATEGORY_LABELS = {
    "referred for youth engagement": _REFERRED,
    "youth engagement referrals": _REFERRED,
    "suitable for youth engagement": _REFERRED,
    "suitable": _REFERRED,
    "other outcomes": _OTHER,
    "not suitable for youth engagement": _OTHER,
    "not suitable": _OTHER,
    "awaiting pps decision": _AWAITING,
    "total": _TOTAL,
}


class YouthEngagementError(Exception):
    """Base exception for Youth Engagement statistics errors."""


class YouthEngagementNotFoundError(YouthEngagementError):
    """Raised when an edition, workbook or table cannot be located."""


class YouthEngagementValidationError(YouthEngagementError):
    """Raised when parsed data fails validation."""


download_file = bind_download_file(_downloader, YouthEngagementNotFoundError, _CACHE_TTL_HOURS)

Sheets = list[tuple[str, pd.DataFrame]]


@dataclass(frozen=True)
class _Edition:
    """The financial year an edition is for."""

    label: str  # "2025/26"
    start: int  # 2025

    @property
    def title_label(self) -> str:
        return self.label.replace("/", "-")


@dataclass(frozen=True)
class _Table:
    """A table: a pattern for its worksheet title and, where a sheet holds several, one for the label above it."""

    pattern: re.Pattern[str]
    what: str
    label: re.Pattern[str] | None = None


@dataclass(frozen=True)
class _Grid:
    """The cells of one table, header row first, with the periods named in its worksheet title."""

    first: str
    last: str
    label: str
    rows: list[list[object]]


def _t(pattern: str, what: str, label: str | None = None) -> _Table:
    return _Table(re.compile(pattern), what, re.compile(label) if label else None)


_REFERRALS = _t(
    r"^youth engagement referrals and cases (?:with other outcomes|for youth engagement)$", "Table 1", r"^table 1a\b"
)
_REFERRALS_GENDER = _t(r"referrals and cases .*by gender", "Table 2", r"^table 2a\b")
_REFERRALS_AGE = _t(r"referrals and outcomes by age group", "Table 3", r"^table 3a\b")
_REASONS = _t(r"^reasons cases assessed", "Table 4")
_CLINIC = _t(r"^outcomes of youth engagement clinics$", "Table 5")
_CLINIC_GENDER = _t(r"^outcomes of youth engagement clinics by gender", "Table 6", r"^table 6a\b")
_CLINIC_AGE = _t(r"^outcomes of youth engagement clinics by age", "Table 7", r"^table 7a\b")
_REMOVAL = _t(r"^reason for removal from process post-clinic$", "Table 8")
_STAGES = _t(r"^length of stages in the youth engagement process", "Table 9", r"^table 9[a-d]\b")
_LEGAL = _t(r"^cases with legal representation at clinics$", "Table 10", r"^table 10a\b")
_VICTIM = _t(r"^number and percentage of cases with victim", "Table 11")
_SURVEYS = {
    "young_person": _t(r"satisfaction survey - young person survey$", "Table 12"),
    "parent_carer": _t(r"satisfaction survey - parent/carer survey$", "Table 13"),
}

# ---------------------------------------------------------------------------
# Discovery and download
# ---------------------------------------------------------------------------


def list_editions(force_refresh: bool = False) -> pd.DataFrame:
    """List the editions linked from the DoJ series page, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        One row per edition with ``financial_year`` (``2025/26``), ``year_start`` and ``url`` (the publication page).

    Raises:
        YouthEngagementNotFoundError: If the series page cannot be fetched or links no edition.
    """
    try:
        soup = fetch_soup(_PAGE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise YouthEngagementNotFoundError(f"Could not fetch the series page: {e}") from e

    editions: dict[int, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _SERIES_HREF_RE.search(href)
        if not match:
            continue
        try:
            label, start = parse_financial_year(f"{match.group(1)}/{match.group(2)}")
        except ValueError:
            continue
        editions.setdefault(start, {"financial_year": label, "year_start": start, "url": urljoin(_PAGE_URL, href)})
    if not editions:
        raise YouthEngagementNotFoundError("The series page links no edition")
    rows = [editions[start] for start in sorted(editions, reverse=True)]
    return pd.DataFrame(rows, columns=["financial_year", "year_start", "url"])


def _select_edition(year: int | None, force_refresh: bool) -> dict:
    editions = list_editions(force_refresh=force_refresh)
    if year is None:
        return editions.iloc[0].to_dict()
    chosen = editions[editions["year_start"] == year]
    if chosen.empty:
        listed = ", ".join(editions["financial_year"])
        raise YouthEngagementNotFoundError(
            f"No Youth Engagement edition for the financial year starting {year}; the series page lists {listed}"
        )
    return chosen.iloc[0].to_dict()


def get_workbook_url(year: int | None = None, force_refresh: bool = False) -> str:
    """URL of the ODS tables workbook of an edition, scraped from its publication page.

    Args:
        year: Start of the edition's financial year (``2025`` for 2025/26). Defaults to the latest edition.
        force_refresh: Bypass the page caches.

    Returns:
        The absolute URL of the ``.ods`` file.

    Raises:
        YouthEngagementNotFoundError: If the edition is not listed or its page links no workbook.
    """
    edition = _select_edition(year, force_refresh)
    try:
        links = scrape_file_links(edition["url"], ".ods", base_url=_SITE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise YouthEngagementNotFoundError(
            f"Could not fetch the {edition['financial_year']} publication page: {e}"
        ) from e
    if not links:
        raise YouthEngagementNotFoundError(f"No ODS workbook linked for the {edition['financial_year']} edition")
    return links[0]["url"]


def _read_sheets(path: Path | str) -> Sheets:
    workbook = ExcelFile(path)
    return [(str(name), parse_sheet(workbook, str(name), header=None)) for name in workbook.sheet_names]


def _load(year: int | None, force_refresh: bool) -> tuple[_Edition, Sheets]:
    edition = _select_edition(year, force_refresh)
    url = get_workbook_url(edition["year_start"], force_refresh=force_refresh)
    path = download_file(url, force_refresh=force_refresh)
    return _Edition(edition["financial_year"], edition["year_start"]), _read_sheets(path)


# ---------------------------------------------------------------------------
# Table location and cell parsing
# ---------------------------------------------------------------------------


def _fail(message: str) -> YouthEngagementValidationError:
    return YouthEngagementValidationError(message)


def _number(value: object, where: str) -> float:
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=YouthEngagementValidationError)


def _text(value: object) -> str:
    """A label without footnote markers, ``(see Table N)`` pointers or the ``.0`` a float age gains."""
    text = _SEE_TABLE_RE.sub("", _NOTE_RE.sub("", clean_label(value))).strip()
    return re.sub(r"^(\d+)\.0$", r"\1", text)


def _category(value: object) -> str:
    text = _text(value)
    return _CATEGORY_LABELS.get(text.lower(), text)


def _title_of(sheet: pd.DataFrame) -> tuple[str, str, str] | None:
    """``(lower-case title, first period, last period)`` of a worksheet, or ``None`` if it is not a table sheet."""
    text = clean_label(sheet.iat[0, 0]) if sheet.size else ""
    if not _WORKSHEET_RE.match(text):
        return None
    text = _NOTE_RE.sub("", _TABLE_REF_RE.sub("", _WORKSHEET_RE.sub("", text))).strip()
    period = _PERIOD_RE.search(text)
    if period is None:
        return text.lower(), "", ""
    return text[: period.start()].strip().lower(), period.group(1), period.group(2) or period.group(1)


def _runs(sheet: pd.DataFrame) -> list[tuple[str, list[int]]]:
    """Blocks of consecutive rows with two or more filled cells, each with the one-cell label row above it."""
    filled = sheet.notna().sum(axis=1)
    runs: list[tuple[str, list[int]]] = []
    for index in range(len(sheet)):
        if filled.iloc[index] < 2:
            continue
        if runs and runs[-1][1][-1] == index - 1:
            runs[-1][1].append(index)
            continue
        label = clean_label(sheet.iat[index - 1, 0]) if index and filled.iloc[index - 1] == 1 else ""
        runs.append((label, [index]))
    return runs


def _grids(sheets: Sheets, table: _Table, edition: _Edition) -> list[_Grid]:
    """Every block of the one worksheet titled ``table`` whose label matches, checked against the edition's year."""
    found = [(sheet, title) for _, sheet in sheets if (title := _title_of(sheet)) and table.pattern.search(title[0])]
    if not found:
        raise YouthEngagementNotFoundError(f"The workbook has no worksheet titled like {table.what}")
    if len(found) > 1:
        raise YouthEngagementNotFoundError(f"The workbook has several worksheets titled like {table.what}")
    sheet, (_, first, last) = found[0]
    if last != edition.title_label:
        raise _fail(f"{table.what} is titled for {last or 'no period'}, not the {edition.label} edition")
    runs = _runs(sheet)
    if table.label is not None:
        runs = [run for run in runs if table.label.search(run[0].lower())]
    if not runs:
        raise YouthEngagementNotFoundError(f"The workbook has no block labelled like {table.what}")
    return [
        _Grid(first, last, label, [[sheet.iat[r, c] for c in range(sheet.shape[1])] for r in rows])
        for label, rows in runs
    ]


def _grid(sheets: Sheets, table: _Table, edition: _Edition) -> _Grid:
    grids = _grids(sheets, table, edition)
    if len(grids) > 1:
        raise _fail(f"{table.what} holds {len(grids)} blocks, expected one")
    return grids[0]


def _body(grid: _Grid) -> list[tuple[str, list[object]]]:
    """Label and values of each data row below the header, skipping rows with no label."""
    return [(_text(row[0]), row[1:]) for row in grid.rows[1:] if _text(row[0])]


def _year_columns(grid: _Grid, where: str) -> dict[int, tuple[str, int]]:
    """Column index to ``(financial year, start)`` for each year header; the span must match the worksheet title."""
    years = {}
    for col, cell in enumerate(grid.rows[0][1:], start=1):
        text = _text(cell)
        if _YEAR_HEADER_RE.match(text):
            try:
                years[col] = parse_financial_year(text)
            except ValueError as e:
                raise _fail(f"{where}: {e}") from e
    if not years:
        raise _fail(f"{where} has no financial-year columns")
    starts = [start for _, start in years.values()]
    first, last = parse_financial_year(grid.first)[1], parse_financial_year(grid.last)[1]
    if starts != list(range(first, last + 1)):
        raise _fail(f"{where}: year columns {sorted(starts)} do not span the title's {grid.first} to {grid.last}")
    return years


def _with_year(df: pd.DataFrame, edition: _Edition) -> pd.DataFrame:
    out = df.copy()
    out.insert(0, "year_ending", edition.start + 1)
    out.insert(0, "year_start", edition.start)
    out.insert(0, "financial_year", edition.label)
    return out


def _check_sums(df: pd.DataFrame, where: str, axes: tuple[str, ...], by: tuple[str, ...] = ("year_start",)) -> None:
    """Check that, along each axis, the published parts sum to the published ``Total`` row or column."""
    records = df.to_dict("records")
    for axis in axes:
        others = [c for c in (*by, *axes) if c != axis]
        sums: dict[tuple, float] = {}
        totals: dict[tuple, float] = {}
        incomplete: set[tuple] = set()
        for record in records:
            key = tuple(record[c] for c in others)
            if record[axis] == _TOTAL:
                totals[key] = record["cases"]
            elif pd.isna(record["cases"]):
                incomplete.add(key)
            else:
                sums[key] = sums.get(key, 0.0) + record["cases"]
        for key, total in totals.items():
            if key not in incomplete and not pd.isna(total) and abs(sums.get(key, 0.0) - total) > 0.5:
                raise _fail(f"{where}: {axis} parts for {key} sum to {sums.get(key, 0.0):g}, not the total {total:g}")


# ---------------------------------------------------------------------------
# Table readers
# ---------------------------------------------------------------------------


def _by_year(grid: _Grid, key: str, where: str, value: str = "cases", label=_text) -> pd.DataFrame:
    """A table with one row per measure and one column per financial year, as long records."""
    years = _year_columns(grid, where)
    records = []
    for name, values in _body(grid):
        for col, (financial_year, start) in years.items():
            records.append(
                {
                    "financial_year": financial_year,
                    "year_start": start,
                    "year_ending": start + 1,
                    key: label(name),
                    value: _number(values[col - 1], f"{where} {name} {financial_year}"),
                }
            )
    out = pd.DataFrame(records)
    out["is_total"] = out[key] == _TOTAL
    return out


def _cross(grid: _Grid, where: str, dimension: str, tidy, transpose: bool = False) -> pd.DataFrame:
    """A two-way count table as long records; ``outcome`` runs down the rows unless ``transpose``."""
    across, down = (_category, tidy) if transpose else (tidy, _category)
    columns = {col: label for col, cell in enumerate(grid.rows[0][1:], start=1) if (label := across(cell))}
    records = []
    for name, values in _body(grid):
        for col, column in columns.items():
            outcome, other = (column, down(name)) if transpose else (down(name), column)
            records.append(
                {
                    "outcome": outcome,
                    dimension: other,
                    "cases": _number(values[col - 1], f"{where} {name} / {column}"),
                }
            )
    out = pd.DataFrame(records)
    out["is_total"] = (out["outcome"] == _TOTAL) | (out[dimension] == _TOTAL)
    return out


def _gender(value: object) -> str:
    return _category(value)


def _age_group(value: object) -> str:
    text = _category(value)
    match = _AGE_RE.match(text)
    if match is None:
        return text
    return f"{match.group(1)}-{match.group(2)}" if match.group(2) else match.group(1)


def _with_ages(df: pd.DataFrame) -> pd.DataFrame:
    parsed = df["age_group"].str.extract(r"^(\d+)(?:-(\d+))?$")
    low = pd.to_numeric(parsed[0]).astype("Int64")
    df["age_min"] = low
    df["age_max"] = pd.to_numeric(parsed[1]).astype("Int64").fillna(low)
    return df


def _referral_outcomes(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _by_year(_grid(sheets, _REFERRALS, edition), "outcome", "Table 1a", label=_category)
    _check_sums(out, "Table 1a", ("outcome",))
    return out[["financial_year", "year_start", "year_ending", "outcome", "cases", "is_total"]]


def _referral_outcomes_by_gender(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _cross(_grid(sheets, _REFERRALS_GENDER, edition), "Table 2a", "gender", _gender)
    _check_sums(out.assign(year_start=edition.start), "Table 2a", ("outcome", "gender"))
    return _with_year(out, edition)[
        ["financial_year", "year_start", "year_ending", "outcome", "gender", "cases", "is_total"]
    ]


def _referral_outcomes_by_age(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _cross(_grid(sheets, _REFERRALS_AGE, edition), "Table 3a", "age_group", _age_group, transpose=True)
    _check_sums(out.assign(year_start=edition.start), "Table 3a", ("outcome", "age_group"))
    out = _with_ages(_with_year(out, edition))
    return out[
        [
            "financial_year",
            "year_start",
            "year_ending",
            "outcome",
            "age_group",
            "age_min",
            "age_max",
            "cases",
            "is_total",
        ]
    ]


def _other_outcome_reasons(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    grid = _grid(sheets, _REASONS, edition)
    records = [{"reason": name, "cases": _number(values[0], f"Table 4 {name}")} for name, values in _body(grid)]
    out = _with_year(pd.DataFrame(records), edition)
    out["is_total"] = out["reason"] == _TOTAL
    _check_sums(out, "Table 4", ("reason",))
    return out[["financial_year", "year_start", "year_ending", "reason", "cases", "is_total"]]


def _clinic_outcomes(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _by_year(_grid(sheets, _CLINIC, edition), "outcome", "Table 5")
    _check_sums(out, "Table 5", ("outcome",))
    return out[["financial_year", "year_start", "year_ending", "outcome", "cases", "is_total"]]


def _clinic_outcomes_by_gender(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _cross(_grid(sheets, _CLINIC_GENDER, edition), "Table 6a", "gender", _gender)
    _check_sums(out.assign(year_start=edition.start), "Table 6a", ("outcome", "gender"))
    return _with_year(out, edition)[
        ["financial_year", "year_start", "year_ending", "outcome", "gender", "cases", "is_total"]
    ]


def _clinic_outcomes_by_age(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _cross(_grid(sheets, _CLINIC_AGE, edition), "Table 7a", "age_group", _age_group)
    _check_sums(out.assign(year_start=edition.start), "Table 7a", ("outcome", "age_group"))
    out = _with_ages(_with_year(out, edition))
    return out[
        [
            "financial_year",
            "year_start",
            "year_ending",
            "outcome",
            "age_group",
            "age_min",
            "age_max",
            "cases",
            "is_total",
        ]
    ]


def _removal_reasons(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _by_year(_grid(sheets, _REMOVAL, edition), "reason", "Table 8")
    _check_sums(out, "Table 8", ("reason",))
    return out[["financial_year", "year_start", "year_ending", "reason", "cases", "is_total"]]


def _stage_durations(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    frames = []
    for grid in _grids(sheets, _STAGES, edition):
        stage = _text(grid.rows[0][0])
        description = _text(grid.label.split(":", 1)[1]).split(" - ", 1)[-1] if ":" in grid.label else ""
        frame = _by_year(grid, "statistic", f"Table 9 {stage}", value="days")
        frame.insert(3, "stage", stage)
        frame.insert(4, "stage_description", description)
        frames.append(frame.drop(columns="is_total"))
    out = pd.concat(frames, ignore_index=True)
    wide = out.pivot_table(index=["stage", "year_start"], columns="statistic", values="days", aggfunc="first")
    if {"Minimum", "Median", "80th Percentile", "Maximum"} <= set(wide.columns):
        ordered = wide[["Minimum", "Median", "80th Percentile", "Maximum"]].dropna()
        if not ordered.apply(lambda row: row.is_monotonic_increasing, axis=1).all():
            raise _fail("Table 9: minimum, median, 80th percentile and maximum are not in order")
    return out


def _legal_representation(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _by_year(_grid(sheets, _LEGAL, edition), "representation", "Table 10a")
    return out[["financial_year", "year_start", "year_ending", "representation", "cases"]]


def _victim_involvement(edition: _Edition, sheets: Sheets) -> pd.DataFrame:
    out = _by_year(_grid(sheets, _VICTIM, edition), "involvement", "Table 11")
    return out[["financial_year", "year_start", "year_ending", "involvement", "cases"]]


def _survey(edition: _Edition, sheets: Sheets, respondent: str) -> pd.DataFrame:
    grid = _grid(sheets, _SURVEYS[respondent], edition)
    question = _text(grid.rows[0][0])
    records = [
        {
            "respondent": respondent,
            "question": question,
            "answer": name,
            "responses": _number(values[0], f"Table 12/13 {name}"),
        }
        for name, values in _body(grid)
    ]
    out = _with_year(pd.DataFrame(records), edition)
    out["is_total"] = out["answer"] == _TOTAL
    answers = out[~out["is_total"]]["responses"].sum()
    total = out[out["is_total"]]["responses"]
    if len(total) and abs(answers - total.iloc[0]) > 0.5:
        raise _fail(f"Survey table: answers sum to {answers:g}, not the total {total.iloc[0]:g}")
    return out[
        ["financial_year", "year_start", "year_ending", "respondent", "question", "answer", "responses", "is_total"]
    ]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_referral_outcomes(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Cases by referral decision for each financial year in the edition (Table 1a).

    Categories are ``Referred for Youth Engagement``, ``Other Outcomes`` and ``Awaiting PPS decision`` (cases still
    awaiting a PPS decision have no outcome yet, so the latest year is incomplete), plus the published ``Total``.
    Counts are cases, not people, and exclude informal out of court disposals such as Community Resolution Notices.

    Args:
        year: Start of the edition's financial year (``2025`` for 2025/26). Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``cases``, ``is_total``.

    Raises:
        YouthEngagementNotFoundError: If the edition or table cannot be found.
        YouthEngagementValidationError: If the parts do not sum to the published totals.
    """
    return _referral_outcomes(*_load(year, force_refresh))


def get_referral_outcomes_by_gender(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The edition year's cases by referral decision and gender (Table 2a).

    ``Male`` includes a small number of cases where gender was unknown or the person identified as transgender.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``gender``, ``cases``, ``is_total``.
    """
    return _referral_outcomes_by_gender(*_load(year, force_refresh))


def get_referral_outcomes_by_age(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The edition year's cases by referral decision and age at the date of offence (Table 3a).

    Age groups are ``10-13``, ``14``, ``15``, ``16`` and ``17``, with ``age_min``/``age_max`` bounds (missing for the
    total). Includes a small number of cases where age was unknown.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``age_group``, ``age_min``,
        ``age_max``, ``cases``, ``is_total``.
    """
    return _referral_outcomes_by_age(*_load(year, force_refresh))


def get_other_outcome_reasons(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Why the edition year's ``Other Outcomes`` cases were assessed as they were (Table 4).

    ``Prosecution`` is the outcome category published for the case, not a conviction.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``reason``, ``cases``, ``is_total``.
    """
    return _other_outcome_reasons(*_load(year, force_refresh))


def get_clinic_outcomes(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Outcomes of Youth Engagement clinics for each financial year in the edition (Table 5).

    Covers the cases ``Referred for Youth Engagement`` in Table 1. ``Outcome Pending`` cases have no final outcome yet.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``cases``, ``is_total``.
    """
    return _clinic_outcomes(*_load(year, force_refresh))


def get_clinic_outcomes_by_gender(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The edition year's clinic outcomes by gender (Table 6a); ``Male`` includes unknown and transgender cases.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``gender``, ``cases``, ``is_total``.
    """
    return _clinic_outcomes_by_gender(*_load(year, force_refresh))


def get_clinic_outcomes_by_age(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The edition year's clinic outcomes by age at the date of offence (Table 7a).

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``outcome``, ``age_group``, ``age_min``,
        ``age_max``, ``cases``, ``is_total``.
    """
    return _clinic_outcomes_by_age(*_load(year, force_refresh))


def get_removal_reasons(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Why cases were removed from the process after their clinic, by financial year (Table 8).

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``reason``, ``cases``, ``is_total``.
    """
    return _removal_reasons(*_load(year, force_refresh))


def get_stage_durations(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Calendar days taken by each stage of the process, by financial year (Tables 9a to 9d).

    Stages are the date accused informed to file submitted to the PPS (``Stage 1``), the PPS decision (``Stage 2``), the
    first clinic appointment (``Stage 3``) and ``End to End``. Statistics are ``Median``, ``80th Percentile``,
    ``Minimum`` and ``Maximum``, in days.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``stage``, ``stage_description``, ``statistic``,
        ``days``.
    """
    return _stage_durations(*_load(year, force_refresh))


def get_legal_representation(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Cases by legal representation at clinics, by financial year (Table 10a).

    Supplied by the PSNI and based on clinics held in the year, not cases charged in it; the categories are not the
    same population as Table 5 and do not total to it.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``representation``, ``cases``.
    """
    return _legal_representation(*_load(year, force_refresh))


def get_victim_involvement(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Victim or representative involvement in clinics that ended in a restorative caution, by year (Table 11).

    Supplied by the PSNI and based on clinics held in the year.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``involvement``, ``cases``.
    """
    return _victim_involvement(*_load(year, force_refresh))


def get_clinic_survey(
    respondent: str = "young_person", year: int | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Answers to the YJA clinic satisfaction survey question (Table 12 or 13).

    Args:
        respondent: ``young_person`` (Table 12) or ``parent_carer`` (Table 13).
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        Columns ``financial_year``, ``year_start``, ``year_ending``, ``respondent``, ``question``, ``answer``,
        ``responses``, ``is_total``.

    Raises:
        ValueError: If ``respondent`` is not one of the two.
    """
    if respondent not in _SURVEYS:
        raise ValueError(f"respondent must be one of {sorted(_SURVEYS)}, not {respondent!r}")
    return _survey(*_load(year, force_refresh), respondent)


def _value(df: pd.DataFrame, column: str, **where: object) -> float:
    mask = pd.Series(True, index=df.index)
    for key, expected in where.items():
        mask &= df[key] == expected
    return float(df.loc[mask, column].iloc[0])


def get_consistency_checks(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Compare totals that should agree across the tables of one edition.

    Cases referred for Youth Engagement in Table 1 are the cases Tables 5 to 7 describe, those removed after clinic in
    Table 5 are Table 8's total, and the latest year's totals in Tables 1 to 4 describe the same cases.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per comparison: ``check``, ``left``, ``right`` and ``agree``.
    """
    edition, sheets = _load(year, force_refresh)
    t1 = _referral_outcomes(edition, sheets)
    t2 = _referral_outcomes_by_gender(edition, sheets)
    t3 = _referral_outcomes_by_age(edition, sheets)
    t4 = _other_outcome_reasons(edition, sheets)
    t5 = _clinic_outcomes(edition, sheets)
    t6 = _clinic_outcomes_by_gender(edition, sheets)
    t7 = _clinic_outcomes_by_age(edition, sheets)
    t8 = _removal_reasons(edition, sheets)
    latest = edition.start
    rows: list[tuple[str, float, float]] = []
    for start in sorted(t1["year_start"].unique()):
        label = f"{start}/{(start + 1) % 100:02d}"
        rows.append(
            (
                f"{label}: referred (Table 1) vs clinic outcomes (Table 5)",
                _value(t1, "cases", year_start=start, outcome=_REFERRED),
                _value(t5, "cases", year_start=start, outcome=_TOTAL),
            )
        )
        rows.append(
            (
                f"{label}: removed post clinic (Table 5) vs removal reasons (Table 8)",
                _value(t5, "cases", year_start=start, outcome="Removed Post Clinic"),
                _value(t8, "cases", year_start=start, reason=_TOTAL),
            )
        )
    for outcome in (_REFERRED, _OTHER, _AWAITING, _TOTAL):
        left = _value(t1, "cases", year_start=latest, outcome=outcome)
        rows.append(
            (
                f"{edition.label}: {outcome} (Table 1 vs Table 2)",
                left,
                _value(t2, "cases", outcome=outcome, gender=_TOTAL),
            )
        )
        rows.append(
            (
                f"{edition.label}: {outcome} (Table 1 vs Table 3)",
                left,
                _value(t3, "cases", outcome=outcome, age_group=_TOTAL),
            )
        )
    referred = _value(t1, "cases", year_start=latest, outcome=_REFERRED)
    rows.append(
        (
            f"{edition.label}: referred (Table 1 vs Table 6)",
            referred,
            _value(t6, "cases", outcome=_TOTAL, gender=_TOTAL),
        )
    )
    rows.append(
        (
            f"{edition.label}: referred (Table 1 vs Table 7)",
            referred,
            _value(t7, "cases", outcome=_TOTAL, age_group=_TOTAL),
        )
    )
    rows.append(
        (
            f"{edition.label}: other outcomes (Table 1 vs Table 4)",
            _value(t1, "cases", year_start=latest, outcome=_OTHER),
            _value(t4, "cases", reason=_TOTAL),
        )
    )
    out = pd.DataFrame(rows, columns=["check", "left", "right"])
    out["agree"] = out["left"] == out["right"]
    return out


def list_tables(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The table worksheets in an edition's workbook: sheet name and published title.

    Args:
        year: Start of the edition's financial year. Defaults to the latest edition.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per worksheet that carries a table, with ``sheet`` and ``title`` (lower case, without the
        ``Worksheet N: Table N`` prefix, notes and period).
    """
    _, sheets = _load(year, force_refresh)
    rows = [{"sheet": name, "title": title[0]} for name, sheet in sheets if (title := _title_of(sheet))]
    return pd.DataFrame(rows, columns=["sheet", "title"])
