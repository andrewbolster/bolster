"""Client for the Central Statistics Office (CSO) Ireland open data API.

The CSO publishes through PxStat, the same platform as NISRA's open data portal
(:mod:`bolster.data_sources.nisra.pxstat`), at a different API root::

    https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/{CUBE}/JSON-stat/2.0/en

This module reads cubes as JSON-stat 2.0 rather than CSV. The CSV route (``.../CSV/1.0/en``) is also served, but
the CSO answers it with ``HTTP 403`` and the body ``API.RESTful_Output`` for the largest cubes: ``RIQ02`` (RTB
average rent, quarterly, about 1.4 million cells) is refused on CSV with or without a browser-like ``User-Agent``
and on repeated requests, while the same cube is served as JSON-stat (about 7.7 MB) because blank cells are
nulls. JSON-stat is therefore the primary route for every cube here; the CSV route is the cross-check used when
verifying values.

Raw responses are cached for 24 hours in ``~/.cache/bolster/cso/`` (``force_refresh=True`` bypasses the cache).

Cube metadata, including the publisher's contact and ``updated`` timestamp, is in the document's ``extension``
and ``updated`` fields; :func:`read_cube` carries ``updated`` in ``frame.attrs['updated']``.

Source:
    https://data.cso.ie/ (cube catalogue) and https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadCollection/2024-01-01

Example:
    >>> from bolster.data_sources import cso_pxstat
    >>> cso_pxstat.API_ROOT
    'https://ws.cso.ie/public/api.restful'
"""

import json
import logging
import re

import pandas as pd

from bolster.data_sources._jsonstat import JsonStatError, parse_jsonstat, snake
from bolster.utils.cache import CachedDownloader, DownloadError

logger = logging.getLogger(__name__)

API_ROOT = "https://ws.cso.ie/public/api.restful"
DATASET_URL = f"{API_ROOT}/PxStat.Data.Cube_API.ReadDataset"

_TIME_ID = re.compile(r"^TLIST\((?P<freq>[MQHA])1\)$")


class CSOError(Exception):
    """Raised when the CSO API cannot be reached or does not return the expected cube."""


class CSONotFoundError(CSOError):
    """Raised when a requested category or period is not in a cube."""


_downloader = CachedDownloader("cso", timeout=120)


def download_file(url: str, force_refresh: bool = False):
    """Download (or reuse the cached copy of) a CSO API response."""
    try:
        return _downloader.download(url, cache_ttl_hours=24, force_refresh=force_refresh)
    except DownloadError as exc:
        raise CSOError(str(exc)) from exc


def period_code(code: str, freq: str) -> str:
    """Convert a PxStat time code to the package period format.

    ``YYYYMM`` becomes ``'YYYY-MM'`` (``M``), ``YYYYq`` becomes ``'YYYYQq'`` (``Q``), ``YYYYh`` becomes
    ``'YYYYHh'`` (``H``) and ``YYYY`` stays ``'YYYY'`` (``A``).

    Raises:
        CSOError: If the code does not have the length its frequency implies.
    """
    shapes = {
        "M": (6, lambda c: f"{c[:4]}-{c[4:]}"),
        "Q": (5, lambda c: f"{c[:4]}Q{c[4]}"),
        "H": (5, lambda c: f"{c[:4]}H{c[4]}"),
        "A": (4, str),
    }
    length, build = shapes[freq]
    if len(code) != length or not code.isdigit():
        raise CSOError(f"Unexpected {freq}-frequency time code {code!r}")
    return build(code)


def read_cube(matrix: str, select: dict | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Read a CSO cube as a tidy long frame.

    Args:
        matrix: Cube code such as ``"HPM09"``.
        select: Optional ``{dimension: categories}`` restriction (dimension by id or label, category by code or
            label), applied before the cube is expanded. An unknown dimension or category raises
            :class:`CSONotFoundError` listing what is available.
        force_refresh: Bypass the cache and re-download.

    Returns:
        One row per cell with ``statistic`` / ``statistic_label`` (the cube's metric), ``unit``, ``period`` (package
        period format) and ``value`` (``float``, ``NaN`` for blank cells), plus for every other dimension a code
        column ``<name>_code`` and a label column ``<name>`` where ``<name>`` is the snake_case dimension label.
        ``frame.attrs['updated']`` is the cube's last-updated timestamp.

    Raises:
        CSOError: If the download fails, the cube does not exist (the API answers an unknown cube with an HTML
            rejection page) or the payload is not as expected.
        CSONotFoundError: If ``select`` names something the cube does not have.

    Example:
        >>> read_cube("HPQ01", {"Dwelling Status": "New"})  # doctest: +SKIP
    """
    path = download_file(f"{DATASET_URL}/{matrix}/JSON-stat/2.0/en", force_refresh=force_refresh)
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise CSOError(f"CSO did not return JSON for cube {matrix!r} (unknown cube?): {path}") from exc
    try:
        role = payload["role"]
        time_id, metric_id = role["time"][0], role["metric"][0]
        freq = _TIME_ID.match(time_id)
        if freq is None:
            raise CSOError(f"Cube {matrix!r} has an unrecognised time dimension {time_id!r}")
        frame = parse_jsonstat(payload, select)
    except JsonStatError as exc:
        raise CSONotFoundError(f"CSO cube {matrix!r}: {exc}") from exc
    except (KeyError, IndexError, TypeError) as exc:
        raise CSOError(f"CSO cube {matrix!r} lacks metric or time roles ({exc!r})") from exc

    labels = frame.attrs["dimension_labels"]
    frame = frame.drop(columns=["flag", f"{time_id}_label"])
    frame["period"] = [period_code(c, freq["freq"]) for c in frame.pop(time_id)]
    renames = {metric_id: "statistic", f"{metric_id}_label": "statistic_label"}
    for dim_id, label in labels.items():
        if dim_id not in (time_id, metric_id):
            renames[dim_id] = f"{snake(label)}_code"
            renames[f"{dim_id}_label"] = snake(label)
    frame = frame.rename(columns=renames)
    frame.attrs["updated"] = payload.get("updated")
    return frame


def require_units(frame: pd.DataFrame, expected: dict[str, str], matrix: str) -> None:
    """Check each statistic carries the unit this package labels it with.

    Args:
        frame: A frame from :func:`read_cube`.
        expected: Statistic code to the unit label the CSO must publish for it.
        matrix: Cube code for the error message.

    Raises:
        CSOError: If a statistic is missing or carries a different unit.
    """
    seen = dict(zip(frame["statistic"], frame["unit"], strict=True))
    for statistic, unit in expected.items():
        if seen.get(statistic) != unit:
            raise CSOError(
                f"CSO cube {matrix} statistic {statistic} has unit {seen.get(statistic)!r}, expected {unit!r}"
            )
