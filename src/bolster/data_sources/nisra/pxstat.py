"""NISRA PxStat API client.

Provides access to the NISRA open data API at https://data.nisra.gov.uk/,
powered by the PxStat platform (https://github.com/CSOIreland/PxStat).

The API is publicly accessible without authentication and has no observed
rate limits, making it a more reliable alternative to scraping Excel files
from publication pages.

API endpoint pattern::

    GET https://ws-data.nisra.gov.uk/public/api.restful/
        PxStat.Data.Cube_API.ReadDataset/{MATRIX}/CSV/1.0/en

CSV responses include a UTF-8 BOM, which :func:`read_dataset` removes by
decoding with ``utf-8-sig``. The raw response is cached on disk for 24 hours
(``force_refresh=True`` bypasses it, ``cache_ttl_hours=0`` disables it); cached
files live in ``~/.cache/bolster/pxstat/`` and a large matrix such as ``DWT`` is
tens of megabytes.

Discovery helpers use two more endpoints of the same API::

    PxStat.Data.Cube_API.ReadCollection/{YYYY-MM-DD}
    PxStat.Data.Cube_API.ReadMetadata/{MATRIX}/JSON-stat/2.0/en

``ReadCollection`` lists the matrices updated on or after the date given, so an
early date (``2000-01-01``) returns the full catalogue. ``ReadMetadata`` returns
the dimensions, category codes and labels, sizes and last-updated timestamp of
one matrix without any data values.

The API answers an unknown matrix or a malformed date with HTTP 200 and an HTML
"Request Rejected" page rather than an error status; every function here turns
that into a :class:`PxStatError`.

Category labels can change letter case between re-publications of the same
matrix (``"Financial Year"`` becoming ``"Financial year"``). Analyses should key
on the code columns, not the label columns.

Example::

    >>> from bolster.data_sources.nisra.pxstat import read_dataset
    >>> df = read_dataset("WDTHS")
    >>> "VALUE" in df.columns
    True
"""

import json
import logging
import math
import re
from dataclasses import dataclass
from datetime import date
from io import StringIO
from pathlib import Path

import pandas as pd

from bolster.utils.cache import CachedDownloader, hash_url
from bolster.utils.web import session

logger = logging.getLogger(__name__)

_API_ROOT = "https://ws-data.nisra.gov.uk/public/api.restful"
_BASE_URL = f"{_API_ROOT}/PxStat.Data.Cube_API.ReadDataset"
_COLLECTION_URL = f"{_API_ROOT}/PxStat.Data.Cube_API.ReadCollection"
_METADATA_URL = f"{_API_ROOT}/PxStat.Data.Cube_API.ReadMetadata"
_HEADERS = {"Referer": "https://data.nisra.gov.uk/"}

#: Collection date that returns every matrix in the catalogue.
FULL_CATALOGUE_DATE = "2000-01-01"

GEOGRAPHIES = ("LGD", "DEA", "SOA", "HSCT", "NI", "other")
_GEOGRAPHY_SUFFIX = re.compile(r"(LGD|DEA|SOA|HSCT|NI)$")


class PxStatError(Exception):
    """Raised when the PxStat API returns an unexpected response."""


def _is_rejection(text: str) -> bool:
    """Return True when the API answered with its HTML "Request Rejected" page."""
    return text.lstrip()[:5].lower() in ("<html", "<!doc")


def _cache_path(downloader: CachedDownloader, url: str) -> Path:
    """Return the on-disk cache path :class:`CachedDownloader` uses for ``url``."""
    return downloader.cache_dir / f"{hash_url(url)}{Path(url).suffix or '.bin'}"


def _parse_csv(matrix: str, content: bytes, url: str) -> pd.DataFrame:
    """Decode and parse a ReadDataset CSV body.

    Raises:
        PxStatError: If the body is the API's HTML "Request Rejected" page.
        ValueError: If the body is empty or not parseable CSV.
    """
    text = content.decode("utf-8-sig")
    if _is_rejection(text):
        raise PxStatError(f"PxStat rejected the request for matrix {matrix!r} (unknown matrix?): {url}")
    return pd.read_csv(StringIO(text))


def read_dataset(
    matrix: str, timeout: int = 30, *, force_refresh: bool = False, cache_ttl_hours: int | None = 24
) -> pd.DataFrame:
    """Fetch a dataset from the NISRA PxStat API as a DataFrame.

    The raw CSV response is cached on disk (namespace ``pxstat``, keyed by the
    request URL, so by matrix) for ``cache_ttl_hours``. Only responses that
    parse are written, so a rejected request is never cached, and an unreadable
    cache file is replaced by a fresh download.

    Category labels can change letter case between re-publications of a
    matrix, so key analyses on the code columns, not the label columns.

    Args:
        matrix: Dataset matrix code (e.g. ``"WDTHS"`` for weekly deaths).
        timeout: HTTP request timeout in seconds.
        force_refresh: Bypass the cache, re-download and rewrite the cache entry.
        cache_ttl_hours: Cache validity in hours. ``0`` or ``None`` disables
            caching entirely (nothing is read or written).

    Returns:
        DataFrame with raw API columns. The ``VALUE`` column contains the
        numeric values; all other columns are dimension labels and codes.

    Raises:
        PxStatError: If the API returns a non-200 response or rejects the
            matrix code.

    Example:
        >>> df = read_dataset("WDTHS")
        >>> "VALUE" in df.columns
        True
    """
    url = f"{_BASE_URL}/{matrix}/CSV/1.0/en"
    downloader = None
    if cache_ttl_hours:
        downloader = CachedDownloader("pxstat", timeout=timeout)
        cached = None if force_refresh else downloader.get_cached_file(url, cache_ttl_hours)
        if cached is not None:
            try:
                return _parse_csv(matrix, cached.read_bytes(), url)
            except (PxStatError, ValueError) as exc:
                logger.warning("Discarding unreadable PxStat cache file %s: %s", cached, exc)

    response = session.get(url, headers=_HEADERS, timeout=timeout)

    if response.status_code != 200:
        raise PxStatError(f"PxStat API returned {response.status_code} for matrix {matrix!r}: {url}")

    df = _parse_csv(matrix, response.content, url)
    if downloader is not None:
        _cache_path(downloader, url).write_bytes(response.content)
    logger.debug("PxStat %s: %d rows, columns: %s", matrix, len(df), list(df.columns))
    return df


def _get_json(url: str, what: str, cache_ttl_hours: int | None, timeout: int, force_refresh: bool = False) -> dict:
    """Fetch a JSON document, through the on-disk cache when ``cache_ttl_hours`` is set.

    Only responses that parse as JSON are written to the cache, so a rejected
    request is never cached.

    Raises:
        PxStatError: On a non-200 status or a response that is not JSON.
    """
    downloader = CachedDownloader("pxstat", timeout=timeout)
    if cache_ttl_hours and not force_refresh:
        cached = downloader.get_cached_file(url, cache_ttl_hours)
        if cached is not None:
            return json.loads(cached.read_text(encoding="utf-8"))

    response = session.get(url, headers=_HEADERS, timeout=timeout)
    if response.status_code != 200:
        raise PxStatError(f"PxStat API returned {response.status_code} for {what}: {url}")
    try:
        payload = json.loads(response.content.decode("utf-8-sig"))
    except ValueError as exc:
        raise PxStatError(f"PxStat rejected the request for {what} (not found?): {url}") from exc

    if cache_ttl_hours:
        _cache_path(downloader, url).write_text(json.dumps(payload), encoding="utf-8")
    return payload


def _geography_of(code: str) -> str:
    match = _GEOGRAPHY_SUFFIX.search(code)
    return match.group(1) if match else "other"


def list_matrices(
    since: str = FULL_CATALOGUE_DATE,
    cache_ttl_hours: int = 24,
    force_refresh: bool = False,
    timeout: int = 60,
) -> pd.DataFrame:
    """List the matrices in the PxStat catalogue.

    The catalogue is cached on disk for ``cache_ttl_hours`` (namespace
    ``pxstat``).

    Args:
        since: ISO date ``YYYY-MM-DD``. Only matrices updated on or after this
            date are returned; the default returns the full catalogue.
        cache_ttl_hours: Cache validity in hours.
        force_refresh: Bypass the cache and re-download.
        timeout: HTTP request timeout in seconds.

    Returns:
        DataFrame with columns ``code``, ``label`` and ``geography`` (one of
        ``LGD``, ``DEA``, ``SOA``, ``HSCT``, ``NI`` or ``other``, taken from the
        suffix of the matrix code).

    Raises:
        ValueError: If ``since`` is not an ISO date.
        PxStatError: If the API rejects the request or returns no matrices.
    """
    try:
        date.fromisoformat(since)
    except ValueError as exc:
        raise ValueError(f"since must be an ISO date (YYYY-MM-DD), got {since!r}") from exc

    url = f"{_COLLECTION_URL}/{since}"
    payload = _get_json(url, f"collection since {since}", cache_ttl_hours, timeout, force_refresh)

    try:
        rows = [{"code": item["extension"]["matrix"], "label": item["label"]} for item in payload["link"]["item"]]
    except (KeyError, TypeError) as exc:
        raise PxStatError(f"Unexpected PxStat collection structure from {url}") from exc
    if not rows:
        raise PxStatError(f"PxStat returned no matrices for collection date {since}: {url}")

    df = pd.DataFrame(rows, columns=["code", "label"])
    df["geography"] = df["code"].map(_geography_of)
    return df


def search_matrices(pattern: str, geography: str | None = None, **kwargs) -> pd.DataFrame:
    """Search the PxStat catalogue by regex over matrix label and code.

    Matching is case-insensitive and uses :func:`re.search` against both the
    label and the code.

    Args:
        pattern: Regular expression.
        geography: Optional filter on the geography suffix: ``LGD``, ``DEA``,
            ``SOA``, ``HSCT``, ``NI`` or ``other`` (case-insensitive).
        **kwargs: Passed to :func:`list_matrices` (``cache_ttl_hours``,
            ``force_refresh``, ``timeout``).

    Returns:
        DataFrame with columns ``code``, ``label`` and ``geography``, sorted by
        code. Empty when nothing matches.

    Raises:
        ValueError: If ``pattern`` is not a valid regex or ``geography`` is not
            one of the known values.
        PxStatError: If the catalogue cannot be fetched.

    Example:
        >>> search_matrices("weekly deaths")  # doctest: +SKIP
    """
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression {pattern!r}: {exc}") from exc

    wanted = None
    if geography is not None:
        wanted = next((g for g in GEOGRAPHIES if g.lower() == geography.lower()), None)
        if wanted is None:
            raise ValueError(f"Unknown geography {geography!r}; expected one of {', '.join(GEOGRAPHIES)}")

    catalogue = list_matrices(**kwargs)
    mask = catalogue["label"].map(lambda x: bool(regex.search(x))) | catalogue["code"].map(
        lambda x: bool(regex.search(x))
    )
    if wanted is not None:
        mask &= catalogue["geography"] == wanted
    return catalogue[mask].sort_values("code").reset_index(drop=True)


@dataclass(frozen=True)
class MatrixDescription:
    """Structure of one PxStat matrix, as returned by :func:`describe`.

    Attributes:
        matrix: Matrix code.
        label: Matrix title.
        updated: Last-updated timestamp (UTC).
        rows: Number of rows in the dataset table (product of the dimension sizes).
        period_dimension: Id of the time dimension, or ``None`` if there is none.
        period_first: First period code, or ``None``.
        period_last: Last period code, or ``None``.
        dimensions: One row per category with columns ``dimension``,
            ``dimension_label``, ``role`` (``time``, ``metric``, ``geo`` or
            empty), ``code`` and ``label``.
    """

    matrix: str
    label: str
    updated: pd.Timestamp
    rows: int
    period_dimension: str | None
    period_first: str | None
    period_last: str | None
    dimensions: pd.DataFrame


def describe(matrix: str, timeout: int = 30) -> MatrixDescription:
    """Describe a matrix's dimensions, periods, size and last-updated date.

    Reads the ``ReadMetadata`` endpoint (JSON-stat 2.0), which carries the
    structure but no data values, so the table itself is not downloaded.
    Results are not cached.

    Category labels can change letter case between re-publications of a
    matrix, so key analyses on the category codes, not the labels.

    Args:
        matrix: Matrix code (e.g. ``"WDTHS"``).
        timeout: HTTP request timeout in seconds.

    Returns:
        A :class:`MatrixDescription`.

    Raises:
        PxStatError: If the matrix is not found or the response is malformed.

    Example:
        >>> describe("WDTHS").matrix  # doctest: +SKIP
        'WDTHS'
    """
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", matrix or ""):
        raise PxStatError(f"Invalid matrix code {matrix!r}")
    url = f"{_METADATA_URL}/{matrix}/JSON-stat/2.0/en"
    payload = _get_json(url, f"matrix {matrix!r}", None, timeout)

    try:
        ids = payload["id"]
        sizes = payload["size"]
        roles = {dim: role for role, members in (payload.get("role") or {}).items() for dim in members}
        records = []
        for dim_id in ids:
            dim = payload["dimension"][dim_id]
            labels = dim["category"]["label"]
            index = dim["category"].get("index", list(labels))
            codes = sorted(index, key=index.get) if isinstance(index, dict) else list(index)
            records.extend(
                {
                    "dimension": dim_id,
                    "dimension_label": dim.get("label", dim_id),
                    "role": roles.get(dim_id, ""),
                    "code": code,
                    "label": labels.get(code, code),
                }
                for code in codes
            )
        updated = pd.Timestamp(payload["updated"])
        if not isinstance(updated, pd.Timestamp):
            raise ValueError("updated is not a timestamp")
        title = payload["label"]
    except (KeyError, TypeError, ValueError) as exc:
        raise PxStatError(f"Unexpected PxStat metadata structure for matrix {matrix!r}: {url}") from exc

    table = pd.DataFrame(records, columns=["dimension", "dimension_label", "role", "code", "label"])
    period_dim = next((d for d in ids if roles.get(d) == "time"), None)
    periods = table.loc[table["dimension"] == period_dim, "code"].tolist() if period_dim else []
    return MatrixDescription(
        matrix=matrix,
        label=title,
        updated=updated,
        rows=math.prod(sizes),
        period_dimension=period_dim,
        period_first=periods[0] if periods else None,
        period_last=periods[-1] if periods else None,
        dimensions=table,
    )
