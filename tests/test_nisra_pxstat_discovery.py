"""Tests for PxStat matrix discovery (search_matrices, describe) and read_dataset hygiene."""

import json

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import pxstat
from bolster.data_sources.nisra.pxstat import PxStatError

REJECTED = b"<html><head><title>Request Rejected</title></head><body>rejected</body></html>"


def _item(code, label):
    return {"label": label, "extension": {"matrix": code}}


COLLECTION = {
    "link": {
        "item": [
            _item("ABILGD", "Annual Business Inquiry by Local Government District"),
            _item("ABINI", "Annual Business Inquiry - Northern Ireland"),
            _item("POPDEA", "Population by District Electoral Area"),
            _item("DEPSOA", "Deprivation by Super Output Area"),
            _item("APPRHSCT", "Apprenticeships by Health Trust"),
            _item("WDTHS", "Deaths registered"),
        ]
    }
}

METADATA = {
    "id": ["STATISTIC", "TLIST(A1)", "LGD"],
    "size": [2, 3, 4],
    "label": "Test matrix",
    "updated": "2025-02-03T10:05:31.387Z",
    "role": {"metric": ["STATISTIC"], "time": ["TLIST(A1)"], "geo": ["LGD"]},
    "dimension": {
        "STATISTIC": {
            "label": "Statistic",
            "category": {"index": ["A", "B"], "label": {"A": "Alpha", "B": "Beta"}},
        },
        "TLIST(A1)": {
            "label": "Year",
            "category": {"index": ["2021", "2022", "2023"], "label": {"2021": "2021", "2022": "2022", "2023": "2023"}},
        },
        "LGD": {
            "label": "District",
            "category": {
                "index": {"N1": 1, "N0": 0, "N3": 3, "N2": 2},
                "label": {"N0": "Antrim", "N1": "Belfast", "N2": "Down", "N3": "Derry"},
            },
        },
    },
}


class _Response:
    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code


@pytest.fixture
def fake_api(monkeypatch, tmp_path):
    """Route pxstat HTTP calls to canned responses and isolate the cache directory."""
    monkeypatch.setattr("bolster.utils.cache.CACHE_BASE", tmp_path)
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        if "ReadCollection/" in url:
            day = url.rsplit("/", 1)[1]
            if day == "2000-01-01":
                return _Response(json.dumps(COLLECTION).encode())
            return _Response(REJECTED)
        if url.endswith("/TEST/JSON-stat/2.0/en"):
            return _Response(b"\xef\xbb\xbf" + json.dumps(METADATA).encode())
        if "ReadDataset/TEST/" in url:
            return _Response(b'\xef\xbb\xbf"STATISTIC","VALUE"\n"A",1\n')
        return _Response(REJECTED)

    monkeypatch.setattr(pxstat.session, "get", get)
    return calls


def test_search_matches_label_and_code_case_insensitively(fake_api):
    by_label = pxstat.search_matrices("business inquiry")
    assert list(by_label["code"]) == ["ABILGD", "ABINI"]
    assert list(by_label.columns) == ["code", "label", "geography"]
    assert list(pxstat.search_matrices("^wdths$")["code"]) == ["WDTHS"]


def test_geography_suffixes(fake_api):
    all_rows = pxstat.search_matrices(".")
    assert dict(zip(all_rows["code"], all_rows["geography"], strict=True)) == {
        "ABILGD": "LGD",
        "ABINI": "NI",
        "APPRHSCT": "HSCT",
        "DEPSOA": "SOA",
        "POPDEA": "DEA",
        "WDTHS": "other",
    }


def test_geography_filter(fake_api):
    assert list(pxstat.search_matrices("inquiry", geography="lgd")["code"]) == ["ABILGD"]
    assert pxstat.search_matrices("deaths", geography="DEA").empty


def test_search_rejects_bad_inputs(fake_api):
    with pytest.raises(ValueError, match="Invalid regular expression"):
        pxstat.search_matrices("(")
    with pytest.raises(ValueError, match="Unknown geography"):
        pxstat.search_matrices("x", geography="WARD")


def test_catalogue_is_cached(fake_api):
    pxstat.search_matrices("a")
    pxstat.search_matrices("b")
    assert len(fake_api) == 1
    pxstat.search_matrices("b", force_refresh=True)
    assert len(fake_api) == 2


def test_unknown_collection_date_raises_and_is_not_cached(fake_api):
    with pytest.raises(PxStatError, match="rejected"):
        pxstat.list_matrices(since="2099-01-01")
    with pytest.raises(PxStatError):
        pxstat.list_matrices(since="2099-01-01")
    assert len(fake_api) == 2
    with pytest.raises(ValueError, match="ISO date"):
        pxstat.list_matrices(since="yesterday")


def test_describe(fake_api):
    info = pxstat.describe("TEST")
    assert (info.matrix, info.label, info.rows) == ("TEST", "Test matrix", 24)
    assert info.updated == pd.Timestamp("2025-02-03T10:05:31.387Z")
    assert (info.period_dimension, info.period_first, info.period_last) == ("TLIST(A1)", "2021", "2023")
    dims = info.dimensions
    assert list(dims.columns) == ["dimension", "dimension_label", "role", "code", "label"]
    assert len(dims) == 9
    # dict-style JSON-stat index is ordered by position, not insertion order
    assert list(dims.loc[dims["dimension"] == "LGD", "code"]) == ["N0", "N1", "N2", "N3"]
    assert dims.loc[dims["code"] == "N0", "label"].item() == "Antrim"


def test_describe_unknown_matrix_raises(fake_api):
    with pytest.raises(PxStatError, match="NOSUCH"):
        pxstat.describe("NOSUCH")
    with pytest.raises(PxStatError, match="Invalid matrix code"):
        pxstat.describe("../etc")


def test_read_dataset_has_no_bom_in_first_header(fake_api):
    df = pxstat.read_dataset("TEST")
    assert list(df.columns) == ["STATISTIC", "VALUE"]
    assert not df.columns[0].startswith("﻿")


def test_read_dataset_unknown_matrix_raises(fake_api):
    with pytest.raises(PxStatError, match="NOSUCH"):
        pxstat.read_dataset("NOSUCH")


def test_cli_search_and_describe(fake_api):
    runner = CliRunner()
    result = runner.invoke(cli, ["nisra", "pxstat-search", "inquiry", "--geography", "LGD"])
    assert result.exit_code == 0, result.output
    assert "ABILGD" in result.output and "ABINI" not in result.output

    result = runner.invoke(cli, ["nisra", "pxstat-describe", "TEST", "--format", "json"])
    assert result.exit_code == 0, result.output
    assert "Rows: 24" in result.output and "Antrim" in result.output

    result = runner.invoke(cli, ["nisra", "pxstat-describe", "NOSUCH"])
    assert result.exit_code != 0 and "NOSUCH" in result.output


@pytest.mark.network
def test_live_search_and_describe():
    found = pxstat.search_matrices("^WDTHS$")
    assert list(found["code"]) == ["WDTHS"]
    info = pxstat.describe("WDTHS")
    assert info.rows > 0 and info.period_first is not None
