"""Invest NI financial offers of assistance to businesses, by district and financial year (OpenDataNI).

Invest NI, Northern Ireland's economic development agency, publishes the offers of financial
assistance it approved between 1 April 2021 and 31 March 2026 (financial years 2021/22 to 2025/26) as
one CKAN package on OpenDataNI (``invest-ni-open-data-latest-5year``) with three resources: an ODS
workbook of *total tables*, an XLSX of the *detail* of the offers that can be disclosed, and a PDF
guidance note. Both data files are located by resource name through the CKAN API, never by URL.

What the figures are (Invest NI's own Open Data Guidance):

    - An **offer** is a formal Letter of Offer approved by Invest NI towards a business project. It
      is *not* a payment: funding is released only when the business evidences agreed milestones,
      the offer is revised downwards if the project does not proceed as planned, and it is not
      increased if costs rise. Advice, workshops, events and trade missions are not financial
      assistance and are not counted.
    - **Assistance offered** is the amount Invest NI offered towards the project.
      **Investment promoted** ("Total Investment") is the amount the business plans to invest as a
      result of the supported project and includes the Invest NI assistance.
      **Jobs to be created** is the number of jobs the business expects to create once the project is
      fully implemented, not jobs in post. Many projects are not aimed at jobs, so cost-per-job
      figures from these data are inaccurate.
    - The district (council, ``DCA``) is the one in which the business was located *when the offer
      was made*; projects in more than one area can appear in more than one area, so the sum of
      area counts may exceed the all-offers total. Offers not allocable to one council are labelled
      ``Remote / Not Yet Determined`` and support to external delivery organisations and
      universities ``EDO / UNI (Excl Local Councils)``.
    - Figures are provisional and revised only when later years are published. Some detail is
      withheld to prevent disclosure of confidential data and personal information is redacted;
      the detail file therefore holds fewer offers than the total tables.

Two views, which are not the same population:

    - :func:`get_offers_by_lgd` and :func:`get_offers_by_sector` read the ODS *total tables*, which
      aggregate the published *and* the non-disclosed offers. Money in the ODS is published in GBP
      million and is converted to GBP here.
    - :func:`get_published_offers` and :func:`get_published_offers_by_lgd` read the XLSX *detail*,
      one row per disclosed offer. It is a subset of the total tables: summed by district and year it
      is below the ODS figures by the offers that are not disclosed. One exception to a plain subset:
      the detail gives offers to external delivery organisations and universities (``business_size``
      ``EDO`` or ``UNI``) a council, whereas the total tables count them in the separate EDO / UNI row,
      so leave those two sizes out for a like-for-like comparison by district (on the live files the
      disclosed offers are then 49 to 81 per cent of the ODS offer count in every district and year).

Suppressed cells (an investment shown as ``****``) are NaN, never zero. Aggregations of the detail
count those offers in ``offers_investment_suppressed`` and sum the remaining investment values.

Original data source:
    https://www.opendatani.gov.uk/@invest-northern-ireland/invest-ni-open-data-latest-5year

Update Frequency: Annually (the dataset was last modified in December 2026)
Geography: 11 Local Government Districts, plus ``Remote / Not Yet Determined`` and EDO / UNI
Reference Period: Financial years 2021/22 to 2025/26 (April to March)

Example:
    >>> from bolster.data_sources import invest_ni
    >>> invest_ni.PACKAGE_ID
    'invest-ni-open-data-latest-5year'
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra._opendatani import SUPPRESSED, download_resource
from bolster.utils.excel import read_excel
from bolster.utils.geography import lgd_name, with_lgd_code
from bolster.utils.text import parse_financial_year

logger = logging.getLogger(__name__)

PACKAGE_ID = "invest-ni-open-data-latest-5year"

#: Labels of the area rows that are not one of the 11 districts, as Invest NI publishes them.
TOTAL_BY_AREA = "Total by Area"
REMOTE_AREA = "Remote / Not Yet Determined"
EDO_UNI_AREA = "EDO / UNI (Excl Local Councils)"
_AREA_TYPES = {
    TOTAL_BY_AREA: "total_of_areas",
    REMOTE_AREA: "remote_not_determined",
    EDO_UNI_AREA: "edo_uni",
}
_DETAIL_AREA_TYPES = {"Remote Working": "remote_not_determined", "Not Yet Determined": "remote_not_determined"}
_NON_DISTRICTS = tuple(_AREA_TYPES) + tuple(_DETAIL_AREA_TYPES)
_OWNERSHIPS = ("External", "Local")
_MEASURES = {
    "No of Investments": "offers",
    "Total Assistance Offered £m": "assistance_offered_gbp",
    "Total Investment £m": "investment_promoted_gbp",
    "Jobs to be Created": "jobs_to_be_created",
}
_GROUPS = {
    "type_of_support": "type_of_support",
    "sector": "sector",
    "ownership": "ownership",
    "business_size": "business_size",
}
_DETAIL_COLUMNS = {
    "financial year offer made": "financial_year",
    "total assistance offered by invest ni (£)": "assistance_offered_gbp",
    "total investment (includes invest ni assistance) £": "investment_promoted_gbp",
    "type of support": "type_of_support",
    "offer date": "offer_date",
    "jobs to be created": "jobs_to_be_created",
    "ownership (when the offer was made)": "ownership",
    "business size": "business_size",
    "council in which business was located when offer was made": "council",
    "sic sector": "sector",
}
_MILLION = 1_000_000
_SUPPRESSED = SUPPRESSED | {"****"}
_YEAR_CELL = re.compile(r"^\d{4}[-/]\d{2}$")


def _ods_sheet(sheet: str, force_refresh: bool) -> tuple[pd.DataFrame, dict]:
    path, resource = download_resource(PACKAGE_ID, ["total tables"], force_refresh=force_refresh)
    raw = read_excel(path, sheet_name=sheet, header=None, dtype=object)
    return raw, {k: resource.get(k) for k in ("name", "url", "last_modified")}


def _year_fields(label: str) -> dict:
    canonical, start = parse_financial_year(label)
    return {"financial_year": canonical, "year_start": start, "year_ending": start + 1}


def _numbers(values: pd.Series, what: str) -> pd.Series:
    """Parse cells to floats; blank cells and suppression markers become NaN, anything else raises."""
    text = values.astype("string").str.strip()
    blank = text.isna() | text.str.lower().isin(_SUPPRESSED)
    numbers = pd.to_numeric(text.str.replace(",", "", regex=False).mask(blank), errors="coerce")
    bad = text[numbers.isna() & ~blank]
    if len(bad):
        raise NISRAValidationError(f"{what}: unparseable cells {sorted(bad.unique())[:5]}")
    return numbers.astype(float)


def _require_year(df: pd.DataFrame, financial_year: str | None, what: str) -> pd.DataFrame:
    if financial_year is None:
        return df
    wanted = parse_financial_year(financial_year)[0]
    available = sorted(df["financial_year"].unique().tolist())
    if wanted not in available:
        raise NISRADataNotFoundError(f"{what} has no data for {wanted!r}; published: {available}")
    return df[df["financial_year"] == wanted].reset_index(drop=True)


def _parse_block(raw: pd.DataFrame, first_cell: str, what: str) -> tuple[list[tuple[str, str | None, dict]], dict]:
    """Parse one 'label x year x measure' table of a total-tables sheet.

    The table starts at the row whose first cell begins with ``first_cell``; the same row holds the
    financial years (a ``Total`` column is ignored) and the next row the four measure names. Each
    following row is a label with its four measures per year, and ends at the first fully empty
    row. Returns ``(label, ownership, {year: {measure: value}})`` triples and the year labels.
    """
    first = raw.iloc[:, 0].astype("string").str.strip()
    starts = first.index[first.str.startswith(first_cell, na=False)]
    if len(starts) == 0:
        raise NISRAValidationError(f"{what}: no table starting {first_cell!r} found")
    header = int(starts[0])
    year_columns = {
        int(col): str(val).strip()
        for col, val in raw.iloc[header].items()
        if col != 0 and pd.notna(val) and _YEAR_CELL.match(str(val).strip())
    }
    if not year_columns:
        raise NISRAValidationError(f"{what}: no financial years in the table header")
    measures = {}
    for start_col, year in year_columns.items():
        names = [str(raw.iat[header + 1, start_col + i]).strip() for i in range(len(_MEASURES))]
        if names != list(_MEASURES):
            raise NISRAValidationError(f"{what}: unexpected measures {names} for {year}; expected {list(_MEASURES)}")
        measures[year] = start_col
    rows: list[tuple[str, str | None, dict]] = []
    label = ""
    for i in range(header + 2, len(raw)):
        cells = raw.iloc[i]
        if cells.isna().all():
            break
        if pd.isna(cells.iloc[0]):
            raise NISRAValidationError(f"{what}: row {i} has values but no label")
        name = str(cells.iloc[0]).strip()
        ownership = name if name in _OWNERSHIPS else None
        if ownership is None:
            label = name
        values = {}
        for year, start_col in measures.items():
            block = cells.iloc[start_col : start_col + len(_MEASURES)]
            if block.isna().all():
                continue
            values[year] = dict(zip(_MEASURES.values(), _numbers(block, what), strict=True))
        rows.append((label, ownership, values))
    return rows, measures


def _tidy_total_table(rows: list, label_column: str) -> pd.DataFrame:
    records = []
    for label, ownership, values in rows:
        for year, measures in values.items():
            records.append(
                {
                    **_year_fields(year),
                    label_column: label,
                    "ownership": ownership or "All",
                    "offers": measures["offers"],
                    "assistance_offered_gbp": round(measures["assistance_offered_gbp"] * _MILLION, 2),
                    "investment_promoted_gbp": round(measures["investment_promoted_gbp"] * _MILLION, 2),
                    "jobs_to_be_created": measures["jobs_to_be_created"],
                }
            )
    return pd.DataFrame.from_records(records)


def get_offers_by_lgd(financial_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Offers of financial assistance by district, financial year and ownership (the ODS total tables).

    These tables include offers that are not disclosed in the detail file. For each district the
    ``All`` row is the total and ``External`` and ``Local`` are the ownership split (external is at
    least 50 per cent ownership outside Northern Ireland, at the time of the offer). A district,
    ownership and year with no published figure (an empty table cell) has no row: that is no
    offers, and is not filled with zeros.

    Args:
        financial_year: Keep one financial year such as ``"2025/26"`` (``"2025-26"`` also works); an
            unpublished year raises :class:`NISRADataNotFoundError` listing the published years.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``lgd``, ``lgd_code``
        (NaN for the non-district rows), ``area_type`` (``district``, ``total_of_areas`` for the
        published ``Total by Area`` row, ``remote_not_determined`` or ``edo_uni``), ``is_total``
        (True for ``Total by Area``), ``ownership``, ``offers``, ``assistance_offered_gbp``,
        ``investment_promoted_gbp`` and ``jobs_to_be_created``. The CKAN record of the workbook is
        in ``df.attrs["resource"]``.

    Raises:
        NISRADataNotFoundError: If ``financial_year`` is not published.
        NISRAValidationError: If the workbook does not have the expected layout.

    Example:
        >>> get_offers_by_lgd("2025/26")  # doctest: +SKIP
    """
    raw, resource = _ods_sheet("Geography", force_refresh)
    rows, _ = _parse_block(raw, "DCA", "Invest NI Geography sheet")
    df = _tidy_total_table(rows, "lgd")
    df["area_type"] = df["lgd"].map(_AREA_TYPES).fillna("district")
    df["is_total"] = df["lgd"] == TOTAL_BY_AREA
    df = with_lgd_code(df, "lgd", non_districts=tuple(_AREA_TYPES))
    districts = df["area_type"] == "district"
    df.loc[districts, "lgd"] = df.loc[districts, "lgd_code"].map(lgd_name)
    df = _require_year(df, financial_year, "Invest NI offers by district")
    order = ["financial_year", "year_start", "year_ending", "lgd", "lgd_code", "area_type", "is_total", "ownership"]
    out = df[[*order, "offers", "assistance_offered_gbp", "investment_promoted_gbp", "jobs_to_be_created"]]
    out = out.sort_values(["year_start", "is_total", "area_type", "lgd", "ownership"]).reset_index(drop=True)
    out.attrs["resource"] = resource
    return out


def get_offers_by_sector(financial_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Offers of financial assistance for Northern Ireland by SIC sector and financial year (ODS total tables).

    Includes the non-disclosed offers. The sector is the main industrial activity of the business
    (UK Standard Industrial Classification section). ``Total Sector`` is the published total of the
    sector rows and ``EDO/UNI/Not Determined`` is published separately.

    Args:
        financial_year: Keep one financial year such as ``"2025/26"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``sector``, ``is_total``
        (True for ``Total Sector``), ``offers``, ``assistance_offered_gbp``,
        ``investment_promoted_gbp`` and ``jobs_to_be_created``.

    Raises:
        NISRADataNotFoundError: If ``financial_year`` is not published.

    Example:
        >>> get_offers_by_sector("2025/26")  # doctest: +SKIP
    """
    raw, resource = _ods_sheet("Sector", force_refresh)
    rows, _ = _parse_block(raw, "Sector", "Invest NI Sector sheet")
    df = _tidy_total_table(rows, "sector").drop(columns="ownership")
    df["is_total"] = df["sector"] == "Total Sector"
    df = _require_year(df, financial_year, "Invest NI offers by sector")
    columns = ["financial_year", "year_start", "year_ending", "sector", "is_total"]
    out = df[[*columns, "offers", "assistance_offered_gbp", "investment_promoted_gbp", "jobs_to_be_created"]]
    out = out.sort_values(["year_start", "is_total", "sector"]).reset_index(drop=True)
    out.attrs["resource"] = resource
    return out


def get_published_offers(financial_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The disclosed offers of financial assistance, one row per offer (the XLSX detail file).

    Business names, company numbers and addresses are not returned. Offers that Invest NI has not
    disclosed (redacted or planned announcements) are not in this file: see the module notes and
    use :func:`get_offers_by_lgd` for totals that include them.

    Args:
        financial_year: Keep one financial year such as ``"2025/26"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``offer_date``, ``lgd``,
        ``lgd_code`` (NaN for ``Remote Working`` and ``Not Yet Determined``), ``area_type``,
        ``type_of_support``, ``sector``, ``ownership``, ``business_size``, ``assistance_offered_gbp``,
        ``investment_promoted_gbp`` (NaN where suppressed) and ``jobs_to_be_created``.

    Raises:
        NISRADataNotFoundError: If ``financial_year`` is not published.
        NISRAValidationError: If a column is missing or a cell cannot be parsed.

    Example:
        >>> get_published_offers("2025/26")  # doctest: +SKIP
    """
    path, resource = download_resource(PACKAGE_ID, ["financial offers"], force_refresh=force_refresh)
    raw = read_excel(path, dtype=str)
    renamed = {str(c).strip().lower(): c for c in raw.columns}
    missing = [c for c in _DETAIL_COLUMNS if c not in renamed]
    if missing:
        raise NISRAValidationError(f"Invest NI detail file is missing columns {missing}; has {list(raw.columns)}")
    df = raw[[renamed[c] for c in _DETAIL_COLUMNS]].rename(
        columns={renamed[c]: name for c, name in _DETAIL_COLUMNS.items()}
    )
    parsed = df["financial_year"].map(parse_financial_year)
    df["financial_year"] = parsed.str[0]
    df["year_start"] = parsed.str[1].astype(int)
    df["year_ending"] = df["year_start"] + 1
    for column in ("assistance_offered_gbp", "investment_promoted_gbp", "jobs_to_be_created"):
        df[column] = _numbers(df[column], f"Invest NI detail {column}")
    df["offer_date"] = pd.to_datetime(df["offer_date"], errors="raise")
    df["council"] = df["council"].str.strip()
    df["area_type"] = df["council"].map(_DETAIL_AREA_TYPES).fillna("district")
    df = df.rename(columns={"council": "lgd"})
    df = with_lgd_code(df, "lgd", non_districts=tuple(_DETAIL_AREA_TYPES))
    districts = df["area_type"] == "district"
    df.loc[districts, "lgd"] = df.loc[districts, "lgd_code"].map(lgd_name)
    df = _require_year(df, financial_year, "Invest NI published offers")
    columns = [
        "financial_year",
        "year_start",
        "year_ending",
        "offer_date",
        "lgd",
        "lgd_code",
        "area_type",
        "type_of_support",
        "sector",
        "ownership",
        "business_size",
        "assistance_offered_gbp",
        "investment_promoted_gbp",
        "jobs_to_be_created",
    ]
    out = df[columns].sort_values(["offer_date", "lgd"]).reset_index(drop=True)
    out.attrs["resource"] = {k: resource.get(k) for k in ("name", "url", "last_modified")}
    return out


def get_published_offers_by_lgd(
    group_by: str | None = None, financial_year: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Disclosed offers summed by district and financial year (and optionally one more attribute).

    Sums of the rows of :func:`get_published_offers`; these are below the ODS totals of
    :func:`get_offers_by_lgd` by the offers that are not disclosed.

    Args:
        group_by: One of ``type_of_support``, ``sector``, ``ownership`` or ``business_size`` to
            break each district-year down further; ``None`` for district and year only.
        financial_year: Keep one financial year such as ``"2025/26"``; an unpublished year raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``lgd``, ``lgd_code``,
        ``area_type``, the ``group_by`` column if given, ``offers``, ``assistance_offered_gbp``,
        ``investment_promoted_gbp`` (sum of the values that are not suppressed),
        ``offers_investment_suppressed`` and ``jobs_to_be_created``. Combinations with no disclosed
        offer have no row.

    Raises:
        ValueError: If ``group_by`` is not one of the accepted names.
        NISRADataNotFoundError: If ``financial_year`` is not published.

    Example:
        >>> get_published_offers_by_lgd(group_by="sector")  # doctest: +SKIP
    """
    if group_by is not None and group_by not in _GROUPS:
        raise ValueError(f"group_by must be None or one of {sorted(_GROUPS)}, not {group_by!r}")
    offers = get_published_offers(financial_year=financial_year, force_refresh=force_refresh)
    resource = offers.attrs["resource"]
    keys = ["financial_year", "year_start", "year_ending", "lgd", "lgd_code", "area_type"]
    if group_by is not None:
        keys.append(group_by)
    grouped = (
        offers.assign(offers=1, offers_investment_suppressed=offers["investment_promoted_gbp"].isna().astype(int))
        .groupby(keys, dropna=False)
        .agg(
            offers=("offers", "sum"),
            assistance_offered_gbp=("assistance_offered_gbp", "sum"),
            investment_promoted_gbp=("investment_promoted_gbp", "sum"),
            offers_investment_suppressed=("offers_investment_suppressed", "sum"),
            jobs_to_be_created=("jobs_to_be_created", "sum"),
        )
        .reset_index()
    )
    out = grouped.sort_values(["year_start", "area_type", "lgd", *([group_by] if group_by else [])]).reset_index(
        drop=True
    )
    out.attrs["resource"] = resource
    return out
