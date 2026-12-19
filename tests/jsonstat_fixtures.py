"""Builders for JSON-stat 2.0 cubes used by the CSO and Eurostat tests (fixtures are built in code, not stored)."""

import itertools
import json
from pathlib import Path
from unittest.mock import patch


def build_cube(dimensions, values=None, status=None, units=None, role=None, sparse=False, extra=None):
    """Build a JSON-stat 2.0 payload.

    Args:
        dimensions: Ordered ``{id: (label, {code: label})}``.
        values: ``{(code, code, ...): value}`` keyed by the category codes in dimension order; missing cells are null.
        status: ``{(code, ...): flag}``.
        units: ``{dimension_id: {code: unit_label}}`` per-category units.
        role: JSON-stat ``role`` mapping.
        sparse: Emit ``value`` and ``status`` as flat-position mappings (Eurostat style) rather than lists.
        extra: Extra top-level keys.
    """
    ids = list(dimensions)
    cats = {i: list(dimensions[i][1]) for i in ids}
    size = [len(cats[i]) for i in ids]
    cells = list(itertools.product(*[cats[i] for i in ids]))
    flat = [(values or {}).get(c) for c in cells]
    payload = {
        "version": "2.0",
        "class": "dataset",
        "updated": "2026-12-16T11:00:00.000Z",
        "id": ids,
        "size": size,
        "dimension": {
            i: {"label": dimensions[i][0], "category": {"index": cats[i], "label": dimensions[i][1]}} for i in ids
        },
        "value": {str(n): v for n, v in enumerate(flat) if v is not None} if sparse else flat,
    }
    for dim_id, mapping in (units or {}).items():
        payload["dimension"][dim_id]["category"]["unit"] = {c: {"label": u} for c, u in mapping.items()}
    if role:
        payload["role"] = role
    if status:
        payload["status"] = (
            {str(cells.index(c)): f for c, f in status.items()} if sparse else [status.get(c) for c in cells]
        )
    payload.update(extra or {})
    return payload


def serve_json(module, tmp_path, payloads):
    """Patch ``module.download_file`` to write the payload registered for the requested URL substring."""

    def _download(url, force_refresh=False):
        for needle, payload in payloads.items():
            if needle in url:
                path = Path(tmp_path) / f"{abs(hash(needle))}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                return path
        raise AssertionError(f"unexpected URL {url}")

    return patch.object(module, "download_file", side_effect=_download)
