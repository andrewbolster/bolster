"""Offline tests for the shared OpenDataNI (CKAN) lookups: the caller supplies the fetching and the errors."""

import pytest

from bolster.utils import ckan


class _NotFound(Exception):
    pass


class _Ambiguous(Exception):
    pass


def _listing(*names):
    return {
        "success": True,
        "result": {
            "resources": [{"name": n, "url": f"https://x/{i}.csv", "format": "CSV"} for i, n in enumerate(names)]
        },
    }


def _fetcher(reply):
    """A ``fetch_json`` that returns (or raises) ``reply`` for any URL and records the URLs asked for."""
    seen = []

    def fetch(url):
        seen.append(url)
        if isinstance(reply, Exception):
            raise reply
        return reply

    fetch.seen = seen
    return fetch


class TestListResources:
    def test_returns_the_resources_and_asks_for_the_package(self):
        fetch = _fetcher(_listing("A", "B"))
        out = ckan.list_resources("pkg-1", fetch_json=fetch, error_cls=_NotFound)
        assert [r["name"] for r in out] == ["A", "B"]
        assert fetch.seen == [f"{ckan.CKAN_PACKAGE_SHOW}?id=pkg-1"]

    def test_unsuccessful_reply_raises_the_callers_error(self):
        fetch = _fetcher({"success": False, "error": {"message": "Not found"}})
        with pytest.raises(_NotFound, match=r"OpenDataNI package 'pkg-1' not available: \{'message': 'Not found'\}"):
            ckan.list_resources("pkg-1", fetch_json=fetch, error_cls=_NotFound)

    def test_a_reply_that_is_not_json_is_unreadable_metadata(self):
        fetch = _fetcher(ValueError("Expecting value"))
        with pytest.raises(_NotFound, match="OpenDataNI returned unreadable metadata for package 'pkg-1'") as exc:
            ckan.list_resources("pkg-1", fetch_json=fetch, error_cls=_NotFound)
        assert isinstance(exc.value.__cause__, ValueError)

    def test_other_fetch_errors_propagate_untouched(self):
        fetch = _fetcher(ConnectionError("down"))
        with pytest.raises(ConnectionError):
            ckan.list_resources("pkg-1", fetch_json=fetch, error_cls=_NotFound)


class TestFindResource:
    def test_matches_case_insensitively_on_every_include_and_no_exclude(self):
        fetch = _fetcher(_listing("Housing Starts 2024", "Housing Completions 2024", "Housing starts (old)"))
        hit = ckan.find_resource("p", ["STARTS", "2024"], ["old"], fetch_json=fetch, error_cls=_NotFound)
        assert hit["name"] == "Housing Starts 2024"

    @pytest.mark.parametrize("include", [["nothing"], ["housing"]])
    def test_zero_or_several_matches_raise_listing_every_name(self, include):
        fetch = _fetcher(_listing("Housing Starts", "Housing Completions"))
        with pytest.raises(_NotFound, match=r"found [02]; resources: \['Housing Starts', 'Housing Completions'\]"):
            ckan.find_resource("p", include, fetch_json=fetch, error_cls=_NotFound)

    def test_match_failures_use_the_match_error_class_when_given(self):
        fetch = _fetcher(_listing("A", "B"))
        with pytest.raises(_Ambiguous):
            ckan.find_resource("p", ["zzz"], fetch_json=fetch, error_cls=_NotFound, match_error_cls=_Ambiguous)

    def test_listing_failures_still_use_the_primary_error_class(self):
        fetch = _fetcher({"success": False, "error": "gone"})
        with pytest.raises(_NotFound):
            ckan.find_resource("p", ["a"], fetch_json=fetch, error_cls=_NotFound, match_error_cls=_Ambiguous)


class TestMatchResource:
    RESOURCES = [{"name": "Starts 2024", "url": "a"}, {"name": "Completions 2024", "url": "b"}]

    def test_picks_the_one_match_without_any_fetching(self):
        hit = ckan.match_resource(self.RESOURCES, "p", ["START"], error_cls=_NotFound)
        assert hit["url"] == "a"

    def test_zero_matches_lists_every_name(self):
        with pytest.raises(_Ambiguous, match=r"found 0; resources: \['Starts 2024', 'Completions 2024'\]"):
            ckan.match_resource(self.RESOURCES, "p", ["nope"], error_cls=_Ambiguous)


class TestSearchPackages:
    def test_returns_the_results_and_encodes_the_query(self):
        url = f"{ckan.CKAN_PACKAGE_SEARCH}?q=road+safety+partnership&rows=50"
        fetch = _fetcher({"success": True, "result": {"results": [{"name": "p1", "resources": []}]}})
        out = ckan.search_packages("road safety partnership", fetch_json=fetch, error_cls=_NotFound)
        assert out == [{"name": "p1", "resources": []}]
        assert fetch.seen == [url]

    def test_unsuccessful_reply_raises(self):
        fetch = _fetcher({"success": False})
        with pytest.raises(_NotFound, match="OpenDataNI search 'x' not available"):
            ckan.search_packages("x", fetch_json=fetch, error_cls=_NotFound, rows=5)
