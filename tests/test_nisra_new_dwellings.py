"""Tests for new dwelling starts and completions (OpenDataNI CSVs resolved through the CKAN API).

Offline tests serve CSV text built in code through a fake ``download_file``; one live smoke test
reconciles the real files.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import _opendatani as odni
from bolster.data_sources.nisra import new_dwellings as nd
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.geography import UnknownLGDError

LGD_ROWS = {"Belfast": [10, 20], "Newry, Mourne and Down": [5, None]}
LEGACY_ROWS = {"Antrim": [1, 2], "Down": [3, 4]}


def _wide(label, quarters, rows, total_label):
    """Quarters-as-columns CSV with a trailing total row (blank cells are empty strings)."""
    lines = [",".join([label, *quarters])]
    totals = [0] * len(quarters)
    for name, values in rows.items():
        cells = ["" if v is None else str(v) for v in values]
        totals = [t + (v or 0) for t, v in zip(totals, values, strict=True)]
        lines.append(",".join([f'"{name}"', *cells]))
    lines.append(",".join([total_label, *(f'"{t:,}"' for t in totals)]))
    return "\n".join(lines) + "\n"


def _by_category(columns, rows):
    header = ",".join([f'"{c}"' for c in ["Quarter Year", *columns]])
    return header + "\n" + "\n".join(",".join([q, *map(str, values)]) for q, values in rows.items()) + "\n"


def _resources(measure="starts"):
    cap = measure.capitalize()
    total_col = f"Total \nNew Dwelling \n{cap}"
    return {
        f"New dwelling {measure} by LGD": _wide(
            "Quarter Year", ["Q2 2015", "Q3 2015"], LGD_ROWS, f"Total new dwelling {measure}"
        ),
        f"Private and speculative new dwelling {measure} by LGD Q2 2015 - Q3 2025": _wide(
            "Quarter Year",
            ["Q2 2015", "Q3 2015"],
            {"Belfast": [6, 20], "Newry, Mourne and Down": [4, None]},
            "Total private",
        ),
        f"Social housing new dwelling {measure} by LGD Q2 2015 - Q3 2025": _wide(
            "Quarter Year",
            ["Q2 2015", "Q3 2015"],
            {"Belfast": [4, 0], "Newry, Mourne and Down": [1, None]},
            "Total social",
        ),
        f"New dwelling {measure} by LGD Q1 2005 - Q1 2015": _wide("LGD", ["Q4 2014", "Q1 2015"], LEGACY_ROWS, "Total"),
        f"Private and speculative new dwelling {measure} by LGD Q1 2005 - Q1 2015": "unused\n",
        f"New dwelling {measure} by development type": _by_category(
            ["Private owner/ speculative development", "Social Housing Development", total_col],
            {"Q1 2015": [8, 2, 10], "Q2 2015": [10, 5, 15]},
        ),
        f"New dwelling {measure} by property type": _by_category(
            ["Apartments", "Houses", total_col], {"Q1 2015": [1, 9, 10], "Q2 2015": [5, 10, 15]}
        ),
    }


@pytest.fixture
def serve():
    """Patch the OpenDataNI downloader to serve a ``{resource name: csv text}`` mapping."""

    def _serve(resources_by_package, tmp_path):
        files = {}
        for package, resources in resources_by_package.items():
            records = []
            for i, (name, text) in enumerate(resources.items()):
                url = f"https://example.test/{package}/{i}.csv"
                path = tmp_path / f"{package}-{i}.csv"
                path.write_text(text, encoding="utf-8")
                files[url] = path
                records.append({"name": name, "url": url, "last_modified": "2025-11-26"})
            listing = tmp_path / f"{package}.json"
            listing.write_text(json.dumps({"success": True, "result": {"resources": records}}))
            files[f"{odni.CKAN_PACKAGE_SHOW}?id={package}"] = listing

        def fake(url, cache_ttl_hours=24, force_refresh=False):
            return files[url]

        return patch.object(odni, "download_file", fake)

    return _serve


@pytest.fixture
def both(serve, tmp_path):
    with serve(
        {nd._PACKAGES["starts"]: _resources("starts"), nd._PACKAGES["completions"]: _resources("completions")}, tmp_path
    ):
        yield


class TestByLgd:
    def test_all_districts_and_total(self, both):
        df = nd.get_starts_by_lgd()
        assert list(df.columns) == [
            "period",
            "year",
            "quarter",
            "lgd",
            "development_type",
            "starts",
            "is_total",
            "lgd_code",
        ]
        assert df["period"].tolist() == ["2015Q2"] * 3 + ["2015Q3"] * 3
        assert df[["year", "quarter"]].drop_duplicates().values.tolist() == [[2015, "Q2"], [2015, "Q3"]]
        total = df[df["is_total"]]
        assert total["lgd"].unique().tolist() == ["Northern Ireland"]
        assert total["lgd_code"].isna().all()
        assert df[~df["is_total"]]["lgd_code"].tolist() == ["N09000003", "N09000010"] * 2
        by_period = df.groupby("period")
        assert (
            by_period.apply(lambda g: g[g["is_total"]]["starts"].iloc[0] == g[~g["is_total"]]["starts"].sum())
        ).all()
        assert df["development_type"].unique().tolist() == ["All"]
        assert df.attrs["resource"]["name"] == "New dwelling starts by LGD"

    def test_blank_cell_is_na_not_zero_and_counts_are_integers(self, both):
        df = nd.get_starts_by_lgd()
        blank = df[(df["lgd"] == "Newry, Mourne and Down") & (df["period"] == "2015Q3")]
        assert blank["starts"].isna().all()
        assert str(df["starts"].dtype) == "Int64"

    @pytest.mark.parametrize(
        ("kind", "label", "belfast"),
        [("private_speculative", "Private owner/speculative", 6), ("social", "Social housing", 4)],
    )
    def test_development_types(self, both, kind, label, belfast):
        df = nd.get_completions_by_lgd(development_type=kind, period="2015Q2")
        assert df["development_type"].unique().tolist() == [label]
        assert "completions" in df.columns
        assert df[df["lgd"] == "Belfast"]["completions"].iloc[0] == belfast

    def test_period_filter_and_unpublished_period(self, both):
        assert nd.get_starts_by_lgd(period="2015Q3")["period"].unique().tolist() == ["2015Q3"]
        with pytest.raises(NISRADataNotFoundError, match=r"2020Q1.*\['2015Q2', '2015Q3'\]"):
            nd.get_starts_by_lgd(period="2020Q1")

    def test_unknown_development_type(self, both):
        with pytest.raises(ValueError, match="development_type"):
            nd.get_starts_by_lgd(development_type="other")

    def test_unrecognised_district_name_raises(self, serve, tmp_path):
        resources = _resources()
        resources["New dwelling starts by LGD"] = _wide("Quarter Year", ["Q2 2015"], {"Atlantis": [1]}, "Total")
        with serve({nd._PACKAGES["starts"]: resources}, tmp_path), pytest.raises(UnknownLGDError):
            nd.get_starts_by_lgd()

    def test_missing_total_row_raises(self, serve, tmp_path):
        resources = _resources()
        resources["New dwelling starts by LGD"] = "Quarter Year,Q2 2015\nBelfast,1\n"
        with serve({nd._PACKAGES["starts"]: resources}, tmp_path), pytest.raises(NISRAValidationError, match="Total"):
            nd.get_starts_by_lgd()

    def test_bad_quarter_label_raises(self, serve, tmp_path):
        resources = _resources()
        resources["New dwelling starts by LGD"] = "Quarter Year,2015 Q2\nBelfast,1\nTotal,1\n"
        with serve({nd._PACKAGES["starts"]: resources}, tmp_path), pytest.raises(NISRAValidationError, match="quarter"):
            nd.get_starts_by_lgd()

    def test_resource_drift_is_an_error_listing_names(self, serve, tmp_path):
        resources = _resources()
        resources["Another new dwelling starts by LGD"] = resources["New dwelling starts by LGD"]
        with (
            serve({nd._PACKAGES["starts"]: resources}, tmp_path),
            pytest.raises(NISRAValidationError, match="Another new"),
        ):
            nd.get_starts_by_lgd()


class TestLegacyDistricts:
    def test_legacy_frame_keeps_published_names(self, both):
        df = nd.get_completions_by_legacy_district()
        assert list(df.columns) == ["period", "year", "quarter", "district", "completions", "is_total"]
        assert df["period"].unique().tolist() == ["2014Q4", "2015Q1"]
        assert sorted(df[~df["is_total"]]["district"].unique()) == ["Antrim", "Down"]
        assert df[df["is_total"]]["district"].unique().tolist() == ["Northern Ireland"]
        assert df[df["is_total"]]["completions"].tolist() == [4, 6]

    def test_period_filter(self, both):
        assert len(nd.get_starts_by_legacy_district(period="2015Q1")) == 3
        with pytest.raises(NISRADataNotFoundError, match="2015Q2"):
            nd.get_starts_by_legacy_district(period="2015Q2")


class TestCategorySplits:
    def test_development_type(self, both):
        df = nd.get_starts_by_development_type()
        assert list(df.columns) == ["period", "year", "quarter", "development_type", "starts", "is_total"]
        assert df["development_type"].unique().tolist() == ["Private owner/speculative", "Social housing", "Total"]
        parts = df[~df["is_total"]].groupby("period")["starts"].sum()
        assert parts.tolist() == df[df["is_total"]]["starts"].tolist() == [10, 15]

    def test_property_type_with_period(self, both):
        df = nd.get_completions_by_property_type(period="2015Q2")
        assert df["property_type"].tolist() == ["Apartments", "Houses", "Total"]
        assert df["completions"].tolist() == [5, 10, 15]

    def test_unrecognised_column_raises(self, serve, tmp_path):
        resources = _resources()
        resources["New dwelling starts by property type"] = _by_category(["Bungalows", "Total"], {"Q1 2015": [1, 1]})
        with (
            serve({nd._PACKAGES["starts"]: resources}, tmp_path),
            pytest.raises(NISRAValidationError, match="Bungalows"),
        ):
            nd.get_starts_by_property_type()

    def test_unpublished_period_raises(self, both):
        with pytest.raises(NISRADataNotFoundError, match="2030Q1"):
            nd.get_starts_by_development_type(period="2030Q1")


class TestOpenDataNIHelpers:
    def test_unreadable_listing(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("<html>")
        with (
            patch.object(odni, "download_file", return_value=bad),
            pytest.raises(NISRADataNotFoundError, match="unreadable"),
        ):
            odni.list_resources("pkg")

    def test_failed_listing(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps({"success": False, "error": {"message": "Not found"}}))
        with (
            patch.object(odni, "download_file", return_value=bad),
            pytest.raises(NISRADataNotFoundError, match="Not found"),
        ):
            odni.list_resources("pkg")

    def test_clean_numbers(self):
        cleaned = odni.clean_numbers(pd.Series(["3,397", "", "-", "..", " 12 ", "0"]), "x")
        assert cleaned.isna().tolist() == [False, True, True, True, False, False]
        assert cleaned.dropna().tolist() == [3397.0, 12.0, 0.0]
        with pytest.raises(NISRAValidationError, match="unparseable"):
            odni.clean_numbers(pd.Series(["abc"]), "x")

    def test_require_period_none_keeps_everything(self):
        df = pd.DataFrame({"period": ["2025Q1"]})
        assert odni.require_period(df, None, "x") is df


@pytest.mark.integration
class TestLiveSmoke:
    def test_files_reconcile(self):
        for measure, lgd_fn, dev_fn, prop_fn, legacy_fn in (
            (
                "starts",
                nd.get_starts_by_lgd,
                nd.get_starts_by_development_type,
                nd.get_starts_by_property_type,
                nd.get_starts_by_legacy_district,
            ),
            (
                "completions",
                nd.get_completions_by_lgd,
                nd.get_completions_by_development_type,
                nd.get_completions_by_property_type,
                nd.get_completions_by_legacy_district,
            ),
        ):
            lgd = lgd_fn()
            total = lgd[lgd["is_total"]].set_index("period")[measure]
            assert (lgd[~lgd["is_total"]].groupby("period")[measure].sum() == total).all()
            assert lgd["lgd_code"][~lgd["is_total"]].notna().all()
            for kind in ("private_speculative", "social"):
                part = lgd_fn(kind)
                assert (
                    part[~part["is_total"]].groupby("period")[measure].sum()
                    == part[part["is_total"]].set_index("period")[measure]
                ).all()
            dev = dev_fn()
            dev_total = dev[dev["is_total"]].set_index("period")[measure]
            assert (dev[~dev["is_total"]].groupby("period")[measure].sum() == dev_total).all()
            assert (dev_total.reindex(total.index) == total).all()
            prop = prop_fn()
            assert (
                prop[~prop["is_total"]].groupby("period")[measure].sum()
                == prop[prop["is_total"]].set_index("period")[measure]
            ).all()
            legacy = legacy_fn()
            legacy_total = legacy[legacy["is_total"]].set_index("period")[measure]
            assert (legacy[~legacy["is_total"]].groupby("period")[measure].sum() == legacy_total).all()
            assert (dev_total.reindex(legacy_total.index) == legacy_total).all()
            assert not set(legacy["period"]) & set(lgd["period"])
        with pytest.raises(NISRADataNotFoundError):
            nd.get_starts_by_lgd(period="1999Q1")
