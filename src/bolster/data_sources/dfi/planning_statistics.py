"""Northern Ireland planning applications by council, financial year and development category (DfI).

The Department for Infrastructure (DfI) publishes the *Northern Ireland planning statistics* each
year as an annual statistical bulletin, tables and an application-level CSV *dataset* per financial
year, which is also on OpenDataNI (CKAN package
``northern-ireland-planning-statistics-annual-dataset``, one CSV resource per financial year,
2016/17 to 2025/26 at the last check). The CSV resources sit on different hosts, some without a
last-modified date, so each is found by its resource *name* through the CKAN API, never by URL.

What a row is: one planning **application** (``ID``), not an aggregate. A year's file holds every
application that was received, decided or withdrawn in that financial year, plus every application
still *live* (undecided) at 31 March, so an application received in an earlier year appears again
when it is decided later. The year's activity is therefore read from the quarter fields, not by
counting rows:

    - **received**: ``ReceivedQ`` is set (``Q1``..``Q4`` of the financial year).
    - **decided**: ``DecidedQ`` is set; the decision (``Decision_Withdrawal``) is ``Approved`` or
      ``Refused``.
    - **approved**: decided with decision ``Approved``; **refused**: decided with ``Refused``.
    - **withdrawn**: ``WithdrawnQ`` is set; a withdrawn application is not a decision and is
      never in ``decided``.
    - **live at 31 March**: ``Live@31Mar`` is 1 (still in the planning system at year end).

The approval rate (``approval_rate_pct``) is published in the bulletin as approved applications as
a share of decided applications, which excludes withdrawals; 94.5 per cent for 2024/25 (8,774
approved of 9,284 decided). Financial years run 1 April to 31 March and quarters are
``Q1`` April to June, ``Q2`` July to September, ``Q3`` October to December and ``Q4`` January to
March. Planning powers moved from the Department to the 11 councils on 1 April 2015, so the series
by council begins in 2015/16; no pre-2015 district council appears in these files. Applications
the Department itself handles (regionally significant and called-in cases) have the authority
``Strategic Planning Division`` and are kept as their own row, not as a district. The bulletin
notes that the pandemic and the introduction of two new planning IT systems in 2022 affect
comparisons between years.

``StatsCategory`` is the development type (``Residential``, ``Commercial``, ``Industrial``,
``Civic``, ``Agricultural``, ``Change of Use``, ``Mixed Use``, ``Other``). ``Residential`` is the
housing category and it includes extensions and alterations to dwellings: ``HousingType`` splits it
into new single dwellings, housing developments, replacement dwellings, extensions and
alterations and other, rural (settlement or countryside) or urban. The dataset has no count of
dwelling units or floorspace, so dwelling numbers cannot be derived from it: an application for a
housing development is one application whatever the number of homes. ``Classification`` is the
application class (``Local``, ``Major`` or ``Regional``).

An overlapping but separate NISRA PxStat series of totals by district is wrapped in
:mod:`bolster.data_sources.nisra.planning_statistics`; the counts here equal it (checked on
the live data for every council and year). Counts here are of applications and are not comparable
with the new dwelling starts and completions of
:mod:`bolster.data_sources.nisra.new_dwellings` (dwellings from Building Control records).

Column names drift between years: ``Id``/``ID``, ``AppCategory`` (2016/17 to 2018/19) or
``Classification``, the ``LPA19`` columns from 2019/20 onward and text encodings (mostly Windows-1252,
UTF-8 in 2024/25) are all handled; a file missing a needed column raises.

Original data source:
    https://www.opendatani.gov.uk/@department-for-infrastructure/northern-ireland-planning-statistics-annual-dataset
    https://www.infrastructure-ni.gov.uk/publications/northern-ireland-planning-statistics-april-2024-march-2025

Update Frequency: Annually (the 2025/26 file was modified in September 2026)
Geography: 11 councils (local planning authorities) plus the Department (Strategic Planning Division)
Reference Period: Financial years from 2016/17 (the CKAN package holds ten years)

Example:
    >>> from bolster.data_sources.dfi import planning_statistics
    >>> planning_statistics.BY_OPTIONS
    ('stats_category', 'housing_type', 'classification', 'application_type')
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError, download_file
from bolster.data_sources.nisra._opendatani import list_resources, read_csv_text
from bolster.utils.geography import lgd_name, with_lgd_code
from bolster.utils.text import parse_financial_year

logger = logging.getLogger(__name__)

PACKAGE_ID = "northern-ireland-planning-statistics-annual-dataset"

NI_NAME = "Northern Ireland"
DEPARTMENT = "Strategic Planning Division"

#: Values accepted by the ``by`` argument of :func:`get_activity_by_council`.
BY_OPTIONS = ("stats_category", "housing_type", "classification", "application_type")

_ENCODINGS = ("utf-8-sig", "cp1252")
_NOT_APPLICABLE = "Not a housing application"
_YEAR_IN_NAME = re.compile(r"(\d{4}/\d{2}) annual dataset", re.IGNORECASE)
# source column (lower case) -> tidy name; ``classification`` was ``AppCategory`` until 2018/19
_COLUMNS = {
    "id": "application_id",
    "datereceived": "date_received",
    "receivedq": "received_quarter",
    "authority": "authority",
    "apptype": "application_type",
    "classification": "classification",
    "appcategory": "classification",
    "statscategory": "stats_category",
    "urban_rural": "urban_rural",
    "housingtype": "housing_type",
    "status@31mar": "status_at_31_mar",
    "decision_withdrawal": "decision",
    "decisionissueddate": "date_decided",
    "decidedq": "decided_quarter",
    "datewithdrawn": "date_withdrawn",
    "withdrawnq": "withdrawn_quarter",
    "processingtime_wks": "processing_time_weeks",
    "live@31mar": "live_at_31_mar",
}
_REQUIRED = set(_COLUMNS.values())
_DECISIONS = {"", "Approved", "Refused", "Withdrawn"}
_DATE_FORMATS = ("%d-%b-%Y", "%d/%m/%Y")
_COUNTS = [
    "applications_received",
    "applications_decided",
    "applications_approved",
    "applications_refused",
    "applications_withdrawn",
    "applications_live_at_31_mar",
]


def _year_label(resource_name: str) -> str | None:
    match = _YEAR_IN_NAME.search(resource_name)
    return parse_financial_year(match.group(1))[0] if match else None


def _dataset_resources(force_refresh: bool) -> dict[str, dict]:
    resources = {}
    for resource in list_resources(PACKAGE_ID, force_refresh):
        label = _year_label(resource["name"])
        if label is not None:
            resources[label] = resource
    return resources


def list_financial_years(force_refresh: bool = False) -> list[str]:
    """Financial years (such as ``"2025/26"``) that have a dataset resource on OpenDataNI, oldest first.

    Args:
        force_refresh: Bypass the cache and re-fetch the CKAN package record.

    Returns:
        The labels of the published years.

    Example:
        >>> list_financial_years()  # doctest: +SKIP
        ['2016/17', '2017/18', ..., '2025/26']
    """
    return sorted(_dataset_resources(force_refresh))


def _parse_dates(values: pd.Series, what: str) -> pd.Series:
    text = values.str.strip()
    blank = text == ""
    parsed = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    for fmt in _DATE_FORMATS:
        todo = parsed.isna() & ~blank
        parsed[todo] = pd.to_datetime(text[todo], format=fmt, errors="coerce")
    bad = text[parsed.isna() & ~blank]
    if len(bad):
        raise NISRAValidationError(f"{what}: unparseable dates {sorted(bad.unique())[:5]}")
    return parsed


def _read_year(label: str, resource: dict, force_refresh: bool) -> pd.DataFrame:
    path = download_file(resource["url"], force_refresh=force_refresh)
    raw = read_csv_text(path, _ENCODINGS)
    columns = {}
    for source in raw.columns:
        name = _COLUMNS.get(source.lower())
        if name is not None:
            columns[source] = name
    missing = sorted(_REQUIRED - set(columns.values()))
    if missing:
        raise NISRAValidationError(f"Planning dataset {label} is missing columns {missing}; has {list(raw.columns)}")
    df = raw[list(columns)].rename(columns=columns)
    for column in df.columns:
        df[column] = df[column].str.strip()
    unknown = sorted(set(df["decision"]) - _DECISIONS)
    if unknown:
        raise NISRAValidationError(f"Planning dataset {label}: unrecognised decisions {unknown}")
    decided = df["decided_quarter"] != ""
    if (decided & ~df["decision"].isin(["Approved", "Refused"])).any():
        raise NISRAValidationError(f"Planning dataset {label}: a decided application has no approve/refuse decision")
    df["financial_year"], start = parse_financial_year(label)
    df["year_start"] = start
    df["year_ending"] = start + 1
    for column in ("date_received", "date_decided", "date_withdrawn"):
        df[column] = _parse_dates(df[column], f"Planning dataset {label} {column}")
    text_weeks = df["processing_time_weeks"].str.replace(",", "", regex=False)
    weeks = pd.to_numeric(text_weeks.replace("", pd.NA), errors="coerce")
    bad_weeks = text_weeks[weeks.isna() & (text_weeks != "")]
    if len(bad_weeks):
        raise NISRAValidationError(f"Planning dataset {label}: unparseable processing times {bad_weeks.unique()[:3]}")
    df["processing_time_weeks"] = weeks.astype(float)
    df["live_at_31_mar"] = df["live_at_31_mar"] == "1"
    return df.reset_index(drop=True)


def _select_years(financial_year: str | None, force_refresh: bool) -> dict[str, dict]:
    resources = _dataset_resources(force_refresh)
    if financial_year is None:
        return resources
    wanted = parse_financial_year(financial_year)[0]
    if wanted not in resources:
        raise NISRADataNotFoundError(f"No planning dataset for {wanted!r}; published: {sorted(resources)}")
    return {wanted: resources[wanted]}


def get_applications(financial_year: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Application-level planning records, one row per application per financial-year file.

    Proposal text, site addresses and coordinates are not returned. An application that is live
    at a year end appears again in the next year's file, so use the quarter columns (see the module
    notes) rather than counting rows; :func:`get_activity_by_council` does this.

    Args:
        financial_year: Keep one year such as ``"2025/26"`` (``"2025-26"`` also works); ``None``
            reads every published year. An unpublished year raises :class:`NISRADataNotFoundError`
            listing the published years.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``application_id``,
        ``authority``, ``application_type``, ``classification``, ``stats_category``,
        ``urban_rural``, ``housing_type``, ``date_received``, ``received_quarter``,
        ``date_decided``, ``decided_quarter``, ``date_withdrawn``, ``withdrawn_quarter``,
        ``decision`` (``Approved``, ``Refused``, ``Withdrawn`` or empty while live),
        ``status_at_31_mar``, ``processing_time_weeks`` (NaN when not set), ``live_at_31_mar``. The
        CKAN records of the resources are in ``df.attrs["resources"]`` keyed by year.

    Raises:
        NISRADataNotFoundError: If ``financial_year`` is not published.
        NISRAValidationError: If a file lacks a needed column or holds an unrecognised value.

    Example:
        >>> get_applications("2025/26")  # doctest: +SKIP
    """
    selected = _select_years(financial_year, force_refresh)
    frames = [_read_year(label, resource, force_refresh) for label, resource in sorted(selected.items())]
    out = pd.concat(frames, ignore_index=True)
    first = ["financial_year", "year_start", "year_ending", "application_id", "authority"]
    out = out[[*first, *[c for c in out.columns if c not in first]]]
    out.attrs["resources"] = {
        label: {k: resource.get(k) for k in ("name", "url", "last_modified")} for label, resource in selected.items()
    }
    return out


def activity_from_applications(applications: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Count received, decided, approved, refused, withdrawn and live applications by council and year.

    The rules are in the module notes. The Northern Ireland row (``is_total`` True) is the sum
    of the rows above it, over all authorities including the Department's Strategic Planning
    Division.

    Args:
        applications: A frame as returned by :func:`get_applications`.
        by: ``None`` for council and year only, or one of :data:`BY_OPTIONS` to split each further.
            Combinations with no application have no row. Non-housing applications have
            ``housing_type`` ``Not a housing application``.

    Returns:
        See :func:`get_activity_by_council`.

    Raises:
        ValueError: If ``by`` is not ``None`` or one of :data:`BY_OPTIONS`.
    """
    if by is not None and by not in BY_OPTIONS:
        raise ValueError(f"by must be None or one of {BY_OPTIONS}, not {by!r}")
    df = applications.copy()
    decided = df["decided_quarter"] != ""
    flags = pd.DataFrame(
        {
            "applications_received": df["received_quarter"] != "",
            "applications_decided": decided,
            "applications_approved": decided & (df["decision"] == "Approved"),
            "applications_refused": decided & (df["decision"] == "Refused"),
            "applications_withdrawn": df["withdrawn_quarter"] != "",
            "applications_live_at_31_mar": df["live_at_31_mar"],
        }
    ).astype(int)
    keys = ["financial_year", "year_start", "year_ending", "authority"]
    if by is not None:
        keys.append(by)
        df[by] = df[by].mask(df[by] == "", _NOT_APPLICABLE if by == "housing_type" else "Not stated")
    counts = pd.concat([df[keys], flags], axis=1).groupby(keys).sum().reset_index()
    total_keys = [k for k in keys if k != "authority"]
    totals = counts.groupby(total_keys)[_COUNTS].sum().reset_index()
    totals["authority"] = NI_NAME
    counts["is_total"] = False
    totals["is_total"] = True
    out = pd.concat([counts, totals], ignore_index=True)
    out["approval_rate_pct"] = (out["applications_approved"] / out["applications_decided"] * 100).where(
        out["applications_decided"] > 0
    )
    out = out.rename(columns={"authority": "lgd"})
    out["lgd"] = out["lgd"].replace({"Strategic Planning Division": DEPARTMENT})
    out = with_lgd_code(out, "lgd", non_districts=(NI_NAME, DEPARTMENT))
    districts = out["lgd_code"].notna()
    out.loc[districts, "lgd"] = out.loc[districts, "lgd_code"].map(lgd_name)
    lead = ["financial_year", "year_start", "year_ending", "lgd", "lgd_code", "is_total"]
    order = [*lead, *([by] if by else []), *_COUNTS, "approval_rate_pct"]
    sort = ["year_start", "is_total", "lgd", *([by] if by else [])]
    return out[order].sort_values(sort).reset_index(drop=True)


def get_activity_by_council(
    financial_year: str | None = None, by: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Planning applications received, decided, approved and withdrawn by council and financial year.

    Built from the application-level files (see the module notes for the definitions of each
    count). The 11 councils are keyed by ``lgd``/``lgd_code``; the Department's own applications
    are the row ``Strategic Planning Division`` (``lgd_code`` NaN) and the sum of all rows is the
    ``Northern Ireland`` row (``is_total`` True).

    Args:
        financial_year: Keep one year such as ``"2025/26"``; ``None`` for every published year. An
            unpublished year raises :class:`NISRADataNotFoundError` listing the published years.
        by: Optionally split by one of :data:`BY_OPTIONS`. ``by="stats_category"`` gives the
            development category, whose ``Residential`` rows are the housing-related applications.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with ``financial_year``, ``year_start``, ``year_ending``, ``lgd``, ``lgd_code``,
        ``is_total``, the ``by`` column if given, ``applications_received``, ``applications_decided``,
        ``applications_approved``, ``applications_refused``, ``applications_withdrawn``,
        ``applications_live_at_31_mar`` and ``approval_rate_pct`` (approved as a percentage of
        decided; NaN when nothing was decided). Counts are numbers of applications, not dwellings.

    Raises:
        ValueError: If ``by`` is not ``None`` or one of :data:`BY_OPTIONS`.
        NISRADataNotFoundError: If ``financial_year`` is not published.

    Example:
        >>> get_activity_by_council("2025/26", by="stats_category")  # doctest: +SKIP
    """
    if by is not None and by not in BY_OPTIONS:
        raise ValueError(f"by must be None or one of {BY_OPTIONS}, not {by!r}")
    applications = get_applications(financial_year=financial_year, force_refresh=force_refresh)
    out = activity_from_applications(applications, by)
    out.attrs["resources"] = applications.attrs["resources"]
    return out
