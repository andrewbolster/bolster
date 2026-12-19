"""Tests for the ONS UK House Price Index workbook (country and region series, NI districts).

Offline tests build the workbook in code; the live smoke test (marked ``integration``) reconciles the real
workbook with the NI House Price Index module.
"""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import uk_house_price_index as hpi
from bolster.data_sources._ons_datasets import ONSDataNotFoundError
from bolster.data_sources.ons_cpi import ONSDataError
from bolster.utils.excel import ExcelFile

AREA_HEADERS = ["Time period", "United Kingdom", "Northern Ireland [note 3] ", "East ", "London"]
MONTHS = ["Jan 2026", "Feb 2026 [r]", "Mar 2026 [p]"]

TITLES = {
    "index": "UK House Price Index - Indices, countries and regions [note 1] [note 2]",
    "average_price_gbp": "UK House Price Index - Average price (£s), countries and regions [note 1]",
    "annual_change_pct": "UK House Price Index - Annual percentage change, countries and regions [note 1]",
    "monthly_change_sa_pct": (
        "UK House Price Index - Monthly percentage change, seasonally adjusted, countries and regions [note 2]"
    ),
}
LA_TITLE = "Northern Ireland LA values - Quarter 3 2026 [note 1] [note 2]"


def _write(path: Path, sheets: dict[str, list[list]]):
    with pd.ExcelWriter(path) as writer:
        for name, rows in sheets.items():
            width = max(len(r) for r in rows)
            pd.DataFrame([r + [None] * (width - len(r)) for r in rows]).to_excel(
                writer, sheet_name=name, header=False, index=False
            )


def _area_sheet(measure, months=MONTHS, header=None, base=100.0):
    rows = [[TITLES[measure]], ["This worksheet contains one table."], header or AREA_HEADERS]
    for i, month in enumerate(months):
        ni = "[x]" if measure == "monthly_change_sa_pct" else base + 20
        rows.append([month, base + i, ni, base + 5 + i, base + 10])
    return rows


def _la_sheet(title=LA_TITLE, header=None):
    header = header or ["AreaCode", "RegionName", "Average Price (£)", "Annual percentage change"]
    return [
        [title],
        ["This worksheet contains one table."],
        header,
        ["N09000003", "Belfast", 191127, 7.5],
        ["N09000001", "Antrim and Newtownabbey", 210688, "[x]"],
    ]


def _book(path: Path, **overrides):
    sheets = {"Cover sheet": [["UK House Price Index: monthly price statistics"]]}
    for i, measure in enumerate(TITLES, start=1):
        months = ["Dec 2025", *MONTHS] if measure == "monthly_change_sa_pct" else MONTHS
        sheets[str(i)] = overrides.get(measure) or _area_sheet(measure, months)
    sheets["11"] = overrides.get("la") or _la_sheet()
    _write(path, sheets)
    return path


def _open(book):
    return patch.object(hpi, "open_latest_workbook", return_value=(ExcelFile(book), "https://ons.example/hpi.xlsx"))


class TestParseMonth:
    def test_statuses(self):
        assert hpi._parse_month("Jan 2011") == (pd.Timestamp("2011-01-01"), "published")
        assert hpi._parse_month("Oct 2026 [p]") == (pd.Timestamp("2026-10-01"), "provisional")
        assert hpi._parse_month("May 2026 [r]") == (pd.Timestamp("2026-05-01"), "revised")

    def test_not_a_month(self):
        assert hpi._parse_month("Source: HMLR") is None
        assert hpi._parse_month(None) is None
        assert hpi._parse_month("Foo 2026") is None

    def test_unknown_flag_raises(self):
        with pytest.raises(ONSDataError, match="status flag"):
            hpi._parse_month("Jan 2026 [q]")


class TestGetHousePriceIndex:
    def test_tidy_merge_of_four_tables(self, tmp_path):
        with _open(_book(tmp_path / "b.xlsx")):
            df = hpi.get_house_price_index()
        assert list(df.columns) == [
            "date",
            "period",
            "area_code",
            "area",
            "area_type",
            "status",
            "quarterly_source",
            *hpi.MEASURE_COLUMNS,
        ]
        assert df.attrs["source_url"] == "https://ons.example/hpi.xlsx"
        assert df["area_code"].nunique() == 4
        assert df["period"].min() == "2025-12"  # the seasonally adjusted table starts a month earlier
        december = df[df["period"] == "2025-12"]
        assert december["index"].isna().all()
        assert december["monthly_change_sa_pct"].notna().any()
        assert december["status"].unique().tolist() == ["published"]
        statuses = df[df["area_code"] == "K02000001"].set_index("period")["status"].to_dict()
        assert statuses == {
            "2025-12": "published",
            "2026-01": "published",
            "2026-02": "revised",
            "2026-03": "provisional",
        }
        east = df[df["area_code"] == "E12000006"]
        assert east["area"].unique().tolist() == ["East of England"]
        assert east["area_type"].unique().tolist() == ["english_region"]

    def test_northern_ireland_is_flagged_quarterly_and_has_no_sa_change(self, tmp_path):
        with _open(_book(tmp_path / "b.xlsx")):
            df = hpi.get_house_price_index()
        ni = df[df["area_code"] == hpi.NI_CODE]
        assert ni["quarterly_source"].all()
        assert not df[df["area_code"] != hpi.NI_CODE]["quarterly_source"].any()
        assert ni["monthly_change_sa_pct"].isna().all()
        assert ni["average_price_gbp"].dropna().tolist() == [120.0] * 3

    def test_filters(self, tmp_path):
        with _open(_book(tmp_path / "b.xlsx")):
            one = hpi.get_house_price_index(period="2026-02", area_type="country", force_refresh=True)
            assert one["area_code"].tolist() == [hpi.NI_CODE]
            with pytest.raises(ONSDataNotFoundError, match="2026-03"):
                hpi.get_house_price_index(period="1999-01")
            with pytest.raises(ONSDataNotFoundError, match="available:.*english_region"):
                hpi.get_house_price_index(area_type="ward")

    def test_unknown_area_header_raises(self, tmp_path):
        sheet = _area_sheet("index", header=[*AREA_HEADERS[:4], "Atlantis"])
        with _open(_book(tmp_path / "b.xlsx", index=sheet)), pytest.raises(ONSDataError, match="Atlantis"):
            hpi.get_house_price_index()

    def test_no_month_rows_raises(self, tmp_path):
        sheet = _area_sheet("index", months=["Source: HMLR"])
        with _open(_book(tmp_path / "b.xlsx", index=sheet)), pytest.raises(ONSDataError, match="No month rows"):
            hpi.get_house_price_index()

    def test_missing_header_and_table_raise(self, tmp_path):
        sheet = _area_sheet("index", header=["Month", "United Kingdom"])
        with _open(_book(tmp_path / "b.xlsx", index=sheet)), pytest.raises(ONSDataError, match="Time period"):
            hpi.get_house_price_index()
        sheet = [["A different table"], ["x"], AREA_HEADERS]
        with (
            _open(_book(tmp_path / "c.xlsx", annual_change_pct=sheet)),
            pytest.raises(ONSDataNotFoundError, match="annual percentage change"),
        ):
            hpi.get_house_price_index()


class TestNIDistrictPrices:
    def test_latest_quarter(self, tmp_path):
        with _open(_book(tmp_path / "b.xlsx")):
            df = hpi.get_ni_district_prices(force_refresh=True)
        assert list(df.columns) == ["period", "lgd_code", "lgd", "average_price_gbp", "annual_change_pct"]
        assert df["period"].unique().tolist() == ["2026Q3"]
        assert df["lgd_code"].tolist() == ["N09000001", "N09000003"]
        assert df["average_price_gbp"].tolist() == [210688.0, 191127.0]
        assert df["annual_change_pct"].isna().tolist() == [True, False]  # [x] is NaN
        assert df.attrs["source_url"] == "https://ons.example/hpi.xlsx"

    def test_title_without_a_quarter_raises(self, tmp_path):
        with (
            _open(_book(tmp_path / "b.xlsx", la=_la_sheet(title="Northern Ireland LA values [note 1]"))),
            pytest.raises(ONSDataError, match="No quarter"),
        ):
            hpi.get_ni_district_prices()

    def test_missing_columns_raise(self, tmp_path):
        with (
            _open(_book(tmp_path / "b.xlsx", la=_la_sheet(header=["AreaCode", "RegionName"]))),
            pytest.raises(ONSDataError, match="lacks columns"),
        ):
            hpi.get_ni_district_prices()

    def test_missing_sheet_raises(self, tmp_path):
        with (
            _open(_book(tmp_path / "b.xlsx", la=[["Wales LA values - Quarter 3 2026"], ["x"], ["AreaCode"]])),
            pytest.raises(ONSDataNotFoundError, match="northern ireland la values"),
        ):
            hpi.get_ni_district_prices()


@pytest.mark.integration
class TestLiveSmoke:
    """The NI series in the UK HPI is the LPS series wrapped by ni_house_price_index: reconcile them."""

    def test_ni_matches_the_lps_house_price_index(self):
        from bolster.data_sources import ni_house_price_index as nihpi

        df = hpi.get_house_price_index()
        ni = df[df["area_code"] == hpi.NI_CODE].dropna(subset=["average_price_gbp"]).copy()
        ni["quarter"] = ni["date"].dt.year.astype(str) + "Q" + ni["date"].dt.quarter.astype(str)
        assert (ni.groupby("quarter")["average_price_gbp"].nunique() == 1).all()  # copied forward within a quarter
        quarterly = ni.groupby("quarter")[["index", "average_price_gbp", "annual_change_pct"]].first()

        lps = nihpi.get_hpi_trends().assign(quarter=lambda t: t["Period"].astype(str)).set_index("quarter")
        both = quarterly.join(lps, how="inner")
        assert len(both) >= 40
        assert (both["average_price_gbp"] - both["NI House Standardised Price"]).abs().max() < 1.0
        assert (both["index"] - both["NI House Price Index"]).abs().max() < 0.06
        assert (both["annual_change_pct"] - both["Annual Change"] * 100).abs().max() < 0.06

        districts = hpi.get_ni_district_prices()
        assert len(districts) == 11
        latest = nihpi.get_hpi_by_lgd_long()
        latest = latest[(latest["period"] == districts["period"].iloc[0]) & (latest["measure"] == "Price")]
        joined = districts.merge(latest, on="lgd_code")
        assert len(joined) == 11
        assert (joined["average_price_gbp"] - joined["value"]).abs().max() < 1.0
