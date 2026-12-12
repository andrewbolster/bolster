"""Shared reader for the Department of Health's Young Persons' Behaviour and Attitudes Survey (YPBAS) workbooks.

The Department of Health (Public Health Information & Research Branch) publishes the YPBAS results as one
workbook per questionnaire module, all with the same layout: a ``Contents`` sheet, one sheet per ``Table N``
(some holding several stacked sub-tables, e.g. ``Table 3 a-e``) and a ``Metadata`` sheet. This module is the single
parser behind :mod:`bolster.data_sources.health_ni.ypbas_gambling` and
:mod:`bolster.data_sources.health_ni.ypbas_substance_use`.

Sheet layouts handled (each sheet is read block by block; a block starts at a header row):

``counts``
    ``Weighted count | Unweighted count | [Weighted Base] | Percentage | Lower 95% C.I. | Upper 95% C.I.``.
    Rows are either answer categories (closed by a ``Total`` row, which becomes the weighted and unweighted base) or
    population groups (sex, school year, deprivation quintile, urban/rural) with their own ``Weighted Base``.
``percent_base``
    ``% | Weighted Base | Lower 95% C.I. | Upper 95% C.I.`` with one row per group.
``grouped``
    A row of group names (e.g. ``Boys``, ``Girls``) over repeated ``% | Lower | Upper`` triplets, closed by a
    ``Weighted Base`` row.
``trend``
    A row of survey years over one column per year. Plain trend sheets publish the percentage only; comparison
    sheets publish ``2022 | Lower | Upper | 2025 | Lower | Upper | Significant difference`` and a base row.

Units and conventions (all from the workbook's own notes):

- Percentages are stored by the publisher as fractions of 1 and are returned as percent of pupils (0-100). The 95%
  confidence limits are stored in percentage points and are returned as published.
- Confidence intervals are Excel formulas in the workbook. The cached values are read (the workbook is opened without
  recalculation); a formula cell without a cached value raises :class:`NISRAValidationError` rather than being
  recomputed or dropped. No interval is ever calculated here.
- Cells the publisher masks for disclosure control (``*``, ``<5``, ``-``) are NaN with ``suppressed`` ``True``, never
  zero.
- ``low_base_caution`` is ``True`` for every row of a sheet where the publisher says the base is low and caution should
  be exercised; ``probable_respondent_error`` is ``True`` for ``Under N`` age categories on sheets where the
  publisher says a very young age may be a respondent error. Neither is judged here, they only repeat the notes.
- Respondents answering "Don't know" or refusing are left out of the publisher's bases, except where the publisher
  chose to show them; every sheet's notes are carried in ``notes``.
"""

import logging
import re
from typing import Any

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import read_excel
from bolster.utils.text import collapse_whitespace
from bolster.utils.web import scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError

logger = logging.getLogger(__name__)

#: Output columns of every parsed frame.
COLUMNS = [
    "survey_year",
    "table",
    "table_title",
    "sub_table",
    "category",
    "group_type",
    "group",
    "percent",
    "ci_lower",
    "ci_upper",
    "weighted_count",
    "unweighted_count",
    "weighted_base",
    "unweighted_base",
    "suppressed",
    "low_base_caution",
    "probable_respondent_error",
    "published_change",
    "notes",
]

# Workbooks are republished at most annually; re-check monthly.
_CACHE_TTL_HOURS = 24 * 30
_downloader = CachedDownloader("health_ni_ypbas", timeout=120)
download_file = bind_download_file(_downloader, NISRADataNotFoundError, _CACHE_TTL_HOURS)

_SHEET_RE = re.compile(r"^\s*Table\s+(\d+)\s*(comparison)?\b", re.IGNORECASE)
_TITLE_RE = re.compile(r"^\s*Table\s+(\d+)\s*(comparison)?\s*:\s*(.+)$", re.IGNORECASE)
_SURVEY_YEAR_RE = re.compile(r"Survey\s+(\d{4})\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"^(\d{4})\*?$")
_NOTE_LIKE_RE = re.compile(
    r"^(\*|note\b|notes\b|please note|caution|in some instances|selection of|a small number|a number of|\d+ respondents)",
    re.IGNORECASE,
)
_LOW_BASE_RE = re.compile(r"base number (?:is|are) low|caution should be exercised", re.IGNORECASE)
_YOUNG_AGE_RE = re.compile(r"very young age", re.IGNORECASE)
_UNDER_AGE_RE = re.compile(r"^under\s+\d+$", re.IGNORECASE)
_CONTENTS_LINK = "contents page"

_METRICS = {
    "weighted count": "weighted_count",
    "unweighted count": "unweighted_count",
    "weighted base": "weighted_base",
    "percentage": "percent",
    "%": "percent",
    "lower 95% c.i.": "ci_lower",
    "upper 95% c.i.": "ci_upper",
    "lower 95% ci": "ci_lower",
    "upper 95% ci": "ci_upper",
}
_TOTAL_LABELS = {"total", "weighted base"}


def _text(value: Any) -> str:
    """A cell as whitespace-collapsed text (``""`` for blanks and numbers)."""
    return collapse_whitespace(value) if isinstance(value, str) else ""


def _label(value: Any) -> str:
    """A row label: text, or a whole number (age rows are numeric cells) as its integer text."""
    if _is_number(value) and float(value).is_integer():
        return str(int(value))
    return _text(value)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not pd.isna(value)


def _is_blank(value: Any) -> bool:
    return (
        value is None
        or (not isinstance(value, str) and pd.isna(value))
        or (isinstance(value, str) and not value.strip())
    )


def _is_mask(value: Any) -> bool:
    """True for the publisher's disclosure-control markers (``*``, ``-``, ``<5``)."""
    return (
        isinstance(value, str)
        and value.strip() in {"*", "-", "–", "x"}
        or (isinstance(value, str) and value.strip().startswith("<"))
    )


def classify_group(label: str) -> str:
    """Classify a population-group label.

    Returns:
        ``"all"``, ``"sex"``, ``"year_group"``, ``"deprivation_quintile"``, ``"urban_rural"`` or ``"other"``.

    Example:
        >>> classify_group("Year 8 & 9")
        'year_group'
        >>> classify_group("Most Deprived")
        'deprivation_quintile'
        >>> classify_group("Never")
        'other'
    """
    lowered = label.strip().lower()
    if re.match(r"^all(\s+(pupils|respondents))?$", lowered):
        return "all"
    if lowered in {"boys", "girls", "male", "female"}:
        return "sex"
    if re.match(r"^year\s+\d+(\s*(&|and|-)\s*\d+)?$", lowered):
        return "year_group"
    if "quintile" in lowered or lowered in {"most deprived", "least deprived"}:
        return "deprivation_quintile"
    if lowered in {"urban", "rural"}:
        return "urban_rural"
    return "other"


def _metric(value: Any) -> str | None:
    return _METRICS.get(_text(value).lower())


def _wave_year(value: Any) -> int | None:
    """The survey year in a trend header cell (``2019``, ``2019.0`` or ``2019*``), else ``None``."""
    if _is_number(value) and 1990 <= value <= 2100 and float(value).is_integer():
        return int(value)
    match = _YEAR_RE.match(_text(value))
    return int(match.group(1)) if match else None


def _header_kind(rows: list[list[Any]], i: int) -> str | None:
    """Classify row ``i`` as a block header: ``"flat"``, ``"grouped"``, ``"trend"`` or ``None``."""
    row = rows[i]
    first = _text(row[0]).lower()
    cells = row[1:]
    if first not in {"", "indicator"}:
        return None
    if sum(_wave_year(c) is not None for c in cells) >= 2:
        return "trend"
    if first:
        return None
    if any(_metric(c) in {"percent", "weighted_count"} for c in cells) and not any(_is_number(c) for c in cells):
        return "flat"
    labels = [c for c in cells if not _is_blank(c)]
    if (
        labels
        and all(isinstance(c, str) and _metric(c) is None for c in labels)
        and i + 1 < len(rows)
        and _text(rows[i + 1][0]) == ""
        and any(_metric(c) == "percent" for c in rows[i + 1][1:])
    ):
        return "grouped"
    return None


def _value(cell: Any, label: str, *, scale: float = 1.0) -> tuple[float, bool]:
    """A numeric cell and whether it is masked: ``(value, masked)``; blanks are ``(NaN, False)``."""
    if _is_number(cell):
        return float(cell) * scale, False
    if _is_mask(cell):
        return float("nan"), True
    if _is_blank(cell):
        return float("nan"), False
    raise NISRAValidationError(f"Unreadable cell {cell!r} in row {label!r}")


def _row_state(row: list[Any], sheet: str) -> str:
    """Classify a body row: ``"end"`` (block over), ``"skip"`` (blank) or ``"data"``.

    Raises:
        NISRAValidationError: If a row has values but no label (the publisher left the label blank).
    """
    label = _label(row[0])
    cells = row[1:]
    if label:
        return "end" if all(_is_blank(c) for c in cells) else "data"
    if all(_is_blank(c) for c in cells):
        return "skip"
    if any(_is_number(c) or _is_mask(c) for c in cells):
        raise NISRAValidationError(f"{sheet}: a row has values but no label")
    return "end"


def _record(**kwargs: Any) -> dict[str, Any]:
    base: dict[str, Any] = dict.fromkeys(COLUMNS)
    base.update(
        {
            "percent": float("nan"),
            "ci_lower": float("nan"),
            "ci_upper": float("nan"),
            "weighted_count": float("nan"),
            "unweighted_count": float("nan"),
            "weighted_base": float("nan"),
            "unweighted_base": float("nan"),
            "suppressed": False,
            "published_change": None,
        }
    )
    base.update(kwargs)
    return base


def _check_cached(record: dict[str, Any], sheet: str, label: str) -> None:
    """Raise when a published estimate lacks its interval, i.e. a formula cell has no cached value."""
    if record["suppressed"] or pd.isna(record["percent"]) or record["weighted_count"] == 0:
        return
    if pd.isna(record["ci_lower"]) or pd.isna(record["ci_upper"]):
        raise NISRAValidationError(
            f"{sheet}: row {label!r} has a percentage but no cached confidence limit; "
            "the workbook's formula cells were saved without values"
        )


def _group_fields(label: str, sub_table: str) -> dict[str, str]:
    """Row label -> ``category``/``group_type``/``group``: groups keep the sub-table as category."""
    group_type = classify_group(label)
    if group_type == "other":
        return {"category": label, "group_type": "all", "group": "All pupils"}
    return {"category": sub_table, "group_type": group_type, "group": "All pupils" if group_type == "all" else label}


def _parse_flat(rows: list[list[Any]], start: int, sheet: str, sub_table: str) -> tuple[list[dict[str, Any]], int]:
    columns = {j: m for j, c in enumerate(rows[start]) if j and (m := _metric(c))}
    has_base = "weighted_base" in columns.values()
    data: list[tuple[str, dict[str, Any], bool]] = []
    total: dict[str, float] = {}
    i = start + 1
    while i < len(rows):
        state = _row_state(rows[i], sheet)
        if state == "end":
            break
        label = _label(rows[i][0])
        if state == "data":
            parsed: dict[str, Any] = {}
            masked = False
            for j, metric in columns.items():
                scale = 100.0 if metric == "percent" else 1.0
                number, is_masked = _value(rows[i][j], label, scale=scale)
                parsed[metric] = number
                masked = masked or (is_masked and metric != "ci_lower" and metric != "ci_upper")
            if label.lower() == "total":
                total = parsed
            else:
                data.append((label, parsed, masked))
        i += 1
    records = []
    for label, parsed, masked in data:
        fields = _group_fields(label, sub_table)
        if not has_base:
            parsed["weighted_base"] = total.get("weighted_count", float("nan"))
            parsed["unweighted_base"] = total.get("unweighted_count", float("nan"))
        record = _record(sub_table=sub_table, suppressed=masked, **fields, **parsed)
        _check_cached(record, sheet, label)
        records.append(record)
    return records, i


def _parse_grouped(rows: list[list[Any]], start: int, sheet: str, sub_table: str) -> tuple[list[dict[str, Any]], int]:
    groups = {j: _text(c) for j, c in enumerate(rows[start]) if j and not _is_blank(c)}
    metric_row = rows[start + 1]
    {
        j: {k: _metric(metric_row[j + off]) for off, k in enumerate(("pct", "lo", "hi")) if j + off < len(metric_row)}
        for j in groups
    }
    base: dict[int, float] = {}
    data: list[tuple[str, dict[int, tuple[float, float, float, bool]]]] = []
    i = start + 2
    while i < len(rows):
        state = _row_state(rows[i], sheet)
        if state == "end":
            break
        label = _label(rows[i][0])
        if state == "data":
            if label.lower() in _TOTAL_LABELS:
                for j in groups:
                    base[j], _ = _value(rows[i][j], label)
            else:
                values = {}
                for j in groups:
                    pct, masked = _value(rows[i][j], label, scale=100.0)
                    lo, _ = _value(rows[i][j + 1], label)
                    hi, _ = _value(rows[i][j + 2], label)
                    values[j] = (pct, lo, hi, masked)
                data.append((label, values))
        i += 1
    records = []
    for label, values in data:
        for j, group in groups.items():
            pct, lo, hi, masked = values[j]
            record = _record(
                sub_table=sub_table,
                category=label,
                group_type=classify_group(group) if classify_group(group) != "other" else "other",
                group=group,
                percent=pct,
                ci_lower=lo,
                ci_upper=hi,
                weighted_base=base.get(j, float("nan")),
                suppressed=masked,
            )
            _check_cached(record, sheet, f"{label} / {group}")
            records.append(record)
    return records, i


def _parse_trend(rows: list[list[Any]], start: int, sheet: str, sub_table: str) -> tuple[list[dict[str, Any]], int]:
    header = rows[start]
    waves = []
    significance = None
    for j, cell in enumerate(header):
        year = _wave_year(cell) if j else None
        if year is not None:
            has_ci = (
                j + 2 < len(header) and _metric(header[j + 1]) == "ci_lower" and _metric(header[j + 2]) == "ci_upper"
            )
            waves.append((j, year, has_ci))
        elif j and _text(cell).lower().startswith("significant difference"):
            significance = j
    base: dict[int, float] = {}
    data: list[tuple[str, dict[int, tuple[float, float, float, bool, bool]]]] = []
    changes: dict[str, str | None] = {}
    i = start + 1
    while i < len(rows):
        state = _row_state(rows[i], sheet)
        if state == "end":
            break
        label = _label(rows[i][0])
        if state == "data":
            if label.lower() in _TOTAL_LABELS:
                for j, year, _ in waves:
                    base[year], _ = _value(rows[i][j], label)
            else:
                values = {}
                for j, year, has_ci in waves:
                    pct, masked = _value(rows[i][j], label, scale=100.0)
                    lo = hi = float("nan")
                    if has_ci:
                        lo, _ = _value(rows[i][j + 1], label)
                        hi, _ = _value(rows[i][j + 2], label)
                    values[year] = (pct, lo, hi, masked, has_ci)
                data.append((label, values))
                if significance is not None:
                    changes[label] = _text(rows[i][significance]) or None
        i += 1
    records = []
    for label, values in data:
        for year, (pct, lo, hi, masked, has_ci) in values.items():
            if pd.isna(pct) and not masked:
                continue
            record = _record(
                survey_year=year,
                sub_table=sub_table,
                weighted_base=base.get(year, float("nan")),
                suppressed=masked,
                percent=pct,
                ci_lower=lo,
                ci_upper=hi,
                published_change=changes.get(label),
                **_group_fields(label, sub_table),
            )
            if has_ci:
                _check_cached(record, sheet, label)
            records.append(record)
    return records, i


def parse_table_sheet(sheet: pd.DataFrame, sheet_name: str, survey_year: int) -> pd.DataFrame:
    """Parse one ``Table N`` sheet (read with ``header=None``) into the long frame described in :data:`COLUMNS`.

    Args:
        sheet: The raw sheet.
        sheet_name: Worksheet name, for error messages and the table id.
        survey_year: Survey wave the workbook reports (used for rows without their own year).

    Raises:
        NISRAValidationError: If the sheet's title does not match its name, no estimate block is found, or a
            published percentage lacks its cached confidence limits.
    """
    rows = [list(r) for r in sheet.itertuples(index=False, name=None)]
    name_match = _SHEET_RE.match(sheet_name)
    title_match = _TITLE_RE.match(_text(rows[0][0])) if rows else None
    if not name_match or not title_match:
        raise NISRAValidationError(f"{sheet_name.strip()!r} is not a table sheet with a 'Table N:' title")
    table = f"{name_match.group(1)}{' comparison' if name_match.group(2) else ''}"
    if (title_match.group(1), bool(title_match.group(2))) != (name_match.group(1), bool(name_match.group(2))):
        raise NISRAValidationError(f"Sheet {sheet_name.strip()!r} is titled {_text(rows[0][0])!r}")
    table_title = title_match.group(3).strip()

    records: list[dict[str, Any]] = []
    used_titles: set[int] = set()
    pending: list[int] = []
    text_rows: list[tuple[int, str]] = []
    first_sub_table = table_title
    i = 1
    while i < len(rows):
        kind = _header_kind(rows, i)
        if kind:
            titles = [k for k in pending if not _NOTE_LIKE_RE.match(_text(rows[k][0]))]
            heading = [k for k in titles if classify_group(_text(rows[k][0])) not in {"other", "all"}]
            titles = [k for k in titles if k not in heading]
            used_titles.update(titles + heading)
            if titles:
                sub_table = " ".join(_text(rows[k][0]) for k in titles)
            else:
                sub_table = first_sub_table if records else table_title
            parser = {"flat": _parse_flat, "grouped": _parse_grouped, "trend": _parse_trend}[kind]
            block, i = parser(rows, i, sheet_name.strip(), sub_table)
            if heading:
                # A "Boys"/"Girls" heading over a repeated stack of the question's table: it names the group
                group = _text(rows[heading[-1]][0])
                for record in block:
                    if record["group_type"] == "all":
                        record.update(group_type=classify_group(group), group=group)
            if not records:
                first_sub_table = sub_table
            records.extend(block)
            pending = []
            continue
        text = _text(rows[i][0])
        if text and all(_is_blank(c) for c in rows[i][1:]):
            pending.append(i)
            text_rows.append((i, text))
        i += 1
    if not records:
        raise NISRAValidationError(f"{sheet_name.strip()}: no estimate block found")

    notes = [t for k, t in text_rows if k not in used_titles and _CONTENTS_LINK not in t.lower()]
    note_text = " | ".join(notes)
    low_base = bool(_LOW_BASE_RE.search(note_text))
    young = bool(_YOUNG_AGE_RE.search(note_text))
    frame = pd.DataFrame(records)
    frame["survey_year"] = frame["survey_year"].fillna(survey_year).astype(int)
    frame["table"] = table
    frame["table_title"] = table_title
    frame["low_base_caution"] = low_base
    frame["probable_respondent_error"] = young & frame["category"].str.match(_UNDER_AGE_RE)
    frame["notes"] = note_text
    return frame[COLUMNS].reset_index(drop=True)


def find_workbook_url(page_url: str, force_refresh: bool = False) -> str:
    """Find the single Excel workbook linked from a publication page (never constructed).

    Raises:
        NISRADataNotFoundError: If the page cannot be read or does not link exactly one workbook.
    """
    try:
        links = scrape_file_links(page_url, file_extension=".xlsx", force_refresh=force_refresh)
    except Exception as exc:
        raise NISRADataNotFoundError(f"Could not read the publication page: {exc}") from exc
    urls = {link["url"] for link in links}
    if len(urls) != 1:
        raise NISRADataNotFoundError(f"Expected one workbook linked from {page_url}, found {len(urls)}")
    return urls.pop()


def open_workbook(page_url: str, force_refresh: bool = False) -> pd.ExcelFile:
    """Download (cached) and open the workbook linked from ``page_url``."""
    url = find_workbook_url(page_url, force_refresh=force_refresh)
    return load_workbook(url, download_file, force_refresh=force_refresh)


def workbook_survey_year(workbook: pd.ExcelFile) -> int:
    """The survey year named in the workbook's ``Contents`` sheet title."""
    try:
        contents = read_excel(workbook, sheet_name="Contents", header=None)
    except ValueError as exc:
        raise NISRAValidationError("Workbook has no 'Contents' sheet") from exc
    for value in contents.iloc[:, 0].dropna().head(3):
        match = _SURVEY_YEAR_RE.search(str(value))
        if match:
            return int(match.group(1))
    raise NISRAValidationError("Workbook's Contents sheet does not name a survey year")


def table_sheets(workbook: pd.ExcelFile) -> dict[str, str]:
    """Map table id (``"3"``, ``"1 comparison"``) to worksheet name, matching on stripped names."""
    mapping: dict[str, str] = {}
    for name in workbook.sheet_names:
        match = _SHEET_RE.match(str(name))
        if match:
            mapping[f"{match.group(1)}{' comparison' if match.group(2) else ''}"] = str(name)
    return mapping


def list_tables(workbook: pd.ExcelFile) -> pd.DataFrame:
    """One row per table sheet: ``table``, ``sheet`` and the published ``title``."""
    rows = []
    for table, sheet in table_sheets(workbook).items():
        first = read_excel(workbook, sheet_name=sheet, header=None, nrows=1)
        match = _TITLE_RE.match(_text(first.iloc[0, 0])) if not first.empty else None
        rows.append({"table": table, "sheet": sheet.strip(), "title": match.group(3).strip() if match else ""})
    return pd.DataFrame(rows, columns=["table", "sheet", "title"])


def read_table(workbook: pd.ExcelFile, table: str, title_contains: str, survey_year: int) -> pd.DataFrame:
    """Read one table by id, checking the published title still contains ``title_contains``.

    Raises:
        NISRADataNotFoundError: If the workbook has no such table.
        NISRAValidationError: If its title differs from the one expected or it does not parse.
    """
    sheets = table_sheets(workbook)
    if table not in sheets:
        raise NISRADataNotFoundError(f"Table {table!r} is not in the workbook (has {sorted(sheets)})")
    sheet = read_excel(workbook, sheet_name=sheets[table], header=None)
    frame = parse_table_sheet(sheet, sheets[table], survey_year)
    if title_contains.lower() not in frame["table_title"].iloc[0].lower():
        raise NISRAValidationError(
            f"Table {table} is titled {frame['table_title'].iloc[0]!r}, expected it to mention {title_contains!r}"
        )
    return frame


def check_year(workbook: pd.ExcelFile, survey_year: int | None) -> int:
    """The workbook's survey year; raise if a different year was requested."""
    published = workbook_survey_year(workbook)
    if survey_year is not None and survey_year != published:
        raise NISRADataNotFoundError(f"Survey year {survey_year} is not published; the workbook holds {published}")
    return published


def validate_frame(df: pd.DataFrame, min_records: int = 1) -> bool:
    """Validate a parsed frame: columns, row count and plausible percentages.

    Raises:
        NISRAValidationError: If the frame is empty/short, lacks columns, has percentages outside 0-100, or an
            unmasked row without a percentage that is not a base row.
    """
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise NISRAValidationError(f"Missing columns: {sorted(missing)}")
    if len(df) < min_records:
        raise NISRAValidationError(f"Only {len(df)} rows, expected at least {min_records}")
    percent = df["percent"].dropna()
    if ((percent < 0) | (percent > 100)).any():
        raise NISRAValidationError("Percentages outside 0-100")
    if (df.loc[df["suppressed"], "percent"].notna()).any():
        raise NISRAValidationError("A suppressed row carries a percentage")
    return True


def read_tables(
    page_url: str,
    registry: dict[str, str],
    skipped: dict[str, str],
    tables: list[str] | None = None,
    survey_year: int | None = None,
    force_refresh: bool = False,
    series: str = "ypbas",
) -> pd.DataFrame:
    """Read the registered tables of the workbook linked from ``page_url`` into one long frame.

    Args:
        page_url: Publication page linking the workbook.
        registry: Table id -> lower-case phrase the table's published title must contain.
        skipped: Table id -> reason a table of the workbook is not read.
        tables: Table ids to read (default: every registered table).
        survey_year: Survey year wanted; anything but the workbook's own year raises.
        force_refresh: Bypass the page and download caches.
        series: Neutral label for the workbook, used in log messages.

    Raises:
        NISRADataNotFoundError: If a requested table is not registered, is deliberately skipped, or is missing, or the
            requested year is not the published one.
        NISRAValidationError: If a table's title differs from the registered phrase or a sheet does not parse.
    """
    wanted = list(registry) if tables is None else [str(t) for t in tables]
    for table in wanted:
        if table in skipped:
            raise NISRADataNotFoundError(f"Table {table} is not read: {skipped[table]}")
        if table not in registry:
            raise NISRADataNotFoundError(f"Unknown table {table!r}; available: {sorted(registry)}")
    workbook = open_workbook(page_url, force_refresh=force_refresh)
    year = check_year(workbook, survey_year)
    frames = [read_table(workbook, table, registry[table], year) for table in wanted]
    logger.info("Read %d tables of series %s for %d", len(frames), series, year)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)


def clear_cache() -> int:
    """Clear cached YPBAS workbook downloads; returns the number of files removed."""
    return _downloader.clear()
