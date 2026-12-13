"""Offline tests for the naming conventions in STYLE_GUIDE.md: ``lgd_code``, ``year_start`` and ``is_total``.

Each new column is checked against a fixture built from the structure the source publishes, and one test walks
every district-keyed frame changed here and asserts that it exposes a trailing ``lgd_code``.
"""

from __future__ import annotations

import math

import pandas as pd
import pytest

from bolster.data_sources.dfe import further_education_outcomes as feo
from bolster.data_sources.dfe import higher_education_enrolments as enrolments
from bolster.data_sources.nisra import business_register as br
from bolster.data_sources.nisra import homelessness as h
from bolster.data_sources.nisra import housing_bulletin as hb
from bolster.data_sources.nisra import housing_statistics as hs
from bolster.data_sources.nisra import life_expectancy as le
from bolster.data_sources.nisra import school_leavers
from bolster.utils.embedded_downloads import EmbeddedTable
from bolster.utils.fallback import FallbackWarning, ResolvedUrl
from bolster.utils.geography import LGDS, UnknownLGDError, lgd_code, with_lgd_code
from tests.frames import ragged_frame
from tests.test_nisra_homelessness_individuals import (
    ACCEPTED_LGD,
    PLACEMENTS_LGD,
    PRESENT_LGD,
    make_workbook,
)
from tests.test_nisra_homelessness_integrity import _acceptances_sheet, _presentations_sheet
from tests.test_nisra_housing_bulletin_demand_tables import URL, WAITING_LIST_INDIVIDUALS_LGD, _write_workbook
from tests.test_nisra_housing_statistics import _rows
from tests.test_nisra_life_expectancy import _build, _cube
from tests.test_tidy_total_level_columns import _px

CODES = {d.name: d.code for d in LGDS}


# --- the helper and the aliases -------------------------------------------------------------------------------


class TestWithLgdCode:
    def test_districts_get_their_code_and_the_total_is_nan(self):
        df = with_lgd_code(pd.DataFrame({"lgd": ["Belfast", "Northern Ireland", "Mid & East Antrim", "Belfast"]}))
        assert list(df.columns) == ["lgd", "lgd_code"]
        assert df["lgd_code"].iloc[[0, 2, 3]].tolist() == ["N09000003", "N09000008", "N09000003"]
        assert math.isnan(df["lgd_code"].iloc[1])
        assert df["lgd_code"].dtype == pd.Series(["a"]).dtype

    def test_other_column_and_custom_non_districts(self):
        df = with_lgd_code(pd.DataFrame({"area": ["Mid Ulster", "Don't know"]}), "area", non_districts=["Don't know"])
        assert df["lgd_code"].iloc[0] == "N09000009"
        assert pd.isna(df["lgd_code"].iloc[1])

    def test_an_unlisted_non_district_raises_rather_than_losing_its_code(self):
        with pytest.raises(UnknownLGDError):
            with_lgd_code(pd.DataFrame({"lgd": ["Belfast", "Northern Ireland"]}), non_districts=())

    def test_existing_columns_and_index_are_untouched(self):
        df = pd.DataFrame({"x": [1, 2], "lgd": ["Belfast", "Northern Ireland"]}, index=[7, 9])
        before = df.copy()
        result = with_lgd_code(df)
        assert result.index.tolist() == [7, 9]
        pd.testing.assert_frame_equal(result[["x", "lgd"]], before)

    @pytest.mark.parametrize(
        ("spelling", "code"),
        [
            ("Armagh, Banbridge and Craigavon", "N09000002"),
            ("Armagh City, Banbridge & Craigavon", "N09000002"),
            ("North Down and Ards", "N09000011"),
            ("Belfast City", "N09000003"),
        ],
    )
    def test_spellings_the_published_frames_use_already_resolve(self, spelling, code):
        assert lgd_code(spelling) == code


# --- housing statistics and the housing bulletin ----------------------------------------------------------------


def _bulletin_sheets():
    return {
        "Contents": [["Northern Ireland Housing Bulletin July - September 2026"]],
        "T1_3": [
            ["1.3 Dwelling stock"],
            [],
            ["Local government district", "Total", "Occupied", "Owner", "Private", "Social", "Rent free"],
            ["Belfast", 1, 2, 3, 4, 5, 6],
            ["Northern Ireland", 7, 8, 9, 10, 11, 12],
        ],
        "T2_2": [
            ["2.2 Waiting list by district"],
            [],
            ["Local government district", "Total", "Stress", "FDA"],
            ["Antrim & Newtownabbey", 1, 2, 3],
            ["Northern Ireland", 4, 5, 6],
        ],
        "T2_3": [
            ["2.3 Allocations by district"],
            [],
            ["Local government district", "a", "b", "c", "d"],
            ["Belfast", 1, 2, 3, 4],
            ["Total allocations", 5, 6, 7, 8],
        ],
        "T2_2a": WAITING_LIST_INDIVIDUALS_LGD,
        "T3_2": [
            ["3.2 New dwelling sales by district"],
            [],
            [],
            [],
            [None, "Jul-Sep 2026"],
            [],
            [],
            ["Belfast", 10, 200, 5, 150, 15, 180],
            ["Northern Ireland", 100, 210, 50, 160, 150, 190],
            ["Footnote"],
        ],
    }


@pytest.fixture
def bulletin(tmp_path, monkeypatch):
    path = _write_workbook(tmp_path / "bulletin.ods", _bulletin_sheets())
    monkeypatch.setattr(hb, "_download", lambda force_refresh=False, allow_fallback=False: hb._Source(path, None, URL))
    return path


def _bulletin_frames():
    return {
        "stock": hb.get_dwelling_stock_by_tenure(),
        "waiting_list": hb.get_waiting_list_by_district(),
        "allocations": hb.get_allocations_by_district(),
        "sales": hb.get_new_dwelling_sales_by_district(),
        "individuals": hb.get_waiting_list_individuals_by_district(),
    }


class TestHousing:
    def test_housing_statistics_stock_has_a_trailing_lgd_code(self):
        df = hs._parse_table(ragged_frame(_rows()), "1.2a Estimated stock of dwellings 2025")
        assert df.columns[-1] == "lgd_code"
        assert set(df["lgd_code"].dropna()) == {d.code for d in LGDS}
        assert df.loc[df["lgd"] == "Northern Ireland", "lgd_code"].isna().all()

    def test_every_bulletin_district_frame_has_codes_and_release_metadata(self, bulletin):
        for name, df in _bulletin_frames().items():
            assert df.columns[-1] == "lgd_code", name
            assert df.attrs["release"] == {
                "edition": "ni-housing-bulletin-jul-sep26-tables.ODS",
                "workbook_url": URL,
                "hub_url": hb._HUB_URL,
                "is_pinned_edition": False,
            }
            non_district = df[df["lgd"] == "Northern Ireland"]
            assert not non_district.empty
            assert non_district["lgd_code"].isna().all()
            districts = df[df["lgd"] != "Northern Ireland"]
            assert (districts["lgd_code"] == districts["lgd"].map(CODES)).all()
        sales = _bulletin_frames()["sales"]
        assert sales["lgd_code"].dropna().unique().tolist() == ["N09000003"]
        assert sales["lgd_code"].isna().sum() == 3

    def test_a_non_district_frame_still_gets_release_metadata(self, tmp_path, monkeypatch):
        sheets = {"Contents": [["Bulletin"]], "T2_1a": [["2.1a Waiting lists (individuals)"]]}
        path = _write_workbook(tmp_path / "other.ods", sheets)
        monkeypatch.setattr(
            hb, "_download", lambda force_refresh=False, allow_fallback=False: hb._Source(path, None, URL)
        )
        df = hb._finish(pd.DataFrame({"x": [1]}), hb._download())
        assert df.attrs["release"]["is_pinned_edition"] is False
        assert "lgd_code" not in df.columns

    def test_the_pinned_edition_is_flagged_in_the_release_and_marked(self):
        source = hb._Source("unused", "no newer edition", hb._FALLBACK_URL)
        df = hb._finish(pd.DataFrame({"x": [1]}), source)
        assert df.attrs["release"]["is_pinned_edition"] is True
        assert df.attrs["release"]["edition"] == hb._FALLBACK_URL.rsplit("/", 1)[-1]
        assert df.attrs["fallback"]["served"] == hb._PINNED_EDITION

    def test_a_table_with_no_district_rows_stays_empty_rather_than_failing(self):
        raw = ragged_frame([["2.2 title"], [], ["Local government district", "Total"], ["Footnote text"]])
        assert hb._parse_lgd_table(raw, header_row=2, columns={1: "total"}).empty


# --- homelessness --------------------------------------------------------------------------------------------


class TestHomelessness:
    def test_households_frames_have_a_trailing_lgd_code(self):
        presentations = h._parse_lgd_period_sheet(
            _presentations_sheet(), "presentations", "1_3", "presenting", with_rate=True
        )
        acceptances = h._parse_lgd_period_sheet(_acceptances_sheet(), "acceptances", "2_3", "accepted", with_rate=False)
        for df in (presentations, acceptances):
            assert df.columns[-1] == "lgd_code"
            assert df.loc[df["lgd"] == "Belfast", "lgd_code"].eq("N09000003").all()
            assert df.loc[df["lgd"] == "Northern Ireland", "lgd_code"].isna().all()

    def test_a_sheet_with_every_count_suppressed_stays_empty(self):
        sheet = _presentations_sheet()
        sheet.iloc[4:7, 1:] = "*"
        assert h._parse_lgd_period_sheet(sheet, "presentations", "1_3", "presenting", with_rate=True).empty

    def test_individuals_district_tables_keep_is_total_before_lgd_code(self, tmp_path):
        book = make_workbook(
            tmp_path / "i.xlsx",
            {"B": PRESENT_LGD, "2.2": ACCEPTED_LGD, "3.2": PLACEMENTS_LGD},
        )
        for table in ("presentations_by_district", "acceptances_by_district", "placements_by_district"):
            df = h.parse_individuals_table(book, table)
            assert list(df.columns[-2:]) == ["is_total", "lgd_code"], table
            assert df["lgd_code"].isna().tolist() == df["is_total"].tolist(), table

    def test_the_combined_frame_keeps_section_before_the_trailing_lgd_code(self, monkeypatch):
        release = h.Release("t", "https://example.org/p", "https://example.org/w.xlsx", "t", True)
        monkeypatch.setattr(
            h, "_resolve_release", lambda individuals, allow_fallback: (ResolvedUrl("u", None), release)
        )
        monkeypatch.setattr(h, "download_file", lambda *args, **kwargs: "unused")
        monkeypatch.setattr(
            h,
            "parse_presentations",
            lambda path: h._parse_lgd_period_sheet(
                _presentations_sheet(), "presentations", "1_3", "presenting", with_rate=True
            ),
        )
        monkeypatch.setattr(
            h,
            "parse_acceptances",
            lambda path: h._parse_lgd_period_sheet(_acceptances_sheet(), "acceptances", "2_3", "accepted", False),
        )
        df = h.get_latest_data("all")
        assert list(df.columns) == ["year", "period", "lgd", "count", "rate_per_1000", "section", "lgd_code"]
        assert df.attrs["release"]["title"] == "t"
        assert df.loc[df["lgd"] == "Belfast", "lgd_code"].eq("N09000003").all()


# --- other district frames -----------------------------------------------------------------------------------


def _business_register_sheet():
    return pd.DataFrame(
        [
            ["Table 3.1", None, None],
            ["Local Government District", 2023, 2024],
            ["Belfast", 10, 11],
            ["Northern Ireland", 100, 110],
        ]
    )


def test_business_register_lgd_frame_has_codes(monkeypatch):
    monkeypatch.setattr(br, "get_idbr_publication_url", lambda: ("https://example.org/x.xlsx", 2025))
    monkeypatch.setattr(br, "download_file", lambda *args, **kwargs: "unused")
    monkeypatch.setattr(br, "read_excel", lambda *args, **kwargs: _business_register_sheet())
    df = br.get_businesses_by_lgd()
    assert list(df.columns) == ["lgd", "year", "businesses", "lgd_code"]
    assert df.loc[df["lgd"] == "Belfast", "lgd_code"].eq("N09000003").all()
    assert df.loc[df["lgd"] == "Northern Ireland", "lgd_code"].isna().all()


def test_fe_leavers_working_by_lgd_has_codes_and_nan_for_dont_know(monkeypatch):
    data = pd.DataFrame({"a": ["Belfast City", "Mid Ulster", "Don't know"], "b": ["18", "8", "3"]})
    table = EmbeddedTable(label="fig", title="Employed leavers working in NI by LGD", data=data)
    url = "https://example.org/fe-outcomes-2024-25.pdf"
    monkeypatch.setattr(feo, "_load", lambda force_refresh: (url, {"fig": table}))
    df = feo.get_leavers_working_by_lgd()
    assert list(df.columns) == ["lgd", "pct", "academic_year", "lgd_code"]
    assert df["lgd_code"].iloc[:2].tolist() == ["N09000003", "N09000009"]
    assert pd.isna(df["lgd_code"].iloc[2])


# --- year columns --------------------------------------------------------------------------------------------


class TestYearStart:
    def test_school_leavers_year_start_is_year_ending_minus_one(self, monkeypatch):
        categories = [("SchoolLeavers", "total LEAVERS", 100), ("fivegcseatoc", "At least 5 GCSEs", 70)]
        monkeypatch.setattr(
            school_leavers,
            "read_dataset",
            lambda matrix, force_refresh=False: _px(
                "ATTAIN", "Attainment", categories, [("N92000002", "Northern Ireland")]
            ),
        )
        df = school_leavers.get_latest_school_leavers("attainment", "settlement")
        assert df.columns[-1] == "year_start"
        assert (df["year_start"] == df["year_ending"] - 1).all()
        assert (df["year_start"].astype(str) == df["academic_year"].str.slice(0, 4)).all()
        assert df["year_start"].dtype == df["year_ending"].dtype

    def test_he_enrolments_year_start_parses_the_academic_year_label(self, tmp_path):
        rows = [
            ["Table 1: Example", None, None],
            [None, None, None],
            [None, "Group A", None],
            [None, "Location", None],
            ["Mode and Year", "X", "Y"],
            ["Full-time", None, None],
            ["2015/16", 10, 20],
            ["2024/25", 11, 21],
            ["Source: Example", None, None],
        ]
        path = tmp_path / "t.xlsx"
        with pd.ExcelWriter(path) as writer:
            pd.DataFrame(rows).to_excel(writer, sheet_name="Sheet1", header=False, index=False)
        table = enrolments._parse_wide_table(path, "Sheet1")
        assert table.columns[-1] == "year_start"
        assert table.set_index("year")["year_start"].to_dict() == {"2015/16": 2015, "2024/25": 2024}
        assert table["year_start"].dtype.kind == "i"


# --- life expectancy -----------------------------------------------------------------------------------------


class TestLifeExpectancyIsTotal:
    def test_pxstat_geography_flags_the_northern_ireland_code(self, monkeypatch):
        cube = _cube("LGD2014", "Local Government District", "SEX", [("N09000003", "Belfast"), ("N92000002", "NI")])
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: cube)
        df = le.get_life_expectancy("birth", "lgd")
        assert df.columns[-1] == "is_total"
        assert df["is_total"].dtype == bool
        assert set(df.loc[df["is_total"], "geography"]) == {"NI"}
        assert set(df.loc[~df["is_total"], "geography"]) == {"Belfast"}

    def test_quintile_frame_flags_the_northern_ireland_code(self, monkeypatch):
        rows = [
            {"TLIST(A1)": "2022-24", "MDM_Quintile": q, "Deprivation quintile": f"Q{q}", "SEX": 1, "VALUE": 50.0}
            for q in (1, "N92000002")
        ]
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: pd.DataFrame(rows))
        df = le.get_dfle_by_deprivation_quintile()
        assert df.columns[-1] == "is_total"
        assert df.loc[df["is_total"], "deprivation_quintile_code"].tolist() == ["N92000002"]

    def test_workbook_frames(self, tmp_path):
        book = _build(tmp_path / "tables.xlsx")
        summary = le.parse_workbook_summary(book)
        assert summary.columns[-1] == "is_total"
        assert set(summary.loc[summary["is_total"], "group"]) == {"northern_ireland"}
        assert not summary.loc[summary["group"] == "inequality_gap", "is_total"].any()
        by_area = le.parse_workbook_by_geography(book, "lgd")
        assert by_area.columns[-1] == "is_total"
        assert set(by_area.loc[by_area["is_total"], "geography_code"]) == {"N92000002"}


# --- the convention ------------------------------------------------------------------------------------------


def _district_frames():
    frames = {f"bulletin.{name}": df for name, df in _bulletin_frames().items()}
    frames["housing_statistics"] = hs._parse_table(ragged_frame(_rows()), "1.2a Estimated stock of dwellings 2025")
    frames["homelessness.presentations"] = h._parse_lgd_period_sheet(
        _presentations_sheet(), "presentations", "1_3", "presenting", with_rate=True
    )
    frames["homelessness.acceptances"] = h._parse_lgd_period_sheet(
        _acceptances_sheet(), "acceptances", "2_3", "accepted", with_rate=False
    )
    return frames


def test_every_district_keyed_frame_exposes_lgd_code_as_its_last_column(bulletin):
    frames = _district_frames()
    assert len(frames) == 8
    for name, df in frames.items():
        assert "lgd" in df.columns, name
        assert df.columns[-1] == "lgd_code", name
        named = df.dropna(subset=["lgd_code"])
        assert (named["lgd_code"] == named["lgd"].map(CODES)).all(), name
        assert set(named["lgd_code"]) <= {d.code for d in LGDS}, name
        assert df.loc[df["lgd_code"].isna(), "lgd"].eq("Northern Ireland").all(), name


# --- the strict-fallback signal survives the lgd_code step ----------------------------------------------------


class TestFallbackSurvivesLgdCode:
    @pytest.mark.parametrize("section", ["presentations", "acceptances", "all"])
    def test_every_section_is_marked_and_keeps_its_codes(self, monkeypatch, section):
        pinned = ResolvedUrl("https://example.org/pinned.xlsx", "no newer release")
        monkeypatch.setattr(h, "_resolve_release", lambda individuals, allow_fallback: (pinned, None))
        monkeypatch.setattr(h, "download_file", lambda *args, **kwargs: "unused")
        monkeypatch.setattr(
            h,
            "parse_presentations",
            lambda path: h._parse_lgd_period_sheet(
                _presentations_sheet(), "presentations", "1_3", "presenting", with_rate=True
            ),
        )
        monkeypatch.setattr(
            h,
            "parse_acceptances",
            lambda path: h._parse_lgd_period_sheet(_acceptances_sheet(), "acceptances", "2_3", "accepted", False),
        )
        with pytest.warns(FallbackWarning):
            df = h.get_latest_data(section=section, allow_fallback=True)
        assert df["fallback_used"].all()
        assert set(df["served_period"]) == {h._PINNED_EDITION}
        assert df.attrs["fallback"]["served"] == h._PINNED_EDITION
        assert df.loc[df["lgd"] == "Belfast", "lgd_code"].eq("N09000003").all()

    def test_release_and_fallback_attrs_coexist_on_the_bulletin_frames(self):
        source = hb._Source("unused", "no newer edition", hb._FALLBACK_URL)
        with pytest.warns(FallbackWarning):
            df = hb._finish(with_lgd_code(pd.DataFrame({"lgd": ["Belfast"]})), source)
        assert set(df.attrs) == {"release", "fallback"}
        assert df["fallback_used"].all()
        assert df["served_period"].eq(hb._PINNED_EDITION).all()
