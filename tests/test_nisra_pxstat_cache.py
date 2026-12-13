"""Unit tests for the on-disk cache behind ``pxstat.read_dataset`` (fake session, no network)."""

import os
import time

import pytest

from bolster.data_sources.nisra import pxstat
from bolster.data_sources.nisra.pxstat import PxStatError, read_dataset
from bolster.utils import cache

CSV = "﻿STATISTIC,Statistic Label,VALUE\nA,Alpha,1\nB,Beta,2\n".encode()
CSV_V2 = "﻿STATISTIC,Statistic Label,VALUE\nA,Alpha,10\n".encode()
REJECTED = b"<html><head><title>Request Rejected</title></head></html>"


class _Response:
    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code


class _Session:
    """Serve queued responses and record every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.urls = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        return self.responses.pop(0)


@pytest.fixture
def isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_BASE", tmp_path)
    return tmp_path / "pxstat"


def _install(monkeypatch, *responses):
    fake = _Session(*responses)
    monkeypatch.setattr(pxstat, "session", fake)
    return fake


def _age(path, hours):
    stamp = time.time() - hours * 3600
    os.utime(path, (stamp, stamp))


class TestReadDatasetCache:
    def test_second_call_is_served_from_disk(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV))
        hits_before = cache.hits

        first = read_dataset("TESTM")
        second = read_dataset("TESTM")

        assert len(fake.urls) == 1
        assert cache.hits == hits_before + 1
        assert first.equals(second)
        assert list(first.columns) == ["STATISTIC", "Statistic Label", "VALUE"]
        assert len(list(isolated_cache.iterdir())) == 1

    def test_matrices_are_cached_separately(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))

        one = read_dataset("ONE")
        two = read_dataset("TWO")

        assert len(fake.urls) == 2
        assert len(one) == 2
        assert len(two) == 1
        assert len(list(isolated_cache.iterdir())) == 2

    def test_stale_entry_is_refetched(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))
        read_dataset("TESTM")
        (entry,) = isolated_cache.iterdir()
        _age(entry, hours=25)

        refreshed = read_dataset("TESTM")

        assert len(fake.urls) == 2
        assert refreshed["VALUE"].tolist() == [10]

    def test_ttl_is_honoured(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))
        read_dataset("TESTM")
        (entry,) = isolated_cache.iterdir()
        _age(entry, hours=2)

        assert read_dataset("TESTM", cache_ttl_hours=3)["VALUE"].tolist() == [1, 2]
        assert len(fake.urls) == 1
        assert read_dataset("TESTM", cache_ttl_hours=1)["VALUE"].tolist() == [10]
        assert len(fake.urls) == 2

    def test_force_refresh_bypasses_and_rewrites(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))
        read_dataset("TESTM")

        forced = read_dataset("TESTM", force_refresh=True)
        later = read_dataset("TESTM")

        assert len(fake.urls) == 2
        assert forced["VALUE"].tolist() == [10]
        assert later["VALUE"].tolist() == [10]

    @pytest.mark.parametrize("ttl", [0, None])
    def test_no_ttl_means_no_caching(self, isolated_cache, monkeypatch, ttl):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV))

        read_dataset("TESTM", cache_ttl_hours=ttl)
        read_dataset("TESTM", cache_ttl_hours=ttl)

        assert len(fake.urls) == 2
        assert not isolated_cache.exists()

    def test_no_ttl_ignores_an_existing_entry(self, isolated_cache, monkeypatch):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))
        read_dataset("TESTM")

        assert read_dataset("TESTM", cache_ttl_hours=0)["VALUE"].tolist() == [10]
        assert len(fake.urls) == 2

    @pytest.mark.parametrize(
        "damage",
        [b"", b"\xff\xfe\xfa not utf-8", REJECTED],
        ids=["empty", "undecodable", "rejection-page"],
    )
    def test_corrupt_entry_is_replaced_by_a_refetch(self, isolated_cache, monkeypatch, damage):
        fake = _install(monkeypatch, _Response(CSV), _Response(CSV_V2))
        read_dataset("TESTM")
        (entry,) = isolated_cache.iterdir()
        entry.write_bytes(damage)

        recovered = read_dataset("TESTM")

        assert len(fake.urls) == 2
        assert recovered["VALUE"].tolist() == [10]
        assert read_dataset("TESTM")["VALUE"].tolist() == [10]
        assert len(fake.urls) == 2

    def test_rejection_is_raised_and_never_cached(self, isolated_cache, monkeypatch):
        _install(monkeypatch, _Response(REJECTED))

        with pytest.raises(PxStatError, match="rejected"):
            read_dataset("NOPE")

        assert list(isolated_cache.iterdir()) == []

    def test_http_error_is_raised_and_never_cached(self, isolated_cache, monkeypatch):
        _install(monkeypatch, _Response(b"", status_code=503))

        with pytest.raises(PxStatError, match="503"):
            read_dataset("TESTM")

        assert list(isolated_cache.iterdir()) == []

    def test_unparseable_body_is_not_cached(self, isolated_cache, monkeypatch):
        _install(monkeypatch, _Response(b""))

        with pytest.raises(ValueError):
            read_dataset("TESTM")

        assert list(isolated_cache.iterdir()) == []

    def test_catalogue_and_dataset_share_the_namespace_without_clashing(self, isolated_cache, monkeypatch):
        fake = _install(
            monkeypatch,
            _Response(b'{"link": {"item": [{"label": "x", "extension": {"matrix": "A"}}]}}'),
            _Response(CSV),
        )

        pxstat.list_matrices()
        read_dataset("TESTM")

        assert len(fake.urls) == 2
        assert len(list(isolated_cache.iterdir())) == 2
