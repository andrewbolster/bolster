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
from bolster.utils import ckan
from bolster.utils.frames import require_value

CKAN_PACKAGE_SHOW = ckan.CKAN_PACKAGE_SHOW

#: Cell texts that mean "no published value"; they become NaN, never zero.
SUPPRESSED = frozenset({"", "-", "..", "x", "*", "[x]", "n/a", "na", "[c]", "c"})


def _fetch_json(force_refresh: bool):
    """A ``fetch_json`` for :mod:`bolster.utils.ckan` that goes through this package's cached ``download_file``."""

    def fetch(url: str):
        return json.loads(download_file(url, force_refresh=force_refresh).read_text(encoding="utf-8"))

    return fetch


def list_resources(package_id: str, force_refresh: bool = False) -> list[dict]:
    """Return the CKAN resource records (``name``, ``url``, ``last_modified`` ...) of a package.

    Raises:
        NISRADataNotFoundError: If the package cannot be fetched or the API reports failure.
    """
    return ckan.list_resources(package_id, fetch_json=_fetch_json(force_refresh), error_cls=NISRADataNotFoundError)


def find_resource(
    package_id: str, include: Iterable[str], exclude: Iterable[str] = (), force_refresh: bool = False
) -> dict:
    """Find the single resource whose name contains every ``include`` and no ``exclude`` fragment.

    Matching is case-insensitive.

    Raises:
        NISRAValidationError: If zero or several resources match (the message lists every name).
    """
    return ckan.match_resource(
        list_resources(package_id, force_refresh), package_id, include, exclude, error_cls=NISRAValidationError
    )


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
    return require_value(df, "period", period, what=what, error_cls=NISRADataNotFoundError)
