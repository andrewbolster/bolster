"""Quarterly Direct Payment statistics for Northern Ireland (Department of Health).

Direct Payments are cash payments made by an HSC Trust, in lieu of social services, to people assessed as
needing them. The Department of Health (Community Information Branch, from the SPPG Direct Payment Return)
publishes each quarter two tidy CSVs, each holding the whole history back to the quarter ending 31 December
2016, alongside an Excel report:

``dp-trust-number-amount-<month>-<yy>.csv``
    Number of direct payments and amount paid, by HSC Trust.
``dp-clientgroup-number-amount-<month>-<yy>.csv``
    The same by client group (programme of care), Northern Ireland only.

Update Frequency: Quarterly, about seven weeks after the quarter end.
Geographic Coverage: Northern Ireland, split by the five HSC Trusts or by client group.

Data Source:
    **Series page**: https://www.health-ni.gov.uk/articles/direct-payments

    The latest ``quarterly-direct-payments-statistics-<month>-<year>`` publication linked from that page is
    read. File names embed the month and year, so they are discovered from the publication page, never built
    from a date. Each file carries the full history, so earlier releases are not needed.

Notes:
    - ``payments`` is the number of direct payments paid during the quarter, including one-off payments and
      payments that ceased in the quarter; ``amount_gbp`` is the amount paid in pounds and pence. Both are
      flows over the quarter, not a count of people or a stock at the quarter end, and are not directly
      comparable with the Programme for Government measure of adults receiving social care at home.
    - Geography is HSC Trust (``BHSCT``, ``NHSCT``, ``SEHSCT``, ``SHSCT``, ``WHSCT``; the source gives
      names only, the codes follow :mod:`bolster.data_sources.health_ni.smoking_cessation`). There is no
      crosswalk from Trusts to Local Government Districts in this repository; do not join these frames to
      district data by name.
    - Join on ``trust_code`` and ``quarter_end``. The source has no client group codes; ``client_group_code``
      is a lower-case slug of the published label.
    - The Trust and client group files should total to the same figure each quarter. They do to within a
      penny, except for 8 payments in the quarter ending 30 June 2017 and GBP 180.01 in the quarter ending
      30 September 2022; the two frames are not forced to reconcile.
    - The publisher's notes travel with each frame in ``DataFrame.attrs["notes"]``. They say a new regional
      minimum rate under Self-Directed Support may cause inconsistency in money paid between quarters, that
      the Western Trust recoded some payments from Family and Child Care to Children with a Disability
      after an audit (history is not strictly comparable for those two groups), and that Children with a
      Disability may include a small number of CAMHS payments.
    - Counts are published whole; amounts are to the penny. Blank or marker cells (``-``, ``..``, ``[c]``)
      are returned as NaN, never as a number; the current files contain none. A client group can
      legitimately have zero payments in a quarter (Primary Health and Adult Community has).

Example:
    >>> from bolster.data_sources.health_ni import direct_payments
    >>> df = direct_payments.get_by_trust()  # doctest: +SKIP
    >>> {"quarter_end", "trust_code", "payments", "amount_gbp"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging

import pandas as pd

from ._base import (
    HEALTH_NI_BASE_URL,
    NISRADataNotFoundError,
    NISRAValidationError,
    download_file,
    find_publication_csv,
    list_dated_publications,
)

logger = logging.getLogger(__name__)

_PAGE_URL = f"{HEALTH_NI_BASE_URL}/articles/direct-payments"
_SLUG_PATTERN = r"/quarterly-direct-payments-statistics-([a-z]+)-(\d{4})"
_FILE_KEYWORDS = {"trust": "dp-trust", "client_group": "dp-clientgroup"}

#: Source column -> output column for each file; the trailing notes column is not listed.
_COLUMNS = {
    "trust": {
        "Quarter_Ending": "quarter_end",
        "HSC_Trust": "trust",
        "Payments": "payments",
        "Amount_GBP": "amount_gbp",
    },
    "client_group": {
        "Quarter_Ending": "quarter_end",
        "Area": "area",
        "Client_group": "client_group",
        "Payments": "payments",
        "Amount_GBP": "amount_gbp",
    },
}

#: Published Trust names -> Trust codes.
TRUST_CODES = {
    "Belfast HSC Trust": "BHSCT",
    "Northern HSC Trust": "NHSCT",
    "South Eastern HSC Trust": "SEHSCT",
    "Southern HSC Trust": "SHSCT",
    "Western HSC Trust": "WHSCT",
}

_MARKERS = {"", "-", "..", "*", "[c]", "[x]", "[z]", "[w]", "[u]"}


def latest_release_url() -> str:
    """URL of the newest quarterly publication linked from the series page.

    Raises:
        NISRADataNotFoundError: If the page cannot be fetched or links no quarterly publication.
    """
    return str(list_dated_publications(_PAGE_URL, _SLUG_PATTERN).iloc[0]["url"])


def _number(value: str, column: str) -> float:
    text = value.replace(",", "").replace("\xa0", " ").strip()
    if text.lower() in _MARKERS:
        return float("nan")
    try:
        return float(text)
    except ValueError as exc:
        raise NISRAValidationError(f"Non-numeric value {value!r} in column {column}") from exc


def _read(kind: str, force_refresh: bool) -> tuple[pd.DataFrame, dict[str, str]]:
    """Download and parse one of the two CSVs.

    Returns:
        The parsed frame and its metadata (publisher's notes and file URL).

    Raises:
        NISRADataNotFoundError: If the publication, the file or its rows cannot be found.
        NISRAValidationError: If a column is missing or a value cannot be read.
    """
    publication = latest_release_url()
    url = find_publication_csv(publication, _FILE_KEYWORDS[kind])
    path = download_file(url, force_refresh=force_refresh)
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        raise NISRADataNotFoundError(f"{url} could not be read as CSV: {exc}") from exc
    if raw.empty:
        raise NISRADataNotFoundError(f"{url} has no rows")
    columns = _COLUMNS[kind]
    missing = set(columns) - set(raw.columns)
    if missing:
        raise NISRAValidationError(f"{url} is missing columns {sorted(missing)}")
    notes = " ".join(str(c) for c in raw.columns if c not in columns and str(c).startswith("Note"))
    df = raw[list(columns)].rename(columns=columns)
    for column in ("payments", "amount_gbp"):
        df[column] = [_number(v, column) for v in df[column]]
    try:
        df["quarter_end"] = pd.to_datetime(df["quarter_end"], format="%d/%m/%Y")
    except ValueError as exc:
        raise NISRAValidationError(f"{url} has an unreadable Quarter_Ending: {exc}") from exc
    df["avg_payment_gbp"] = (df["amount_gbp"] / df["payments"]).where(df["payments"] > 0)
    return df, {"notes": notes, "source_url": url}


def get_by_trust(force_refresh: bool = False) -> pd.DataFrame:
    """Direct payments and amount paid per quarter by HSC Trust, from the latest release.

    Args:
        force_refresh: Re-download the CSV instead of using the cache.

    Returns:
        DataFrame with ``quarter_end``, ``trust_code``, ``trust`` (published name), ``payments``,
        ``amount_gbp`` and ``avg_payment_gbp`` (``amount_gbp / payments``, NaN when there are no payments),
        sorted by quarter then Trust. ``attrs["notes"]`` holds the publisher's notes.

    Raises:
        NISRADataNotFoundError: If the publication, file or rows are missing.
        NISRAValidationError: If the file structure or values are not as expected, including a Trust name
            with no known code.
    """
    df, meta = _read("trust", force_refresh)
    unknown = sorted(set(df["trust"]) - set(TRUST_CODES))
    if unknown:
        raise NISRAValidationError(f"Unrecognised HSC Trust names {unknown}")
    df.insert(1, "trust_code", df["trust"].map(TRUST_CODES))
    df = df.sort_values(["quarter_end", "trust_code"]).reset_index(drop=True)
    validate_data(df, key=["quarter_end", "trust_code"])
    df.attrs.update(meta)
    return df


def get_by_client_group(force_refresh: bool = False) -> pd.DataFrame:
    """Direct payments and amount paid per quarter by client group, Northern Ireland, latest release.

    Args:
        force_refresh: Re-download the CSV instead of using the cache.

    Returns:
        DataFrame with ``quarter_end``, ``area`` (always Northern Ireland), ``client_group`` (published
        label), ``client_group_code`` (slug of the label), ``payments``, ``amount_gbp`` and
        ``avg_payment_gbp``, sorted by quarter then group. ``attrs["notes"]`` holds the publisher's notes.

    Raises:
        NISRADataNotFoundError: If the publication, file or rows are missing.
        NISRAValidationError: If the file structure or values are not as expected.
    """
    df, meta = _read("client_group", force_refresh)
    df.insert(3, "client_group_code", df["client_group"].str.lower().str.replace(r"[^a-z0-9]+", "_", regex=True))
    df = df.sort_values(["quarter_end", "client_group_code"]).reset_index(drop=True)
    validate_data(df, key=["quarter_end", "client_group_code"])
    df.attrs.update(meta)
    return df


def validate_data(df: pd.DataFrame, key: list[str] | None = None) -> bool:
    """Validate a frame returned by one of the accessors.

    Args:
        df: Accessor output.
        key: Columns that must identify each row uniquely.

    Returns:
        True when the data is valid.

    Raises:
        NISRAValidationError: If the frame is empty, duplicates a key or has negative payments or amounts.

    Example:
        >>> validate_data(pd.DataFrame({"payments": [3.0], "amount_gbp": [10.0]}))
        True
    """
    if df.empty:
        raise NISRAValidationError("Direct payment data is empty")
    if key and df.duplicated(subset=key).any():
        raise NISRAValidationError(f"Duplicate rows for key {key}")
    for column in ("payments", "amount_gbp"):
        if (df[column].dropna() < 0).any():
            raise NISRAValidationError(f"Negative values in column {column}")
    return True
