"""Shared helpers for datasets published as CSV resources on OpenDataNI (the CKAN portal).

Resource file URLs are never constructed: a dataset is located by its CKAN package id through
the ``package_show`` API and each CSV is found by matching the resource *name*, so a re-uploaded
file with a new URL (or a renamed date range inside a resource's file name) does not break a
loader. A name that matches no resource, or more than one, raises with the names the package
holds instead of guessing.
"""

import json
import re
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError, download_file

CKAN_PACKAGE_SHOW = "https://admin.opendatani.gov.uk/api/3/action/package_show"

#: Cell texts that mean "no published value"; they become NaN, never zero.
SUPPRESSED = frozenset({"", "-", "..", "x", "*", "[x]", "n/a", "na", "[c]", "c"})


def list_resources(package_id: str, force_refresh: bool = False) -> list[dict]:
    """Return the CKAN resource records (``name``, ``url``, ``last_modified`` ...) of a package.

    Raises:
        NISRADataNotFoundError: If the package cannot be fetched or the API reports failure.
    """
    path = download_file(f"{CKAN_PACKAGE_SHOW}?id={package_id}", force_refresh=force_refresh)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise NISRADataNotFoundError(f"OpenDataNI returned unreadable metadata for package {package_id!r}") from exc
    if not payload.get("success"):
        raise NISRADataNotFoundError(f"OpenDataNI package {package_id!r} not available: {payload.get('error')}")
    return payload["result"]["resources"]


def find_resource(
    package_id: str, include: Iterable[str], exclude: Iterable[str] = (), force_refresh: bool = False
) -> dict:
    """Find the single resource whose name contains every ``include`` and no ``exclude`` fragment.

    Matching is case-insensitive.

    Raises:
        NISRAValidationError: If zero or several resources match (the message lists every name).
    """
    include = [fragment.lower() for fragment in include]
    exclude = [fragment.lower() for fragment in exclude]
    resources = list_resources(package_id, force_refresh)
    hits = [
        r
        for r in resources
        if all(f in r["name"].lower() for f in include) and not any(f in r["name"].lower() for f in exclude)
    ]
    if len(hits) != 1:
        names = [r["name"] for r in resources]
        raise NISRAValidationError(
            f"Expected one resource in {package_id!r} matching {include} without {exclude}, found {len(hits)}; "
            f"resources: {names}"
        )
    return hits[0]


def download_resource(
    package_id: str, include: Iterable[str], exclude: Iterable[str] = (), force_refresh: bool = False
) -> tuple[Path, dict]:
    """Download the single resource matched by :func:`find_resource`; return its local path and CKAN record."""
    resource = find_resource(package_id, include, exclude, force_refresh)
    return download_file(resource["url"], force_refresh=force_refresh), resource


def read_resource_csv(
    package_id: str,
    include: Iterable[str],
    exclude: Iterable[str] = (),
    force_refresh: bool = False,
    encodings: Iterable[str] = ("utf-8-sig",),
) -> pd.DataFrame:
    """Download one resource CSV (all cells as text) with its CKAN record in ``attrs["resource"]``.

    ``encodings`` are tried in order; the first that decodes the whole file wins, and the last
    failure is raised if none does (a file is never decoded lossily).
    """
    path, resource = download_resource(package_id, include, exclude, force_refresh)
    df = read_csv_text(path, encodings)
    df.attrs["resource"] = {k: resource.get(k) for k in ("name", "url", "last_modified")}
    return df


def read_csv_text(path: Path, encodings: Iterable[str] = ("utf-8-sig",)) -> pd.DataFrame:
    """Read a CSV as text with the first encoding that decodes it; headers get whitespace collapsed."""
    failure: UnicodeDecodeError | None = None
    for encoding in encodings:
        try:
            df = pd.read_csv(path, dtype=str, encoding=encoding, keep_default_na=False)
        except UnicodeDecodeError as exc:
            failure = exc
            continue
        df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
        return df
    raise failure if failure is not None else ValueError("no encodings given")


def clean_numbers(values: pd.Series, what: str) -> pd.Series:
    """Parse text counts (thousands separators allowed) to a float Series.

    Blank and suppression markers become NaN; any other unparseable cell raises.

    Raises:
        NISRAValidationError: If a cell is neither a number nor a suppression marker.
    """
    text = values.astype(str).str.strip()
    blank = text.str.lower().isin(SUPPRESSED)
    numbers = pd.to_numeric(text.str.replace(",", "", regex=False).mask(blank), errors="coerce")
    bad = text[numbers.isna() & ~blank]
    if len(bad):
        raise NISRAValidationError(f"{what}: unparseable cells {sorted(bad.unique())[:5]}")
    return numbers


def require_period(df: pd.DataFrame, period: str | None, what: str) -> pd.DataFrame:
    """Keep one ``period`` (such as ``"2025Q3"``) or raise listing the published periods."""
    if period is None:
        return df
    available = sorted(df["period"].unique().tolist())
    if period not in available:
        raise NISRADataNotFoundError(f"{what} has no data for {period!r}; published: {available}")
    return df[df["period"] == period].reset_index(drop=True)
