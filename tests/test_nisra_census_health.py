"""Tests for the Census 2021 health and disability module.

Offline tests read small fixture CSVs shaped like the PxStat responses; one
network smoke test hits the live API.
"""

from pathlib import Path

import pandas as pd
import pytest

from bolster.data_sources.nisra import census_health
from bolster.data_sources.nisra.pxstat import PxStatError

FIXTURES = Path(__file__).parent / "fixtures" / "census_health"


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURES / name)


@pytest.fixture
def patch_fetch(monkeypatch):
    """Serve a fixture file for every matrix request."""

    def _patch(name: str):
        monkeypatch.setattr(census_health, "read_dataset", lambda matrix, **_: _read(name))

    return _patch


class TestTidy:
    def test_schema_and_values(self, patch_fetch):
        patch_fetch("C21008LGD.csv")
        df = census_health.get_disability("lgd")
        assert list(df.columns) == ["area_code", "area_name", "level", "category_code", "category", "count"]
        assert len(df) == 6
        assert set(df["level"]) == {"lgd"}
        row = df[(df["area_code"] == "N09000003") & (df["category_code"] == 1)].iloc[0]
        assert row["area_name"] == "Belfast"
        assert row["count"] == 150

    def test_age_sex_schema(self, patch_fetch):
        patch_fetch("C21010LGD.csv")
        df = census_health.get_disability("lgd", by_age_sex=True)
        assert {"age_band_code", "age_band", "sex_code", "sex"} <= set(df.columns)
        assert df["count"].sum() == 300

    def test_bom_on_first_header_is_stripped(self):
        raw = _read("C21008LGD.csv").rename(columns={"STATISTIC": "﻿STATISTIC"})
        df = census_health.tidy_cube(raw, "C21008LGD", "lgd", "DISABILITY", False)
        assert len(df) == 6

    def test_labels_differing_in_case_still_join(self, patch_fetch):
        patch_fetch("C21008LGD.csv")
        normal = census_health.get_disability("lgd")
        patch_fetch("C21008LGD_recased.csv")
        recased = census_health.get_disability("lgd")
        assert (normal["category"] != recased["category"]).all()
        merged = normal.merge(recased, on=["area_code", "category_code"], suffixes=("_a", "_b"))
        assert len(merged) == len(normal)
        assert (merged["count_a"] == merged["count_b"]).all()


class TestShareLimited:
    def test_all_ages(self, patch_fetch):
        patch_fetch("C21008LGD.csv")
        out = census_health.share_limited("lgd")
        assert list(out["area_name"]) == ["Belfast", "Lisburn and Castlereagh"]
        belfast = out.iloc[0]
        assert belfast["population"] == 1000
        assert belfast["pct_limited_a_lot"] == pytest.approx(15.0)
        assert belfast["pct_limited_a_little"] == pytest.approx(10.0)
        assert belfast["pct_limited"] == pytest.approx(25.0)

    def test_age_min_excludes_children(self, patch_fetch):
        patch_fetch("C21010LGD.csv")
        everyone = census_health.share_limited("lgd", age_min=0).iloc[0]
        adults = census_health.share_limited("lgd", age_min=16).iloc[0]
        assert everyone["population"] == 300
        assert adults["population"] == 200
        assert adults["pct_limited_a_lot"] == pytest.approx(20.0)
        assert everyone["pct_limited_a_lot"] == pytest.approx(100 * 50 / 300)

    def test_age_min_must_be_band_bound(self, patch_fetch):
        patch_fetch("C21010LGD.csv")
        with pytest.raises(ValueError, match="lower bound"):
            census_health.share_limited("lgd", age_min=18)


class TestErrors:
    def test_unknown_level(self):
        with pytest.raises(ValueError, match="Unknown level"):
            census_health.get_disability("ward")

    def test_dea_has_no_age_sex_cube(self):
        with pytest.raises(ValueError, match="by-age-and-sex"):
            census_health.get_disability("dea", by_age_sex=True)
        with pytest.raises(ValueError, match="by-age-and-sex"):
            census_health.share_limited("dea", age_min=16)

    def test_empty_matrix_raises(self, monkeypatch):
        monkeypatch.setattr(census_health, "read_dataset", lambda matrix, **_: _read("C21008LGD.csv").iloc[0:0])
        with pytest.raises(PxStatError, match="no rows"):
            census_health.get_disability("lgd")

    def test_missing_column_raises(self, monkeypatch):
        monkeypatch.setattr(
            census_health, "read_dataset", lambda matrix, **_: _read("C21008LGD.csv").drop(columns=["DISABILITY"])
        )
        with pytest.raises(PxStatError, match="missing expected columns"):
            census_health.get_disability("lgd")

    def test_requests_the_expected_matrix(self, monkeypatch):
        seen = []
        monkeypatch.setattr(census_health, "read_dataset", lambda m, **_: seen.append(m) or _read("C21008LGD.csv"))
        census_health.get_disability("lgd")
        assert seen == ["C21008LGD"]


@pytest.mark.network
def test_live_district_disability():
    df = census_health.share_limited("lgd")
    assert len(df) == 11
    assert df["pct_limited_a_lot"].between(5, 25).all()
    assert df["population"].sum() == pytest.approx(1_903_176, abs=100)
