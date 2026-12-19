"""Minimal JSON-stat 2.0 reader shared by the CSO (Ireland) and Eurostat modules.

Both publishers serve JSON-stat 2.0 cubes: ``id`` (ordered dimension ids), ``size``, ``dimension`` (category codes
and labels), ``value`` and an optional ``status`` (observation flags). ``value`` and ``status`` are either a list
indexed by flat cell position (CSO) or a sparse mapping from flat position to value (Eurostat); both are accepted.
Cells without a value become ``NaN``, never zero.

This is a private helper: the public loaders are in :mod:`bolster.data_sources.cso_pxstat`,
:mod:`bolster.data_sources.cso_property_market` and :mod:`bolster.data_sources.eurostat_housing`.
"""

import re

import numpy as np
import pandas as pd

#: How many category codes an error message lists before eliding the rest.
_LISTING_LIMIT = 40


class JsonStatError(ValueError):
    """Raised when a JSON-stat payload is malformed or a selection does not match it."""


def available(items: list[str]) -> str:
    """Render a list of codes or periods for an error message, eliding the middle of a long one."""
    if len(items) <= _LISTING_LIMIT:
        return str(items)
    return f"{items[:3]} ... {items[-12:]} ({len(items)} in total)"


def period_to_date(period: pd.Series) -> pd.Series:
    """Convert ``'YYYY-MM'``, ``'YYYYQn'``, ``'YYYYHn'`` or ``'YYYY'`` strings to period-start timestamps."""
    kind = period.str.replace(r"\d", "9", regex=True)
    if kind.nunique() != 1:
        raise JsonStatError(f"Mixed period formats: {sorted(kind.unique())}")
    pattern = kind.iloc[0]
    if pattern == "9999-99":
        return pd.to_datetime(period, format="%Y-%m")
    if pattern == "9999Q9":
        return pd.PeriodIndex(period, freq="Q").to_timestamp().to_series(index=period.index)
    if pattern == "9999H9":
        half = period.str[-1].astype(int)
        return pd.to_datetime(period.str[:4] + "-" + ((half - 1) * 6 + 1).astype(str).str.zfill(2), format="%Y-%m")
    if pattern == "9999":
        return pd.to_datetime(period, format="%Y")
    raise JsonStatError(f"Unrecognised period format {period.iloc[0]!r}")


def snake(text: str) -> str:
    """Lower-case snake_case form of a dimension label (``'Type of Residential Property'`` to ``'type_of_residential_property'``)."""
    return re.sub(r"[^0-9a-z]+", "_", text.lower()).strip("_")


def _categories(dimension: dict) -> tuple[list[str], dict[str, str]]:
    category = dimension["category"]
    index = category["index"]
    codes = sorted(index, key=index.get) if isinstance(index, dict) else list(index)
    labels = category.get("label") or {}
    return codes, {code: labels.get(code, code) for code in codes}


def _dense(source, size: list[int], fill, dtype) -> np.ndarray:
    """Expand a list or sparse-mapping JSON-stat ``value``/``status`` into an array of shape ``size``."""
    out = np.full(int(np.prod(size)), fill, dtype=dtype)
    items = source.items() if isinstance(source, dict) else enumerate(source or [])
    for position, item in items:
        if item is not None:
            out[int(position)] = item
    return out.reshape(size)


def _resolve(selection: dict, ids: list[str], dimension: dict) -> dict[str, list[str]]:
    """Map a ``select`` argument (dimension id or label to category codes or labels) to dimension id and codes."""
    by_name = {}
    for dim_id in ids:
        by_name[dim_id] = dim_id
        by_name[dimension[dim_id].get("label", dim_id)] = dim_id
    resolved: dict[str, list[str]] = {}
    for key, wanted in selection.items():
        if key not in by_name:
            raise JsonStatError(f"No dimension {key!r}; dimensions: {sorted(set(by_name))}")
        dim_id = by_name[key]
        codes, labels = _categories(dimension[dim_id])
        by_label = {label: code for code, label in labels.items()}
        chosen = []
        for item in [wanted] if isinstance(wanted, str) else list(wanted):
            if item in labels:
                chosen.append(item)
            elif item in by_label:
                chosen.append(by_label[item])
            else:
                raise JsonStatError(
                    f"{key!r} has no category {item!r}; available: {available([f'{c} ({labels[c]})' for c in codes])}"
                )
        resolved[dim_id] = chosen
    return resolved


def parse_jsonstat(payload: dict, select: dict | None = None) -> pd.DataFrame:
    """Flatten a JSON-stat 2.0 dataset into a tidy long frame.

    Args:
        payload: The decoded JSON-stat document.
        select: Optional ``{dimension: categories}`` restriction. A dimension is named by its id or its label and a
            category by its code or its label; the cube is sliced before it is expanded, so a large cube stays cheap.

    Returns:
        One row per selected cell with, for every dimension ``<id>``, a code column ``<id>`` and a label column
        ``<id>_label``; ``value`` (``float``, ``NaN`` where the cell is blank); ``flag`` (the observation status
        string or ``None``); and, when a dimension carries per-category units (CSO ``STATISTIC``), ``unit``.
        ``frame.attrs['dimension_labels']`` maps each dimension id to its label.

    Raises:
        JsonStatError: If the payload is not a JSON-stat dataset, or ``select`` names a dimension or category the
            cube does not have (the message lists what is available).
    """
    try:
        ids = list(payload["id"])
        size = list(payload["size"])
        dimension = payload["dimension"]
        raw_value = payload["value"]
    except (KeyError, TypeError) as exc:
        raise JsonStatError(f"Not a JSON-stat dataset (missing or unusable {exc})") from exc

    cats = {dim_id: _categories(dimension[dim_id]) for dim_id in ids}
    values = _dense(raw_value, size, np.nan, float)
    flags = _dense(payload.get("status"), size, None, object)

    kept = {dim_id: list(range(len(cats[dim_id][0]))) for dim_id in ids}
    for dim_id, chosen in _resolve(select or {}, ids, dimension).items():
        kept[dim_id] = [cats[dim_id][0].index(code) for code in chosen]
    window = np.ix_(*[kept[dim_id] for dim_id in ids])
    values, flags = values[window], flags[window]

    grid = np.indices(values.shape).reshape(len(ids), -1)
    columns: dict[str, np.ndarray] = {}
    for axis, dim_id in enumerate(ids):
        codes, labels = cats[dim_id]
        selected = np.array([codes[i] for i in kept[dim_id]], dtype=object)
        columns[dim_id] = selected[grid[axis]]
        columns[f"{dim_id}_label"] = np.array([labels[c] for c in selected], dtype=object)[grid[axis]]
        units = dimension[dim_id]["category"].get("unit")
        if units:
            columns["unit"] = np.array([units[c]["label"] for c in selected], dtype=object)[grid[axis]]
    columns["value"] = values.reshape(-1)
    columns["flag"] = flags.reshape(-1)
    frame = pd.DataFrame(columns)
    frame.attrs["dimension_labels"] = {dim_id: dimension[dim_id].get("label", dim_id) for dim_id in ids}
    return frame
