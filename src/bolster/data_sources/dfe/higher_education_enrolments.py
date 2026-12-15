"""Enrolments at UK Higher Education Institutions: Northern Ireland Analysis.

Annual Department for the Economy (DfE) statistical bulletin, sourced from
HESA (the Higher Education Statistics Agency), covering two related
populations:

- **NI-domiciled students enrolled at any UK HEI** (Table 1) -- by level of
  study, mode of study and location of institution (NI / GB / Open
  University).
- **All enrolments at NI's own HEIs** (Table 8), regardless of domicile --
  by level of study, mode of study and country of domicile (NI / GB / RoI /
  other EU / non-EU).

The publication has 14 tables in total (with dozens of lettered
percentage-change and demographic sub-tables); this module covers the two
headline cross-tabulations. Both share the same layout: a title row, a
three-row nested column header (level of study -> location/domicile ->
NI/GB/.../Total), then repeating ``Mode`` marker rows (Full-time, Part-time,
Total) each followed by one data row per academic year.

Data Source:
    **Hub page**: https://www.economy-ni.gov.uk/articles/higher-education-enrolments

    The current edition is discovered by scraping the hub page for the
    "Enrolments at UK Higher Education Institutions" publication link, then
    scraping that publication page for its workbook. Filenames change every
    year (e.g. ``Enrolments 2024_25 Tables.xlsx``), so the URL is always
    discovered, never constructed.

Update Frequency: Annual, typically published in September.
Geographic Coverage: Northern Ireland, GB, Republic of Ireland, EU and
    non-EU (by domicile/location, not sub-NI geography).
Reference Period: Academic year (e.g. 2024/25), 2015/16 to present.

Column names:
    ``ou`` in a column name is the **Open University** (the workbook's own column heading is ``OU(1)``, with
    the note "Open University. May include a few NI students who are registered with the OU in GB rather than
    NI"). The ``_1`` suffix is that footnote marker ``(1)`` left in the cleaned name, so ``first_degree_ou_1``
    is first-degree students at the Open University. ``ni_heis_incl_ni_ou`` is the workbook's ``NI HEIs (incl.
    NI OU)`` column: students at NI higher education institutions including the Open University in NI.
    The names are kept as published; a rename is a breaking change. The clearer names
    ``first_degree_open_university``, ``other_undergraduate_open_university``,
    ``postgraduate_open_university``, ``total_open_university`` and ``ni_heis_incl_ni_open_university`` are
    added as trailing copies on the NI-domiciled frame (same values); the ``ou`` names are deprecated, to be
    removed in a future release, not before 0.14.0 (see ``docs/deprecations.rst``).

    ``year`` is the academic year as published (``"2024/25"``); ``year_start`` is its first calendar year (an
    int, ``2024``), the same convention as ``year_start`` in the enrolments and apprenticeships modules and
    ``year_ending - 1`` in school leavers.

Note:
    **Summing modes double counts.** ``mode`` holds ``full_time``, ``part_time`` and a published
    ``total`` block (full-time plus part-time), so summing all three triples the count. ``is_total``
    is ``True`` on the ``total`` block: add the modes with ``df[~df.is_total]`` or take the published
    figure with ``df[df.is_total]``, never both. The ``*_total`` columns (for example ``first_degree_total``,
    ``total_total``) are likewise sums of their sibling columns.

    Counts are rounded to the nearest 5 (0, 1, 2 round to 0) to prevent
    identification of individuals, so components will not always sum
    exactly to their published totals.

Example:
    >>> from bolster.data_sources.dfe import higher_education_enrolments as enrolments
    >>> df = enrolments.get_ni_domiciled_enrolments()  # doctest: +SKIP
    >>> sorted(df['mode'].unique())  # doctest: +SKIP
    ['full_time', 'part_time', 'total']
"""

from __future__ import annotations

import logging
import re

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.excel import find_marker_row, read_excel
from bolster.utils.text import clean_column_name as _clean_column
from bolster.utils.text import parse_financial_year
from bolster.utils.web import find_publication_link

from ._base import DfEDataNotFoundError, DfEValidationError

logger = logging.getLogger(__name__)

HUB_URL = "https://www.economy-ni.gov.uk/articles/higher-education-enrolments"
_PUB_TEXT = "Enrolments at UK Higher Education Institutions"

# Annual publication -- re-check monthly for a new edition.
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("dfe_higher_education_enrolments", timeout=60)
download_file = bind_download_file(_downloader, DfEDataNotFoundError, _CACHE_TTL_HOURS)

_TOTAL_MODE_LABEL = "Total"
_MODE_LABELS = {"Full-time", "Part-time", _TOTAL_MODE_LABEL}
_YEAR_RE = re.compile(r"^\d{4}/\d{2}$")


def get_workbook_url(force_refresh: bool = False) -> str:
    """Find the URL of the latest Enrolments workbook.

    Args:
        force_refresh: Bypass the page-discovery cache.

    Returns:
        Absolute URL of the Excel workbook.

    Raises:
        DfEDataNotFoundError: If the publication or file link can't be found.

    Example:
        >>> url = get_workbook_url()  # doctest: +SKIP
        >>> url.endswith('.xlsx')  # doctest: +SKIP
        True
    """
    try:
        return find_publication_link(
            hub_url=HUB_URL,
            pub_text_contains=_PUB_TEXT,
            file_href_contains="Enrolments",
            force_refresh=force_refresh,
        )
    except Exception as e:
        raise DfEDataNotFoundError(f"Could not find the Enrolments workbook: {e}") from e


#: Deprecated ``ou`` column -> its clearer replacement (the copy is added last, the old column stays).
_OPEN_UNIVERSITY_COLUMNS = {
    "first_degree_ou_1": "first_degree_open_university",
    "other_undergraduate_ou_1": "other_undergraduate_open_university",
    "postgraduate_ou_1": "postgraduate_open_university",
    "total_ou_1": "total_open_university",
    "ni_heis_incl_ni_ou": "ni_heis_incl_ni_open_university",
}


def _parse_wide_table(path, sheet_name: str) -> pd.DataFrame:
    """Parse a "Mode and Year" cross-tabulation sheet (Table 1 / Table 8 shape).

    Args:
        path: Path to the downloaded workbook.
        sheet_name: Sheet to parse.

    Returns:
        DataFrame with columns ``mode``, ``year``, one numeric column per
        (level of study x location/domicile) combination, ``is_total``
        (``True`` on the published ``Total`` mode block) and ``year_start`` (int, first calendar year of
        the academic year in ``year``: ``2015`` for ``"2015/16"``).

    Raises:
        DfEDataNotFoundError: If the sheet has no "Mode and Year" header row.
    """
    sheet = read_excel(path, sheet_name=sheet_name, header=None)

    header_row = find_marker_row(sheet, lambda v: str(v).strip() == "Mode and Year")
    if header_row is None:
        raise DfEDataNotFoundError(f"Could not find a 'Mode and Year' header row in sheet {sheet_name!r}")

    group_row = sheet.iloc[header_row - 2]
    sub_row = sheet.iloc[header_row]

    columns = ["mode", "year"]
    data_columns = []
    current_group = None
    for col in range(1, sheet.shape[1]):
        sub_label = sub_row[col]
        if pd.isna(sub_label):
            current_group = None
            continue
        if pd.notna(group_row[col]):
            current_group = group_row[col]
        name = f"{current_group} {sub_label}" if current_group is not None else str(sub_label)
        columns.append(_clean_column(name))
        data_columns.append(col)

    rows = []
    mode = None
    for index in range(header_row + 1, len(sheet)):
        label = sheet.iat[index, 0]
        if pd.isna(label):
            continue
        label = str(label).strip()
        if label in _MODE_LABELS:
            mode = label
            continue
        if _YEAR_RE.match(label):
            rows.append([mode, label] + [sheet.iat[index, col] for col in data_columns])
            continue
        break  # Footer text ("Source: ...", "Notes", ...) reached.

    table = pd.DataFrame(rows, columns=columns)
    is_total = table["mode"].eq(_TOTAL_MODE_LABEL)
    table["mode"] = table["mode"].str.lower().str.replace("-", "_", regex=False)
    for column in columns[2:]:
        table[column] = pd.to_numeric(table[column], errors="coerce")
    table["is_total"] = is_total
    table["year_start"] = [parse_financial_year(label)[1] for label in table["year"]]
    for old, new in _OPEN_UNIVERSITY_COLUMNS.items():
        if old in table.columns:
            table[new] = table[old]
    return table


def get_ni_domiciled_enrolments(force_refresh: bool = False) -> pd.DataFrame:
    """Return NI-domiciled students enrolled at any UK HEI (Table 1).

    Args:
        force_refresh: Bypass the download cache.

    Returns:
        DataFrame with columns ``mode`` (``full_time``/``part_time``/
        ``total``), ``year`` (e.g. ``"2024/25"``), one number column per
        (level of study x location) combination -- e.g.
        ``first_degree_ni``, ``postgraduate_total`` -- and
        ``ni_heis_incl_ni_ou``, a convenience total across all levels for
        students at NI institutions specifically, plus ``is_total`` (``True``
        on the ``total`` mode rows, which are full-time plus part-time: sum
        ``df[~df.is_total]`` to add the modes, or read ``df[df.is_total]``) and ``year_start`` (int,
        ``2015`` for ``"2015/16"``), then the trailing copies ``first_degree_open_university``,
        ``other_undergraduate_open_university``, ``postgraduate_open_university``,
        ``total_open_university`` and ``ni_heis_incl_ni_open_university`` of the Open University columns
        ``first_degree_ou_1``, ``other_undergraduate_ou_1``, ``postgraduate_ou_1``, ``total_ou_1`` and
        ``ni_heis_incl_ni_ou``. The ``ou`` names are deprecated, to be removed in a future release, not
        before 0.14.0.

    Example:
        >>> df = get_ni_domiciled_enrolments()  # doctest: +SKIP
        >>> total_row = df[(df['mode'] == 'total') & (df['year'] == '2024/25')]  # doctest: +SKIP
        >>> int(total_row['total_total'].iloc[0]) > 0  # doctest: +SKIP
        True
    """
    path = download_file(get_workbook_url(force_refresh=force_refresh), force_refresh=force_refresh)
    return _parse_wide_table(path, "Table1")


def get_ni_hei_enrolments(force_refresh: bool = False) -> pd.DataFrame:
    """Return all enrolments at NI's own HEIs, by domicile (Table 8).

    Args:
        force_refresh: Bypass the download cache.

    Returns:
        DataFrame with columns ``mode``, ``year``, one number column per
        (level of study x country of domicile) combination -- e.g.
        ``first_degree_ni``, ``postgraduate_non_eu`` -- and ``is_total``
        (``True`` on the ``total`` mode rows, which are full-time plus part-time:
        sum ``df[~df.is_total]`` to add the modes, or read ``df[df.is_total]``) and ``year_start``
        (int, ``2015`` for ``"2015/16"``).

    Example:
        >>> df = get_ni_hei_enrolments()  # doctest: +SKIP
        >>> sorted(df['mode'].unique())  # doctest: +SKIP
        ['full_time', 'part_time', 'total']
    """
    path = download_file(get_workbook_url(force_refresh=force_refresh), force_refresh=force_refresh)
    return _parse_wide_table(path, "Table8")


def validate_data(df: pd.DataFrame) -> bool:
    """Check that a parsed DataFrame is structurally sound.

    Args:
        df: DataFrame returned by :func:`get_ni_domiciled_enrolments` or
            :func:`get_ni_hei_enrolments`.

    Returns:
        ``True`` if the frame passes all checks.

    Raises:
        DfEValidationError: If the frame is empty, missing ``mode``/``year``
            columns, or has no non-null numeric data.

    Example:
        >>> validate_data(get_ni_domiciled_enrolments())  # doctest: +SKIP
        True
    """
    if df.empty:
        raise DfEValidationError("DataFrame is empty")

    if not {"mode", "year"}.issubset(df.columns):
        raise DfEValidationError(f"Missing expected 'mode'/'year' columns in {list(df.columns)}")

    data_columns = [c for c in df.columns if c not in {"mode", "year", "is_total", "year_start"}]
    if not data_columns:
        raise DfEValidationError("No data columns found")

    if df[data_columns].notna().sum().sum() == 0:
        raise DfEValidationError("All data columns are entirely null")

    return True
