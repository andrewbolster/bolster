"""Resource lookup on the OpenDataNI portal (a CKAN instance), shared by the data source modules.

Several modules located a dataset's files through the portal's ``package_show`` or
``package_search`` API, each with its own copy of the request and the checks on the reply
(see issue #2566). The lookups here take the *fetching* and the *error class* from the caller,
so every provider keeps its own caching, retries, headers and exceptions:

* ``fetch_json(url)`` returns the parsed JSON reply for a URL (a ``ValueError`` from a reply
  that is not JSON is reported as an unreadable-metadata error).
* ``error_cls`` is the exception the caller raises when the portal has no usable answer;
  ``match_error_cls`` (default the same) is raised when a name matches no resource or several.

A file URL is never constructed: a dataset is found by its CKAN package id and a file by
matching the resource *name*, so a re-uploaded file with a new URL does not break a loader.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlencode

CKAN_ACTION_API = "https://admin.opendatani.gov.uk/api/3/action"
CKAN_PACKAGE_SHOW = f"{CKAN_ACTION_API}/package_show"
CKAN_PACKAGE_SEARCH = f"{CKAN_ACTION_API}/package_search"

FetchJson = Callable[[str], Any]
"""``fetch_json(url)``: the parsed JSON reply for ``url``."""


def _result(url: str, what: str, *, fetch_json: FetchJson, error_cls: type[Exception]) -> Any:
    """Fetch ``url``, check the CKAN envelope and return its ``result``."""
    try:
        payload = fetch_json(url)
    except ValueError as exc:
        raise error_cls(f"OpenDataNI returned unreadable metadata for {what}") from exc
    if not payload.get("success"):
        raise error_cls(f"OpenDataNI {what} not available: {payload.get('error')}")
    return payload["result"]


def list_resources(package_id: str, *, fetch_json: FetchJson, error_cls: type[Exception]) -> list[dict]:
    """Return the CKAN resource records (``name``, ``url``, ``format``, ``last_modified`` ...) of a package.

    Raises:
        error_cls: If the reply is not JSON or the API reports failure.
    """
    result = _result(
        f"{CKAN_PACKAGE_SHOW}?id={package_id}",
        f"package {package_id!r}",
        fetch_json=fetch_json,
        error_cls=error_cls,
    )
    return result["resources"]


def match_resource(
    resources: list[dict],
    package_id: str,
    include: Iterable[str],
    exclude: Iterable[str] = (),
    *,
    error_cls: type[Exception],
) -> dict:
    """Pick the single resource whose name contains every ``include`` and no ``exclude`` fragment.

    Matching is case-insensitive. A pure function of the listing, so callers that list the package
    their own way can still use the shared matching and its message.

    Raises:
        error_cls: If zero or several resources match (the message lists every name).
    """
    include = [fragment.lower() for fragment in include]
    exclude = [fragment.lower() for fragment in exclude]
    hits = [
        r
        for r in resources
        if all(f in r["name"].lower() for f in include) and not any(f in r["name"].lower() for f in exclude)
    ]
    if len(hits) != 1:
        names = [r["name"] for r in resources]
        raise error_cls(
            f"Expected one resource in {package_id!r} matching {include} without {exclude}, found {len(hits)}; "
            f"resources: {names}"
        )
    return hits[0]


def find_resource(
    package_id: str,
    include: Iterable[str],
    exclude: Iterable[str] = (),
    *,
    fetch_json: FetchJson,
    error_cls: type[Exception],
    match_error_cls: type[Exception] | None = None,
) -> dict:
    """List the package, then pick the single resource :func:`match_resource` finds.

    Raises:
        error_cls: If the package cannot be listed.
        match_error_cls: If zero or several resources match; defaults to ``error_cls``.
    """
    resources = list_resources(package_id, fetch_json=fetch_json, error_cls=error_cls)
    return match_resource(resources, package_id, include, exclude, error_cls=match_error_cls or error_cls)


def search_packages(query: str, *, fetch_json: FetchJson, error_cls: type[Exception], rows: int = 50) -> list[dict]:
    """Return the packages (each with its ``resources``) that the portal's search finds for ``query``.

    Raises:
        error_cls: If the reply is not JSON or the API reports failure.
    """
    url = f"{CKAN_PACKAGE_SEARCH}?{urlencode({'q': query, 'rows': rows})}"
    return _result(url, f"search {query!r}", fetch_json=fetch_json, error_cls=error_cls)["results"]
