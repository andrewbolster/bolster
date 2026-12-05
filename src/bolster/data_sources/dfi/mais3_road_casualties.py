"""Clinically seriously injured (MAIS 3+) road casualties in Northern Ireland (Department for Infrastructure).

A research series from the Department for Infrastructure (DfI) with NISRA that links hospital admissions for
road traffic collisions to the Abbreviated Injury Scale (AIS). A casualty is **MAIS 3+** when the most severe
injury recorded on admission scores 3 or more on the AIS ("serious" or worse). Every vintage re-publishes the
whole history from 1999.

Data is published only as a spreadsheet (no PxStat matrix); this module scrapes the article page for the newest
publication, finds the ``.xlsx`` on it and reads these tables, located by their titles:

- :func:`get_admissions_by_severity` - hospital admissions by AIS severity, 1999-2024.
- :func:`get_mais3_vs_police` - admissions and MAIS 3+ beside the PSNI-reported serious injuries, 1999-2024.
- :func:`get_by_sex` - the three measures by sex (PSNI from 2002).
- :func:`get_by_age` - the three measures by age band (PSNI from 2002).
- :func:`get_by_road_user` - MAIS 3+ by road user type, 1999-2024.
- :func:`get_road_user_comparison` - MAIS 3+ beside PSNI serious injuries by road user type for the
  most recent five years.

The three-year rolling averages and the age-by-sex proportions in the workbook are not read; they can be derived
from the annual counts.

Data Source:
    **Article page**: https://www.infrastructure-ni.gov.uk/articles/clinically-serious-injured-mais-3-road-casualties-northern-ireland

    The newest publication page linked from the article carries the workbook.

Update Frequency: Annual
Geographic Coverage: Northern Ireland only (no district breakdown is published)
Reference Period: Calendar years 1999 onwards (the year of admission)

Definitions and caveats:
    - MAIS 3+ is a clinical severity score. The PSNI "serious injury" counted in
      :mod:`bolster.data_sources.psni.road_traffic_collisions` is a police-recorded severity category (a police
      judgement, not a clinical score). The two are different measures of
      different casualties, so they must not be summed or treated as the same quantity.
    - Hospital admissions are admissions, not people: one patient can be admitted more than once for the same
      collision (the publisher expects such cases to be very small).
    - For admissions and MAIS 3+ the age is the age at the start of the admission; for PSNI serious injuries it
      is the age at the time of the collision.
    - The sex and age tables hold PSNI figures from 2002 only (the workbook notes the Department holds PSNI data from
      2002); earlier PSNI cells are blank in the source and are omitted, not set to zero.
      The headline PSNI series in :func:`get_mais3_vs_police` starts in 1999.
    - The workbook applies no suppression or rounding: small counts, including zeros, are published as they are.
    - The road-user categories differ between tables: the 1999-2024 table separates ``other`` and ``unknown``;
      the five-year comparison merges them as ``other_unknown``.

Example:
    >>> from bolster.data_sources.dfi import mais3_road_casualties
    >>> df = mais3_road_casualties.get_mais3_vs_police()  # doctest: +SKIP
    >>> {"year", "admissions", "mais3_plus", "police_serious_injuries"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from collections.abc import Callable, Sequence
from typing import cast
from urllib.parse import urljoin

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import parse_sheet
from bolster.utils.web import fetch_soup, scrape_file_links

logger = logging.getLogger(__name__)

BASE_URL = "https://www.infrastructure-ni.gov.uk"

# Article page listing every vintage of the series
INDEX_URL = f"{BASE_URL}/articles/clinically-serious-injured-mais-3-road-casualties-northern-ireland"

_PUBLICATION_PATH = "/publications/clinically-serious-injured-mais-3-road-casualties-northern-ireland-"
# Publication slugs end ``<first year>-<last year>`` with an optional ``-<n>`` re-publication suffix
_SLUG_YEARS = re.compile(r"-(\d{4})-(\d{4})(?:-\d+)?/?$")

_downloader = CachedDownloader("dfi_mais3_workbook", timeout=120)


class Mais3Error(Exception):
    """Base exception for the MAIS 3+ road casualty series."""


class Mais3DataNotFoundError(Mais3Error):
    """Raised when a publication, the workbook or a table in it cannot be located."""


class Mais3ValidationError(Mais3Error):
    """Raised when parsed data fails validation."""


# download_file(url, cache_ttl_hours=24*7, force_refresh=False) -> Path
download_file = bind_download_file(_downloader, Mais3DataNotFoundError, 24 * 7)


# --------------------------------------------------------------------------------------
# Publication discovery
# --------------------------------------------------------------------------------------
def list_publications(index_url: str = INDEX_URL, force_refresh: bool = False) -> list[dict]:
    """List the published vintages of the series, newest first.

    Args:
        index_url: URL of the article page that links every vintage.
        force_refresh: Bypass the page cache.

    Returns:
        ``{"end_year": int, "page_url": str}`` dicts ordered by ``end_year`` descending.

    Raises:
        Mais3DataNotFoundError: If the page cannot be fetched or links no dated publication.
    """
    try:
        soup = fetch_soup(index_url, force_refresh=force_refresh)
    except Exception as exc:
        raise Mais3DataNotFoundError(f"Failed to fetch {index_url}: {exc}") from exc

    found: dict[int, str] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = str(anchor["href"])
        if _PUBLICATION_PATH not in href.lower():
            continue
        match = _SLUG_YEARS.search(href.lower())
        if match:
            found.setdefault(int(match.group(2)), urljoin(BASE_URL, href))

    if not found:
        raise Mais3DataNotFoundError(f"No dated MAIS 3+ publications linked from {index_url}")
    return [{"end_year": year, "page_url": found[year]} for year in sorted(found, reverse=True)]


def find_publication_xlsx(page_url: str, force_refresh: bool = False) -> str:
    """Find the accompanying ``.xlsx`` workbook linked from a publication page.

    Args:
        page_url: URL of one publication page.
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the workbook.

    Raises:
        Mais3DataNotFoundError: If the page cannot be fetched or links no ``.xlsx``.
    """
    try:
        links = scrape_file_links(page_url, ".xlsx", base_url=BASE_URL, force_refresh=force_refresh)
    except Exception as exc:
        raise Mais3DataNotFoundError(f"Failed to fetch publication page {page_url}: {exc}") from exc
    if not links:
        raise Mais3DataNotFoundError(f"No .xlsx workbook linked from {page_url}")
    return links[0]["url"]


def get_latest_publication_url(index_url: str = INDEX_URL, force_refresh: bool = False) -> tuple[str, int]:
    """Workbook URL and last data year of the newest publication.

    Args:
        index_url: URL of the article page.
        force_refresh: Bypass the page cache.

    Returns:
        ``(workbook_url, end_year)``.

    Raises:
        Mais3DataNotFoundError: If the newest publication has no workbook. Older vintages are not substituted.
    """
    newest = list_publications(index_url, force_refresh=force_refresh)[0]
    url = find_publication_xlsx(newest["page_url"], force_refresh=force_refresh)
    logger.info(f"MAIS 3+ workbook for data to {newest['end_year']}: {url}")
    return url, newest["end_year"]


# --------------------------------------------------------------------------------------
# Table location and cell helpers
# --------------------------------------------------------------------------------------
class _Table:
    """A titled table found in the workbook: its title and the rows beneath it (``header=None`` frame)."""

    def __init__(self, title: str, rows: pd.DataFrame):
        self.title = title
        self.rows = rows


def _txt(value) -> str:
    return "" if pd.isna(value) else " ".join(str(value).split())


def _norm(value) -> str:
    """Lower-case text with whitespace collapsed and ``*`` footnote markers removed."""
    return _txt(value).replace("*", "").lower()


def _is_year(value) -> bool:
    """True for a bare four-digit year cell (``2024``, ``2024.0`` or ``"2024"``)."""
    if isinstance(value, bool) or pd.isna(value):
        return False
    try:
        number = float(str(value).strip())
    except ValueError:
        return False
    return number.is_integer() and 1900 <= number <= 2100


def _number(value, where: str) -> float | None:
    """A numeric cell as float; ``None`` for a blank. Anything else is a structural error."""
    if pd.isna(value) or _txt(value) == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise Mais3ValidationError(f"Non-numeric cell {value!r} in {where}") from exc


def _titles(sheet: pd.DataFrame) -> list[tuple[int, str]]:
    """``(row, title)`` for each ``Table ...:`` title in column 0; titles can wrap over following rows."""
    out = []
    for row in range(len(sheet)):
        text = _txt(sheet.iat[row, 0])
        if not re.match(r"table\s+\w+\s*:", text, flags=re.IGNORECASE):
            continue
        parts = [text]
        nxt = row + 1
        while nxt < len(sheet) and _txt(sheet.iat[nxt, 0]) and sheet.iloc[nxt, 1:].isna().all():
            parts.append(_txt(sheet.iat[nxt, 0]))
            nxt += 1
        out.append((nxt, " ".join(parts)))
    return out


def _block(sheet: pd.DataFrame, start: int) -> pd.DataFrame:
    """Rows from ``start`` to the first blank row or footnote/navigation row."""
    while start < len(sheet) and sheet.iloc[start].isna().all():
        start += 1
    end = start
    while end < len(sheet):
        first = _txt(sheet.iat[end, 0])
        if sheet.iloc[end].isna().all() or re.match(r"(\*|note|home\b|table\s+\w+\s*:)", first, flags=re.IGNORECASE):
            break
        end += 1
    block = sheet.iloc[start:end]
    return block.dropna(how="all").reset_index(drop=True)


def _find_table(
    workbook: pd.ExcelFile,
    includes: Sequence[str],
    excludes: Sequence[str] = (),
    accept: Callable[[pd.DataFrame], bool] | None = None,
) -> _Table:
    """Find the table whose title contains every ``includes`` phrase and none of ``excludes``.

    ``accept`` may veto a candidate by its rows (used where two tables share a title and differ in layout).

    Raises:
        Mais3DataNotFoundError: If no table matches.
    """
    for name in workbook.sheet_names:
        sheet = parse_sheet(workbook, str(name), header=None, keep_default_na=False, na_values=[""])
        for start, title in _titles(sheet):
            lowered = _norm(title)
            if not all(p in lowered for p in includes) or any(p in lowered for p in excludes):
                continue
            rows = _block(sheet, start)
            if rows.empty or (accept is not None and not accept(rows)):
                continue
            return _Table(title, rows)
    raise Mais3DataNotFoundError(f"No table titled with {list(includes)} (excluding {list(excludes)}) in the workbook")


def _starts_with_year(rows: pd.DataFrame) -> bool:
    """Accept a table whose first data row is keyed by a single calendar year."""
    return any(_is_year(v) for v in rows.iloc[:, 0])


def _columns_by_header(header: pd.Series, wanted: dict[str, str], where: str) -> dict[int, str]:
    """Map column index to output name for each wanted header (matched on normalised text)."""
    found: dict[int, str] = {}
    for idx, cell in enumerate(header):
        key = _norm(cell).replace(" ", "")
        if key in wanted:
            found[idx] = wanted[key]
    missing = set(wanted.values()) - set(found.values())
    if missing:
        raise Mais3ValidationError(f"{where}: missing columns {sorted(missing)}")
    return found


def _year_rows(rows: pd.DataFrame, columns: dict[int, str], where: str) -> pd.DataFrame:
    """Data rows keyed by year, as ``year`` plus the named columns; blank cells stay ``NaN``."""
    records = []
    for _, row in rows.iterrows():
        if not _is_year(row.iloc[0]):
            continue
        record: dict[str, float | int | None] = {"year": int(float(row.iloc[0]))}
        for idx, name in columns.items():
            record[name] = _number(row.iloc[idx], f"{where} {record['year']} {name}")
        records.append(record)
    if not records:
        raise Mais3DataNotFoundError(f"{where}: no year rows found")
    return pd.DataFrame(records)


def _measure(label: str) -> str:
    """Canonical measure name for a column-group or row-group label."""
    text = _norm(label)
    if "admission" in text:
        return "admissions"
    if "mais" in text:
        return "mais3_plus"
    if "psni" in text:
        return "police_serious_injuries"
    raise Mais3ValidationError(f"Unrecognised measure label {label!r}")


def _snake(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _norm(label)).strip("_")


def _open(force_refresh: bool) -> pd.ExcelFile:
    url, _ = get_latest_publication_url(force_refresh=force_refresh)
    return load_workbook(url, download_file, force_refresh=force_refresh)


def _check_total(df: pd.DataFrame, parts: list[str], total: str, where: str) -> None:
    """Raise unless ``parts`` sum to ``total`` row by row (rows with a blank part are skipped)."""
    complete = df.dropna(subset=[*parts, total])
    off = complete[complete[parts].sum(axis=1) != complete[total]]
    if not off.empty:
        raise Mais3ValidationError(f"{where}: components do not sum to the published total in {len(off)} row(s)")


# --------------------------------------------------------------------------------------
# Accessors
# --------------------------------------------------------------------------------------
def get_admissions_by_severity(force_refresh: bool = False) -> pd.DataFrame:
    """Hospital admissions for road traffic collisions by Abbreviated Injury Scale severity.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``year`` (calendar year of admission), ``mais_1_2``, ``mais_3_plus``, ``mais_unknown``
        and ``total`` (all admissions).

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If cells are non-numeric, duplicated, negative or the severities do not sum to the total.
    """
    table = _find_table(
        _open(force_refresh), ["admissions to hospital", "severity of injury"], accept=_starts_with_year
    )
    header = table.rows.iloc[0]
    columns = _columns_by_header(
        header,
        {"mais1-2": "mais_1_2", "mais3+": "mais_3_plus", "maisunknown": "mais_unknown", "total": "total"},
        "admissions by severity",
    )
    df = _year_rows(table.rows, columns, "admissions by severity")
    _check_total(df, ["mais_1_2", "mais_3_plus", "mais_unknown"], "total", "admissions by severity")
    validate_data(df, key=["year"])
    return df[["year", "mais_1_2", "mais_3_plus", "mais_unknown", "total"]]


def get_mais3_vs_police(force_refresh: bool = False) -> pd.DataFrame:
    """Hospital admissions and MAIS 3+ casualties beside PSNI-reported serious injuries.

    The PSNI column is the police-recorded serious injury count (see the module notes): it is a different
    definition from MAIS 3+ and the columns must not be added together.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``year``, ``admissions``, ``mais3_plus``, ``police_serious_injuries`` and
        ``mais3_share_of_admissions`` (``mais3_plus`` divided by ``admissions``).

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If cells are non-numeric, duplicated or negative.
    """
    table = _find_table(
        _open(force_refresh),
        ["admissions to hospital", "psni reported serious injuries"],
        accept=_starts_with_year,
    )
    columns = _columns_by_header(
        table.rows.iloc[0],
        {"numberofadmissions": "admissions", "mais3+": "mais3_plus", "psniseriousinjuries": "police_serious_injuries"},
        "admissions versus police",
    )
    df = _year_rows(table.rows, columns, "admissions versus police")
    validate_data(df, key=["year"])
    df["mais3_share_of_admissions"] = df["mais3_plus"] / df["admissions"]
    return df[["year", "admissions", "mais3_plus", "police_serious_injuries", "mais3_share_of_admissions"]]


def get_by_sex(force_refresh: bool = False) -> pd.DataFrame:
    """Admissions, MAIS 3+ casualties and PSNI serious injuries by sex, per year.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        Long DataFrame with ``year``, ``measure`` (``admissions``, ``mais3_plus`` or ``police_serious_injuries``),
        ``sex`` (``male`` or ``female``) and ``count``. PSNI rows start in 2002; earlier cells are blank in the
        source and omitted. The two sexes can sum to one less than the published total (2003 admissions: 1,260 +
        604 against 1,865); the remainder is not attributed to either sex.

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If the layout is not as expected or cells are non-numeric.
    """
    table = _find_table(_open(force_refresh), ["psni reported serious injuries", "by sex"], excludes=["by age"])
    rows = table.rows
    group_row, sub_row = rows.iloc[0], rows.iloc[1]
    groups: dict[int, str] = {}
    current = ""
    for idx in range(1, len(group_row)):
        if _txt(group_row.iloc[idx]):
            current = _measure(_txt(group_row.iloc[idx]))
        groups[idx] = current
    columns: dict[int, tuple[str, str]] = {}
    for idx in range(1, len(sub_row)):
        label = _norm(sub_row.iloc[idx])
        if label in {"male", "female", "total"} and groups.get(idx):
            columns[idx] = (groups[idx], label)
    if len({m for m, _ in columns.values()}) != 3:
        raise Mais3ValidationError("Sex table: expected admissions, MAIS 3+ and PSNI column groups")

    records = []
    for _, row in rows.iloc[2:].iterrows():
        if not _is_year(row.iloc[0]):
            continue
        year = int(float(row.iloc[0]))
        wide: dict[tuple[str, str], float | None] = {
            key: _number(row.iloc[idx], f"sex table {year} {key}") for idx, key in columns.items()
        }
        for measure in {m for m, _ in columns.values()}:
            male, female = wide.get((measure, "male")), wide.get((measure, "female"))
            if male is None and female is None:
                continue
            if male is None or female is None:
                raise Mais3ValidationError(f"Sex table: {measure} {year} has only one sex published")
            records += [
                {"year": year, "measure": measure, "sex": "male", "count": male},
                {"year": year, "measure": measure, "sex": "female", "count": female},
            ]
    df = pd.DataFrame(records)
    validate_data(df, key=["year", "measure", "sex"])
    return df


def get_by_age(force_refresh: bool = False) -> pd.DataFrame:
    """Admissions, MAIS 3+ casualties and PSNI serious injuries by age band, per year.

    Age is the age at the start of the admission for admissions and MAIS 3+, and at the time of the
    collision for PSNI serious injuries.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        Long DataFrame with ``year``, ``measure`` (``admissions``, ``mais3_plus`` or ``police_serious_injuries``),
        ``age_band`` (as published, e.g. ``"0-9"``, ``"70+"``) and ``count``. PSNI rows start in 2002; earlier
        cells are blank in the source and omitted. The bands can sum to less than the published total (for
        example PSNI 2014: 705 against 710) because casualties of unrecorded age are in the total only; the
        published ``Total`` row is not returned.

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If the layout is not as expected, cells are non-numeric or the age bands exceed
            the published total.
    """
    table = _find_table(
        _open(force_refresh),
        ["psni reported serious injuries", "by age"],
        excludes=["sex"],
    )
    rows = table.rows
    year_cols: dict[int, int] = {}
    for idx in range(2, rows.shape[1]):
        if _is_year(rows.iat[0, idx]):
            year_cols[idx] = int(float(rows.iat[0, idx]))
        elif year_cols:
            break  # the period-total column that follows the annual columns
    if not year_cols:
        raise Mais3ValidationError("Age table: no year columns in the header")

    records = []
    measure = ""
    for _, row in rows.iloc[1:].iterrows():
        if _txt(row.iloc[0]):
            measure = _measure(_txt(row.iloc[0]))
        band = _txt(row.iloc[1])
        if not measure or not band or band.startswith("%"):
            continue
        for idx, year in year_cols.items():
            value = _number(row.iloc[idx], f"age table {measure} {band} {year}")
            if value is not None:
                records.append({"year": year, "measure": measure, "age_band": band, "count": value})
    if not records:
        raise Mais3DataNotFoundError("Age table: no counts found")
    long = pd.DataFrame(records)
    is_total = long["age_band"].str.lower() == "total"
    totals, bands = long[is_total], long[~is_total]
    summed = bands.groupby(["year", "measure"])["count"].sum()
    published = totals.set_index(["year", "measure"])["count"]
    aligned = summed.reindex(published.index)
    if aligned.isna().any() or (aligned > published).any():
        raise Mais3ValidationError("Age table: age bands exceed, or are missing against, the published total")
    df = bands.reset_index(drop=True)
    validate_data(df, key=["year", "measure", "age_band"])
    return df


def get_by_road_user(force_refresh: bool = False) -> pd.DataFrame:
    """MAIS 3+ casualties by road user type, per year.

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        Long DataFrame with ``year``, ``road_user`` (``pedestrian``, ``pedal_cyclist``, ``motor_cyclist``, ``car``,
        ``other``, ``unknown``) and ``mais3_plus``.

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If cells are non-numeric, duplicated or the types do not sum to the published total.
    """
    table = _find_table(
        _open(force_refresh),
        ["number of mais 3+ casualties by road user type"],
        accept=_starts_with_year,
    )
    header = table.rows.iloc[0]
    columns = {i: _snake(c) for i, c in enumerate(header) if i > 0 and _txt(c)}
    if "total" not in columns.values() or len(columns) < 3:
        raise Mais3ValidationError("Road user table: header lacks road user columns and a total")
    wide = _year_rows(table.rows, columns, "road user table")
    parts = [c for c in wide.columns if c not in {"year", "total"}]
    _check_total(wide, parts, "total", "road user table")
    long = wide.melt(id_vars="year", value_vars=parts, var_name="road_user", value_name="mais3_plus")
    validate_data(long, key=["year", "road_user"])
    return long.sort_values(["year", "road_user"]).reset_index(drop=True)


def get_road_user_comparison(force_refresh: bool = False) -> pd.DataFrame:
    """MAIS 3+ casualties beside PSNI serious injuries by road user type, summed over the table's period.

    The table covers the most recent five years of the vintage (the period is read from its title). Road users
    are grouped differently from :func:`get_by_road_user` (``other_unknown`` merges ``other`` and ``unknown``).

    Args:
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``period_start``, ``period_end``, ``road_user``, ``mais3_plus`` and
        ``police_serious_injuries``.

    Raises:
        Mais3DataNotFoundError: If the publication, workbook or table cannot be found.
        Mais3ValidationError: If the layout is not as expected, cells are non-numeric or road users do not sum
            to the published totals.
    """
    table = _find_table(
        _open(force_refresh),
        ["mais3+ casualties and psni reported serious injuries", "by road user type"],
        excludes=["age"],
    )
    periods = re.findall(r"(\d{4})\s*-\s*(\d{4})", table.title)
    if not periods:
        raise Mais3ValidationError(f"Road user comparison: no period in title {table.title!r}")
    start, end = (int(y) for y in periods[-1])

    rows = table.rows
    first_data = next((i for i in range(len(rows)) if _number_or_none(rows.iat[i, 1]) is not None), None)
    if first_data is None:
        raise Mais3DataNotFoundError("Road user comparison: no numeric rows")
    group_row = next(
        (
            rows.iloc[i]
            for i in range(first_data - 1, -1, -1)
            if any("mais" in _norm(c) for c in rows.iloc[i]) and any("psni" in _norm(c) for c in rows.iloc[i])
        ),
        None,
    )
    if group_row is None:
        raise Mais3ValidationError("Road user comparison: no header row naming MAIS 3+ and PSNI columns")
    mais_col = next(i for i, c in enumerate(group_row) if "mais" in _norm(c))
    psni_col = next(i for i, c in enumerate(group_row) if "psni" in _norm(c))

    records = []
    total: tuple[float, float] | None = None
    for _, row in rows.iloc[first_data:].iterrows():
        label = _txt(row.iloc[0])
        mais = _number(row.iloc[mais_col], f"road user comparison {label}")
        psni = _number(row.iloc[psni_col], f"road user comparison {label}")
        if label.lower() == "total":
            total = (mais or 0.0, psni or 0.0)
        elif label and mais is not None and psni is not None:
            records.append(
                {
                    "period_start": start,
                    "period_end": end,
                    "road_user": _snake(label),
                    "mais3_plus": mais,
                    "police_serious_injuries": psni,
                }
            )
    df = pd.DataFrame(records)
    if df.empty or total is None:
        raise Mais3ValidationError("Road user comparison: missing road user rows or total row")
    if (df["mais3_plus"].sum(), df["police_serious_injuries"].sum()) != total:
        raise Mais3ValidationError("Road user comparison: road users do not sum to the published totals")
    validate_data(df, key=["road_user"], year_column=None)
    return df


def _number_or_none(value) -> float | None:
    try:
        return _number(value, "header probe")
    except Mais3ValidationError:
        return None


def validate_data(df: pd.DataFrame, key: list[str] | None = None, year_column: str | None = "year") -> bool:
    """Validate a DataFrame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.
        year_column: Column that must hold at least two distinct years, or ``None`` to skip that check.

    Returns:
        True when the data is valid.

    Raises:
        Mais3ValidationError: If the frame is empty, has too few years, duplicates a key or has negative counts.

    Example:
        >>> validate_data(pd.DataFrame({"year": [2023, 2024], "mais3_plus": [69.0, 50.0]}))
        True
    """
    if df.empty:
        raise Mais3ValidationError("MAIS 3+ data is empty")
    if year_column and df[year_column].nunique() < 2:
        raise Mais3ValidationError("Fewer than two distinct years in MAIS 3+ data")
    if key and df.duplicated(subset=key).any():
        raise Mais3ValidationError(f"Duplicate rows for key {key}")
    for column in df.select_dtypes("number").columns:
        if column not in {"year", "period_start", "period_end"} and (df[column].dropna() < 0).any():
            raise Mais3ValidationError(f"Negative values in column {column!r}")
    return True
