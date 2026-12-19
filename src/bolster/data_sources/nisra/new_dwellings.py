"""New dwelling starts and completions in Northern Ireland, quarterly, by district (LPS / OpenDataNI).

Quarterly counts of new dwellings started and completed, published by Land & Property Services
(LPS) on OpenDataNI as two CKAN packages (``northern-ireland-new-dwelling-starts`` and
``northern-ireland-new-dwelling-completions``). In the publisher's words the tables "are based on
data collected by NI Building Control offices within each council". A *start* is a new dwelling on
which building work has begun and a *completion* one whose construction is finished, as recorded by
Building Control; the counts are numbers of dwellings, not of building notices. These are not
the NISRA PxStat series: PxStat holds no starts or completions cube.

Geography changed in April 2015, so each measure has two eras with different areas, which are never
mixed in one frame:

    - :func:`get_starts_by_lgd` / :func:`get_completions_by_lgd`: the 11 Local Government Districts,
      2015Q2 onward, with a Northern Ireland total row (``is_total`` True, ``lgd_code`` NaN) that equals
      the sum of the districts. ``development_type`` selects all new dwellings, private-owner and
      speculative development, or social housing.
    - :func:`get_starts_by_legacy_district` / :func:`get_completions_by_legacy_district`: the 26
      pre-2015 district councils, 2005Q1 to 2015Q1, as published (``district``, no ``lgd_code``; they
      are not re-aggregated to the new districts here). There is no overlapping quarter between the
      two eras: the legacy file ends at 2015Q1 and the LGD file starts at 2015Q2.

Northern Ireland totals for the whole 2005Q1 onward span are in the by-development-type and
by-property-type frames:

    - :func:`get_starts_by_development_type` / :func:`get_completions_by_development_type`: private
      owner/speculative development versus social housing development, plus the total.
    - :func:`get_starts_by_property_type` / :func:`get_completions_by_property_type`: apartments versus
      houses, plus the total.

Each split sums to its total row (and to the district totals where the eras overlap in time) in every
quarter. Counts are nullable integers; blank or suppressed cells are NaN, never zero.

Periods are calendar quarters: ``2025Q3`` is July to September 2025. The DfC Housing Bulletin
(:mod:`bolster.data_sources.nisra.housing_bulletin`) carries its own social-housing starts and
completions on a financial-year basis, from NIHE and DfC records rather than Building Control; the
two do not have to agree and are not merged here.

Staleness: the LPS releases lag. The package metadata records the last modification, available in
``df.attrs["resource"]`` for each frame, and the latest quarter is whatever the CSV holds.

Original data source:
    https://www.opendatani.gov.uk/@land-property/northern-ireland-new-dwelling-starts
    https://www.opendatani.gov.uk/@land-property/northern-ireland-new-dwelling-completions

Update Frequency: Quarterly (published with a lag of about two months or more)
Geography: 11 LGDs (2015Q2 onward), 26 legacy district councils (2005Q1 to 2015Q1), Northern Ireland
Reference Period: 2005Q1 onward

Example:
    >>> from bolster.data_sources.nisra import new_dwellings
    >>> new_dwellings.DEVELOPMENT_TYPES
    ('all', 'private_speculative', 'social')
"""

import logging
import re

import pandas as pd

from bolster.data_sources.nisra._base import NISRAValidationError
from bolster.data_sources.nisra._opendatani import clean_numbers, read_resource_csv, require_period
from bolster.utils.geography import with_lgd_code

logger = logging.getLogger(__name__)

NI_NAME = "Northern Ireland"

#: Values accepted by the ``development_type`` argument of the by-LGD loaders.
DEVELOPMENT_TYPES = ("all", "private_speculative", "social")

_PACKAGES = {
    "starts": "northern-ireland-new-dwelling-starts",
    "completions": "northern-ireland-new-dwelling-completions",
}
_QUARTER_LABEL = re.compile(r"^Q([1-4]) (\d{4})$")
_DEVELOPMENT_LABELS = {"all": "All", "private_speculative": "Private owner/speculative", "social": "Social housing"}
# (name fragments a resource must contain, fragments it must not) for each by-area file
_AREA_RESOURCES = {
    ("lgd", "all"): (["by lgd"], ["private", "social", "q1 2005"]),
    ("lgd", "private_speculative"): (["private", "by lgd"], ["q1 2005"]),
    ("lgd", "social"): (["social housing", "by lgd"], ["q1 2005"]),
    ("legacy", "all"): (["by lgd", "q1 2005"], ["private", "social"]),
}


def _period(label: str) -> str:
    match = _QUARTER_LABEL.match(re.sub(r"\s+", " ", str(label)).strip())
    if match is None:
        raise NISRAValidationError(f"Unrecognised quarter label {label!r}; expected like 'Q3 2025'")
    return f"{match.group(2)}Q{match.group(1)}"


def _with_period_columns(df: pd.DataFrame) -> pd.DataFrame:
    df["year"] = df["period"].str.slice(0, 4).astype(int)
    df["quarter"] = df["period"].str.slice(4)
    return df


def _wide_by_area(measure: str, include: list[str], exclude: list[str], area: str, force_refresh: bool) -> pd.DataFrame:
    """Read a quarters-as-columns file and melt it to ``period, area, dwellings, is_total``.

    The first column holds area names plus one row starting ``Total`` (the Northern Ireland total).
    """
    raw = read_resource_csv(_PACKAGES[measure], include, exclude, force_refresh)
    label_column, quarter_columns = raw.columns[0], list(raw.columns[1:])
    periods = {column: _period(column) for column in quarter_columns}
    is_total = raw[label_column].str.strip().str.lower().str.startswith("total")
    if is_total.sum() != 1:
        raise NISRAValidationError(
            f"Expected one 'Total' row in {raw.attrs['resource']['name']!r}, found {is_total.sum()}"
        )
    long = raw.assign(**{area: raw[label_column].str.strip().mask(is_total, NI_NAME), "is_total": is_total}).melt(
        id_vars=[area, "is_total"], value_vars=quarter_columns, var_name="period", value_name="dwellings"
    )
    long["period"] = long["period"].map(periods)
    long["dwellings"] = clean_numbers(long["dwellings"], raw.attrs["resource"]["name"]).astype("Int64")
    long.attrs["resource"] = raw.attrs["resource"]
    return _with_period_columns(long)


def _by_lgd(measure: str, development_type: str, period: str | None, force_refresh: bool) -> pd.DataFrame:
    if development_type not in DEVELOPMENT_TYPES:
        raise ValueError(f"development_type must be one of {DEVELOPMENT_TYPES}, not {development_type!r}")
    include, exclude = _AREA_RESOURCES[("lgd", development_type)]
    df = _wide_by_area(measure, include, exclude, "lgd", force_refresh)
    resource = df.attrs["resource"]
    df = require_period(df, period, f"New dwelling {measure} by LGD")
    df["development_type"] = _DEVELOPMENT_LABELS[development_type]
    columns = ["period", "year", "quarter", "lgd", "development_type", "dwellings", "is_total"]
    df = df.sort_values(["period", "is_total", "lgd"]).reset_index(drop=True)[columns]
    df = with_lgd_code(df, "lgd").rename(columns={"dwellings": measure})
    df.attrs["resource"] = resource
    return df


def _by_legacy_district(measure: str, period: str | None, force_refresh: bool) -> pd.DataFrame:
    include, exclude = _AREA_RESOURCES[("legacy", "all")]
    df = _wide_by_area(measure, include, exclude, "district", force_refresh)
    resource = df.attrs["resource"]
    df = require_period(df, period, f"New dwelling {measure} by legacy district")
    columns = ["period", "year", "quarter", "district", "dwellings", "is_total"]
    df = df.sort_values(["period", "is_total", "district"]).reset_index(drop=True)[columns]
    df = df.rename(columns={"dwellings": measure})
    df.attrs["resource"] = resource
    return df


def _by_category(
    measure: str, fragment: str, mapping: dict[str, str], category: str, period: str | None, force_refresh: bool
) -> pd.DataFrame:
    """Read a quarters-as-rows file whose columns are categories plus a total column."""
    raw = read_resource_csv(_PACKAGES[measure], [fragment], [], force_refresh)
    name = raw.attrs["resource"]["name"]
    labels = {}
    for column in raw.columns[1:]:
        key = column.lower()
        match = [label for fragment_, label in mapping.items() if key.startswith(fragment_)]
        if len(match) != 1:
            raise NISRAValidationError(f"Unrecognised column {column!r} in {name!r}")
        labels[column] = match[0]
    long = raw.melt(id_vars=raw.columns[0], var_name=category, value_name=measure)
    long["period"] = long[raw.columns[0]].map(_period)
    long[category] = long[category].map(labels)
    long[measure] = clean_numbers(long[measure], name).astype("Int64")
    long["is_total"] = long[category] == "Total"
    long = _with_period_columns(long)
    long = require_period(long, period, f"New dwelling {measure} by {category.replace('_', ' ')}")
    columns = ["period", "year", "quarter", category, measure, "is_total"]
    out = long.sort_values(["period", "is_total", category]).reset_index(drop=True)[columns]
    out.attrs["resource"] = raw.attrs["resource"]
    return out


_DEVELOPMENT_COLUMNS = {
    "private": "Private owner/speculative",
    "social": "Social housing",
    "total": "Total",
}
_PROPERTY_COLUMNS = {"apartments": "Apartments", "houses": "Houses", "total": "Total"}


def get_starts_by_lgd(
    development_type: str = "all", period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Quarterly new dwelling starts by Local Government District, 2015Q2 onward.

    See the module notes for definitions. The Northern Ireland total row (``is_total`` True) equals
    the sum of the 11 districts.

    Args:
        development_type: ``"all"`` (default), ``"private_speculative"`` (private-owner and
            speculative development) or ``"social"`` (social housing development).
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises
            :class:`NISRADataNotFoundError` listing the published quarters.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period`` (``"2025Q3"``), ``year``, ``quarter`` (``"Q3"``), ``lgd``,
        ``development_type``, ``starts`` (nullable integer), ``is_total`` and ``lgd_code``. The CKAN
        record of the CSV is in ``df.attrs["resource"]``.

    Raises:
        ValueError: If ``development_type`` is not one of :data:`DEVELOPMENT_TYPES`.
        NISRADataNotFoundError: If ``period`` is not published.
        NISRAValidationError: If the CSV does not have the expected layout.

    Example:
        >>> get_starts_by_lgd(period="2025Q3")  # doctest: +SKIP
    """
    return _by_lgd("starts", development_type, period, force_refresh)


def get_completions_by_lgd(
    development_type: str = "all", period: str | None = None, force_refresh: bool = False
) -> pd.DataFrame:
    """Quarterly new dwelling completions by Local Government District, 2015Q2 onward.

    As :func:`get_starts_by_lgd` but for completions: the value column is ``completions``.

    Args:
        development_type: ``"all"`` (default), ``"private_speculative"`` or ``"social"``.
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``lgd``, ``development_type``,
        ``completions``, ``is_total`` and ``lgd_code``.

    Raises:
        ValueError: If ``development_type`` is not one of :data:`DEVELOPMENT_TYPES`.
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_completions_by_lgd(development_type="social")  # doctest: +SKIP
    """
    return _by_lgd("completions", development_type, period, force_refresh)


def get_starts_by_legacy_district(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly new dwelling starts by the 26 pre-2015 district councils, 2005Q1 to 2015Q1.

    Names are as published (``Antrim``, ``Ards``, ``Newry and Mourne`` ...) and are not
    mapped to the 11 current districts, so the frame has ``district`` and no ``lgd_code``. The
    Northern Ireland total row is labelled ``Northern Ireland`` with ``is_total`` True.

    Args:
        period: Keep one quarter such as ``"2010Q1"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``district``, ``starts``, ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_starts_by_legacy_district(period="2015Q1")  # doctest: +SKIP
    """
    return _by_legacy_district("starts", period, force_refresh)


def get_completions_by_legacy_district(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Quarterly new dwelling completions by the 26 pre-2015 district councils, 2005Q1 to 2015Q1.

    See :func:`get_starts_by_legacy_district`; the value column is ``completions``.

    Args:
        period: Keep one quarter such as ``"2010Q1"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``district``, ``completions``, ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_completions_by_legacy_district(period="2015Q1")  # doctest: +SKIP
    """
    return _by_legacy_district("completions", period, force_refresh)


def get_starts_by_development_type(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland new dwelling starts split private owner/speculative versus social housing, 2005Q1 onward.

    Args:
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``development_type`` (``"Private
        owner/speculative"``, ``"Social housing"`` or ``"Total"``), ``starts`` and ``is_total``. The two
        development types sum to the ``Total`` row.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_starts_by_development_type(period="2025Q3")  # doctest: +SKIP
    """
    return _by_category(
        "starts", "by development type", _DEVELOPMENT_COLUMNS, "development_type", period, force_refresh
    )


def get_completions_by_development_type(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland new dwelling completions split private owner/speculative versus social housing, 2005Q1 onward.

    Args:
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``development_type``, ``completions``
        and ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_completions_by_development_type(period="2025Q3")  # doctest: +SKIP
    """
    return _by_category(
        "completions", "by development type", _DEVELOPMENT_COLUMNS, "development_type", period, force_refresh
    )


def get_starts_by_property_type(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland new dwelling starts split apartments versus houses, 2005Q1 onward.

    Args:
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``property_type`` (``"Apartments"``,
        ``"Houses"`` or ``"Total"``), ``starts`` and ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_starts_by_property_type(period="2025Q3")  # doctest: +SKIP
    """
    return _by_category("starts", "by property type", _PROPERTY_COLUMNS, "property_type", period, force_refresh)


def get_completions_by_property_type(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland new dwelling completions split apartments versus houses, 2005Q1 onward.

    Args:
        period: Keep one quarter such as ``"2025Q3"``; an unpublished quarter raises.
        force_refresh: Bypass the cache and re-download.

    Returns:
        DataFrame with columns ``period``, ``year``, ``quarter``, ``property_type``, ``completions``
        and ``is_total``.

    Raises:
        NISRADataNotFoundError: If ``period`` is not published.

    Example:
        >>> get_completions_by_property_type(period="2025Q3")  # doctest: +SKIP
    """
    return _by_category("completions", "by property type", _PROPERTY_COLUMNS, "property_type", period, force_refresh)
