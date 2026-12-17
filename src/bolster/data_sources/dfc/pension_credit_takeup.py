"""Pension Credit take-up estimates for Northern Ireland (Department for Communities).

The Department for Communities (DfC) publishes an annual estimate of how many of the people entitled to
Pension Credit claim it. The publication is an HTML report plus an OpenDocument workbook of supplementary
tables, ``PC1`` to ``PC6``; all six tables are read here:

- Table 1, caseload take-up 2019/20 to 2023/24 (:func:`get_national_take_up`)
- Table 2, expenditure take-up and weekly amounts over the same years (:func:`get_national_take_up`)
- Table 3, latest year by family type (:func:`get_take_up_by_family_type`)
- Table 4, latest year by age (:func:`get_take_up_by_age`)
- Table 5, latest year by Local Government District (:func:`get_take_up_by_lgd`)
- Table 6, latest year by band of estimated weekly unclaimed amount (:func:`get_unclaimed_amount_bands`)

The workbook's ``User_Feedback``, ``Contents`` and ``Notes`` sheets carry no data and are not read.

Definitions (from the workbook's notes and the HTML report):

* **Potentially entitled non-recipients** are people recorded on the administrative system at the reference
  date whom DfC estimates do not claim Pension Credit but may be entitled to it.
* **Caseload take-up** compares the number of recipients at a point in time (April 2024) with the number if
  everyone entitled had claimed. **Expenditure take-up** compares the weekly amount claimed with the weekly
  amount if everyone entitled had claimed. The two differ because people who do not claim are, on average,
  entitled to smaller amounts.
* Estimates of non-recipients, take-up rates and amounts unclaimed are calculated from 2023/24 financial-year
  data; coverage is Northern Ireland private households.
* Amounts are pounds **per week**. Rates are fractions (``0.738``), not percentages.

Data Source:
    **Publication hub**: https://www.communities-ni.gov.uk/articles/pension-credit-statistics

    The workbook URL embeds the upload month, so it is scraped from the latest edition's publication page and
    never constructed. Not in the NISRA PxStat API.

Update Frequency: Annual
Geographic Coverage: Northern Ireland; its 11 Local Government Districts (Table 5)
Reference Period: Financial years 2019/20 to 2023/24 (latest edition); April 2024 reference date.

.. note::
    These are Official Statistics in Development, "subject to retrospective revision in any future
    releases", and the methodology "may change, leading to a revision of the figures". Each call reads the
    latest edition only, so the earlier years in :func:`get_national_take_up` are as revised in that edition
    and may differ from the figures published in earlier editions. A change between two years can therefore
    reflect revision as well as change on the ground.

.. note::
    Only point estimates are published. The tables and the HTML report give no confidence intervals, ranges
    or standard errors, and nothing here derives any. Caseload is rounded to the nearest 100, amounts to the
    nearest 0.1 million pounds (Table 5 to the nearest 10,000 pounds, Table 6 to the nearest 1,000 pounds)
    and rates to 0.1 percentage points, with rates calculated on unrounded figures, so published totals
    need not equal the sum of their parts.

.. note::
    ``*`` marks caseload under 50 and expenditure under 5,000 pounds and is read as ``NaN``, never zero. In
    Table 5 the ``Unknown`` row holds claimants whose district could not be identified: its counts and
    amounts are ``*`` but its rates are published. It is kept with ``lgd`` ``"Unknown"`` and no ``lgd_code``.

Example:
    >>> from bolster.data_sources.dfc import pension_credit_takeup as pc
    >>> df = pc.get_national_take_up()  # doctest: +SKIP
    >>> df[["financial_year", "caseload_take_up_rate"]].tail(1)  # doctest: +SKIP
      financial_year  caseload_take_up_rate
    4        2023/24                  0.738
"""

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.excel import ExcelFile, parse_count, parse_sheet
from bolster.utils.geography import LGDS, lgd_name, with_lgd_code
from bolster.utils.text import clean_label, parse_financial_year
from bolster.utils.web import fetch_soup, make_absolute_url, scrape_file_links

logger = logging.getLogger(__name__)

SITE_URL = "https://www.communities-ni.gov.uk"
HUB_URL = f"{SITE_URL}/articles/pension-credit-statistics"

_EDITION_HREF_RE = re.compile(r"/publications/pension-credit-estimates-benefit-take-(\d{4})(\d{2})/?$")
_TABLE_TITLE_RE = re.compile(r"^table\s+\d+\s*:\s*(.*)$", re.IGNORECASE)
_YEAR_LABEL_RE = re.compile(r"^\d{4}/\d{2}$")
_YEAR_IN_TITLE_RE = re.compile(r"\b(\d{4}/\d{2})\b")
_BAND_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)$")
_OPEN_BAND_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*\+$")

_LABEL_COL = 1  # the workbook leaves column A blank
_SUPPRESSED = frozenset({"*"})
_UNKNOWN_LGD = "Unknown"
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("dfc_pension_credit_takeup", timeout=60)


class PensionCreditError(Exception):
    """Base exception for Pension Credit take-up errors."""


class PensionCreditNotFoundError(PensionCreditError):
    """Raised when the edition, workbook or a table cannot be located, or a year is not published."""


class PensionCreditValidationError(PensionCreditError):
    """Raised when parsed data fails validation."""


download_file = bind_download_file(_downloader, PensionCreditNotFoundError, _CACHE_TTL_HOURS)

Sheets = list[tuple[str, pd.DataFrame]]


@dataclass(frozen=True)
class _Table:
    """A supplementary table, found by its published title with the ``Table N:`` prefix removed."""

    pattern: re.Pattern[str]
    what: str


_NATIONAL_CASELOAD = _Table(re.compile(r"take-up .*\(caseload\) by entitlement"), "take-up (caseload) by entitlement")
_NATIONAL_EXPENDITURE = _Table(
    re.compile(r"take-up .*\(expenditure\) by entitlement"), "take-up (expenditure) by entitlement"
)
_BY_FAMILY_TYPE = _Table(re.compile(r"take-up .*by family type"), "take-up by family type")
_BY_AGE = _Table(re.compile(r"take-up .*\(caseload and expenditure\) by age"), "take-up by age")
_BY_LGD = _Table(re.compile(r"take-up .*by geographical area \(local government district\)"), "take-up by district")
_BY_BAND = _Table(re.compile(r"range of estimated weekly unclaimed"), "range of estimated weekly unclaimed expenditure")

# Row labels (Tables 1 to 4) or column headers (Tables 5 and 6) mapped to output columns, matched on lower case
_CASELOAD_MEASURES = (
    (r"^number of claimants", "claimants"),
    (r"^estimated? number of potentially entitled", "potentially_entitled_non_recipients"),
    (r"^take-up rate", "caseload_take_up_rate"),
)
_EXPENDITURE_MEASURES = (
    (r"^mean weekly amount claimed", "mean_weekly_claimed_gbp"),
    (r"^median weekly amount claimed", "median_weekly_claimed_gbp"),
    (r"^mean weekly amount unclaimed", "mean_weekly_unclaimed_gbp"),
    (r"^median weekly amount unclaimed", "median_weekly_unclaimed_gbp"),
    (r"^total weekly amount claimed", "total_weekly_claimed_gbp"),
    (r"^estimated total weekly amount unclaimed", "total_weekly_unclaimed_gbp"),
    (r"^take-up rate", "expenditure_take_up_rate"),
)
_BREAKDOWN_MEASURES = (
    (r"^number of claimants", "claimants"),
    (r"^estimated? number of potentially entitled", "potentially_entitled_non_recipients"),
    (r"^caseload take-up rate", "caseload_take_up_rate"),
    (r"^total weekly amount claimed", "total_weekly_claimed_gbp"),
    (r"^estimated total weekly amount unclaimed", "total_weekly_unclaimed_gbp"),
    (r"^expenditure take-up rate", "expenditure_take_up_rate"),
)
_BAND_MEASURES = (
    (r"^estimated number of potentially entitled", "potentially_entitled_non_recipients"),
    (r"^estimated total weekly unclaimed", "total_weekly_unclaimed_gbp"),
    (r"^% of potentially entitled", "share_of_non_recipients"),
    (r"^% of unclaimed", "share_of_unclaimed_expenditure"),
)

_RATE_COLUMNS = (
    "caseload_take_up_rate",
    "expenditure_take_up_rate",
    "share_of_non_recipients",
    "share_of_unclaimed_expenditure",
)
_YEAR_COLUMNS = ["financial_year", "year_start", "year_ending"]


# ---------------------------------------------------------------------------
# Discovery and download
# ---------------------------------------------------------------------------


def list_editions(force_refresh: bool = False) -> list[dict]:
    """List the Pension Credit take-up editions linked from the publication hub, newest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dicts with ``financial_year`` (the year the edition is titled for), ``year_start`` and ``url``
        (the publication page).

    Raises:
        PensionCreditNotFoundError: If the hub cannot be fetched or links no edition.
    """
    try:
        soup = fetch_soup(HUB_URL, force_refresh=force_refresh)
    except Exception as e:
        raise PensionCreditNotFoundError(f"Could not fetch {HUB_URL}: {e}") from e

    editions: dict[int, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _EDITION_HREF_RE.search(href)
        if not match:
            continue
        try:
            label, start = parse_financial_year(f"{match.group(1)}/{match.group(2)}")
        except ValueError:
            continue
        editions.setdefault(
            start, {"financial_year": label, "year_start": start, "url": make_absolute_url(href, SITE_URL)}
        )
    if not editions:
        raise PensionCreditNotFoundError(f"No Pension Credit take-up edition found on {HUB_URL}")
    return [editions[start] for start in sorted(editions, reverse=True)]


def get_workbook_url(force_refresh: bool = False) -> str:
    """URL of the supplementary tables workbook of the latest edition, scraped from its publication page.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        The absolute URL of the ``.ods`` file.

    Raises:
        PensionCreditNotFoundError: If no edition is listed or its page links no workbook.
    """
    edition = list_editions(force_refresh=force_refresh)[0]
    try:
        links = scrape_file_links(edition["url"], file_extension=".ods", force_refresh=force_refresh)
    except Exception as e:
        raise PensionCreditNotFoundError(f"Could not fetch {edition['url']}: {e}") from e
    if not links:
        raise PensionCreditNotFoundError(f"No supplementary tables workbook linked on {edition['url']}")
    preferred = [link for link in links if "supplementary" in f"{link['text']} {link['url']}".lower()]
    return (preferred or links)[0]["url"]


def _read_sheets(path: Path | str) -> Sheets:
    workbook = ExcelFile(path)
    return [(str(name), parse_sheet(workbook, str(name), header=None)) for name in workbook.sheet_names]


def _load(force_refresh: bool) -> Sheets:
    path = download_file(get_workbook_url(force_refresh=force_refresh), force_refresh=force_refresh)
    return _read_sheets(path)


# ---------------------------------------------------------------------------
# Table location and cell parsing
# ---------------------------------------------------------------------------


def _title_of(sheet: pd.DataFrame) -> str | None:
    """The published title of a data sheet without ``Table N:`` and the trailing ``, NI``, or ``None``."""
    for index in range(min(8, len(sheet))):
        for col in range(min(3, sheet.shape[1])):
            match = _TABLE_TITLE_RE.match(clean_label(sheet.iat[index, col]))
            if match:
                return re.sub(r",\s*NI$", "", match.group(1)).strip()
    return None


def _find_table(sheets: Sheets, table: _Table) -> tuple[str, pd.DataFrame]:
    """The title and cells of the single sheet whose title matches ``table``."""
    found = [
        (title, sheet)
        for _, sheet in sheets
        if (title := _title_of(sheet)) is not None and table.pattern.search(title.lower())
    ]
    if not found:
        raise PensionCreditNotFoundError(f"The workbook has no table titled like '{table.what}'")
    if len(found) > 1:
        raise PensionCreditNotFoundError(f"The workbook has several tables titled like '{table.what}'")
    return found[0]


def _number(value: object, where: str) -> float:
    return parse_count(value, where, suppressed=_SUPPRESSED, error_cls=PensionCreditValidationError)


def _period_of(title: str) -> tuple[str, int]:
    """The financial year a single-year table is for, from its title."""
    match = _YEAR_IN_TITLE_RE.search(title)
    if match is None:
        raise PensionCreditValidationError(f"No financial year in the table title {title!r}")
    try:
        return parse_financial_year(match.group(1))
    except ValueError as e:
        raise PensionCreditValidationError(str(e)) from e


def _match_measure(label: str, measures: Iterable[tuple[str, str]]) -> str | None:
    text = label.lower()
    for pattern, name in measures:
        if re.search(pattern, text):
            return name
    return None


def _label(sheet: pd.DataFrame, row: int) -> str:
    return clean_label(sheet.iat[row, _LABEL_COL]) if sheet.shape[1] > _LABEL_COL else ""


def _measure_rows(sheet: pd.DataFrame, measures: tuple[tuple[str, str], ...], where: str) -> tuple[int, dict[str, int]]:
    """Index of the header row (the row above the first measure row) and each measure's row index."""
    rows: dict[str, int] = {}
    for index in range(len(sheet)):
        name = _match_measure(_label(sheet, index), measures)
        if name is not None and name not in rows:
            rows[name] = index
    missing = [name for _, name in measures if name not in rows]
    if missing:
        raise PensionCreditValidationError(f"{where} has no row for {', '.join(missing)}")
    return min(rows.values()) - 1, rows


def _header_columns(sheet: pd.DataFrame, header: int) -> dict[int, str]:
    """Non-blank labels of a header row by column index, to the right of the label column."""
    labels = {col: clean_label(sheet.iat[header, col]) for col in range(_LABEL_COL + 1, sheet.shape[1])}
    return {col: label for col, label in labels.items() if label}


def _table_end(sheet: pd.DataFrame, header: int) -> list[int]:
    """Row indices below ``header`` up to the first blank label or the ``Notes`` row."""
    rows = []
    for index in range(header + 1, len(sheet)):
        label = _label(sheet, index)
        if not label or label.lower().startswith("notes"):
            break
        rows.append(index)
    return rows


def _header_index(sheet: pd.DataFrame, first_header: str, where: str) -> int:
    for index in range(len(sheet)):
        if _label(sheet, index).lower().startswith(first_header):
            return index
    raise PensionCreditValidationError(f"{where} has no header row starting {first_header!r}")


def _measure_columns(
    sheet: pd.DataFrame, header: int, measures: tuple[tuple[str, str], ...], where: str
) -> dict[str, int]:
    columns: dict[str, int] = {}
    for col, label in _header_columns(sheet, header).items():
        name = _match_measure(label, measures)
        if name is not None:
            columns[name] = col
    missing = [name for _, name in measures if name not in columns]
    if missing:
        raise PensionCreditValidationError(f"{where} has no column for {', '.join(missing)}")
    return columns


def _with_year(df: pd.DataFrame, label: str, start: int) -> pd.DataFrame:
    out = df.copy()
    out.insert(0, "year_ending", start + 1)
    out.insert(0, "year_start", start)
    out.insert(0, "financial_year", label)
    return out


def _check_rates(df: pd.DataFrame, where: str) -> None:
    for column in _RATE_COLUMNS:
        if column in df and not df[column].dropna().between(0, 1).all():
            raise PensionCreditValidationError(f"{where}: {column} has values outside 0 to 1")


def _select_year(df: pd.DataFrame, year: int | None) -> pd.DataFrame:
    """Rows of ``df`` for the financial year starting in ``year``; an unpublished year raises."""
    if year is None:
        return df
    available = sorted(df["year_start"].unique())
    if year not in available:
        published = ", ".join(f"{y}/{(y + 1) % 100:02d}" for y in available)
        raise PensionCreditNotFoundError(
            f"No Pension Credit take-up estimate for the financial year starting {year}; "
            f"the latest edition publishes {published}"
        )
    return df[df["year_start"] == year].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _years_table(sheet: pd.DataFrame, measures: tuple[tuple[str, str], ...], where: str) -> pd.DataFrame:
    """Tables 1 and 2: one column per financial year, one row per measure."""
    header, rows = _measure_rows(sheet, measures, where)
    years = {col: label for col, label in _header_columns(sheet, header).items() if _YEAR_LABEL_RE.match(label)}
    if not years:
        raise PensionCreditValidationError(f"{where} has no financial-year columns")
    records = []
    for col, label in years.items():
        financial_year, start = parse_financial_year(label)
        record: dict[str, object] = {"financial_year": financial_year, "year_start": start, "year_ending": start + 1}
        for name, row in rows.items():
            record[name] = _number(sheet.iat[row, col], f"{where} {name} {label}")
        records.append(record)
    return pd.DataFrame(records)


def get_national_take_up(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland Pension Credit take-up by financial year (Tables 1 and 2).

    Caseload take-up is the number of claimants as a share of claimants plus potentially entitled
    non-recipients; expenditure take-up is the same comparison for weekly amounts. Earlier years are as
    revised in the latest edition (Official Statistics in Development), and no interval is published.

    Args:
        year: Financial year start (``2023`` for 2023/24) to keep one year, or ``None`` for all years.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per financial year with ``financial_year``, ``year_start``, ``year_ending``, ``claimants``,
        ``potentially_entitled_non_recipients``, ``caseload_take_up_rate`` (fraction), ``mean_weekly_claimed_gbp``,
        ``median_weekly_claimed_gbp``, ``mean_weekly_unclaimed_gbp``, ``median_weekly_unclaimed_gbp``,
        ``total_weekly_claimed_gbp``, ``total_weekly_unclaimed_gbp`` and ``expenditure_take_up_rate`` (fraction).

    Raises:
        PensionCreditNotFoundError: If the edition or a table cannot be found, or ``year`` is not published.
        PensionCreditValidationError: If a cell is unreadable or a rate is outside 0 to 1.
    """
    sheets = _load(force_refresh)
    return _national_from_sheets(sheets, year)


def _national_from_sheets(sheets: Sheets, year: int | None) -> pd.DataFrame:
    _, caseload_sheet = _find_table(sheets, _NATIONAL_CASELOAD)
    _, expenditure_sheet = _find_table(sheets, _NATIONAL_EXPENDITURE)
    caseload = _years_table(caseload_sheet, _CASELOAD_MEASURES, "Table 1")
    expenditure = _years_table(expenditure_sheet, _EXPENDITURE_MEASURES, "Table 2")
    df = caseload.merge(expenditure, on=_YEAR_COLUMNS, how="outer", validate="one_to_one")
    df = df.sort_values("year_start").reset_index(drop=True)
    _check_rates(df, "National take-up")
    return _select_year(df, year)


def _breakdown_table(sheet: pd.DataFrame, key: str, where: str) -> pd.DataFrame:
    """Tables 3 and 4: one column per group, one row per measure, returned one row per group."""
    header, rows = _measure_rows(sheet, _BREAKDOWN_MEASURES, where)
    groups = _header_columns(sheet, header)
    if not groups:
        raise PensionCreditValidationError(f"{where} has no group columns")
    records = []
    for col, group in groups.items():
        record: dict[str, object] = {key: group, "is_total": group.lower() == "all"}
        for name, row in rows.items():
            record[name] = _number(sheet.iat[row, col], f"{where} {name} {group}")
        records.append(record)
    df = pd.DataFrame(records)
    _check_rates(df, where)
    return df


def _single_year(sheets: Sheets, table: _Table, key: str, where: str, year: int | None) -> pd.DataFrame:
    title, sheet = _find_table(sheets, table)
    label, start = _period_of(title)
    df = _with_year(_breakdown_table(sheet, key, where), label, start)
    return _select_year(df, year)


def get_take_up_by_family_type(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Pension Credit take-up by family type for the latest year (Table 3).

    A family is a single adult or a married or cohabiting couple and any dependent children. The ``All`` row
    is the Northern Ireland total (``is_total`` is true); the groups are published point estimates.

    Args:
        year: Financial year start; only the edition's year is published, so any other raises.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per group with ``financial_year``, ``year_start``, ``year_ending``, ``family_type`` (as
        published: ``All``, ``Couple``, ``Single Female``, ``Single Male``), ``is_total``, ``claimants``,
        ``potentially_entitled_non_recipients``, ``caseload_take_up_rate``, ``total_weekly_claimed_gbp``,
        ``total_weekly_unclaimed_gbp`` and ``expenditure_take_up_rate``.

    Raises:
        PensionCreditNotFoundError: If the edition or table cannot be found, or ``year`` is not published.
        PensionCreditValidationError: If a cell is unreadable or a rate is outside 0 to 1.
    """
    return _single_year(_load(force_refresh), _BY_FAMILY_TYPE, "family_type", "Table 3", year)


def get_take_up_by_age(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Pension Credit take-up by age of claimant for the latest year (Table 4).

    Age is the claimant's age at the extract date as recorded on the benefit system, split ``Over 75`` and
    ``Under 75``. The ``All`` row is the Northern Ireland total (``is_total`` is true).

    Args:
        year: Financial year start; only the edition's year is published, so any other raises.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        As :func:`get_take_up_by_family_type` with ``age_band`` (``All``, ``Over 75``, ``Under 75``) in place
        of ``family_type``.

    Raises:
        PensionCreditNotFoundError: If the edition or table cannot be found, or ``year`` is not published.
        PensionCreditValidationError: If a cell is unreadable or a rate is outside 0 to 1.
    """
    return _single_year(_load(force_refresh), _BY_AGE, "age_band", "Table 4", year)


def _lgd_from_sheet(sheet: pd.DataFrame) -> pd.DataFrame:
    where = "Table 5"
    header = _header_index(sheet, "local government district", where)
    columns = _measure_columns(sheet, header, _BREAKDOWN_MEASURES, where)
    records = []
    for row in _table_end(sheet, header):
        record: dict[str, object] = {"lgd": _label(sheet, row)}
        for name, col in columns.items():
            record[name] = _number(sheet.iat[row, col], f"{where} {name} {record['lgd']}")
        records.append(record)
    if not records:
        raise PensionCreditValidationError(f"{where} has no district rows")
    df = with_lgd_code(pd.DataFrame(records), "lgd", non_districts=(_UNKNOWN_LGD,))
    df["lgd"] = [
        lgd_name(code) if isinstance(code, str) else name for name, code in zip(df["lgd"], df["lgd_code"], strict=True)
    ]
    missing = sorted({d.name for d in LGDS} - set(df["lgd"]))
    if missing:
        raise PensionCreditValidationError(f"{where} has no row for {', '.join(missing)}")
    df.insert(1, "is_total", False)
    _check_rates(df, where)
    return df


def get_take_up_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Pension Credit take-up by Local Government District for the latest year (Table 5).

    Districts are assigned by matching the postcode on the benefit system to a postcode directory. The
    ``Unknown`` row holds claimants whose district could not be identified; its counts and amounts are
    suppressed (``NaN``) but its rates are published. No Northern Ireland total row is published in this
    table; use :func:`get_national_take_up`.

    Args:
        year: Financial year start; only the edition's year is published, so any other raises.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per district plus ``Unknown`` with ``financial_year``, ``year_start``, ``year_ending``,
        ``lgd`` (canonical name; ``Unknown`` kept), ``is_total`` (always false), ``claimants``,
        ``potentially_entitled_non_recipients``, ``caseload_take_up_rate``, ``total_weekly_claimed_gbp``,
        ``total_weekly_unclaimed_gbp``, ``expenditure_take_up_rate`` and ``lgd_code`` (``NaN`` for ``Unknown``).

    Raises:
        PensionCreditNotFoundError: If the edition or table cannot be found, or ``year`` is not published.
        PensionCreditValidationError: If a district is missing, a cell is unreadable or a rate is outside 0 to 1.
    """
    title, sheet = _find_table(_load(force_refresh), _BY_LGD)
    label, start = _period_of(title)
    df = _with_year(_lgd_from_sheet(sheet), label, start)
    return _select_year(df, year)


def _band_bounds(label: str) -> tuple[float, float]:
    match = _BAND_RE.match(label)
    if match:
        return float(match.group(1)), float(match.group(2))
    match = _OPEN_BAND_RE.match(label)
    if match:
        return float(match.group(1)), float("nan")
    raise PensionCreditValidationError(f"Unrecognised unclaimed-amount band {label!r}")


def _bands_from_sheet(sheet: pd.DataFrame) -> pd.DataFrame:
    where = "Table 6"
    header = _header_index(sheet, "estimated weekly unclaimed amount", where)
    columns = _measure_columns(sheet, header, _BAND_MEASURES, where)
    records = []
    for row in _table_end(sheet, header):
        band = _label(sheet, row)
        lower, upper = _band_bounds(band)
        record: dict[str, object] = {"band_gbp": band, "lower_gbp": lower, "upper_gbp": upper}
        for name, col in columns.items():
            record[name] = _number(sheet.iat[row, col], f"{where} {name} {band}")
        records.append(record)
    if not records:
        raise PensionCreditValidationError(f"{where} has no band rows")
    df = pd.DataFrame(records)
    _check_rates(df, where)
    return df


def get_unclaimed_amount_bands(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Potentially entitled non-recipients by band of estimated weekly unclaimed amount (Table 6).

    Each band spans ten pounds a week from ``0-9.99`` to ``230-239.99`` plus an open ``240+`` band. Counts
    under 50 are suppressed (``NaN``). The shares are the published fractions of all non-recipients and of
    all unclaimed weekly expenditure; the published tables give no interval around any of these figures.

    Args:
        year: Financial year start; only the edition's year is published, so any other raises.
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per band with ``financial_year``, ``year_start``, ``year_ending``, ``band_gbp`` (as published),
        ``lower_gbp``, ``upper_gbp`` (``NaN`` for the open band), ``potentially_entitled_non_recipients``,
        ``total_weekly_unclaimed_gbp``, ``share_of_non_recipients`` and ``share_of_unclaimed_expenditure``.

    Raises:
        PensionCreditNotFoundError: If the edition or table cannot be found, or ``year`` is not published.
        PensionCreditValidationError: If a band or cell is unreadable or a share is outside 0 to 1.
    """
    title, sheet = _find_table(_load(force_refresh), _BY_BAND)
    label, start = _period_of(title)
    return _select_year(_with_year(_bands_from_sheet(sheet), label, start), year)


def list_tables(force_refresh: bool = False) -> pd.DataFrame:
    """The data tables in the latest workbook: sheet name and published title.

    Args:
        force_refresh: Bypass the page and workbook caches.

    Returns:
        One row per sheet that carries a ``Table N:`` title, with ``sheet`` and ``title``.
    """
    rows = [{"sheet": name, "title": title} for name, sheet in _load(force_refresh) if (title := _title_of(sheet))]
    return pd.DataFrame(rows, columns=["sheet", "title"])
