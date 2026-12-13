"""Northern Ireland local government district (LGD) lookup and boundary geometry.

Eleven LGDs have existed since April 2015. This module holds the one shared table
of their ONS codes (``N09000001``..``N09000011``), canonical names and short names,
plus name matching and boundary download, so data-source modules do not each keep
their own copy.

Canonical names are the ones used by NISRA PxStat (``LGD2014`` dimension), the
Department for Communities and the ONS Open Geography portal.

Example:
    >>> lgd_code("Newry, Mourne & Down")
    'N09000010'
    >>> lgd_name("N09000002")
    'Armagh City, Banbridge and Craigavon'
    >>> len(LGDS)
    11
"""

import json
import logging
import re
from collections.abc import Collection
from dataclasses import dataclass
from urllib.parse import urlencode

import pandas as pd

from .cache import CachedDownloader, DownloadError

logger = logging.getLogger(__name__)

__all__ = [
    "LGD",
    "LGDS",
    "LGD_BOUNDARIES_URL",
    "LGDBoundaryError",
    "UnknownLGDError",
    "get_lgd_boundaries",
    "lgd_code",
    "lgd_name",
    "plot_lgd_choropleth",
    "with_lgd_code",
]


class UnknownLGDError(ValueError):
    """Raised when a name or code does not identify exactly one NI local government district."""


class LGDBoundaryError(Exception):
    """Raised when the ONS boundary service does not return the expected 11 NI districts."""


@dataclass(frozen=True)
class LGD:
    """One local government district: ONS code, canonical name and short name."""

    code: str
    name: str
    short_name: str


LGDS: tuple[LGD, ...] = (
    LGD("N09000001", "Antrim and Newtownabbey", "Antrim & Newtownabbey"),
    LGD("N09000002", "Armagh City, Banbridge and Craigavon", "Armagh, Banbridge & Craigavon"),
    LGD("N09000003", "Belfast", "Belfast"),
    LGD("N09000004", "Causeway Coast and Glens", "Causeway Coast & Glens"),
    LGD("N09000005", "Derry City and Strabane", "Derry & Strabane"),
    LGD("N09000006", "Fermanagh and Omagh", "Fermanagh & Omagh"),
    LGD("N09000007", "Lisburn and Castlereagh", "Lisburn & Castlereagh"),
    LGD("N09000008", "Mid and East Antrim", "Mid & East Antrim"),
    LGD("N09000009", "Mid Ulster", "Mid Ulster"),
    LGD("N09000010", "Newry, Mourne and Down", "Newry, Mourne & Down"),
    LGD("N09000011", "Ards and North Down", "Ards & North Down"),
)

# Extra spellings published by individual sources (e.g. PSNI's "Belfast City").
_ALIASES = {
    "Belfast City": "N09000003",
    "Lisburn and Castlereagh City": "N09000007",
    "Derry City and Strabane District": "N09000005",
    "North Down and Ards": "N09000011",
}


def _normalise(text: str) -> str:
    """Lowercase, treat ``&`` as ``and``, drop punctuation and collapse whitespace."""
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _build_index() -> dict[str, str]:
    index: dict[str, str] = {}
    entries = [(d.name, d.code) for d in LGDS] + [(d.short_name, d.code) for d in LGDS] + list(_ALIASES.items())
    for text, code in entries:
        key = _normalise(text)
        if index.setdefault(key, code) != code:
            raise RuntimeError(f"Ambiguous LGD spelling {text!r}")  # pragma: no cover
    return index


_INDEX = _build_index()
_BY_CODE = {d.code: d for d in LGDS}


def lgd_code(name: str) -> str:
    """Return the ONS code for an LGD name.

    Matching is case-insensitive and ignores punctuation; ``&`` and ``and`` are
    equivalent. Canonical names, short names and known source spellings are accepted.

    Args:
        name: District name in any accepted spelling.

    Returns:
        Code such as ``"N09000003"``.

    Raises:
        UnknownLGDError: If the name matches no district. No fuzzy guessing is done.

    Example:
        >>> lgd_code("armagh city banbridge & craigavon")
        'N09000002'
    """
    if isinstance(name, str):
        code = _INDEX.get(_normalise(name))
        if code is not None:
            return code
    raise UnknownLGDError(f"{name!r} is not a recognised Northern Ireland local government district name")


def with_lgd_code(
    df: pd.DataFrame, column: str = "lgd", *, non_districts: Collection[str] = ("Northern Ireland",)
) -> pd.DataFrame:
    """Add a trailing ``lgd_code`` column holding the ONS code of the district named in ``column``.

    Rows whose name is listed in ``non_districts`` (for example the ``"Northern Ireland"`` total)
    get NaN. Any other name that is not a district raises, so a mislabelled row cannot silently
    lose its code. ``df`` is modified in place and returned; no existing column is touched.

    Args:
        df: Frame with a district name column.
        column: Name of the district column.
        non_districts: Labels that legitimately are not districts and map to NaN.

    Returns:
        ``df`` with ``lgd_code`` as its last column.

    Raises:
        UnknownLGDError: If a name is neither a district nor in ``non_districts``.

    Example:
        >>> frame = pd.DataFrame({"lgd": ["Belfast", "Northern Ireland"]})
        >>> with_lgd_code(frame)["lgd_code"].tolist()
        ['N09000003', nan]
    """
    skip = frozenset(non_districts)
    codes = {name: None if name in skip else lgd_code(name) for name in df[column].dropna().unique()}
    df["lgd_code"] = pd.Series(df[column].map(codes), index=df.index, dtype="str")
    return df


def lgd_name(code: str, *, short: bool = False) -> str:
    """Return the canonical (or short) name for an LGD code.

    Args:
        code: ONS code, case-insensitive (``"N09000001"``).
        short: Return the short name instead of the canonical name.

    Raises:
        UnknownLGDError: If the code is not one of ``N09000001``..``N09000011``.

    Example:
        >>> lgd_name("N09000011")
        'Ards and North Down'
        >>> lgd_name("n09000011", short=True)
        'Ards & North Down'
    """
    entry = _BY_CODE.get(code.strip().upper()) if isinstance(code, str) else None
    if entry is None:
        raise UnknownLGDError(
            f"{code!r} is not a Northern Ireland local government district code (N09000001-N09000011)"
        )
    return entry.short_name if short else entry.name


LGD_BOUNDARIES_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Local_Authority_Districts_December_2024_Boundaries_UK_BUC/FeatureServer/0/query"
)

_downloader = CachedDownloader("geography", timeout=60)


def _boundaries_request_url() -> str:
    params = {"where": "LAD24CD LIKE 'N09%'", "outFields": "*", "outSR": 4326, "f": "geojson"}
    return f"{LGD_BOUNDARIES_URL}?{urlencode(params)}"


def _parse_boundaries(raw: bytes, url: str) -> dict:
    """Validate an ONS response and return a FeatureCollection with ``code``/``name`` properties."""
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise LGDBoundaryError(f"ONS boundary service returned non-JSON content from {url}: {raw[:200]!r}") from e
    features = data.get("features") if isinstance(data, dict) else None
    if features is None:
        raise LGDBoundaryError(f"ONS boundary service returned no 'features' from {url}: {str(data)[:200]}")
    ni = [f for f in features if str(f.get("properties", {}).get("LAD24CD", "")).startswith("N09")]
    if len(ni) != len(LGDS):
        raise LGDBoundaryError(f"Expected {len(LGDS)} NI districts (LAD24CD N09*) from {url}, got {len(ni)}")
    out: list[dict] = []
    for f in sorted(ni, key=lambda f: f["properties"]["LAD24CD"]):
        props = f["properties"]
        out.append(
            {
                "type": "Feature",
                "properties": {"code": props["LAD24CD"], "name": props["LAD24NM"]},
                "geometry": f["geometry"],
            }
        )
    if [f["properties"]["code"] for f in out] != [d.code for d in LGDS]:
        raise LGDBoundaryError(f"ONS district codes from {url} differ from the expected N09000001-N09000011")
    return {"type": "FeatureCollection", "features": out}


def get_lgd_boundaries(force_refresh: bool = False, cache_ttl_hours: int = 24 * 30) -> dict:
    """Download the 11 NI local government district boundaries as GeoJSON.

    Source: ONS Open Geography ``Local_Authority_Districts_December_2024_Boundaries_UK_BUC``
    FeatureServer (generalised, clipped to coastline), in WGS84 (EPSG:4326). The
    response is cached on disk. Another vintage or source is never substituted.

    Args:
        force_refresh: Bypass the cache.
        cache_ttl_hours: Cache lifetime in hours (default 30 days).

    Returns:
        GeoJSON FeatureCollection (dict) of 11 features, ordered by code, each with
        properties ``code`` and ``name``.

    Raises:
        LGDBoundaryError: If the service is unavailable or does not return the 11 expected districts.
    """
    url = _boundaries_request_url()
    last_error: Exception | None = None
    for refresh in (force_refresh, True):
        try:
            path = _downloader.download(url, cache_ttl_hours=cache_ttl_hours, force_refresh=refresh)
        except DownloadError as e:
            raise LGDBoundaryError(f"Could not download LGD boundaries from {url}: {e}") from e
        try:
            return _parse_boundaries(path.read_bytes(), url)
        except LGDBoundaryError as e:
            last_error = e
            if refresh:
                break
    raise last_error  # type: ignore[misc]


def plot_lgd_choropleth(values: dict[str, float], title: str | None = None, colorbar_title: str = "Value"):
    """Build a Plotly choropleth of NI LGDs from a mapping of district to value.

    Plotly is already a dependency of this package; it is imported lazily.

    Args:
        values: Mapping of district (any spelling accepted by :func:`lgd_code`, or an ONS code) to value.
        title: Figure title.
        colorbar_title: Colour bar label.

    Returns:
        A ``plotly.graph_objects.Figure``.

    Raises:
        UnknownLGDError: If a key is not a recognised district.
        ImportError: If plotly is not installed.
    """
    try:
        import plotly.graph_objects as go
    except ImportError as e:  # pragma: no cover
        raise ImportError("plot_lgd_choropleth needs plotly: pip install plotly") from e

    by_code: dict[str, float] = {}
    for key, value in values.items():
        code = key.upper() if key.strip().upper() in _BY_CODE else lgd_code(key)
        by_code[code.strip().upper()] = value
    boundaries = get_lgd_boundaries()
    fig = go.Figure(
        go.Choropleth(
            geojson=boundaries,
            featureidkey="properties.code",
            locations=list(by_code),
            z=list(by_code.values()),
            text=[lgd_name(c) for c in by_code],
            colorbar_title=colorbar_title,
        )
    )
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(title=title, margin={"l": 0, "r": 0, "t": 40 if title else 0, "b": 0})
    return fig
