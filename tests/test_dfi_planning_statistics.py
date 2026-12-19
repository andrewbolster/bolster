"""Tests for the DfI planning statistics application-level dataset (OpenDataNI CKAN resources).

Offline tests serve CSV bytes built in code (old and new column layouts, two text encodings and two
date formats) through patched ``list_resources`` / ``download_file``; one live smoke test checks the
real files against the NISRA PxStat totals.
"""

import math
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.dfi import planning_statistics as ps
from bolster.data_sources.nisra import _opendatani as odni
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.geography import UnknownLGDError

NEW_HEADER = (
    "ID,DateReceived,ReceivedQ,DateValid,Authority,LPA19CD,LPA19NM,Constituency,AppType,Classification,"
    "StatsCategory,Urban_Rural,HousingType,RenewableType,Proposal,SiteAddress,Easting,Northing,Status@31Mar,"
    "Decision_Withdrawal,DecisionIssuedDate,DecidedQ,DateWithdrawn,WithdrawnQ,processingtime_wks,Live@31Mar,"
    "timeinsystem"
)
OLD_HEADER = (
    "Id,DateReceived,ReceivedQ,DateValid,Authority,Constituency,AppType,AppCategory,StatsCategory,Urban_Rural,"
    "HousingType,RenewableType,Proposal,Location,Easting,Northing,Status@31Mar,Decision_Withdrawal,"
    "DecisionIssuedDate,DecidedQ,DateWithdrawn,WithdrawnQ,processingtime_wks,Live@31Mar,timeinsystem"
)


def _new(app_id, authority, cls, category, housing, recv, decided, decision, withdrawn, live, weeks=""):
    """One row of the 2019/20-onward layout; ``recv``/``decided``/``withdrawn`` are quarter labels or ''."""
    return (
        f'{app_id},01-Apr-2025,{recv},01-Apr-2025,"{authority}",N1,"X LPA",FOYLE,Full,{cls},{category},'
        f'Urban,{housing}, ,"Plan, with comma","Café Road","1,000","2,000",Approved,{decision},'
        f"{'01-Jun-2025' if decided else ''},{decided},{'02-Jun-2025' if withdrawn else ''},{withdrawn},"
        f'"{weeks}",{1 if live else ""}, '
    )


def _old(app_id, authority, cls, category, housing, recv, decided, decision, withdrawn, live):
    """One row of the 2016/17-2018/19 layout (slash dates, no LPA columns)."""
    return (
        f"`{app_id},19/09/2016,{recv},19/09/2016,{authority},FOYLE,Full,{cls},{category},Urban,{housing}, ,"
        f'Plan,"Loc","1,000","2,000",Approved,{decision},{"24/02/2017" if decided else ""},{decided},'
        f"{'25/02/2017' if withdrawn else ''},{withdrawn},22,{1 if live else ''}, "
    )


NEW_ROWS = [
    # received and approved in-year
    _new(
        "A/1",
        "Belfast",
        "Local",
        "Residential",
        "New single urban dwellings",
        "Q1",
        "Q2",
        "Approved",
        "",
        False,
        "1,710.6",
    ),
    # received earlier (no ReceivedQ), refused this year
    _new("A/2", "Belfast", "Major", "Commercial", "", "", "Q3", "Refused", "", False, "12"),
    # received and withdrawn
    _new(
        "A/3",
        "Newry, Mourne and Down",
        "Local",
        "Residential",
        "Urban extensions and alterations",
        "Q4",
        "",
        "Withdrawn",
        "Q4",
        False,
    ),
    # received and still live
    _new("A/4", "Derry and Strabane", "Local", "Industrial", "", "Q2", "", "", "", True),
    # departmental
    _new("A/5", "Strategic Planning Division", "Regional", "Other", "", "Q1", "Q4", "Approved", "", False),
]
OLD_ROWS = [
    _old(
        "L/1",
        "Mid Ulster",
        "Local",
        "Residential",
        "New single rural dwellings (countryside)",
        "Q1",
        "Q4",
        "Approved",
        "",
        False,
    ),
    _old("L/2", "Mid Ulster", "Local", "Civic", "", "Q2", "", "", "", True),
]

RESOURCES = [
    {
        "name": "Northern Ireland Planning Statistics 2025/26 annual dataset",
        "url": "u/2025",
        "last_modified": "2026-09-11",
    },
    {"name": "Northern Ireland planning statistics 2016/17 annual dataset", "url": "u/2016", "last_modified": None},
    {"name": "Description of variables", "url": "u/vars", "last_modified": None},
]


def _csv(header, rows, encoding="cp1252"):
    return ("\n".join([header, *rows]) + "\n").encode(encoding)


@pytest.fixture
def serve(tmp_path):
    """Patch the module's CKAN listing and downloader; ``files`` maps url to bytes (override per test)."""
    files = {"u/2025": _csv(NEW_HEADER, NEW_ROWS), "u/2016": _csv(OLD_HEADER, OLD_ROWS)}

    def fake_download(url, cache_ttl_hours=24, force_refresh=False):
        path = tmp_path / url.replace("/", "_")
        path.write_bytes(files[url])
        return path

    with (
        patch.object(ps, "list_resources", return_value=RESOURCES),
        patch.object(ps, "download_file", side_effect=fake_download),
    ):
        yield files


class TestYears:
    def test_lists_dataset_resources_only(self, serve):
        assert ps.list_financial_years() == ["2016/17", "2025/26"]

    def test_unpublished_year_lists_published(self, serve):
        with pytest.raises(NISRADataNotFoundError, match=r"2030/31.*\['2016/17', '2025/26'\]"):
            ps.get_applications("2030/31")

    def test_year_label_may_use_hyphen(self, serve):
        df = ps.get_applications("2025-26")
        assert set(df["financial_year"]) == {"2025/26"}
        assert df["year_start"].unique().tolist() == [2025]
        assert df["year_ending"].unique().tolist() == [2026]


class TestApplications:
    def test_layouts_and_encodings_are_unified(self, serve):
        df = ps.get_applications()
        assert df["financial_year"].tolist() == ["2016/17"] * 2 + ["2025/26"] * 5
        assert {"application_id", "authority", "classification", "stats_category", "housing_type"} <= set(df.columns)
        assert "proposal" not in df.columns
        old = df[df["financial_year"] == "2016/17"].iloc[0]
        assert old["application_id"] == "`L/1"
        assert old["classification"] == "Local"
        assert old["date_decided"] == pd.Timestamp("2017-02-24")
        new = df[df["application_id"] == "A/1"].iloc[0]
        assert new["date_received"] == pd.Timestamp("2025-04-01")
        assert new["processing_time_weeks"] == pytest.approx(1710.6)
        assert math.isnan(df[df["application_id"] == "A/4"].iloc[0]["processing_time_weeks"])
        assert df[df["application_id"] == "A/4"].iloc[0]["live_at_31_mar"]
        assert df.attrs["resources"]["2025/26"]["last_modified"] == "2026-09-11"

    def test_utf8_file_is_read(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER, NEW_ROWS, encoding="utf-8")
        assert len(ps.get_applications("2025/26")) == 5

    def test_missing_column_raises(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER.replace("StatsCategory,", ""), [])
        with pytest.raises(NISRAValidationError, match="missing columns.*stats_category"):
            ps.get_applications("2025/26")

    def test_unknown_decision_raises(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER, [NEW_ROWS[0].replace(",Approved,01-Jun", ",Granted,01-Jun")])
        with pytest.raises(NISRAValidationError, match="unrecognised decisions.*Granted"):
            ps.get_applications("2025/26")

    def test_decided_without_decision_raises(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER, [_new("A/9", "Belfast", "Local", "Other", "", "Q1", "Q2", "", "", False)])
        with pytest.raises(NISRAValidationError, match="no approve/refuse decision"):
            ps.get_applications("2025/26")

    def test_bad_date_and_bad_weeks_raise(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER, [NEW_ROWS[0].replace("01-Apr-2025,Q1", "31-Feb-2025,Q1")])
        with pytest.raises(NISRAValidationError, match="unparseable dates"):
            ps.get_applications("2025/26")
        serve["u/2025"] = _csv(NEW_HEADER, [NEW_ROWS[0].replace("1,710.6", "n/a")])
        with pytest.raises(NISRAValidationError, match="unparseable processing times"):
            ps.get_applications("2025/26")


class TestActivity:
    def test_counts_follow_the_quarter_fields(self, serve):
        a = ps.get_activity_by_council("2025/26")
        belfast = a[a["lgd"] == "Belfast"].iloc[0]
        # A/1 received+approved, A/2 decided (refused) but received earlier
        assert (belfast["applications_received"], belfast["applications_decided"]) == (1, 2)
        assert (belfast["applications_approved"], belfast["applications_refused"]) == (1, 1)
        assert belfast["approval_rate_pct"] == pytest.approx(50.0)
        newry = a[a["lgd"] == "Newry, Mourne and Down"].iloc[0]
        assert (newry["applications_received"], newry["applications_decided"], newry["applications_withdrawn"]) == (
            1,
            0,
            1,
        )
        assert math.isnan(newry["approval_rate_pct"])
        derry = a[a["lgd"] == "Derry City and Strabane"].iloc[0]
        assert derry["applications_live_at_31_mar"] == 1
        assert derry["lgd_code"] == "N09000005"

    def test_department_and_total_rows(self, serve):
        a = ps.get_activity_by_council("2025/26")
        dept = a[a["lgd"] == ps.DEPARTMENT].iloc[0]
        assert pd.isna(dept["lgd_code"]) and not dept["is_total"]
        total = a[a["is_total"]].iloc[0]
        assert total["lgd"] == "Northern Ireland"
        parts = a[~a["is_total"]]
        for column in ps._COUNTS:
            assert total[column] == parts[column].sum()
        assert a["is_total"].tolist()[-1]

    def test_by_category_keeps_total_per_category(self, serve):
        a = ps.get_activity_by_council("2025/26", by="stats_category")
        res = a[(a["stats_category"] == "Residential") & a["is_total"]].iloc[0]
        assert (res["applications_received"], res["applications_decided"]) == (2, 1)
        assert set(a.columns) >= {"stats_category", "approval_rate_pct"}

    def test_by_housing_type_labels_non_housing(self, serve):
        a = ps.get_activity_by_council("2025/26", by="housing_type")
        assert ps._NOT_APPLICABLE in set(a["housing_type"])
        b = ps.get_activity_by_council("2025/26", by="classification")
        assert {"Local", "Major", "Regional"} <= set(b["classification"])

    def test_by_application_type_and_blank_label(self, serve):
        rows = ps.activity_from_applications(ps.get_applications("2025/26"), "application_type")
        assert set(rows["application_type"]) == {"Full"}
        apps = ps.get_applications("2025/26")
        apps["classification"] = ""
        out = ps.activity_from_applications(apps, "classification")
        assert set(out["classification"]) == {"Not stated"}

    def test_all_years_and_year_order(self, serve):
        a = ps.get_activity_by_council()
        assert a["financial_year"].tolist()[0] == "2016/17"
        mid = a[(a["financial_year"] == "2016/17") & (a["lgd"] == "Mid Ulster")].iloc[0]
        assert (mid["applications_received"], mid["applications_decided"], mid["applications_live_at_31_mar"]) == (
            2,
            1,
            1,
        )

    def test_invalid_by_raises(self, serve):
        with pytest.raises(ValueError, match="by must be"):
            ps.get_activity_by_council(by="proposal")
        with pytest.raises(ValueError, match="by must be"):
            ps.activity_from_applications(ps.get_applications("2025/26"), "proposal")

    def test_unknown_authority_raises(self, serve):
        serve["u/2025"] = _csv(NEW_HEADER, [_new("A/9", "Atlantis", "Local", "Other", "", "Q1", "", "", "", True)])
        with pytest.raises(UnknownLGDError):
            ps.get_activity_by_council("2025/26")


class TestOpenDataNIHelpers:
    def test_read_csv_text_encodings(self, tmp_path):
        path = tmp_path / "x.csv"
        path.write_bytes("A  b,C\n£1,2\n".encode("cp1252"))
        with pytest.raises(UnicodeDecodeError):
            odni.read_csv_text(path)
        df = odni.read_csv_text(path, ("utf-8-sig", "cp1252"))
        assert df.columns.tolist() == ["A b", "C"]
        assert df.iloc[0, 0] == "£1"
        with pytest.raises(ValueError, match="no encodings"):
            odni.read_csv_text(path, ())

    def test_download_resource_and_read_resource_csv(self, tmp_path):
        records = [{"name": "Data 2024", "url": "u/data", "last_modified": "d"}]
        path = tmp_path / "data.csv"
        path.write_bytes("a,b\n1,£\n".encode("cp1252"))
        with (
            patch.object(odni, "list_resources", return_value=records),
            patch.object(odni, "download_file", return_value=path),
        ):
            got, resource = odni.download_resource("pkg", ["data"])
            df = odni.read_resource_csv("pkg", ["data"], encodings=("utf-8-sig", "cp1252"))
        assert got == path and resource["url"] == "u/data"
        assert df.iloc[0, 1] == "£"
        assert df.attrs["resource"]["name"] == "Data 2024"


@pytest.mark.integration
class TestLiveSmoke:
    def test_matches_pxstat_totals(self):
        from bolster.data_sources.nisra import planning_statistics as px

        years = ps.list_financial_years()
        assert years[0] == "2016/17" and years[-1] >= "2025/26"
        ours = ps.get_activity_by_council("2024/25")
        theirs = px.parse_planning_by_lgd()
        theirs = theirs[theirs["financial_year"] == "2024/25"].set_index("council")
        total = ours[ours["is_total"]].iloc[0]
        assert total["applications_received"] == 9716
        assert total["applications_decided"] == 9284
        assert round(total["approval_rate_pct"], 1) == 94.5
        districts = ours[ours["lgd_code"].notna()].set_index("lgd")
        for column in ("applications_received", "applications_decided", "applications_approved"):
            assert (districts[column] == theirs.loc[districts.index, column]).all()
        assert (ours[~ours["is_total"]]["applications_received"].sum()) == theirs.loc[
            "Northern Ireland", "applications_received"
        ]
