"""Tests for the Invest NI financial offers data (ODS total tables and XLSX detail on OpenDataNI).

Offline tests write an ODS and an XLSX in code, in the layout of the real files, and serve them
through a patched ``download_resource``; one live smoke test reconciles the real files.
"""

from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import invest_ni as ini
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.geography import UnknownLGDError

MEASURES = list(ini._MEASURES)
YEARS = ["2021-22", "2022-23"]


def _table(first, rows, years=YEARS, measures=MEASURES, trailer=True):
    """A label x year x measure table like the real sheets (a 'Total' column block follows the years)."""
    width = 1 + 4 * (len(years) + 1)
    head = [first, *[v for y in [*years, "Total"] for v in (y, None, None, None)]]
    names = [None, *measures * (len(years) + 1)]
    body = [list(r) + [None] * (width - len(r)) for r in rows]
    cells = [["INVEST NI ACTIVITY"] + [None] * (width - 1), [None] * width, head, names, *body]
    if trailer:
        cells += [[None] * width, ["Notes"] + [None] * (width - 1)]
    return cells


def _row(label, *years):
    """Label then 4 measures per year; ``None`` for a year leaves its cells empty (published blank)."""
    cells = [label]
    for year in years:
        cells += list(year) if year is not None else [None] * 4
    return cells


# offers, assistance GBP million, investment GBP million, jobs
BELFAST = [(10, 1.5, 6.0, 20), (4, 0.5, 2.0, 5)]
NEWRY = [(3, 0.25, 1.0, 2), None]
GEOGRAPHY = _table(
    "DCA / Ownership",
    [
        _row("Belfast", *BELFAST),
        _row("External", (2, 1.0, 4.0, 15), (1, 0.25, 1.0, 5)),
        _row("Local", (8, 0.5, 2.0, 5), (3, 0.25, 1.0, 0)),
        _row("Derry City and Strabane", (5, 0.5, 2.5, 4), (6, 1.5, 3.5, 9)),
        _row("Newry, Mourne and Down", *NEWRY),
        _row("Total by Area", (18, 2.25, 9.5, 26), (10, 2.0, 5.5, 14)),
        _row("Remote / Not Yet Determined", (1, 0.125, 0.5, 8), None),
        _row("Local"),
        _row("EDO / UNI (Excl Local Councils)", (4, 0.5, 0.75, 1), (2, 0.25, 0.25, 0)),
    ],
)
SECTOR = _table(
    "Sector",
    [
        _row("MANUFACTURING", (12, 1.5, 6.0, 20), (6, 1.0, 3.0, 9)),
        _row("Total Sector", (12, 1.5, 6.0, 20), (6, 1.0, 3.0, 9)),
        _row("EDO/UNI/Not Determined", (5, 0.625, 1.25, 9), (2, 0.25, 0.25, 0)),
    ],
)

DETAIL_COLUMNS = [
    "Business Name",
    "Financial Year Offer Made",
    "Total Assistance Offered by Invest NI (£)",
    "Total Investment (Includes Invest NI Assistance) £",
    "Type of Support",
    "Offer Date",
    "Jobs to be Created",
    "Ownership (when the offer was made)",
    "Business Size",
    "Council in which business was located when offer was made",
    "SIC Sector",
    "Client Address Line 1",
]


def _detail(rows):
    return pd.DataFrame(rows, columns=DETAIL_COLUMNS)


DETAIL_ROWS = [
    [
        "A Ltd",
        "2021-22",
        100000,
        400000,
        "Access to Finance",
        "2021-05-01",
        3,
        "Local",
        "SME",
        "Belfast",
        "MANUFACTURING",
        "1 St",
    ],
    [
        "B Ltd",
        "2021-22",
        50000,
        "****",
        "Covid",
        "2021-06-01",
        0,
        "External",
        "Non SME",
        "Belfast",
        "MANUFACTURING",
        None,
    ],
    [
        "C Ltd",
        "2022-23",
        25000,
        90000,
        "Covid",
        "2022-07-01",
        2,
        "Local",
        "SME",
        "Derry City and Strabane",
        "CONSTRUCTION",
        None,
    ],
    ["D Ltd", "2022-23", 5000, 6000, "Covid", "2022-08-01", 1, "Local", "UNI", "Remote Working", "UNI", None],
    [
        "E Ltd",
        "2022-23",
        7000,
        8000,
        "Access to Finance",
        "2022-09-01",
        0,
        "Local",
        "SME",
        "Not Yet Determined",
        "CONSTRUCTION",
        None,
    ],
]

RESOURCES = {
    "total tables": {"name": "Invest NI Total Tables", "url": "u/ods", "last_modified": "2026-06-30"},
    "financial offers": {"name": "Invest NI Financial Offers (Detail)", "url": "u/xlsx", "last_modified": "2026-12-07"},
}


@pytest.fixture
def serve(tmp_path):
    """Write the ODS and XLSX and patch ``download_resource``; ``state`` holds the sheets so tests can alter them."""
    state = {"sheets": {"Geography": GEOGRAPHY, "Sector": SECTOR}, "detail": _detail(DETAIL_ROWS)}

    def fake(package_id, include, exclude=(), force_refresh=False):
        key = include[0]
        path = tmp_path / ("totals.ods" if key == "total tables" else "detail.xlsx")
        if key == "total tables":
            with pd.ExcelWriter(path, engine="odf") as writer:
                for name, cells in state["sheets"].items():
                    pd.DataFrame(cells).to_excel(writer, sheet_name=name, header=False, index=False)
        else:
            state["detail"].to_excel(path, index=False)
        return path, RESOURCES[key]

    with patch.object(ini, "download_resource", side_effect=fake):
        yield state


class TestOffersByLgd:
    def test_tidy_frame(self, serve):
        df = ini.get_offers_by_lgd()
        assert df.attrs["resource"]["last_modified"] == "2026-06-30"
        belfast = df[(df["lgd"] == "Belfast") & (df["ownership"] == "All")].set_index("financial_year")
        assert belfast.loc["2021/22", ["offers", "assistance_offered_gbp", "investment_promoted_gbp"]].tolist() == [
            10.0,
            1_500_000.0,
            6_000_000.0,
        ]
        assert belfast.loc["2021/22", "jobs_to_be_created"] == 20
        assert belfast.loc["2022/23", "year_start"] == 2022 and belfast.loc["2022/23", "year_ending"] == 2023
        assert belfast["lgd_code"].unique().tolist() == ["N09000003"]

    def test_non_district_rows_are_labelled(self, serve):
        df = ini.get_offers_by_lgd()
        areas = df.drop_duplicates("lgd").set_index("lgd")
        assert areas.loc["Total by Area", "area_type"] == "total_of_areas"
        assert bool(areas.loc["Total by Area", "is_total"])
        assert areas.loc["Remote / Not Yet Determined", "area_type"] == "remote_not_determined"
        assert areas.loc["EDO / UNI (Excl Local Councils)", "area_type"] == "edo_uni"
        assert areas.loc[areas["area_type"] != "district", "lgd_code"].isna().all()
        assert areas.loc["Derry City and Strabane", "area_type"] == "district"
        assert not areas.loc["Belfast", "is_total"]

    def test_empty_cells_have_no_row_and_districts_sum_to_total(self, serve):
        df = ini.get_offers_by_lgd()
        newry = df[(df["lgd"] == "Newry, Mourne and Down") & (df["ownership"] == "All")]
        assert newry["financial_year"].tolist() == ["2021/22"]
        remote_local = df[(df["lgd"] == "Remote / Not Yet Determined") & (df["ownership"] == "Local")]
        assert remote_local.empty
        a = df[df["ownership"] == "All"]
        year = a[a["financial_year"] == "2021/22"]
        assert year[year["area_type"] == "district"]["offers"].sum() == year[year["is_total"]]["offers"].iloc[0]

    def test_ownership_split(self, serve):
        df = ini.get_offers_by_lgd("2021/22")
        belfast = df[df["lgd"] == "Belfast"].set_index("ownership")["offers"]
        assert belfast["External"] + belfast["Local"] == belfast["All"]

    def test_unpublished_year_lists_published(self, serve):
        with pytest.raises(NISRADataNotFoundError, match=r"2019/20.*\['2021/22', '2022/23'\]"):
            ini.get_offers_by_lgd("2019-20")
        assert set(ini.get_offers_by_lgd("2022-23")["financial_year"]) == {"2022/23"}

    def test_layout_errors(self, serve):
        serve["sheets"]["Geography"] = [["nothing here"], [None]]
        with pytest.raises(NISRAValidationError, match="no table starting"):
            ini.get_offers_by_lgd()
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [], years=["Total"])
        with pytest.raises(NISRAValidationError, match="no financial years"):
            ini.get_offers_by_lgd()
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [], measures=["a", "b", "c", "d"])
        with pytest.raises(NISRAValidationError, match="unexpected measures"):
            ini.get_offers_by_lgd()
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [[None, 1, 1, 1, 1]])
        with pytest.raises(NISRAValidationError, match="no label"):
            ini.get_offers_by_lgd()
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [_row("Belfast", (1, "n/a-text", 1, 1))])
        with pytest.raises(NISRAValidationError, match="unparseable"):
            ini.get_offers_by_lgd()

    def test_table_may_end_the_sheet(self, serve):
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [_row("Belfast", *BELFAST)], trailer=False)
        assert ini.get_offers_by_lgd()["offers"].tolist() == [10.0, 4.0]

    def test_unknown_district_raises(self, serve):
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [_row("Atlantis", (1, 1, 1, 1))])
        with pytest.raises(UnknownLGDError):
            ini.get_offers_by_lgd()

    def test_suppressed_cell_is_nan(self, serve):
        serve["sheets"]["Geography"] = _table("DCA / Ownership", [_row("Belfast", (3, 1.0, "****", 2))])
        df = ini.get_offers_by_lgd()
        assert df["investment_promoted_gbp"].isna().all()
        assert df["offers"].tolist() == [3.0]


class TestOffersBySector:
    def test_sector_table(self, serve):
        df = ini.get_offers_by_sector("2021/22")
        assert df["sector"].tolist() == ["EDO/UNI/Not Determined", "MANUFACTURING", "Total Sector"]
        total = df[df["is_total"]].iloc[0]
        assert total["assistance_offered_gbp"] == 1_500_000 and total["year_ending"] == 2022
        assert "ownership" not in df.columns
        with pytest.raises(NISRADataNotFoundError):
            ini.get_offers_by_sector("2030/31")


class TestPublishedOffers:
    def test_offer_rows(self, serve):
        df = ini.get_published_offers()
        assert len(df) == 5 and "business_name" not in df.columns and "client_address" not in df.columns
        assert df.attrs["resource"]["last_modified"] == "2026-12-07"
        suppressed = df[df["investment_promoted_gbp"].isna()]
        assert suppressed["assistance_offered_gbp"].tolist() == [50000.0]
        remote = df[df["area_type"] == "remote_not_determined"]
        assert remote["lgd"].tolist() == ["Remote Working", "Not Yet Determined"]
        assert remote["lgd_code"].isna().all()
        belfast = df[df["lgd"] == "Belfast"]
        assert belfast["lgd_code"].unique().tolist() == ["N09000003"] and belfast["offer_date"].is_monotonic_increasing
        assert ini.get_published_offers("2022/23")["year_start"].unique().tolist() == [2022]

    def test_missing_column_and_bad_number(self, serve):
        serve["detail"] = _detail(DETAIL_ROWS).drop(columns="SIC Sector")
        with pytest.raises(NISRAValidationError, match="missing columns"):
            ini.get_published_offers()
        serve["detail"] = _detail(DETAIL_ROWS).astype({"Jobs to be Created": object})
        serve["detail"].loc[0, "Jobs to be Created"] = "three"
        with pytest.raises(NISRAValidationError, match="unparseable"):
            ini.get_published_offers()

    def test_unpublished_year(self, serve):
        with pytest.raises(NISRADataNotFoundError, match="published"):
            ini.get_published_offers("2030/31")


class TestPublishedOffersByLgd:
    def test_sums_and_suppression_count(self, serve):
        df = ini.get_published_offers_by_lgd()
        belfast = df[(df["lgd"] == "Belfast") & (df["financial_year"] == "2021/22")].iloc[0]
        assert belfast["offers"] == 2
        assert belfast["assistance_offered_gbp"] == 150_000
        assert belfast["investment_promoted_gbp"] == 400_000
        assert belfast["offers_investment_suppressed"] == 1
        assert belfast["jobs_to_be_created"] == 3
        assert df["offers"].sum() == 5

    @pytest.mark.parametrize("group", ["type_of_support", "sector", "ownership", "business_size"])
    def test_group_by(self, serve, group):
        df = ini.get_published_offers_by_lgd(group_by=group, financial_year="2021/22")
        assert group in df.columns and df["offers"].sum() == 2
        assert df.attrs["resource"]["name"].startswith("Invest NI Financial Offers")

    def test_invalid_group(self, serve):
        with pytest.raises(ValueError, match="group_by must be"):
            ini.get_published_offers_by_lgd(group_by="business_name")


@pytest.mark.integration
class TestLiveSmoke:
    def test_total_tables_reconcile_with_detail(self):
        totals = ini.get_offers_by_lgd()
        assert totals["financial_year"].min() == "2021/22" and totals["financial_year"].max() >= "2025/26"
        everyone = totals[totals["ownership"] == "All"]
        for _year, rows in everyone.groupby("financial_year"):
            summed = rows[rows["area_type"] == "district"][["offers", "assistance_offered_gbp"]].sum()
            published = rows[rows["is_total"]].iloc[0]
            assert summed["offers"] == published["offers"]
            assert summed["assistance_offered_gbp"] == pytest.approx(published["assistance_offered_gbp"], abs=1)
        detail = ini.get_published_offers_by_lgd()
        by_year = detail.groupby("financial_year")["offers"].sum()
        # the detail excludes undisclosed offers, so it is below the published all-offers totals
        assert (by_year < everyone[everyone["is_total"]].set_index("financial_year")["offers"]).all()
        assert detail["lgd_code"].notna().any()
