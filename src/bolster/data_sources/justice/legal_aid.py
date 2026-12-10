"""Legal aid in Northern Ireland: annual statistics from the Legal Services Agency NI (LSANI).

The Department of Justice publishes the annual legal aid statistics as OpenDocument
workbooks. Two bulletins cover each financial year:

- **Annual statistics** (published in May): applications granted and authorised expenditure
  by category of service (criminal courts, PACE advice and assistance, civil advice and
  assistance, representation lower and higher, exceptional funding), civil primary nature,
  Children Order cases and taxed expenditure.
- **Utilisation** (published in September): registered providers, authorised expenditure by
  provider type, solicitor firms by Local Government District (LGD), and applications granted
  by LGD of the assisted person and by deprivation quintile (NIMDM2017).

Editions up to March 2025 carried both sets of tables in one workbook; the March 2026 edition
split them across the two bulletins. Tables are found by their published title, never by
sheet name or table number, and the same measure names read every edition from March 2023
to the latest.

Meaning of the figures (from the workbooks' own notes):

* Counts are **applications granted**, not people or cases: one person can hold several
  grants, and one case can involve several certificates.
* Expenditure is **authorised expenditure in pounds**, rounded to the nearest pound
  (totals may differ by a few pounds), on a **financial year** (April to March) basis.
  Taxed expenditure is the part of civil higher representation and criminal Court of Appeal
  expenditure assessed by the Taxing Master.
* Criminal legal aid is administered by court tier and is shown alongside PACE advice and
  assistance; civil advice and assistance, representation and exceptional funding follow.
* Rows with ``is_total`` set are category or grand totals and rows with ``is_of_which`` set
  are subsets of the row above, so summing a column across rows double counts.
* By-LGD and by-deprivation tables exclude grants whose assisted person's postcode could not
  be assigned; those are included in the Northern Ireland total, so district rows do not sum
  to it. Population denominators in those tables are NISRA mid-year estimates published
  with the table.
* Suppressed or missing cells are ``NaN``, never zero.

Data Source:
    **Topic page**: https://www.justice-ni.gov.uk/topics/legal-aid-statistics

    The workbook URL embeds the release month, so it is scraped from each publication page
    (``.../publications/legal-aid-northern-ireland-annual-statistics-march-YYYY`` and
    ``.../publications/utilisation-legal-aid-northern-ireland-annual-statistics-march-YYYY``)
    and never guessed. Not in the NISRA PxStat API.

Update Frequency: Annual (May and September)

Geographic Coverage: Northern Ireland, and its 11 Local Government Districts for the
    utilisation tables.

Reference Period: Financial years 2019/20 onwards (a series of seven years in the latest edition).

Example:
    >>> from bolster.data_sources.justice import legal_aid
    >>> df = legal_aid.get_applications_granted()  # doctest: +SKIP
    >>> df[df.is_total & (df.category_of_service == "Grand Total")][["financial_year", "applications_granted"]].tail(1)  # doctest: +SKIP
      financial_year  applications_granted
    6        2025/26                 62627
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urljoin

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)
from odf.opendocument import load as load_ods
from odf.table import Table

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.geography import LGDS, UnknownLGDError, lgd_code, lgd_name
from bolster.utils.text import financial_year_label
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import _parse_value, _sheet_rows

logger = logging.getLogger(__name__)

BASE_URL = "https://www.justice-ni.gov.uk"
TOPIC_URL = f"{BASE_URL}/topics/legal-aid-statistics"

_ANNUAL = "annual"
_UTILISATION = "utilisation"
_SLUGS = {
    _ANNUAL: "legal-aid-northern-ireland-annual-statistics-march",
    _UTILISATION: "utilisation-legal-aid-northern-ireland-annual-statistics-march",
}

# Publication slugs end in the March that closes the financial year, e.g. "...-march-2026" is 2025/26
_PUBLICATION_HREF_RE = re.compile(rf"/publications/({_SLUGS[_UTILISATION]}|{_SLUGS[_ANNUAL]})-(\d{{4}})/?$")
_TABLE_TITLE_RE = re.compile(r"^Table\s+A?\d+\s*:\s*(.*)$", re.IGNORECASE)
_FINANCIAL_YEAR_RE = re.compile(r"^(\d{4})/(\d{2})$")
_NOTE_RE = re.compile(r"\s*\[\s*notes?\s*\d+(?:\s*(?:,|and|&)\s*\d+)*\s*\]", re.IGNORECASE)

_CACHE_TTL_HOURS = 24 * 30
_downloader = CachedDownloader("doj_lsani", timeout=60)

_KNOWN_LGDS = frozenset({d.name for d in LGDS} | {"Northern Ireland"})
_OUTSIDE_NI = "Outside Northern Ireland"
_TOTAL_LABELS = frozenset({"all", "total", "grand total"})


class LegalAidDataError(Exception):
    """Base exception for legal aid statistics errors."""


class LegalAidDataNotFoundError(LegalAidDataError):
    """Raised when a publication, workbook or table cannot be located."""


class LegalAidValidationError(LegalAidDataError):
    """Raised when parsed data fails validation."""


download_file = bind_download_file(_downloader, LegalAidDataNotFoundError, _CACHE_TTL_HOURS)


@dataclass(frozen=True)
class _YearTable:
    """A table with one value column per financial year."""

    bulletin: str
    title: str
    labels: tuple[str, ...]
    value: str


@dataclass(frozen=True)
class _CrossSection:
    """A single-year table keyed on an area; ``columns`` maps header patterns to output names."""

    bulletin: str
    title: str
    key: str
    columns: dict[str, str]


_APPLICATIONS_BY_AREA_COLUMNS = {
    r"^applications granted - criminal$": "applications_criminal",
    r"^applications granted - civil$": "applications_civil",
    r"^applications granted - total$": "applications_total",
}

_MEASURES: dict[str, _YearTable | _CrossSection] = {
    "applications_granted": _YearTable(
        _ANNUAL, r"^Applications granted, \d{4}/\d{2} to", ("category_of_service", "case_type"), "applications_granted"
    ),
    "authorised_expenditure": _YearTable(
        _ANNUAL,
        r"^Authorised expenditure, \d{4}/\d{2} to",
        ("category_of_service", "case_type"),
        "authorised_expenditure_gbp",
    ),
    "expenditure_by_provider_and_service": _YearTable(
        _ANNUAL,
        r"^Authorised expenditure by Provider Type, \d{4}/\d{2} to",
        ("provider_type", "category_of_service"),
        "authorised_expenditure_gbp",
    ),
    "civil_applications_by_nature": _YearTable(
        _ANNUAL,
        r"^Civil applications granted, by Primary Nature",
        ("category_of_service", "primary_nature"),
        "applications_granted",
    ),
    "civil_expenditure_by_nature": _YearTable(
        _ANNUAL,
        r"^Civil authorised expenditure, by Primary Nature",
        ("category_of_service", "primary_nature"),
        "authorised_expenditure_gbp",
    ),
    "children_order_applications": _YearTable(
        _ANNUAL,
        r"^Annual Children Order applications granted",
        ("public_private", "category_of_service", "primary_nature"),
        "applications_granted",
    ),
    "children_order_expenditure": _YearTable(
        _ANNUAL,
        r"^Annual Children Order authorised expenditure",
        ("public_private", "category_of_service", "primary_nature"),
        "authorised_expenditure_gbp",
    ),
    "taxed_expenditure": _YearTable(
        _ANNUAL, r"^Taxed expenditure, \d{4}/\d{2}", ("category_of_service", "case_type"), "taxed_expenditure_gbp"
    ),
    "civil_taxed_expenditure_by_nature": _YearTable(
        _ANNUAL,
        r"^Civil taxed expenditure, by Primary Nature",
        ("category_of_service", "primary_nature"),
        "taxed_expenditure_gbp",
    ),
    "registered_providers": _YearTable(
        _UTILISATION, r"^Registered Legal Aid Service Providers by Type", ("provider",), "registered_providers"
    ),
    "expenditure_by_provider_type": _YearTable(
        _UTILISATION,
        r"^Authorised expenditure by Provider Type, \d{4}/\d{2} to",
        ("provider_type",),
        "authorised_expenditure_gbp",
    ),
    "firms_by_lgd": _CrossSection(
        _UTILISATION,
        r"^Registered Solicitor Firms by Local Government District",
        "lgd",
        {
            r"^solicitor firms$": "solicitor_firms",
            r"^ni population$": "population",
            r"^firms per 100k population$": "firms_per_100k",
            r"^average distance to nearest firm\b": "average_distance_to_nearest_firm",
        },
    ),
    "applications_by_lgd": _CrossSection(
        _UTILISATION,
        r"^Applications granted, by Local Government District",
        "lgd",
        {
            **_APPLICATIONS_BY_AREA_COLUMNS,
            r"^ni population$": "population",
            r"^applications granted per 1,000 population - criminal$": "per_1000_criminal",
            r"^applications granted per 1,000 population - civil$": "per_1000_civil",
            r"^applications granted per 1,000 population - total$": "per_1000_total",
        },
    ),
    "applications_by_deprivation": _CrossSection(
        _UTILISATION, r"^Applications granted, by area of deprivation", "mdm_quintile", _APPLICATIONS_BY_AREA_COLUMNS
    ),
}

MEASURES: tuple[str, ...] = tuple(_MEASURES)


def _clean(text: str) -> str:
    """Strip footnote markers and collapse whitespace.

    Example:
        >>> _clean("Applications granted, by LGD, 2025/26 [note1] [note 6]")
        'Applications granted, by LGD, 2025/26'
    """
    return re.sub(r"\s+", " ", _NOTE_RE.sub("", text)).strip()


def _amount(text: str) -> float:
    """Parse a count or a ``£`` amount; suppressed and blank cells are NaN.

    Example:
        >>> _amount("£1,234")
        1234.0
        >>> import math
        >>> math.isnan(_amount("-"))
        True
    """
    return _parse_value(text.replace("£", ""))


def _year_start(label: str) -> int | None:
    """Starting year of a financial year label such as ``2025/26``, or None.

    Example:
        >>> _year_start("2025/26")
        2025
        >>> _year_start("Total") is None
        True
    """
    match = _FINANCIAL_YEAR_RE.match(_clean(label))
    return int(match.group(1)) if match else None


def list_editions(force_refresh: bool = False) -> pd.DataFrame:
    """List the legal aid bulletins linked from the DoJ legal aid statistics topic page.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        DataFrame with ``bulletin`` (``annual`` or ``utilisation``), ``year_start``,
        ``financial_year`` and ``url`` columns, newest first.

    Raises:
        LegalAidDataNotFoundError: If the topic page cannot be fetched or links no bulletin.
    """
    try:
        soup = fetch_soup(TOPIC_URL, force_refresh=force_refresh)
    except Exception as e:
        raise LegalAidDataNotFoundError(f"Failed to fetch topic page {TOPIC_URL}: {e}") from e

    records: dict[tuple[str, int], dict[str, object]] = {}
    for link in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", link["href"])
        match = _PUBLICATION_HREF_RE.search(href)
        if not match:
            continue
        bulletin = _UTILISATION if match.group(1) == _SLUGS[_UTILISATION] else _ANNUAL
        year_start = int(match.group(2)) - 1
        records.setdefault(
            (bulletin, year_start),
            {
                "bulletin": bulletin,
                "year_start": year_start,
                "financial_year": financial_year_label(year_start),
                "url": urljoin(BASE_URL, href),
            },
        )

    if not records:
        raise LegalAidDataNotFoundError(f"No legal aid statistics publication linked from {TOPIC_URL}")

    return pd.DataFrame(list(records.values())).sort_values("year_start", ascending=False).reset_index(drop=True)


def _publication_url(bulletin: str, year: int) -> str:
    """Publication page for a bulletin and the financial year starting in ``year``."""
    return f"{BASE_URL}/publications/{_SLUGS[bulletin]}-{year + 1}"


def find_publication(
    bulletin: str = _ANNUAL, year: int | None = None, force_refresh: bool = False
) -> dict[str, object]:
    """Locate a bulletin's publication page.

    Args:
        bulletin: ``"annual"`` or ``"utilisation"``.
        year: Start of the financial year, e.g. ``2025`` for 2025/26. ``None`` takes the newest
            edition of that bulletin linked from the topic page.
        force_refresh: Bypass the page cache.

    Returns:
        Mapping with ``bulletin``, ``year_start``, ``financial_year`` and ``url``. For an explicit
        ``year`` the page address follows the publisher's slug convention and is only confirmed
        when its workbook is fetched.

    Raises:
        ValueError: If ``bulletin`` is not known.
        LegalAidDataNotFoundError: If ``year`` is None and no such bulletin is linked.
    """
    if bulletin not in _SLUGS:
        raise ValueError(f"Unknown bulletin {bulletin!r}; expected one of {sorted(_SLUGS)}")
    if year is not None:
        return {
            "bulletin": bulletin,
            "year_start": year,
            "financial_year": financial_year_label(year),
            "url": _publication_url(bulletin, year),
        }
    editions = list_editions(force_refresh=force_refresh)
    editions = editions[editions.bulletin == bulletin]
    if editions.empty:
        raise LegalAidDataNotFoundError(f"No {bulletin} legal aid bulletin is linked from {TOPIC_URL}")
    return editions.iloc[0].to_dict()


def get_data_file_url(publication_url: str, force_refresh: bool = False) -> str:
    """Find the ODS workbook attached to a publication page.

    Args:
        publication_url: Publication page URL.
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the ODS workbook. When a page carries several, the one whose file name
        contains ``tables`` is taken.

    Raises:
        LegalAidDataNotFoundError: If the page is missing, has no ODS attachment, or is ambiguous.
    """
    try:
        links = [link["url"] for link in scrape_file_links(publication_url, ".ods", BASE_URL, force_refresh)]
    except Exception as e:
        raise LegalAidDataNotFoundError(f"Failed to fetch publication page {publication_url}: {e}") from e

    if len(links) > 1:
        links = [url for url in links if "tables" in url.lower()]
    if len(links) != 1:
        raise LegalAidDataNotFoundError(f"Expected one ODS workbook on {publication_url}, found {len(links)}")
    return links[0]


@dataclass(frozen=True)
class _SheetTable:
    """One worksheet table: its published title, header cells and body rows."""

    title: str
    header: list[str]
    body: list[list[str]]


def _read_tables(path: Path) -> list[_SheetTable]:
    """Read every worksheet that opens with a ``Table ...:`` title row.

    Raises:
        LegalAidDataError: If the workbook cannot be read.
    """
    try:
        doc = load_ods(str(path))
    except Exception as e:
        raise LegalAidDataError(f"Failed to read workbook {path}: {e}") from e

    tables = []
    for sheet in doc.spreadsheet.getElementsByType(Table):
        rows = _sheet_rows(sheet)
        title_at = next((i for i, row in enumerate(rows) if _TABLE_TITLE_RE.match(row[0])), None)
        if title_at is None:
            continue
        match = cast("re.Match[str]", _TABLE_TITLE_RE.match(rows[title_at][0]))
        rest = rows[title_at + 1 :]
        header_at = next((i for i, row in enumerate(rest) if len(row) > 1), None)
        if header_at is None:
            continue
        tables.append(
            _SheetTable(
                title=_clean(match.group(1)),
                header=[_clean(cell) for cell in rest[header_at]],
                body=[row for row in rest[header_at + 1 :] if len(row) > 1],
            )
        )
    return tables


def list_tables(bulletin: str = _ANNUAL, year: int | None = None, force_refresh: bool = False) -> list[str]:
    """List the table titles in a bulletin's workbook.

    Args:
        bulletin: ``"annual"`` or ``"utilisation"``.
        year: Start of the financial year. ``None`` takes the newest edition.
        force_refresh: Bypass the caches.

    Returns:
        Table titles in workbook order, without the table number or footnote markers.
    """
    publication = find_publication(bulletin, year, force_refresh)
    url = get_data_file_url(str(publication["url"]), force_refresh)
    return [t.title for t in _read_tables(download_file(url, force_refresh=force_refresh))]


def _year_columns(header: list[str]) -> list[int]:
    """Indexes of the financial year columns in a header row."""
    return [i for i, cell in enumerate(header) if _year_start(cell) is not None]


def _is_total(labels: list[str]) -> bool:
    return any(label.lower() in _TOTAL_LABELS or label.lower().endswith(" total") for label in labels)


def _parse_year_table(table: _SheetTable, spec: _YearTable) -> pd.DataFrame:
    columns = _year_columns(table.header)
    if not columns or columns != list(range(columns[0], columns[0] + len(columns))) or columns[0] != len(spec.labels):
        raise LegalAidValidationError(
            f"Table {table.title!r} does not have {len(spec.labels)} label columns then financial years: {table.header}"
        )
    records = []
    for row in table.body:
        row = row + [""] * (len(table.header) - len(row))
        labels = [_clean(cell) for cell in row[: len(spec.labels)]]
        for col in columns:
            records.append(
                {
                    **dict(zip(spec.labels, labels, strict=True)),
                    "financial_year": table.header[col],
                    "year_start": _year_start(table.header[col]),
                    spec.value: _amount(row[col]),
                    "is_total": _is_total(labels),
                    "is_of_which": any(label.lower().startswith("of which") for label in labels),
                }
            )
    return pd.DataFrame(records).astype({"year_start": int})


def _area_key(label: str, key: str) -> tuple[str, object]:
    """Normalise the row label of an LGD or deprivation table into ``(label, code-or-quintile)``."""
    if label.lower().startswith(("total", "northern ireland")):
        return ("Northern Ireland", None)
    if key == "lgd" and label.lower() == "outside ni":
        return (_OUTSIDE_NI, None)
    if key == "lgd":
        try:
            code = lgd_code(label)
        except UnknownLGDError as e:
            raise LegalAidValidationError(f"Unrecognised district {label!r}") from e
        return (lgd_name(code), code)
    match = re.match(r"^quintile\s+([1-5])\b", label, re.IGNORECASE)
    if not match:
        raise LegalAidValidationError(f"Unrecognised deprivation quintile {label!r}")
    return (label, int(match.group(1)))


def _parse_cross_section(table: _SheetTable, spec: _CrossSection) -> pd.DataFrame:
    positions: dict[str, int] = {}
    for pattern, name in spec.columns.items():
        found = [i for i, cell in enumerate(table.header) if i and re.match(pattern, cell.lower())]
        if len(found) != 1:
            raise LegalAidValidationError(
                f"Column {name!r} not found exactly once in table {table.title!r}: {table.header}"
            )
        positions[name] = found[0]

    records = []
    for row in table.body:
        row = row + [""] * (len(table.header) - len(row))
        label, code = _area_key(_clean(row[0]), spec.key)
        record: dict[str, object] = (
            {"lgd": label, "lgd_code": code} if spec.key == "lgd" else {"mdm_label": label, "mdm_quintile": code}
        )
        record.update({name: _amount(row[col]) for name, col in positions.items()})
        records.append(record)
    df = pd.DataFrame(records)
    if spec.key == "mdm_quintile":
        df["mdm_quintile"] = df["mdm_quintile"].astype("Int64")
    return df


def parse_legal_aid_file(path: Path, measure: str) -> pd.DataFrame:
    """Parse one measure out of a legal aid workbook, finding its table by title.

    Args:
        path: Path to a downloaded workbook.
        measure: One of :data:`MEASURES`.

    Returns:
        Tidy DataFrame. Year-based measures have the label columns, ``financial_year``,
        ``year_start``, the value column, ``is_total`` and ``is_of_which``. Area measures have
        ``lgd`` and ``lgd_code`` (or ``mdm_label`` and ``mdm_quintile``) and the published columns.

    Raises:
        ValueError: If ``measure`` is not known.
        LegalAidDataNotFoundError: If the workbook has no table with the measure's title and layout.
        LegalAidValidationError: If a matched table does not have the expected columns.
    """
    if measure not in _MEASURES:
        raise ValueError(f"Unknown measure {measure!r}; expected one of {list(MEASURES)}")
    spec = _MEASURES[measure]
    pattern = re.compile(spec.title, re.IGNORECASE)
    for table in _read_tables(path):
        if not pattern.search(table.title):
            continue
        if isinstance(spec, _YearTable):
            columns = _year_columns(table.header)
            if not columns or columns[0] != len(spec.labels):
                continue
            return _parse_year_table(table, spec)
        return _parse_cross_section(table, spec)
    raise LegalAidDataNotFoundError(f"No table matching {spec.title!r} in {path}")


def get_latest_data(measure: str, year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Fetch one legal aid measure from the newest, or a named, edition.

    Args:
        measure: One of :data:`MEASURES`.
        year: Start of the financial year the edition closes, e.g. ``2025`` for the bulletin to
            March 2026. ``None`` takes the newest edition of the bulletin that carries the measure.
            For an explicit year both bulletins of that year are searched.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame as described in :func:`parse_legal_aid_file`; ``attrs`` hold the
        ``publication_url`` and ``source_url`` it came from.

    Raises:
        ValueError: If ``measure`` is not known.
        LegalAidDataNotFoundError: If no edition for ``year`` carries the measure. No other
            edition is substituted; the pages checked are named.
    """
    if measure not in _MEASURES:
        raise ValueError(f"Unknown measure {measure!r}; expected one of {list(MEASURES)}")
    primary = _MEASURES[measure].bulletin
    bulletins = [primary] if year is None else [primary, next(b for b in _SLUGS if b != primary)]

    problems: list[str] = []
    for bulletin in bulletins:
        try:
            publication = find_publication(bulletin, year, force_refresh)
            page = str(publication["url"])
            url = get_data_file_url(page, force_refresh)
            df = parse_legal_aid_file(download_file(url, force_refresh=force_refresh), measure)
        except LegalAidDataNotFoundError as e:
            problems.append(f"{bulletin}: {e}")
            continue
        logger.info("Legal aid %s from %s (%s)", measure, page, url)
        df.attrs.update({"publication_url": page, "source_url": url})
        return df
    raise LegalAidDataNotFoundError(f"Measure {measure!r} not published for {year or 'the latest edition'}: {problems}")


def get_applications_granted(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Applications granted by category of service and case type, by financial year."""
    return get_latest_data("applications_granted", year, force_refresh)


def get_authorised_expenditure(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Authorised expenditure in pounds by category of service and case type, by financial year."""
    return get_latest_data("authorised_expenditure", year, force_refresh)


def get_applications_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Applications granted in one financial year by the assisted person's LGD, with population and published rates."""
    return get_latest_data("applications_by_lgd", year, force_refresh)


def get_firms_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Registered solicitor firms by LGD with population and average distance to the nearest firm."""
    return get_latest_data("firms_by_lgd", year, force_refresh)


def get_applications_by_deprivation(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Applications granted in one financial year by NIMDM2017 deprivation quintile."""
    return get_latest_data("applications_by_deprivation", year, force_refresh)


def validate_data(df: pd.DataFrame) -> bool:
    """Validate a frame from :func:`get_latest_data`.

    Args:
        df: Frame to check.

    Returns:
        ``True`` if all checks pass.

    Raises:
        LegalAidValidationError: If empty, an LGD frame lacks a district, or a count or amount is negative.
    """
    if df is None or df.empty:
        raise LegalAidValidationError("Legal aid DataFrame is empty")
    if "lgd" in df.columns and not _KNOWN_LGDS <= set(df["lgd"]) <= _KNOWN_LGDS | {_OUTSIDE_NI}:
        raise LegalAidValidationError(
            f"Districts differ from the 11 LGDs plus Northern Ireland: {sorted(set(df['lgd']))}"
        )
    numeric = df.select_dtypes("number").drop(columns=["year_start", "mdm_quintile"], errors="ignore")
    if (numeric < 0).any().any():
        raise LegalAidValidationError("Negative counts or amounts")
    return True


def validate_totals(df: pd.DataFrame) -> bool:
    """Check that the grand total equals criminal plus civil in each financial year.

    Applies to the ``applications_granted`` and ``authorised_expenditure`` frames, whose
    totals are published in the same table. Counts must match exactly and amounts to within
    five pounds of rounding.

    Args:
        df: Frame from :func:`get_applications_granted` or :func:`get_authorised_expenditure`.

    Returns:
        ``True`` if every year reconciles.

    Raises:
        LegalAidValidationError: If the frame has no such value column or a year does not reconcile.
    """
    value = next((c for c in ("applications_granted", "authorised_expenditure_gbp") if c in df.columns), None)
    if value is None or not {"category_of_service", "case_type"} <= set(df.columns):
        raise LegalAidValidationError("validate_totals needs an applications or expenditure frame by case type")
    tolerance = 0.0 if value == "applications_granted" else 5.0
    top = df[df.case_type == "All"].pivot_table(index="financial_year", columns="category_of_service", values=value)
    missing = {"Grand Total", "Criminal Total", "Civil Total"} - set(top.columns)
    if missing:
        raise LegalAidValidationError(f"Totals rows not found: {sorted(missing)}")
    gap = (top["Grand Total"] - top["Criminal Total"] - top["Civil Total"]).abs()
    if (gap > tolerance).any():
        raise LegalAidValidationError(
            f"Grand total differs from criminal plus civil in: {sorted(gap[gap > tolerance].index)}"
        )
    return True
