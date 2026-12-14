"""Life expectancy in Northern Ireland, from the NISRA PxStat API and the Department of Health workbook.

Period life expectancy is published by the Department of Health (Health and Social Care
Inequalities Monitoring System) for rolling three-year windows such as ``2022-24``.
Consecutive windows share two of their three years, so they are not independent
observations: do not sum or average them, and treat a change between adjacent windows as
a rolling-window change rather than a year-on-year one.

Two sources are exposed separately and are never merged:

* **PxStat** cubes carry the long historical series. Every frame carries
  ``source = "pxstat:<MATRIX>"``. The cubes lag the workbook, so the newest window
  (2023-25 at the time of writing) is not in them; asking for a period a cube does not
  hold raises :class:`NISRADataNotFoundError`.
* **The workbook** published with each release carries the newest window, the five most
  recent windows for Northern Ireland and its deprivation extremes, and the newest window
  by Health and Social Care Trust and Local Government District. Every frame carries
  ``source = "workbook:<file name>"``.

Workbook figures overlap the PxStat windows (for example 2019-21 to 2022-24 appear in
both). Compare them side by side using the ``source`` column; no function here splices
one onto the other.

PxStat matrices used (birth / age 65), by geography:

======  ====================  ====================
Level   At birth              At age 65
======  ====================  ====================
aa      LEAA                  LE65AA
lgd     LELGD                 LE65LGD
hsct    LEHSCT                LE65HSCT
dea     LEDEA                 LE65DEA
======  ====================  ====================

``DFLEDEPQUIN`` holds disability-free life expectancy at birth by deprivation quintile.
Cubes are updated independently and end at different windows; use
:func:`bolster.data_sources.nisra.pxstat.describe` for the current range of each.

The publisher gives no confidence intervals in any of these sources, so none are returned.
Values are in years. Suppressed or unavailable cells are returned as NaN, never zero.

Disability-free and healthy life expectancy come from a survey, and its interviewing mode changed.
Both are calculated from the Health Survey Northern Ireland (HSNI) with the Sullivan method. The release
workbook's ``Information Sources & Guidance`` sheet (cell ``C18`` in the 2023-25 workbook) and the
``DFLEDEPQUIN`` matrix note both say: "due to the coronavirus (COVID-19) pandemic, data collection between
2020/21 and 2022/23 for the HSNI moved from face-to-face interviewing to telephone mode. This may have
influenced the responses given by respondents. In addition, the sample size was lower as a result and
children were not included. To ensure the figures remained as representative as possible of the entire
population, data relating to children in 2019 was held constant from 2020 to 2022." The Department's
2022/23 survey release (https://www.health-ni.gov.uk/news/health-survey-ni-first-results-202223) repeats
that the change "may have altered how people responded to the survey", and its 2023/24 release
(https://www.health-ni.gov.uk/news/health-survey-ni-first-results-202324) says face-to-face interviewing
was reinstated alongside telephone in June 2023 (a mixed mode). The publisher does not say which windows
draw on which survey years, nor how large any effect is, so no frame here flags a window. For orientation
only: the windows whose calendar years include 2020, 2021 or 2022 (``2018-20`` to ``2022-24``) overlap the
telephone survey years. The workbook says the Health Survey is the source only for healthy and
disability-free life expectancy; the other analyses use deaths and population data.

Every frame has a trailing ``is_total`` (bool), ``True`` on the Northern Ireland row (``geography_code``
``N92000002``, ``deprivation_quintile_code`` ``N92000002`` or ``group`` ``northern_ireland``), the same
convention as ``is_total`` in the homelessness and school leavers modules. The published labels
(``geography`` ``"NI"``, ``group``) and the measure names differ between the PxStat cubes and the workbook
and are kept as published.

Geography codes are the published ones (``N09...`` LGD, ``N06...`` Assembly Area,
``N10...`` DEA, ``BHSCT``... HSCT, ``N92000002`` Northern Ireland), so they join to
``bolster.utils.geography`` and the other NISRA modules on code.

Data Source:
    https://www.health-ni.gov.uk/articles/life-expectancy-northern-ireland (latest
    release page and workbook) and the NISRA open data portal, https://data.nisra.gov.uk/

Update Frequency: Annual

Geographic Coverage: Northern Ireland (Assembly Area, LGD, HSC Trust, DEA)

Example:
    >>> from bolster.data_sources.nisra import life_expectancy
    >>> life_expectancy.parse_period("2022-24")
    (2022, 2024)
"""

import logging
import math
import re
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from openpyxl import load_workbook

from bolster.utils.geography import UnknownLGDError, lgd_code, lgd_name

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file, find_publication_link
from .pxstat import read_dataset

logger = logging.getLogger(__name__)

__all__ = [
    "NISRADataNotFoundError",
    "NISRAValidationError",
    "get_dfle_by_deprivation_quintile",
    "get_latest_publication_url",
    "get_latest_workbook_by_geography",
    "get_latest_workbook_summary",
    "get_life_expectancy",
    "parse_period",
    "parse_workbook_by_geography",
    "parse_workbook_summary",
    "validate_life_expectancy",
    "validate_workbook_summary",
    "validate_workbook_vs_geography",
]

_HUB_PAGE = "https://www.health-ni.gov.uk/articles/life-expectancy-northern-ireland"
_SITE_ROOT = "https://www.health-ni.gov.uk"
_NI_CODE = "N92000002"

#: (measure, level) -> (matrix, area code column, area label column, sex column)
_CUBES: dict[tuple[str, str], tuple[str, str, str, str]] = {
    ("birth", "aa"): ("LEAA", "AA", "Assembly Area", "SEX"),
    ("birth", "lgd"): ("LELGD", "LGD2014", "Local Government District", "SEX"),
    ("birth", "hsct"): ("LEHSCT", "HSCT", "Health and Social Care Trust", "SEX"),
    ("birth", "dea"): ("LEDEA", "DEA2014", "District Electoral Area", "SEX"),
    ("age65", "aa"): ("LE65AA", "AA", "Assembly Area", "Sex"),
    ("age65", "lgd"): ("LE65LGD", "LGD2014", "Local Government District", "Sex"),
    ("age65", "hsct"): ("LE65HSCT", "HSCT", "Health and Social Care Trust", "Sex"),
    ("age65", "dea"): ("LE65DEA", "DEA", "District Electoral Area", "Sex"),
}
MEASURES = ("birth", "age65")
LEVELS = ("aa", "lgd", "hsct", "dea")

_SEX = {"1": "Female", "2": "Male"}

_HSCT_CODES = {
    "belfast": "BHSCT",
    "northern": "NHSCT",
    "south eastern": "SEHSCT",
    "southern": "SHSCT",
    "western": "WHSCT",
}
_HSCT_NAMES = {
    "BHSCT": "Belfast",
    "NHSCT": "Northern",
    "SEHSCT": "South Eastern",
    "SHSCT": "Southern",
    "WHSCT": "Western",
    _NI_CODE: "Northern Ireland",
}

_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")

#: workbook summary row labels -> measure slug
_WORKBOOK_MEASURES = {
    "life expectancy at birth": "life_expectancy_birth",
    "life expectancy at 65": "life_expectancy_65",
    "healthy life expectancy": "healthy_life_expectancy",
    "disability-free life expectancy": "disability_free_life_expectancy",
}
_WORKBOOK_GROUPS = {
    "most deprived": "most_deprived",
    "least deprived": "least_deprived",
    "inequality gap": "inequality_gap",
}


def parse_period(label: str) -> tuple[int, int]:
    """Split a rolling-window label into its first and last calendar year.

    Args:
        label: Window label such as ``"2022-24"``.

    Returns:
        ``(start_year, end_year)``, e.g. ``(2022, 2024)``.

    Raises:
        NISRAValidationError: If the label is not ``YYYY-YY`` spanning three years.

    Example:
        >>> parse_period("1998-00")
        (1998, 2000)
    """
    match = _PERIOD_RE.match(str(label).strip())
    if not match:
        raise NISRAValidationError(f"Unrecognised period label {label!r}; expected a window such as '2022-24'")
    start = int(match.group(1))
    end = start - start % 100 + int(match.group(2))
    if end < start:
        end += 100
    if end - start != 2:
        raise NISRAValidationError(f"Period {label!r} is not a three-year window")
    return start, end


def _add_period_columns(df: pd.DataFrame, source_col: str) -> pd.DataFrame:
    spans = df[source_col].map(parse_period)
    df = df.assign(period=df[source_col].astype(str).str.strip())
    df["period_start"] = [s for s, _ in spans]
    df["period_end"] = [e for _, e in spans]
    return df


def _sex_label(codes: pd.Series) -> pd.Series:
    mapped = codes.astype(str).map(_SEX)
    if mapped.isna().any():
        raise NISRAValidationError(f"Unexpected sex codes: {sorted(codes.astype(str)[mapped.isna()].unique())}")
    return mapped


def _select_period(df: pd.DataFrame, period: str | None, matrix: str) -> pd.DataFrame:
    if period is None:
        return df
    wanted = str(period).strip()
    parse_period(wanted)
    subset = df[df["period"] == wanted]
    if subset.empty:
        available = sorted(df["period"].unique(), key=parse_period)
        raise NISRADataNotFoundError(
            f"Period {wanted!r} is not published in PxStat matrix {matrix} (covers {available[0]} to "
            f"{available[-1]}). Newer windows are only in the release workbook: see "
            "get_latest_workbook_summary() and get_latest_workbook_by_geography()."
        )
    return subset.reset_index(drop=True)


def get_life_expectancy(
    measure: str = "birth", level: str = "lgd", period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Period life expectancy by geography and sex from the PxStat cubes.

    The newest window in the workbook (see :func:`get_latest_workbook_summary`) may be
    absent here; requesting a period the cube does not hold raises an error rather than
    returning another period.

    Args:
        measure: ``"birth"`` or ``"age65"``.
        level: ``"aa"`` (Assembly Area), ``"lgd"``, ``"hsct"`` or ``"dea"``.
        period: Optional window such as ``"2022-24"``; ``None`` returns every window.
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Frame with columns ``period``, ``period_start``, ``period_end``, ``measure``,
        ``level``, ``geography_code``, ``geography``, ``sex``, ``value`` (years),
        ``source`` (``"pxstat:<MATRIX>"``) and ``is_total`` (``True`` on the Northern Ireland row,
        ``geography_code == "N92000002"``). ``geography`` is the published label;
        join on ``geography_code``. Windows overlap, so rows are not independent.

    Raises:
        ValueError: If ``measure`` or ``level`` is unknown.
        NISRADataNotFoundError: If ``period`` is not in the cube.
        NISRAValidationError: If the cube has an unexpected structure.

    Example:
        >>> df = get_life_expectancy("birth", "hsct", period="2022-24")  # doctest: +SKIP
        >>> sorted(df["sex"].unique())  # doctest: +SKIP
        ['Female', 'Male']
    """
    if measure not in MEASURES:
        raise ValueError(f"measure must be one of {MEASURES}, got {measure!r}")
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, got {level!r}")
    matrix, code_col, label_col, sex_col = _CUBES[(measure, level)]

    raw = read_dataset(matrix, force_refresh=force_refresh)
    missing = {"TLIST(A1)", code_col, label_col, sex_col, "VALUE"} - set(raw.columns)
    if missing:
        raise NISRAValidationError(f"PxStat matrix {matrix} is missing expected columns {sorted(missing)}")

    df = pd.DataFrame(
        {
            "raw_period": raw["TLIST(A1)"],
            "measure": measure,
            "level": level,
            "geography_code": raw[code_col].astype(str),
            "geography": raw[label_col],
            "sex": _sex_label(raw[sex_col]),
            "value": pd.to_numeric(raw["VALUE"], errors="coerce"),
            "source": f"pxstat:{matrix}",
        }
    )
    df = _add_period_columns(df, "raw_period").drop(columns="raw_period")
    df = _select_period(df, period, matrix)
    df = _ordered(df, ["period", "period_start", "period_end", "measure", "level", "geography_code", "geography"])
    df["is_total"] = df["geography_code"].eq(_NI_CODE)
    return df


def get_dfle_by_deprivation_quintile(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Disability-free life expectancy at birth by deprivation quintile (PxStat ``DFLEDEPQUIN``).

    Quintiles are as published in the cube (quintile 1 is the most deprived); the
    deprivation measure is the publisher's, and its quintile boundaries are not those
    returned by ``nisra.deprivation``. The row with ``deprivation_quintile_code`` equal to
    ``N92000002`` is the Northern Ireland figure.

    The values are survey-based and the Health Survey moved from face-to-face to telephone interviewing
    between 2020/21 and 2022/23, which the publisher says "may have influenced the responses given by
    respondents" and lowered the sample size (quoted in full, with URLs, in the module notes). The publisher
    does not say which windows are affected or by how much. The matrix note also says deprivation quintiles
    from 2018/19 use NIMDM 2017 and earlier data use NIMDM 2010, so "data may not be directly comparable
    across these periods".

    Args:
        period: Optional window such as ``"2022-24"``; ``None`` returns every window.
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        Frame with ``period``, ``period_start``, ``period_end``, ``measure``,
        ``deprivation_quintile_code``, ``deprivation_quintile``, ``sex``, ``value``
        (years), ``source`` (``"pxstat:DFLEDEPQUIN"``) and ``is_total`` (``True`` on the Northern Ireland row).

    Raises:
        NISRADataNotFoundError: If ``period`` is not in the cube.
        NISRAValidationError: If the cube has an unexpected structure.

    Example:
        >>> df = get_dfle_by_deprivation_quintile("2022-24")  # doctest: +SKIP
        >>> len(df)  # doctest: +SKIP
        12
    """
    matrix = "DFLEDEPQUIN"
    raw = read_dataset(matrix, force_refresh=force_refresh)
    missing = {"TLIST(A1)", "MDM_Quintile", "Deprivation quintile", "SEX", "VALUE"} - set(raw.columns)
    if missing:
        raise NISRAValidationError(f"PxStat matrix {matrix} is missing expected columns {sorted(missing)}")
    df = pd.DataFrame(
        {
            "raw_period": raw["TLIST(A1)"],
            "measure": "disability_free_birth",
            "deprivation_quintile_code": raw["MDM_Quintile"].astype(str),
            "deprivation_quintile": raw["Deprivation quintile"],
            "sex": _sex_label(raw["SEX"]),
            "value": pd.to_numeric(raw["VALUE"], errors="coerce"),
            "source": f"pxstat:{matrix}",
        }
    )
    df = _add_period_columns(df, "raw_period").drop(columns="raw_period")
    df = _select_period(df, period, matrix)
    df = _ordered(df, ["period", "period_start", "period_end", "measure", "deprivation_quintile_code"])
    df["is_total"] = df["deprivation_quintile_code"].eq(_NI_CODE)
    return df


def _ordered(df: pd.DataFrame, lead: list[str]) -> pd.DataFrame:
    """Sort by period then the remaining key columns, and put the leading columns first."""
    keys = [*lead, "sex"]
    df = df.sort_values(keys, kind="stable").reset_index(drop=True)
    rest = [c for c in df.columns if c not in lead]
    return df[lead + rest]


def validate_life_expectancy(df: pd.DataFrame) -> bool:
    """Check a frame from :func:`get_life_expectancy` or :func:`get_dfle_by_deprivation_quintile`.

    Args:
        df: Frame to check.

    Returns:
        True if it passes.

    Raises:
        NISRAValidationError: If columns are missing, the frame is empty, a window is not
            three years, a level (not an inequality gap) is outside 10-100 years, or any value is exactly zero.

    Example:
        >>> validate_life_expectancy(pd.DataFrame())
        Traceback (most recent call last):
            ...
        bolster.data_sources.nisra._base.NISRAValidationError: Missing required columns: ['period', 'sex', 'source', 'value']
    """
    required = ["period", "sex", "source", "value"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise NISRAValidationError(f"Missing required columns: {sorted(missing)}")
    if df.empty:
        raise NISRAValidationError("DataFrame is empty")
    for label in df["period"].unique():
        parse_period(label)
    levels = df if "group" not in df.columns else df[df["group"] != "inequality_gap"]
    values = levels["value"].dropna()
    if (df["value"].dropna() == 0).any():
        raise NISRAValidationError("Zero life expectancy found; suppressed values must be NaN")
    if ((values < 10) | (values > 100)).any():
        raise NISRAValidationError("Life expectancy outside the plausible 10-100 year range")
    return True


# ---------------------------------------------------------------------------
# Workbook
# ---------------------------------------------------------------------------


def get_latest_publication_url(force_refresh: bool = False) -> str:
    """Discover the latest life expectancy tables workbook from the release page.

    The workbook file name changes with every release, so it is found by following the
    latest publication link on the hub page, never from a fixed address.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Absolute URL of the workbook.

    Raises:
        NISRADataNotFoundError: If the publication or workbook link cannot be found.

    Example:
        >>> get_latest_publication_url().endswith(".xlsx")  # doctest: +SKIP
        True
    """
    return find_publication_link(
        _HUB_PAGE,
        pub_href_contains="life-expectancy-northern-ireland-20",
        file_href_contains="hscims-life-ni-tables",
        base_url=_SITE_ROOT,
        force_refresh=force_refresh,
    )


def _source_label(url: str) -> str:
    return "workbook:" + (urlsplit(url).path.rsplit("/", 1)[-1] or "life-expectancy")


class _Book:
    """A workbook opened twice, for cached values and formulas, with guarded numeric reads."""

    def __init__(self, path: Path | str):
        self.values = load_workbook(path, data_only=True)
        self.formulas = load_workbook(path, data_only=False)

    def find(self, pattern: str):
        """Yield ``(sheet name, row, column, text)`` for string cells fully matching ``pattern``."""
        rx = re.compile(pattern, re.IGNORECASE)
        for ws in self.values.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and rx.fullmatch(cell.value.strip()):
                        yield ws.title, cell.row, cell.column, cell.value.strip()

    def number(self, sheet: str, row: int, col: int) -> float:
        """Numeric cell value; NaN for blank or non-numeric entries.

        Raises:
            NISRADataNotFoundError: If the cell is a formula whose result was never cached.
        """
        value = self.values[sheet].cell(row, col).value
        formula = self.formulas[sheet].cell(row, col).value
        is_formula = isinstance(formula, str) and formula.startswith("=")
        if is_formula and (value is None or (isinstance(value, float) and math.isnan(value))):
            raise NISRADataNotFoundError(
                f"Workbook cell {self.values[sheet].cell(row, col).coordinate} on sheet {sheet!r} is a formula "
                "with no cached value (the file was saved without calculating); nothing is recomputed."
            )
        if isinstance(value, bool) or not isinstance(value, int | float):
            return float("nan")
        return float(value)

    def text(self, sheet: str, row: int, col: int) -> str | None:
        value = self.values[sheet].cell(row, col).value
        return value.strip() if isinstance(value, str) and value.strip() else None


def parse_workbook_summary(path: Path | str, source: str = "workbook") -> pd.DataFrame:
    """Parse the summary table of the release workbook (five windows, deprivation extremes).

    The table is found by its titles (``Male Life Expectancy (Years)`` and ``Female Life
    Expectancy (Years)``), not by sheet name or position. It holds life expectancy at
    birth and at 65, healthy life expectancy and disability-free life expectancy for
    Northern Ireland, the most and least deprived areas, and the inequality gap between
    them. All figures, including the gap rows, are the publisher's cached values; nothing
    is recomputed. The windows overlap and the publisher gives no confidence intervals.
    ``healthy_life_expectancy`` and ``disability_free_life_expectancy`` are survey-based; the
    workbook notes that the Health Survey moved from face-to-face to telephone interviewing
    between 2020/21 and 2022/23 (see the module notes for the wording and the publisher's pages).

    Args:
        path: Local workbook path.
        source: Value for the ``source`` column.

    Returns:
        Frame with ``period``, ``period_start``, ``period_end``, ``measure``
        (``life_expectancy_birth``, ``life_expectancy_65``, ``healthy_life_expectancy``,
        ``disability_free_life_expectancy``), ``group`` (``northern_ireland``,
        ``most_deprived``, ``least_deprived``, ``inequality_gap``), ``sex``, ``value``
        (years), ``source`` and ``is_total`` (``True`` where ``group`` is ``northern_ireland``).

    Raises:
        NISRADataNotFoundError: If the table is not found or a formula cell has no cached value.
        NISRAValidationError: If a row label or window is not recognised.

    Example:
        >>> df = parse_workbook_summary("tables.xlsx")  # doctest: +SKIP
        >>> df["period"].nunique()  # doctest: +SKIP
        5
    """
    book = _Book(path)
    females = {(sh, r): c for sh, r, c, _ in book.find(r"Female Life Expectancy \(Years\)")}
    pairs = [
        (sh, r, c, females[(sh, r)])
        for sh, r, c, _ in book.find(r"Male Life Expectancy \(Years\)")
        if (sh, r) in females
    ]
    if len(pairs) != 1:
        raise NISRADataNotFoundError(
            "Summary table not found: expected exactly one row holding both a 'Male Life Expectancy (Years)' "
            f"and a 'Female Life Expectancy (Years)' title, found {len(pairs)}"
        )
    sheet, title_row, male_col, female_col = pairs[0]
    period_row = title_row + 1

    columns = []
    ws = book.values[sheet]
    for col in range(1, ws.max_column + 1):
        label = book.text(sheet, period_row, col)
        if label and _PERIOD_RE.match(label) and col >= male_col:
            columns.append((col, "Female" if col >= female_col else "Male", label))
    if not columns:
        raise NISRADataNotFoundError(f"No period headings found under the titles on sheet {sheet!r}")
    label_col = min(c for c, _, _ in columns) - 1

    records = []
    measure = None
    for row in range(period_row + 1, ws.max_row + 1):
        label = book.text(sheet, row, label_col)
        if label is None:
            continue
        if label.startswith("*"):
            break
        key = label.lower()
        if key in _WORKBOOK_GROUPS:
            if measure is None:
                raise NISRAValidationError(f"Row {label!r} appears before any measure on sheet {sheet!r}")
            group = _WORKBOOK_GROUPS[key]
        elif key in _WORKBOOK_MEASURES:
            measure = _WORKBOOK_MEASURES[key]
            group = "northern_ireland"
        else:
            raise NISRAValidationError(f"Unrecognised row label {label!r} on sheet {sheet!r}")
        for col, sex, period in columns:
            records.append(
                {
                    "raw_period": period,
                    "measure": measure,
                    "group": group,
                    "sex": sex,
                    "value": book.number(sheet, row, col),
                    "source": source,
                }
            )
    df = _add_period_columns(pd.DataFrame(records), "raw_period").drop(columns="raw_period")
    lead = ["period", "period_start", "period_end", "measure", "group"]
    df = df.sort_values([*lead, "sex"], kind="stable").reset_index(drop=True)
    df = df[[*lead, "sex", "value", "source"]]
    df["is_total"] = df["group"].eq("northern_ireland")
    return df


def parse_workbook_by_geography(path: Path | str, level: str = "lgd", source: str = "workbook") -> pd.DataFrame:
    """Parse life expectancy at birth by Trust or LGD for the workbook's newest window.

    The tables are found by their titles (``Male Life Expectancy at Birth`` /
    ``Female Life Expectancy at Birth``) and the ``Trust`` or ``LGD`` row label, not by
    sheet name. Area names are mapped to published codes. The Northern Ireland figure
    printed beside each area is returned once, as ``N92000002``.

    Args:
        path: Local workbook path.
        level: ``"hsct"`` or ``"lgd"``.
        source: Value for the ``source`` column.

    Returns:
        Frame with ``period``, ``period_start``, ``period_end``, ``measure`` (``birth``),
        ``level``, ``geography_code``, ``geography``, ``sex``, ``value`` (years) and
        ``source``.

    Raises:
        ValueError: If ``level`` is not ``"hsct"`` or ``"lgd"``.
        NISRADataNotFoundError: If a table is not found or a formula cell has no cached value.
        NISRAValidationError: If an area name or the window label is not recognised.

    Example:
        >>> df = parse_workbook_by_geography("tables.xlsx", "hsct")  # doctest: +SKIP
        >>> sorted(df["geography_code"].unique())  # doctest: +SKIP
        ['BHSCT', 'N92000002', 'NHSCT', 'SEHSCT', 'SHSCT', 'WHSCT']
    """
    if level not in ("hsct", "lgd"):
        raise ValueError(f"level must be 'hsct' or 'lgd', got {level!r}")
    row_label = "trust" if level == "hsct" else "lgd"
    book = _Book(path)
    titles = list(book.find(r"(Male|Female) Life Expectancy at Birth"))
    records = []
    for sheet, title_row, title_col, title in titles:
        ws = book.values[sheet]
        period = next(
            (
                t
                for c in range(title_col + 1, ws.max_column + 1)
                if (t := book.text(sheet, title_row, c)) and _PERIOD_RE.match(t)
            ),
            None,
        )
        if period is None:
            raise NISRAValidationError(f"No window label beside {title!r} on sheet {sheet!r}")
        sex = title.split()[0].capitalize()
        label_col = title_col
        names_row = title_row + 1
        values_row = None
        ni_row = None
        for row in range(names_row + 1, names_row + 6):
            label = (book.text(sheet, row, label_col) or "").lower()
            if label.startswith(f"{row_label} life expectancy"):
                values_row = row
            elif label.startswith("ni life expectancy"):
                ni_row = row
        if values_row is None or ni_row is None:
            continue  # the other level's table
        col = next(
            (c for c in range(label_col + 1, ws.max_column + 1) if book.text(sheet, names_row, c)), ws.max_column + 1
        )
        names: list[tuple[int, str]] = []
        while (area := book.text(sheet, names_row, col)) is not None:
            names.append((col, area))
            col += 1
        if not names:
            raise NISRADataNotFoundError(f"No area names found under {title!r} on sheet {sheet!r}")
        ni_values = {book.number(sheet, ni_row, c) for c, _ in names}
        if len(ni_values) != 1:
            raise NISRAValidationError(f"Northern Ireland figure differs across columns under {title!r}: {ni_values}")
        records.append((period, sex, _NI_CODE, book.number(sheet, ni_row, names[0][0])))
        for c, name in names:
            records.append((period, sex, _area_code(name, level), book.number(sheet, values_row, c)))
    if not records:
        raise NISRADataNotFoundError(f"No {level} life expectancy tables found in the workbook")

    df = pd.DataFrame(records, columns=["raw_period", "sex", "geography_code", "value"])
    df["measure"] = "birth"
    df["level"] = level
    df["geography"] = df["geography_code"].map(_area_name)
    df["source"] = source
    df = _add_period_columns(df, "raw_period").drop(columns="raw_period")
    lead = ["period", "period_start", "period_end", "measure", "level", "geography_code", "geography"]
    df = _ordered(df, lead)[[*lead, "sex", "value", "source"]]
    df["is_total"] = df["geography_code"].eq(_NI_CODE)
    return df


def _area_name(code: str) -> str:
    return _HSCT_NAMES.get(code) or lgd_name(code)


def _area_code(name: str, level: str) -> str:
    cleaned = name.strip()
    try:
        if level == "hsct":
            return _HSCT_CODES[cleaned.lower()]
        return lgd_code(cleaned.replace("N'abbey", "Newtownabbey"))
    except (KeyError, UnknownLGDError) as exc:
        raise NISRAValidationError(f"Unrecognised {level} area name {name!r} in workbook") from exc


def get_latest_workbook_summary(force_refresh: bool = False) -> pd.DataFrame:
    """Download the latest workbook and return its five-window summary table.

    See :func:`parse_workbook_summary`. These figures overlap the PxStat windows and are
    returned with ``source = "workbook:<file name>"``; they are not merged with PxStat.

    Args:
        force_refresh: Bypass the page and file caches.

    Returns:
        Frame as described in :func:`parse_workbook_summary`.

    Raises:
        NISRADataNotFoundError: If the workbook cannot be found or read.

    Example:
        >>> get_latest_workbook_summary()["period"].max()  # doctest: +SKIP
        '2023-25'
    """
    url = get_latest_publication_url(force_refresh=force_refresh)
    path = download_file(url, cache_ttl_hours=24 * 30, force_refresh=force_refresh)
    return parse_workbook_summary(path, source=_source_label(url))


def get_latest_workbook_by_geography(level: str = "lgd", force_refresh: bool = False) -> pd.DataFrame:
    """Download the latest workbook and return life expectancy at birth by Trust or LGD.

    Only the newest window is published by area in the workbook. See
    :func:`parse_workbook_by_geography`.

    Args:
        level: ``"hsct"`` or ``"lgd"``.
        force_refresh: Bypass the page and file caches.

    Returns:
        Frame as described in :func:`parse_workbook_by_geography`.

    Raises:
        ValueError: If ``level`` is not ``"hsct"`` or ``"lgd"``.
        NISRADataNotFoundError: If the workbook cannot be found or read.

    Example:
        >>> get_latest_workbook_by_geography("hsct")["period"].unique()  # doctest: +SKIP
        array(['2023-25'], dtype=object)
    """
    if level not in ("hsct", "lgd"):
        raise ValueError(f"level must be 'hsct' or 'lgd', got {level!r}")
    url = get_latest_publication_url(force_refresh=force_refresh)
    path = download_file(url, cache_ttl_hours=24 * 30, force_refresh=force_refresh)
    return parse_workbook_by_geography(path, level, source=_source_label(url))


def validate_workbook_summary(df: pd.DataFrame, tolerance: float = 0.01) -> bool:
    """Check the workbook summary: required columns, plausible values and gap arithmetic.

    Each ``inequality_gap`` should equal the least-deprived minus the most-deprived value
    for the same measure, sex and window.

    Args:
        df: Frame from :func:`get_latest_workbook_summary`.
        tolerance: Allowed difference in years.

    Returns:
        True if it passes.

    Raises:
        NISRAValidationError: If a check fails.

    Example:
        >>> validate_workbook_summary(pd.DataFrame())
        Traceback (most recent call last):
            ...
        bolster.data_sources.nisra._base.NISRAValidationError: Missing required columns: ['group', 'measure', 'period', 'sex', 'source', 'value']
    """
    required = ["period", "measure", "group", "sex", "value", "source"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise NISRAValidationError(f"Missing required columns: {sorted(missing)}")
    validate_life_expectancy(df)
    wide = df.pivot_table(index=["period", "measure", "sex"], columns="group", values="value", aggfunc="first")
    if {"most_deprived", "least_deprived", "inequality_gap"} <= set(wide.columns):
        diff = (wide["least_deprived"] - wide["most_deprived"] - wide["inequality_gap"]).abs()
        if (diff > tolerance).any():
            raise NISRAValidationError(
                f"Inequality gap differs from least minus most deprived: {diff[diff > tolerance]}"
            )
    return True


def validate_workbook_vs_geography(summary: pd.DataFrame, geography: pd.DataFrame, tolerance: float = 1e-6) -> bool:
    """Check the Northern Ireland figure in the by-area tables matches the summary table.

    Args:
        summary: Frame from :func:`get_latest_workbook_summary`.
        geography: Frame from :func:`get_latest_workbook_by_geography`.
        tolerance: Allowed difference in years.

    Returns:
        True if they agree.

    Raises:
        NISRAValidationError: If a Northern Ireland birth figure disagrees or has no counterpart.

    Example:
        >>> validate_workbook_vs_geography(pd.DataFrame(), pd.DataFrame())  # doctest: +SKIP
    """
    ni_geo = geography[geography["geography_code"] == _NI_CODE]
    ni_sum = summary[(summary["measure"] == "life_expectancy_birth") & (summary["group"] == "northern_ireland")]
    merged = ni_geo.merge(ni_sum, on=["period", "sex"], suffixes=("_geo", "_sum"), how="left")
    if merged.empty or merged["value_sum"].isna().any():
        raise NISRAValidationError("No matching Northern Ireland figure in the summary table for the by-area window")
    if ((merged["value_geo"] - merged["value_sum"]).abs() > tolerance).any():
        raise NISRAValidationError("Northern Ireland figure differs between the by-area and summary tables")
    return True
