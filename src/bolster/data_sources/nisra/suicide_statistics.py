"""NISRA suicide statistics: registered suicides in Northern Ireland, by year, sex, age, area and more (annual).

Published as: Suicide statistics 2025; Suicide Deaths 2025 Tables; Suicides in Northern Ireland, 2025.

Every table of the annual tables workbook is read to the granularity NISRA publishes it (Tables 1 to 17):
sex, age band, marital status, Local Government District, Health and Social Care (HSC) Trust,
parliamentary constituency, urban/rural classification, NI Multiple Deprivation Measure quintile, method of
suicide, year of registration against year of occurrence, and the publisher's own crude rates, age-standardised
mortality rates (ASMR) and three-year rolling averages. Nothing is derived: every figure is the publisher's.
Tables are found by their title, not by sheet name, and a table that is missing or laid out differently
raises an error rather than returning something else.

Publisher's guidance on reporting and use
    The workbook's ``Guidance`` sheet opens: "Inaccurate use and reporting of data on suicide can have damaging
    consequences such as causing unnecessary or inappropriate concerns." It advises that "any journalist covering
    a suicide related issue, should consider following the Samaritans' media guidelines for reporting suicide",
    which contain best practice "including appropriate terminology and links to sources of support for anyone
    affected by the themes in the article".

    The NISRA series page (https://www.nisra.gov.uk/statistics/cause-death/suicide-deaths) states: "There is
    strong evidence that sensationalist media reports about suicide can lead to subsequent additional suicidal
    behaviours (suicides and suicide attempts). Media professionals should exercise caution in reporting on
    suicide, balancing the public's "right to know" against the risk of causing harm. It is therefore important
    that those reporting on suicide statistics adhere to the guidelines of safe reporting from WHO/ IASP and
    Samaritans." It lists: Lifeline - Phone 0808 808 8000; Samaritans - Freephone 116 123; Minding Your Head.

    Use the publisher's own terms for the figures: they are the "number of suicides registered", defined as
    "Suicide including Intentional Self-harm and Events of Undetermined Intent". "Of which: Intentional
    Self-harm" is the publisher's own sub-count of that figure.

    Definition (``Guidance`` sheet, Box 1): the National Statistics definition of suicide uses ICD codes X60-X84,
    intentional self-harm, for persons aged 10 and over, and Y10-Y34, injury/poisoning of undetermined intent,
    for persons aged 15 and over. ``Notes`` sheet, Note 1: the ICD codes for "Suicide and self-inflicted
    injury" are X60-X84 and Y87.0, and for "Event of Undetermined intent" Y10-Y34 and Y87.2.

    Registration year against occurrence year (``Guidance`` sheet): "Suicide death statistics and mortality
    statistics more generally are published by NISRA as the number of deaths registered within a calendar year,
    as opposed to the number that occurred in that period." Occurrence-year figures "only include those
    registered and validated by 30 June" of the following year, so "for more recent years they will be
    incomplete". "Most suicide deaths (97 per cent) are registered within three years of occurrence. Users are
    therefore cautioned against drawing inferences based on 1 year changes and should refer to occurrence
    trends based on a '3-year rolling average'." ``Notes`` sheet, Note 8: occurrence data "can not be classed
    as final" and are "subject to a lot of revision upwards" for recent years; Note 9: all suicides are
    referred to the coroner, so "there is often a period of time between when the suicide occurs and when it is
    registered" and occurrence-year data "should be treated with caution".

    Series break (``Notes`` sheet, Note 1, and ``Guidance`` sheet, "Revision of Suicide Statistical Series in
    NI"): "Following the review of NI suicide statistics covering the years 2015-2020, comparisons with the
    pre-2015 data series are advised with caution. In the tables this series break is marked with a bold line
    after the 2014 figures." The ``Guidance`` sheet describes "a break in series between 2014 and 2015", due to
    "the impact of both the classification correction and the change in the standard of proof". ``Notes``
    sheet, Note 4: the three-year rolling averages for 2015 and 2016 are not included (published as ``..``)
    because they would use pre-2015 years.

    Other notes (``Notes`` sheet): Note 3, deaths of people usually resident outside Northern Ireland are
    included in the Northern Ireland and sub-national figures, "based on where the death occurred"; Note 5 and
    Note 6, how the marital-status rates and categories are built (marriage includes civil partnerships,
    divorce includes civil partnership dissolutions, single includes deaths under 16); Note 7, age-standardised
    rates are per 100,000 population standardised to the 2013 European Standard Population, using the
    population aged 10 and over; Note 10, HSC Trust rates cannot be produced because population estimates by
    Trust are unavailable (the ``Table8`` sheet is empty for that reason); Note 11, ASMRs by deprivation
    quintile are unavailable from 2021 (published as ``-``); Note 12, "Hanging includes Strangulation and
    Suffocation", "Drug poisoning" uses the ICD codes the note lists, and "Other includes methods of suicide
    such as firearm, smoke, fire and flames, unspecified events and other poisoning".

    Withheld and unavailable cells: the publisher marks a figure it does not publish with ``-`` (not available,
    e.g. 2025 occurrence data) or ``..`` (not included, e.g. the 2015 and 2016 rolling averages); an empty cell
    is also read as missing. All three are read as ``NaN``, never zero. Counts are whole numbers as published;
    rates and rolling averages are rounded to one decimal place, the precision at which the workbook shows
    them.

    ``Correction Notice`` sheet: a correction was made to Table 16 (published 19/11/26) and to Table 14, for
    2020 only (published 01/12/26); "the correction results in small changes to the figures shown, which do not
    effect the overall trends and conclusions presented in the publication". Read the notes with
    :func:`get_publisher_notes`.

Data Source:
    NISRA publication page ``https://www.nisra.gov.uk/publications/suicide-statistics-<year>``, found from the
    series page; the ``.xlsx`` tables workbook link is scraped from it, because file names carry a varying
    suffix and are never constructed. Not in the NISRA PxStat API. Accredited Official Statistics produced by
    the NISRA Vital Statistics Unit as an addendum to the Annual Report of the Registrar General.

Update Frequency: Annual (the 2025 tables were released on 19 November 2026; the next release is stated as
    "Winter 2027").
Geographic Coverage: Northern Ireland, 11 Local Government Districts (published as "District Council"),
    5 HSC Trusts, 18 parliamentary constituencies, urban/rural classes.

Notes:
    - Figures are by year of registration unless the function says otherwise (Tables 5, 16 and 17 add the
      year of occurrence).
    - Several frames carry both aggregate and component rows (for example ``Total``, ``All``, ``Total Rural``
      and a ``Northern Ireland`` row beside the 11 districts). Filter to one level before summing.
    - Small counts: individual cells can be small; the publisher's caution about one-year changes applies to
      every breakdown.

Example:
    >>> from bolster.data_sources.nisra import suicide_statistics
    >>> df = suicide_statistics.get_suicides_by_sex()  # doctest: +SKIP
    >>> {"registration_year", "sex", "suicides", "intentional_self_harm"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pandas as pd

from bolster.utils.cache import load_workbook
from bolster.utils.excel import find_marker_row, parse_sheet
from bolster.utils.geography import UnknownLGDError, lgd_code, lgd_name
from bolster.utils.text import clean_label
from bolster.utils.web import fetch_soup, scrape_file_links

from ._base import NISRADataNotFoundError, NISRAValidationError, download_file

if TYPE_CHECKING:
    from bs4 import Tag

logger = logging.getLogger(__name__)

_ROOT = "https://www.nisra.gov.uk"
_SERIES = f"{_ROOT}/statistics/cause-death/suicide-deaths"
_EDITION_RE = re.compile(r"/publications/suicide-statistics-(\d{4})/?$", re.IGNORECASE)
_COVER_RE = re.compile(r"^suicides in northern ireland,\s*(\d{4})$", re.IGNORECASE)

#: Pointer shown by the CLI. The full text is in this module's docstring and in the workbook's sheets.
GUIDANCE_POINTER = (
    "Publisher's guidance on reporting and use: see the Guidance, Notes and Correction Notice sheets of the "
    "workbook (bolster.data_sources.nisra.suicide_statistics.get_publisher_notes) and the NISRA series page "
    f"{_SERIES}. Follow the Samaritans media guidelines and the WHO/IASP safe-reporting guidelines. Figures are "
    "by registration year; the publisher cautions against drawing inferences from one-year changes. "
    "Lifeline - Phone 0808 808 8000; Samaritans - Freephone 116 123; Minding Your Head."
)

#: Code of the Northern Ireland total row, as used by the PxStat-based modules.
NI_CODE = "N92000002"

_HSCT_CODES = {
    "Belfast": "BHSCT",
    "Northern": "NHSCT",
    "South Eastern": "SEHSCT",
    "Southern": "SHSCT",
    "Western": "WHSCT",
    "Total": NI_CODE,
}
_SEX = {"persons": "All", "males": "Male", "females": "Female"}
_WITHHELD = {"-", "–", "..", "…"}
_NOTE_RE = re.compile(r"\[[^\]]*\]")
_PERIOD_RE = re.compile(r",?\s*\d{4}\s*(?:-|to)\s*\d{4}\s*$", re.IGNORECASE)
_CONTINUATION_STARTS = ("this sheet", "freeze panes", "please press")
_RATE_DECIMALS = 1

_TITLES = {
    "sex": "number of suicides registered in northern ireland by sex",
    "age": "number of suicides registered in northern ireland by sex and age",
    "marital": "number and crude mortality rate per 100,000 population aged 16+ for suicides registered in "
    "northern ireland by marital status",
    "rates": "suicide rate and age-standardised mortality rate (asmr) per 100,000 population for suicides "
    "registered in northern ireland by sex",
    "occurrence_matrix": "number of suicides registered in northern ireland by year of registration and year of "
    "occurrence, and median time between occurrence and registration",
    "lgd": "number of suicides registered in northern ireland by local government district",
    "trust": "number of suicides registered in northern ireland by health and social care trust and sex",
    "trust_rates": "number of suicides registered, suicide rate and age-standardised mortality rate (asmr) per "
    "100,000 population for suicides registered in northern ireland by health and social care trust",
    "constituency": "number of suicides registered in northern ireland by parliamentary constituency",
    "urban_rural": "number of suicides registered in northern ireland by urban rural classification",
    "deprivation": "number of suicides registered in northern ireland by ni multiple deprivation measure (2017)",
    "deprivation_rates": "age-standardised mortality rate (asmr) per 100,000 population for suicides registered in "
    "northern ireland by ni multiple deprivation measure (2017)",
    "method_sex": "number of suicides registered in northern ireland by method and sex",
    "method_age": "number of suicides registered in northern ireland by method and age",
    "method_trust": "number of suicides registered in northern ireland by method and health and social care trust",
    "occurring": "number of suicides occurring in northern ireland by sex",
    "occurring_rates": "age-standardised mortality rate (asmr) per 100,000 population for suicides registered and "
    "occurring in northern ireland by sex",
}


@dataclass(frozen=True)
class _Edition:
    """An opened tables workbook: its publication year, source URL and the normalised title of each sheet."""

    year: int
    url: str
    workbook: pd.ExcelFile
    titles: dict[str, str]


def _label(value: object) -> str:
    return clean_label(value).lower()


def _normalise_title(text: str) -> str:
    """A sheet title without note references and the trailing period, whitespace collapsed, lower case."""
    text = clean_label(_NOTE_RE.sub("", text))
    text = re.sub(r"\s+,", ",", text)
    return _PERIOD_RE.sub("", text).strip().lower()


def _editions(force_refresh: bool) -> dict[int, str]:
    """Publication pages linked from the series page, by publication year."""
    try:
        soup = fetch_soup(_SERIES, force_refresh=force_refresh)
    except Exception as exc:
        raise NISRADataNotFoundError(f"Could not read the NISRA series page {_SERIES}: {exc}") from exc
    found: dict[int, str] = {}
    for anchor in soup.find_all("a", href=True):
        match = _EDITION_RE.search(str(cast("Tag", anchor)["href"]))
        if match:
            found.setdefault(int(match.group(1)), f"{_ROOT}{match.group(0).rstrip('/')}")
    if not found:
        raise NISRADataNotFoundError(f"No annual publication is linked from the NISRA series page {_SERIES}")
    return found


def get_publication_url(year: int | None = None, force_refresh: bool = False) -> tuple[int, str]:
    """Find the tables workbook of an annual release by scraping the publication pages.

    Args:
        year: Publication year (for example ``2025``); ``None`` takes the newest release linked from the series
            page.
        force_refresh: Bypass the page cache.

    Returns:
        ``(year, url)`` of the ``.xlsx`` workbook.

    Raises:
        NISRADataNotFoundError: If the series page, the requested year's publication page or its ``.xlsx``
            tables workbook cannot be found. There is no fallback to another year.
    """
    editions = _editions(force_refresh)
    if year is None:
        year = max(editions)
    elif year not in editions:
        raise NISRADataNotFoundError(f"No {year} release is linked from {_SERIES}; published: {sorted(editions)}")
    page = editions[year]
    try:
        links = scrape_file_links(page, ".xlsx", base_url=_ROOT, force_refresh=force_refresh)
    except Exception as exc:
        raise NISRADataNotFoundError(f"Could not read the {year} publication page {page}: {exc}") from exc
    workbooks = [link["url"] for link in links if link["url"].lower().split("?")[0].endswith(".xlsx")]
    if len(workbooks) > 1:
        workbooks = [url for url in workbooks if "tables" in url.lower()]
    if len(workbooks) != 1:
        raise NISRADataNotFoundError(f"Expected one .xlsx tables workbook on {page}, found {len(workbooks)}")
    return year, workbooks[0]


def _open(year: int | None, force_refresh: bool) -> _Edition:
    """Download and open a workbook, check it is the requested release and index its sheets by title."""
    edition, url = get_publication_url(year, force_refresh)
    workbook = load_workbook(url, download_file, force_refresh=force_refresh)
    titles: dict[str, str] = {}
    cover_year: int | None = None
    for sheet in workbook.sheet_names:
        head = parse_sheet(workbook, str(sheet), header=None, nrows=2, usecols=[0])
        if head.empty:
            continue
        first = clean_label(head.iat[0, 0])
        cover = _COVER_RE.match(first)
        if cover:
            cover_year = int(cover.group(1))
        second = clean_label(head.iat[1, 0]) if len(head) > 1 else ""
        if second and not second.lower().startswith(_CONTINUATION_STARTS):
            first = f"{first} {second}"
        titles[str(sheet)] = _normalise_title(first)
    if cover_year != edition:
        raise NISRAValidationError(f"The workbook at {url} is for {cover_year}, not the requested {edition}")
    logger.info("Opened the %s vital statistics tables from %s", edition, url)
    return _Edition(edition, url, workbook, titles)


def _table(edition: _Edition, key: str) -> pd.DataFrame:
    """The raw cells of the one sheet whose title matches ``key``.

    Raises:
        NISRADataNotFoundError: If no sheet, or more than one sheet, has that title.
    """
    matches = [sheet for sheet, title in edition.titles.items() if title == _TITLES[key]]
    if len(matches) != 1:
        raise NISRADataNotFoundError(
            f"Expected one sheet titled {_TITLES[key]!r} in the {edition.year} workbook, found {len(matches)}"
        )
    return parse_sheet(edition.workbook, matches[0], header=None)


def _count(value: object, where: str) -> float:
    """A published figure: withheld markers and empty cells become NaN, never zero.

    Raises:
        NISRAValidationError: If the cell is neither a number nor a withheld marker, or is negative.
    """
    if isinstance(value, str):
        if value.strip() in _WITHHELD:
            return float("nan")
        raise NISRAValidationError(f"Unexpected non-numeric value {value!r} in {where}")
    if pd.isna(value):
        return float("nan")
    number = float(cast("float", value))
    if number < 0:
        raise NISRAValidationError(f"Negative value {value!r} in {where}")
    return number


def _year(value: object, where: str) -> int:
    """A calendar year from a cell that may hold ``2015``, ``2015.0`` or ``"2015"``."""
    try:
        number = float(str(value).strip())
        year = int(number)
    except (TypeError, ValueError, OverflowError) as exc:
        raise NISRAValidationError(f"Expected a year in {where}, found {value!r}") from exc
    if year != number or not 1900 <= year <= 2100:
        raise NISRAValidationError(f"Expected a year in {where}, found {value!r}")
    return year


def _header_row(raw: pd.DataFrame, label: str, table: str) -> int:
    row = find_marker_row(raw, lambda v: _label(v) == label.lower(), max_rows=10)
    if row is None:
        raise NISRAValidationError(f"{table}: no header row starting {label!r} in its first 10 rows")
    return row


def _data_rows(raw: pd.DataFrame, header: int) -> Iterator[int]:
    for row in range(header + 1, raw.shape[0]):
        if not pd.isna(raw.iat[row, 0]):
            yield row


def _year_rows(raw: pd.DataFrame, table: str, header_label: str) -> tuple[dict[int, str], list[tuple[int, int]]]:
    """Column labels (by index, from column 1) and ``(row, year)`` pairs of a table with years down the side."""
    header = _header_row(raw, header_label, table)
    labels = {c: clean_label(raw.iat[header, c]) for c in range(1, raw.shape[1]) if not pd.isna(raw.iat[header, c])}
    rows = [(r, _year(raw.iat[r, 0], f"{table} row {r + 1}")) for r in _data_rows(raw, header)]
    if not labels or not rows:
        raise NISRAValidationError(f"{table}: no data under the header {header_label!r}")
    return labels, rows


def _round_rates(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    df[columns] = df[columns].round(_RATE_DECIMALS)
    return df


def _check_parts(
    df: pd.DataFrame, keys: list[str], part: str, total: str, value: str, table: str, warn_only: bool = False
) -> None:
    """Check that the components of each group add up to the group's published total row.

    Groups with a withheld or missing cell are skipped: the components cannot be summed. With ``warn_only`` a
    disagreement in the publisher's own figures is logged as a warning and the figures are kept as published.

    Raises:
        NISRAValidationError: If a group's components differ from its published total (unless ``warn_only``).
    """
    for key, group in df.groupby(keys, sort=False):
        totals = group.loc[group[part] == total, value]
        parts = group.loc[group[part] != total, value]
        if len(totals) != 1 or totals.isna().any() or parts.isna().any() or parts.empty:
            continue
        if float(parts.sum()) != float(totals.iloc[0]):
            message = f"{table}: {value} for {key} is {totals.iloc[0]} but its parts sum to {parts.sum()}"
            if not warn_only:
                raise NISRAValidationError(message)
            logger.warning("%s (kept as published)", message)


def _sex_and_measure(raw: pd.DataFrame, table: str, year_header: str, year_column: str) -> pd.DataFrame:
    """Tables 1 and 16: one row per year and sex with the total, the rolling average and the self-harm sub-count."""
    labels, rows = _year_rows(raw, table, year_header)
    columns: dict[tuple[str, str], int] = {}
    for col, text in labels.items():
        sex_word, _, measure = text.lower().partition(" ")
        if sex_word not in _SEX:
            raise NISRAValidationError(f"{table}: unexpected column {text!r}")
        if "rolling average" in measure:
            name = "three_year_rolling_average"
        elif "of which" in measure:
            name = "intentional_self_harm"
        elif measure.startswith("suicide including"):
            name = "suicides"
        else:
            raise NISRAValidationError(f"{table}: unexpected column {text!r}")
        if (_SEX[sex_word], name) in columns:
            raise NISRAValidationError(f"{table}: column {text!r} appears twice")
        columns[(_SEX[sex_word], name)] = col
    for sex in _SEX.values():
        for name in ("suicides", "intentional_self_harm"):
            if (sex, name) not in columns:
                raise NISRAValidationError(f"{table}: no {name} column for {sex}")
    records = []
    for row, year in rows:
        for sex in _SEX.values():
            record: dict[str, object] = {year_column: year, "sex": sex}
            for name in ("suicides", "intentional_self_harm", "three_year_rolling_average"):
                col = columns.get((sex, name))
                record[name] = float("nan") if col is None else _count(raw.iat[row, col], f"{table} row {row + 1}")
            records.append(record)
    return _round_rates(pd.DataFrame(records), ["three_year_rolling_average"])


def _category_table(raw: pd.DataFrame, table: str, category: str, category_name: str, band_name: str) -> pd.DataFrame:
    """Tables 2, 7, 14 and 15: a year and a category down the side, bands across the top."""
    labels, rows = _year_rows(raw, table, "Registration Year")
    if _label(labels.get(1)) != category.lower():
        raise NISRAValidationError(f"{table}: expected column 2 to be {category!r}, found {labels.get(1)!r}")
    bands = {col: text for col, text in labels.items() if col != 1}
    if not bands:
        raise NISRAValidationError(f"{table}: no value columns")
    records = []
    for row, year in rows:
        for col, band in bands.items():
            records.append(
                {
                    "registration_year": year,
                    category_name: clean_label(raw.iat[row, 1]),
                    band_name: band,
                    "suicides": _count(raw.iat[row, col], f"{table} row {row + 1}"),
                }
            )
    return pd.DataFrame(records)


def _wide(raw: pd.DataFrame, table: str, label_headers: list[str], names: list[str]) -> pd.DataFrame:
    """Tables 6, 9, 10 and 13: one or two label columns, then one column per consecutive year."""
    header = _header_row(raw, label_headers[0], table)
    width = len(label_headers)
    for index, expected in enumerate(label_headers):
        if _label(raw.iat[header, index]) != expected.lower():
            raise NISRAValidationError(f"{table}: expected column {index + 1} to be {expected!r}")
    years: dict[int, int] = {}
    for col in range(width, raw.shape[1]):
        if pd.isna(raw.iat[header, col]):
            break
        years[col] = _year(raw.iat[header, col], f"{table} header")
    values = list(years.values())
    if not values or values != list(range(values[0], values[0] + len(values))):
        raise NISRAValidationError(f"{table}: year columns are missing or not consecutive: {values}")
    records = []
    for row in _data_rows(raw, header):
        labels = [clean_label(raw.iat[row, index]) for index in range(width)]
        for col, year in years.items():
            record: dict[str, object] = dict(zip(names, labels, strict=True))
            record["registration_year"] = year
            record["suicides"] = _count(raw.iat[row, col], f"{table} row {row + 1}")
            records.append(record)
    if not records:
        raise NISRAValidationError(f"{table}: no data rows")
    return pd.DataFrame(records)


def get_suicides_by_sex(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered in Northern Ireland by sex, with the three-year rolling average (Table 1).

    Guidance (``Guidance`` sheet): figures are by registration year, not occurrence year; users are cautioned
    against drawing inferences from one-year changes and pointed to the three-year rolling average. Describe the
    figures as the publisher does: the number of suicides registered, "Suicide including Intentional Self-harm
    and Events of Undetermined Intent". See the module docstring for the publisher's reporting guidance and
    for its note on the 2014/2015 series break (``Notes`` sheet, Note 1).

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``sex`` (``All``, ``Male``, ``Female``; the publisher's
        Persons, Males, Females), ``suicides`` (including intentional self-harm and events of undetermined
        intent), ``intentional_self_harm`` (the publisher's "of which" count) and
        ``three_year_rolling_average`` (published for ``All`` only; ``NaN`` for 2015 and 2016, which the
        publisher does not include, Note 4, and ``NaN`` for Male and Female, which it does not publish).

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the table layout differs or the sexes do not add up to the total.
    """
    df = _sex_and_measure(
        _table(_open(year, force_refresh), "sex"), "Table 1", "Registration Year", "registration_year"
    )
    for value in ("suicides", "intentional_self_harm"):
        _check_parts(df, ["registration_year"], "sex", "All", value, "Table 1")
    return df


def get_suicides_by_sex_and_age(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by sex and age band (Table 2).

    Guidance (``Guidance`` sheet): figures are by registration year; the publisher cautions against drawing
    inferences from one-year changes. Small counts in single age bands are volatile. See the module docstring
    for the publisher's reporting guidance.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``sex`` (``All``, ``Male``, ``Female``), ``age_band`` (``Total``,
        ``<20``, ``20-24`` ... ``70-74``, ``75+``, as published) and ``suicides``. ``Total`` and ``All`` rows are
        aggregates of the others.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the table layout differs or the parts do not add up to the published totals.
    """
    df = _category_table(_table(_open(year, force_refresh), "age"), "Table 2", "Sex", "sex", "age_band")
    _check_parts(df, ["registration_year", "sex"], "age_band", "Total", "suicides", "Table 2")
    _check_parts(df, ["registration_year", "age_band"], "sex", "All", "suicides", "Table 2")
    return df


def get_suicides_by_marital_status(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered and the publisher's crude mortality rate by marital status (Table 3).

    Guidance (``Notes`` sheet): the rate is per 100,000 population aged 16 and over (Note 5), using 2011 Census
    population for years before 2017 and the Census 2021 marital and civil partnership status table from 2017,
    with civil partnership and separated added to the married count; marriage includes civil partnerships,
    divorce includes civil partnership dissolutions and single includes deaths under 16 (Note 6). Figures are
    by registration year; the publisher cautions against inferences from one-year changes.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``marital_status`` (``Total``, ``Single``, ``Married``,
        ``Divorced``, ``Widowed``), ``suicides``, ``crude_rate_per_100000`` (the publisher's rate) and
        ``population_year`` (the census year in the publisher's row label, "Crude Mortality Rate (2021
        Population)").

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the table layout differs or a year lacks its count or rate row.
    """
    raw = _table(_open(year, force_refresh), "marital")
    header = _header_row(raw, "Registration Year", "Table 3")
    if _label(raw.iat[header, 1]) != "number and rate":
        raise NISRAValidationError("Table 3: expected column 2 to be 'Number and Rate'")
    statuses = {c: clean_label(raw.iat[header, c]) for c in range(2, raw.shape[1]) if not pd.isna(raw.iat[header, c])}
    if not statuses:
        raise NISRAValidationError("Table 3: no marital status columns")
    counts: dict[tuple[int, str], float] = {}
    rates: dict[tuple[int, str], float] = {}
    population: dict[int, int] = {}
    for row in _data_rows(raw, header):
        where = f"Table 3 row {row + 1}"
        row_year = _year(raw.iat[row, 0], where)
        kind = _label(raw.iat[row, 1])
        if kind == "number of suicides":
            target = counts
        elif kind.startswith("crude mortality rate"):
            target = rates
            match = re.search(r"\((\d{4}) population\)", kind)
            if match is None:
                raise NISRAValidationError(f"{where}: no population year in {kind!r}")
            population[row_year] = int(match.group(1))
        else:
            raise NISRAValidationError(f"{where}: unexpected row label {kind!r}")
        for col, status in statuses.items():
            target[(row_year, status)] = _count(raw.iat[row, col], where)
    if set(counts) != set(rates) or not counts:
        raise NISRAValidationError("Table 3: the number and rate rows do not cover the same years")
    records = [
        {
            "registration_year": row_year,
            "marital_status": status,
            "suicides": counts[(row_year, status)],
            "crude_rate_per_100000": rates[(row_year, status)],
            "population_year": population[row_year],
        }
        for row_year, status in counts
    ]
    df = _round_rates(pd.DataFrame(records), ["crude_rate_per_100000"])
    _check_parts(df, ["registration_year"], "marital_status", "Total", "suicides", "Table 3")
    return df


def get_suicide_rates(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The publisher's suicide rate and age-standardised mortality rate (ASMR) by sex (Table 4).

    Guidance (``Notes`` sheet, Note 7): age-standardised rates are per 100,000 population, standardised to the
    2013 European Standard Population, using the population aged 10 and over, "in line with the suicide
    definition". They are published to allow comparison between populations with different age structures. The
    publisher cautions against drawing inferences from one-year changes. The rates are the publisher's; none are
    calculated here.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``sex`` (``All``, ``Male``, ``Female``), ``suicide_rate`` (the
        publisher's "Suicide Rate" per 100,000 population) and ``asmr`` (per 100,000), both rounded to one
        decimal place as the workbook shows them.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the table layout differs.
    """
    raw = _table(_open(year, force_refresh), "rates")
    labels, rows = _year_rows(raw, "Table 4", "Registration Year")
    mapping = {
        "suicide rate": ("All", "suicide_rate"),
        "male": ("Male", "suicide_rate"),
        "female": ("Female", "suicide_rate"),
        "asmr total": ("All", "asmr"),
        "asmr male": ("Male", "asmr"),
        "asmr female": ("Female", "asmr"),
    }
    columns: dict[tuple[str, str], int] = {}
    for col, text in labels.items():
        target = mapping.get(re.sub(r"\s*-\s*", " ", text.lower()))
        if target is None or target in columns:
            raise NISRAValidationError(f"Table 4: unexpected or repeated column {text!r}")
        columns[target] = col
    if len(columns) != len(mapping):
        raise NISRAValidationError(f"Table 4: columns missing; found {sorted(labels.values())}")
    records = [
        {
            "registration_year": row_year,
            "sex": sex,
            "suicide_rate": _count(raw.iat[row, columns[(sex, "suicide_rate")]], f"Table 4 row {row + 1}"),
            "asmr": _count(raw.iat[row, columns[(sex, "asmr")]], f"Table 4 row {row + 1}"),
        }
        for row, row_year in rows
        for sex in ("All", "Male", "Female")
    ]
    return _round_rates(pd.DataFrame(records), ["suicide_rate", "asmr"])


def _occurrence_matrix(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Table 5 as a long matrix and as the median days to register by registration year."""
    labels, rows = _year_rows(raw, "Table 5", "Registration Year")
    total_col = next((c for c, t in labels.items() if t.lower() == "number of suicides"), None)
    median_col = next((c for c, t in labels.items() if t.lower().startswith("median")), None)
    if total_col is None or median_col is None:
        raise NISRAValidationError("Table 5: no 'Number of Suicides' or 'Median time' column")
    occurrence = {c: t for c, t in labels.items() if c not in (total_col, median_col)}
    if not occurrence:
        raise NISRAValidationError("Table 5: no year-of-occurrence columns")
    matrix, medians = [], []
    for row, row_year in rows:
        where = f"Table 5 row {row + 1}"
        total = _count(raw.iat[row, total_col], where)
        cells = []
        for col, text in occurrence.items():
            is_prior = text.lower().startswith("prior to")
            occurred = None if is_prior else _year(text, f"Table 5 header {text!r}")
            cells.append(
                {
                    "registration_year": row_year,
                    "occurrence_year": pd.NA if occurred is None else occurred,
                    "occurrence_period": text if occurred is None else str(occurred),
                    "suicides": _count(raw.iat[row, col], where),
                }
            )
        parts = pd.Series([c["suicides"] for c in cells], dtype=float)
        if pd.isna(total) or (not parts.isna().any() and float(parts.sum()) != total):
            raise NISRAValidationError(f"Table 5 {row_year}: the year-of-occurrence counts do not add up to {total}")
        matrix.extend(cells)
        medians.append(
            {"registration_year": row_year, "median_days_to_register": _count(raw.iat[row, median_col], where)}
        )
    frame = pd.DataFrame(matrix)
    frame["occurrence_year"] = frame["occurrence_year"].astype("Int64")
    return frame, pd.DataFrame(medians)


def get_suicides_by_occurrence_year(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered, by year of registration and year of occurrence (Table 5).

    Guidance (``Notes`` sheets, Notes 8 and 9; ``Guidance`` sheet): the publisher publishes registrations
    within a calendar year, not deaths occurring in it; all suicides are referred to the coroner, so there is
    often a period between the death and its registration. Occurrence figures for recent years are incomplete
    and treated with caution.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``occurrence_year`` (``<NA>`` for the publisher's "Prior to 2005"
        column), ``occurrence_period`` (the column label as published) and ``suicides``. The publisher's zeros
        (a death cannot be registered before it occurs) are kept as published.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs or a row does not add up to its published total.
    """
    return _occurrence_matrix(_table(_open(year, force_refresh), "occurrence_matrix"))[0]


def get_median_days_to_register(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Median time between occurrence and registration, in days, by registration year (Table 5).

    Guidance (``Notes`` sheet, Note 9): "The median is provided in days." Registration can follow the death by
    a long period because every suicide is referred to the coroner.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year`` and ``median_days_to_register``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs.
    """
    return _occurrence_matrix(_table(_open(year, force_refresh), "occurrence_matrix"))[1]


def get_suicides_by_lgd(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by Local Government District of the death (Table 6).

    Guidance (``Notes`` sheet, Note 3): deaths of people whose usual residence is outside Northern Ireland are
    included in the national and sub-national figures, "based on where the death occurred". Figures are by
    registration year; the publisher cautions against inferences from one-year changes, and district counts
    are small. See the module docstring for the publisher's reporting guidance.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``lgd_code`` (``N09000001``-``N09000011``; ``N92000002`` for the
        Northern Ireland row), ``lgd`` (canonical district name from :mod:`bolster.utils.geography`) and
        ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs, a district is unrecognised or the districts do not add up
            to the Northern Ireland row.
    """
    raw = _table(_open(year, force_refresh), "lgd")
    df = _wide(raw, "Table 6", ["District Council"], ["lgd"])
    codes: dict[str, str] = {}
    for label in df["lgd"].unique():
        if label == "Northern Ireland":
            codes[label] = NI_CODE
            continue
        try:
            codes[label] = lgd_code(label)
        except UnknownLGDError as exc:
            raise NISRAValidationError(f"Table 6: unrecognised district {label!r}") from exc
    df.insert(0, "lgd_code", df["lgd"].map(codes))
    df["lgd"] = [("Northern Ireland" if c == NI_CODE else lgd_name(c)) for c in df["lgd_code"]]
    _check_parts(df, ["registration_year"], "lgd_code", NI_CODE, "suicides", "Table 6")
    return df


def get_suicides_by_hsc_trust(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by HSC Trust and sex (Table 7).

    Guidance (``Notes`` sheet, Note 10): the publisher cannot produce rates by HSC Trust because population
    estimates by Trust are unavailable; only counts are published (see :func:`get_hsc_trust_rates`). Figures are
    by registration year; the publisher cautions against inferences from one-year changes.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``sex`` (``All``, ``Male``, ``Female``), ``hsct_code``
        (``BHSCT``, ``NHSCT``, ``SEHSCT``, ``SHSCT``, ``WHSCT``; ``N92000002`` for the publisher's ``Total``),
        ``hsc_trust`` (as published) and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs, a Trust is unrecognised or the parts do not add up.
    """
    df = _category_table(_table(_open(year, force_refresh), "trust"), "Table 7", "Sex", "sex", "hsc_trust")
    return _with_trust_codes(df, "Table 7", ["registration_year", "sex"], "All", "sex", "suicides")


def _with_trust_codes(
    df: pd.DataFrame, table: str, keys: list[str], total: str, other: str, value: str
) -> pd.DataFrame:
    unknown = sorted(set(df["hsc_trust"]) - set(_HSCT_CODES))
    if unknown:
        raise NISRAValidationError(f"{table}: unrecognised HSC Trust columns {unknown}")
    df.insert(list(df.columns).index("hsc_trust"), "hsct_code", df["hsc_trust"].map(_HSCT_CODES))
    _check_parts(df, keys, "hsct_code", NI_CODE, value, table)
    _check_parts(df, ["registration_year", "hsc_trust"], other, total, value, table)
    return df


def get_hsc_trust_rates(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicide counts, rates and ASMRs by HSC Trust (Table 8); the publisher leaves this table empty.

    Guidance (``Notes`` sheet, Note 10): "A complete series of Mid-Year Population Estimates for 2022 to 2025 by
    HSCT are currently unavailable; it has therefore not been possible to produce rates by HSCT for these
    years." The ``Table8`` sheet carries only the explanation that the population series is unavailable.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        Never returns while the table is empty.

    Raises:
        NISRADataNotFoundError: Always while the sheet has no table, with the publisher's explanation.
        NISRAValidationError: If the sheet now holds a table, whose layout is not read.
    """
    raw = _table(_open(year, force_refresh), "trust_rates")
    marker = find_marker_row(raw, lambda v: _label(v).startswith("please press"), max_rows=10)
    if marker is None:
        raise NISRAValidationError("Table 8: no 'Please press here' line after the title")
    body = [[clean_label(v) for v in raw.iloc[r] if not pd.isna(v)] for r in range(marker + 1, raw.shape[0])]
    body = [cells for cells in body if cells]
    if any(len(cells) > 1 for cells in body):
        raise NISRAValidationError("Table 8 now holds a table; its layout is not supported by this reader")
    explanation = " ".join(cells[0] for cells in body)
    raise NISRADataNotFoundError(f"Table 8 (suicides by HSC Trust with rates) is empty in the workbook: {explanation}")


def get_suicides_by_constituency(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by parliamentary constituency (Table 9).

    Guidance: figures are by registration year, constituency counts are small and the publisher cautions
    against inferences from one-year changes. Deaths of people usually resident outside Northern Ireland are
    included by where the death occurred (``Notes`` sheet, Note 3). The workbook gives no constituency codes.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``constituency`` (as published; includes a ``Northern Ireland``
        row) and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs or the constituencies do not add up to the Northern Ireland
            row.
    """
    raw = _table(_open(year, force_refresh), "constituency")
    df = _wide(raw, "Table 9", ["Parliamentary Constituency"], ["constituency"])
    _check_parts(df, ["registration_year"], "constituency", "Northern Ireland", "suicides", "Table 9")
    return df


def get_suicides_by_urban_rural(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by urban/rural classification (Table 10).

    Guidance: figures are by registration year and the publisher cautions against inferences from one-year
    changes. The table has no Northern Ireland row.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``urban_rural`` (as published: five classes plus ``Total Rural``
        and ``Total Urban``, which are aggregates of the classes) and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs.
    """
    return _wide(
        _table(_open(year, force_refresh), "urban_rural"), "Table 10", ["Urban Rural Classification"], ["urban_rural"]
    )


def get_suicides_by_deprivation(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by NI Multiple Deprivation Measure (2017) quintile (Table 11).

    Guidance: figures are by registration year and the publisher cautions against inferences from one-year
    changes. The quintile classification is the 2017 measure.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``quintile`` (``Quintile 1 - most deprived`` ...
        ``Quintile 5 - least deprived``, and ``Total``) and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs or the quintiles do not add up to the total.
    """
    raw = _table(_open(year, force_refresh), "deprivation")
    labels, rows = _year_rows(raw, "Table 11", "Registration Year")
    return _quintiles(raw, "Table 11", "suicides", labels, rows)


def _quintiles(
    raw: pd.DataFrame, table: str, value: str, labels: dict[int, str], rows: list[tuple[int, int]]
) -> pd.DataFrame:
    df = pd.DataFrame(
        [
            {"registration_year": y, "quintile": text, value: _count(raw.iat[r, c], f"{table} row {r + 1}")}
            for r, y in rows
            for c, text in labels.items()
        ]
    )
    if value == "suicides":
        _check_parts(df, ["registration_year"], "quintile", "Total", value, table)
    return df


def get_suicide_rates_by_deprivation(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Age-standardised mortality rates (ASMR) by NI Multiple Deprivation Measure (2017) quintile (Table 12).

    Guidance (``Notes`` sheet): rates are per 100,000 population standardised to the 2013 European Standard
    Population (Note 7). Note 11: mid-year population estimates by deprivation measure for 2021 to 2025 are
    unavailable, so those years' ASMRs are not published (``-``) and are read here as ``NaN``, never zero.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``quintile`` and ``asmr`` (per 100,000, one decimal place).

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs.
    """
    raw = _table(_open(year, force_refresh), "deprivation_rates")
    labels, rows = _year_rows(raw, "Table 12", "Registration Year")
    return _round_rates(_quintiles(raw, "Table 12", "asmr", labels, rows), ["asmr"])


def get_suicides_by_method_and_sex(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by method and sex (Table 13).

    Guidance: this table is part of the publisher's workbook and is read as published. The publisher's
    reporting guidance (module docstring) applies, including the Samaritans media guidelines, which cover
    appropriate terminology. ``Notes`` sheet, Note 12: "Hanging includes Strangulation and Suffocation"; "Other
    includes methods of suicide such as firearm, smoke, fire and flames, unspecified events and other
    poisoning". Figures are by registration year.

    Each sex's methods are checked against that sex's total and raise if they differ. Where the publisher's
    ``All`` figure for a method differs from its Male plus Female figures, the figures are kept as published and a
    warning is logged.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``sex`` (``All``, ``Male``, ``Female``), ``method`` (``All``, ``Hanging``,
        ``Drug poisoning``, ``Other``), ``registration_year`` and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs or a sex's methods do not add up to its total.
    """
    df = _wide(
        _table(_open(year, force_refresh), "method_sex"), "Table 13", ["Sex", "Method of suicide"], ["sex", "method"]
    )
    _check_parts(df, ["registration_year", "sex"], "method", "All", "suicides", "Table 13")
    _check_parts(df, ["registration_year", "method"], "sex", "All", "suicides", "Table 13", warn_only=True)
    return df


def get_suicides_by_method_and_age(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by method and age band (Table 14).

    Guidance: read as published; the publisher's reporting guidance (module docstring) applies. ``Notes`` sheet,
    Note 12 defines the methods. ``Correction Notice`` sheet: the 2020 total registered by method was corrected
    and republished on 01/12/26. A cell the publisher leaves empty is read as ``NaN``, never zero.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``method`` (``All``, ``Hanging``, ``Drug poisoning``, ``Other``),
        ``age_band`` (``Total`` and the bands of Table 2) and ``suicides``.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs or the parts do not add up.
    """
    df = _category_table(
        _table(_open(year, force_refresh), "method_age"), "Table 14", "Method of suicide", "method", "age_band"
    )
    _check_parts(df, ["registration_year", "method"], "age_band", "Total", "suicides", "Table 14")
    _check_parts(df, ["registration_year", "age_band"], "method", "All", "suicides", "Table 14")
    return df


def get_suicides_by_method_and_hsc_trust(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides registered by method and HSC Trust (Table 15).

    Guidance: read as published; the publisher's reporting guidance (module docstring) applies. ``Notes`` sheet,
    Note 12 defines the methods. Counts by method and Trust are small.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``registration_year``, ``method``, ``hsct_code``, ``hsc_trust`` and ``suicides``, as
        :func:`get_suicides_by_hsc_trust` and :func:`get_suicides_by_method_and_age`.

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs, a Trust is unrecognised or the parts do not add up.
    """
    df = _category_table(
        _table(_open(year, force_refresh), "method_trust"), "Table 15", "Method of suicide", "method", "hsc_trust"
    )
    return _with_trust_codes(df, "Table 15", ["registration_year", "method"], "All", "method", "suicides")


def get_suicides_by_occurrence(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Suicides occurring in Northern Ireland, by year of occurrence and sex (Table 16).

    Guidance (``Notes`` sheet, Note 8): occurrence data "can not be classed as final"; for the most recent
    years the numbers "are subject to a lot of revision upwards"; the table includes registrations up to 30 June
    of the following year; "users are therefore cautioned against drawing inferences based on one year changes
    and should refer to occurrence trends based on a 'three-year rolling average'". Data for the latest year are
    not provided. ``Correction Notice`` sheet: Table 16 was corrected and republished on 19/11/26. Where the
    publisher's ``All`` figure differs from its Male plus Female figures, the figures are kept as published and a
    warning is logged.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``occurrence_year``, ``sex`` (``All``, ``Male``, ``Female``), ``suicides``,
        ``intentional_self_harm`` and ``three_year_rolling_average`` (as :func:`get_suicides_by_sex`;
        ``NaN`` where the publisher uses ``..``).

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs.
    """
    df = _sex_and_measure(
        _table(_open(year, force_refresh), "occurring"), "Table 16", "Occurrence Year", "occurrence_year"
    )
    for value in ("suicides", "intentional_self_harm"):
        _check_parts(df, ["occurrence_year"], "sex", "All", value, "Table 16", warn_only=True)
    return df


def get_rates_by_registration_and_occurrence(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Age-standardised mortality rates (ASMR) for suicides by year of registration and of occurrence (Table 17).

    Guidance (``Notes`` sheet): Note 7, per 100,000 population standardised to the 2013 European Standard
    Population; Note 8, occurrence-based figures cannot be classed as final and are not provided for the latest
    year (published as ``-``, read here as ``NaN``). The publisher cautions against drawing inferences from
    one-year changes. The rates are the publisher's; none are calculated here.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``year``, ``sex`` (``All``, ``Male``, ``Female``), ``asmr_registration`` and
        ``asmr_occurrence`` (per 100,000, one decimal place).

    Raises:
        NISRADataNotFoundError: If the release or table is not found.
        NISRAValidationError: If the layout differs.
    """
    raw = _table(_open(year, force_refresh), "occurring_rates")
    labels, rows = _year_rows(raw, "Table 17", "Year")
    mapping = {
        "registration year": ("All", "asmr_registration"),
        "registration male": ("Male", "asmr_registration"),
        "registration female": ("Female", "asmr_registration"),
        "occurrence year": ("All", "asmr_occurrence"),
        "occurrence male": ("Male", "asmr_occurrence"),
        "occurrence female": ("Female", "asmr_occurrence"),
    }
    columns: dict[tuple[str, str], int] = {}
    for col, text in labels.items():
        target = mapping.get(re.sub(r"\s*-\s*", " ", text.lower()))
        if target is None or target in columns:
            raise NISRAValidationError(f"Table 17: unexpected or repeated column {text!r}")
        columns[target] = col
    if len(columns) != len(mapping):
        raise NISRAValidationError(f"Table 17: columns missing; found {sorted(labels.values())}")
    records = [
        {
            "year": row_year,
            "sex": sex,
            "asmr_registration": _count(raw.iat[row, columns[(sex, "asmr_registration")]], f"Table 17 row {row + 1}"),
            "asmr_occurrence": _count(raw.iat[row, columns[(sex, "asmr_occurrence")]], f"Table 17 row {row + 1}"),
        }
        for row, row_year in rows
        for sex in ("All", "Male", "Female")
    ]
    return _round_rates(pd.DataFrame(records), ["asmr_registration", "asmr_occurrence"])


def get_publisher_notes(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The publisher's own ``Guidance``, ``Notes`` and ``Correction Notice`` sheets, one row per line of text.

    Use this to read the publisher's guidance on reporting and use, its definitions, footnotes and correction
    notices as published, rather than a paraphrase.

    Args:
        year: Publication year; ``None`` takes the newest release.
        force_refresh: Bypass the page and download caches.

    Returns:
        DataFrame with ``sheet`` (``Guidance``, ``Notes``, ``Correction Notice``) and ``text`` (the non-empty
        cells of each row, joined with `` | ``).

    Raises:
        NISRADataNotFoundError: If the workbook has no Guidance or Notes sheet.
    """
    edition = _open(year, force_refresh)
    wanted = {"guidance": False, "notes": False, "correction": False}
    rows = []
    for name in edition.workbook.sheet_names:
        key = next((k for k in wanted if k in str(name).lower()), None)
        if key is None:
            continue
        wanted[key] = True
        raw = parse_sheet(edition.workbook, str(name), header=None)
        for r in range(raw.shape[0]):
            cells = [clean_label(v) for v in raw.iloc[r] if not pd.isna(v)]
            if cells:
                rows.append({"sheet": str(name), "text": " | ".join(cells)})
    if not (wanted["guidance"] and wanted["notes"]):
        raise NISRADataNotFoundError(f"The {edition.year} workbook has no Guidance sheet and Notes sheet")
    return pd.DataFrame(rows)


def validate_data(df: pd.DataFrame) -> bool:
    """Validate a frame returned by one of the ``get_suicides_*`` or rate functions.

    Args:
        df: Frame to check.

    Returns:
        ``True`` if all checks pass.

    Raises:
        NISRAValidationError: If the frame is empty, has negative figures or repeats a row.

    Example:
        >>> validate_data(pd.DataFrame({"registration_year": [2024, 2025], "suicides": [1.0, 2.0]}))
        True
    """
    if df.empty:
        raise NISRAValidationError("Suicide statistics DataFrame is empty")
    figures = [c for c in df.columns if pd.api.types.is_float_dtype(df[c])]
    if (df[figures].dropna(how="all") < 0).any().any():
        raise NISRAValidationError("Negative figures in suicide statistics")
    keys = [c for c in df.columns if c not in figures]
    if df.duplicated(subset=keys).any():
        raise NISRAValidationError(f"Duplicate rows for key {keys}")
    return True
