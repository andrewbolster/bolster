"""Tests for dfi.ev_attitudes.

Offline tests build a workbook in code shaped like the DfI tables (cover and contents sheets, then
worksheets stacking several titled sub-tables with differing column sets) and patch the download;
one light live smoke test reads the real workbook.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfi import ev_attitudes as ev
from bolster.data_sources.dfi.ev_attitudes import (
    EVAttitudesNotFoundError,
    EVAttitudesValidationError,
)

LIKELY_Q = (
    'Percentage of responses to the question "How likely are you to buy an electric vehicle as your next vehicle . . ."'
)
OWN_Q = 'Percentage of responses to the question "Do you currently or have you previously owned an electric vehicle?"'
TIMING_Q = (
    'Percentage of responses to the question "When do you think you would be likely to purchase an electric vehicle?"'
)
CAR_Q = 'Percentage of responses to the question "Do you currently own or have access to a car or van . . ."'
ENC_Q = 'Percentage of responses to the question "Please indicate which of the following options, if any, would encourage you to buy an electric vehicle"'
DIS_Q = 'Percentage of responses to the question "Please indicate which of the following options, if any, would discourage you from buying an electric vehicle"'
DIST_Q = 'Percentage of responses to the question "What do you think is the furthest you would ever have to travel to reach a public charge point?"'

LIKELY_COLS = ["Definitely (%)", "Strongly consider (%)", "Unlikely (%)", "Would not (%)"]
LIKELY_CONDENSED = ["Strongly consider / definitely (%)", "Unlikely (%)", "Would not (%)"]


def _stack(*tables, preamble=("Worksheet: x", "Source: The Continuous Household Survey")):
    """Rows for a sheet: preamble, then tables separated by one blank row.

    Each table is ``(title, header, data rows, optional note row)``.
    """
    rows = [[line] for line in preamble]
    for title, header, data, *note in tables:
        rows.append([title])
        if note:
            rows.append([note[0]])
        rows.append(header)
        rows.extend(data)
        rows.append([None])
    return rows


def likelihood_sheet():
    return _stack(
        (
            f"Table 2.1a: {LIKELY_Q} for All Respondents",
            ["Respondent Group", *LIKELY_COLS, "Total Respondents"],
            [["All respondents", 5.0, 15.0, 26.0, 54.0, 1678]],
        ),
        (
            f"Table 2.1b: {LIKELY_Q} by Age Category",
            ["Age Group", *LIKELY_CONDENSED, "Total Respondents", None],
            [["16 to 34", 21.0, 27.0, 52.0, 228, None], ["65 and over", 14.0, 22.0, 64.0, 538, None]],
        ),
        (
            f"Table 2.1e: {LIKELY_Q} by Local Goverment District",
            ["Local Government District", *LIKELY_CONDENSED, "Total Respondents"],
            [
                ["Antrim and Newtownabbey", 25.0, 28.0, 47.0, 127],
                ["North Down and Ards", 26.0, 27.0, 47.0, 126],
                ["Atlantis", 1.0, 2.0, 97.0, 10],
            ],
        ),
        (
            f"Table 2.1h: {LIKELY_Q} by Year",
            ["Year", *LIKELY_COLS, "Total Respondents"],
            [["2020/21*", 3.7, 30.7, 27.1, 38.5, 1854], ["2025/26", 5.0, 15.0, 26.0, 54.0, 1678]],
            "*A survey methodology change in response to COVID-19 means caution.",
        ),
    )


def sheets():
    return {
        "1.1": _stack(
            (
                f"Table 1.1a: {CAR_Q} for All Respondents",
                ["Respondent Group", "Yes (%)", "No (%)", "Total Respondents"],
                [["All respondents", 75.0, 25.0, 1994]],
            ),
            (
                f"Table 1.1c: {CAR_Q} by Sex",
                ["Sex", "Yes (%)", "No (%)", "Total Respondents"],
                [["Male", 80.0, 20.0, 872]],
            ),
        ),
        "1.2": _stack(
            (
                f"Table 1.2a: {OWN_Q} for All Respondents",
                ["Respondent Group", " Currently own (%)", "Never owned (%)", "Total Respondents"],
                [["All respondents", 6.8, 93.2, 1995]],
            ),
            (
                f"Table 1.2d: {OWN_Q} by Settlement Type",
                ["Settlement", " Currently own (%)", "Don't currently own (%)", "Total Respondents"],
                [["Rural", 7.8, 92.2, 799], ["Urban", 6.3, 93.7, 1192]],
            ),
        ),
        "2.1": likelihood_sheet(),
        "2.2": _stack(
            (
                f"Table 2.2a: {TIMING_Q} for All Respondents",
                ["Respondent Group", "within 2 years (%)", "over 10 years (%)", "Total Respondents"],
                [["All respondents", 27.8, 3.6, 332]],
            ),
            # header cell says "Sex" but the title decides the breakdown (as in the real workbook)
            (
                f"Table 2.2b: {TIMING_Q} by Age",
                ["Sex", "within 2 years (%)", "over 10 years (%)", "Total Respondents"],
                [["16 to 34", 22.4, "[Suppressed]", 51]],
            ),
        ),
        "3.1": _stack(
            (
                f"Table 3.1a: {ENC_Q} for All Respondents",
                ["Respondent Group", "Environmentally friendly (%)", "None (%)", "Total Respondents"],
                [["All Respondents", 28.6, 33.1, 1679]],
            ),
            (
                f"Table 3.1g: {ENC_Q} by Disability",
                ["Disability", "Environmentally friendly (%)", "None (%)", "Total Respondents"],
                [["No disability", 30.0, 25.0, 1100], ["Has disability", 25.0, 41.6, 528]],
            ),
        ),
        "3.2": _stack(
            (
                f"Table 3.2a: {DIS_Q} for All Respondents",
                ["Respondent Group", "Purchase price (%)", "None (%)", "Total Respondents"],
                [["All Respondents", 72.9, 5.8, 1681]],
            ),
            (
                f"Table 3.2f: {DIS_Q} by Deprivation Quintile",
                ["Deprivation Quintile", "Purchase price (%)", "None (%)", "Total Respondents"],
                [["1 - Most Deprived", 70.0, 7.0, 300]],
            ),
        ),
        "4.1": _stack(
            (
                f"Table 4.1a: {DIST_Q} for All Respondents",
                ["Respondent Group", "No more than 5 miles (%)", "More than 50 miles (%)", "Total Respondents"],
                [["All respondents", 58.6, 1.0, 1565]],
            ),
            (
                f"Table 4.1x: {DIST_Q} by Mystery Grouping",
                ["Mystery Grouping", "No more than 5 miles (%)", "More than 15 miles (%)", "Total Respondents"],
                [["Thing", 50.0, 50.0, 100]],
            ),
        ),
    }


def build_workbook(
    path, sheet_rows=None, edition="Attitudes towards electric vehicles in Northern Ireland 2025/26", cover=True
):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    if cover:
        ws = wb.create_sheet("Cover_sheet")
        for row in [["Department for Infrastructure"], [edition], ["Date Published: 10 December 2026"]]:
            ws.append(row)
    wb.create_sheet("Table_of_contents").append(["Worksheet number", "Worksheet title"])
    for name, rows in (sheet_rows or sheets()).items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


@pytest.fixture
def workbook(tmp_path):
    path = build_workbook(tmp_path / "ev.xlsx")
    with (
        patch.object(ev, "get_data_file_url", return_value="https://example.org/ev.xlsx"),
        patch.object(ev, "download_file", return_value=path),
    ):
        yield path


@pytest.fixture
def custom(tmp_path):
    """Patch the download with a workbook built from the given sheets/edition."""

    def make(sheet_rows=None, **kwargs):
        path = build_workbook(tmp_path / "custom.xlsx", sheet_rows, **kwargs)
        return (
            patch.object(ev, "get_data_file_url", return_value="u"),
            patch.object(ev, "download_file", return_value=path),
        )

    return make


GETTERS = [
    ("get_car_access", {"1.1a", "1.1c"}),
    ("get_ev_ownership", {"1.2a", "1.2d"}),
    ("get_purchase_likelihood", {"2.1a", "2.1b", "2.1e", "2.1h"}),
    ("get_purchase_timing", {"2.2a", "2.2b"}),
    ("get_encouragers", {"3.1a", "3.1g"}),
    ("get_discouragers", {"3.2a", "3.2f"}),
    ("get_charge_point_distance", {"4.1a", "4.1x"}),
]


class TestParsing:
    @pytest.mark.parametrize(("getter", "tables"), GETTERS)
    def test_every_question_is_found_by_title(self, workbook, getter, tables):
        df = getattr(ev, getter)()
        assert list(df.columns) == ev.COLUMNS
        assert set(df["table_id"]) == tables
        assert ev.validate_data(df)

    def test_differing_column_sets_and_bases(self, workbook):
        df = ev.get_purchase_likelihood()
        a = df[df["table_id"] == "2.1a"]
        b = df[df["table_id"] == "2.1b"]
        assert len(a) == 4 and len(b) == 6
        assert set(a["response"]) != set(b["response"])
        assert set(a["base"]) == {1678}
        assert b.loc[b["group"] == "16 to 34", "base"].eq(228).all()
        assert (a["breakdown"] == "all").all() and (b["breakdown"] == "age").all()
        assert (df["survey_year"][df["breakdown"] != "year"] == "2025/26").all()
        assert df["pct"].between(0, 100).all()

    def test_response_label_drops_percent_marker(self, workbook):
        df = ev.get_ev_ownership()
        assert "Currently own" in set(df["response"])
        assert not df["response"].str.contains(r"\(%\)").any()

    def test_year_table_with_note_row_and_methodology_caution(self, workbook):
        df = ev.get_purchase_likelihood()
        year = df[df["breakdown"] == "year"]
        assert set(year["survey_year"]) == {"2020/21", "2025/26"}
        assert (year["group"] == year["survey_year"]).all()
        assert year.loc[year["survey_year"] == "2020/21", "caution"].all()
        assert not year.loc[year["survey_year"] == "2025/26", "caution"].any()
        assert not df.loc[df["breakdown"] != "year", "caution"].any()

    def test_lgd_codes_with_source_spelling_and_unknown_district(self, workbook):
        df = ev.get_purchase_likelihood()
        lgd = df[df["breakdown"] == "lgd"].drop_duplicates("group").set_index("group")["lgd_code"]
        assert lgd["Antrim and Newtownabbey"] == "N09000001"
        assert lgd["North Down and Ards"] == "N09000011"
        assert pd.isna(lgd["Atlantis"])
        assert df.loc[df["breakdown"] != "lgd", "lgd_code"].isna().all()

    def test_suppressed_is_nan_never_zero(self, workbook):
        df = ev.get_purchase_timing()
        s = df[df["suppressed"]]
        assert len(s) == 1 and s["pct"].isna().all()
        assert s["response"].iloc[0] == "over 10 years"
        assert s["breakdown"].iloc[0] == "age"  # title says Age though the header cell says Sex
        assert df["pct"].eq(0).sum() == 0

    def test_group_labels_and_unknown_breakdown_slug(self, workbook):
        enc = ev.get_encouragers()
        assert set(enc.loc[enc["breakdown"] == "all", "group"]) == {"All respondents"}
        dist = ev.get_charge_point_distance()
        assert set(dist["breakdown"]) == {"all", "mystery_grouping"}

    def test_survey_year_filter_and_missing_year(self, workbook):
        df = ev.get_purchase_likelihood(survey_year="2020/21")
        assert set(df["survey_year"]) == {"2020/21"}
        with pytest.raises(EVAttitudesNotFoundError, match=r"2019/20.*available"):
            ev.get_car_access(survey_year="2019/20")


class TestFailures:
    def test_missing_question_raises(self, custom):
        only = {"1.1": sheets()["1.1"]}
        p1, p2 = custom(only)
        with p1, p2, pytest.raises(EVAttitudesNotFoundError, match="No table titled"):
            ev.get_encouragers()

    def test_missing_cover_sheet_raises(self, custom):
        p1, p2 = custom(cover=False)
        with p1, p2, pytest.raises(EVAttitudesNotFoundError, match="Cover_sheet"):
            ev.get_car_access()

    def test_cover_without_edition_title_raises(self, custom):
        p1, p2 = custom(edition="Something else entirely")
        with p1, p2, pytest.raises(EVAttitudesValidationError, match="Cover_sheet"):
            ev.get_car_access()

    def test_missing_base_header_raises(self, custom):
        rows = _stack(
            (f"Table 1.1a: {CAR_Q} for All Respondents", ["Respondent Group", "Yes (%)"], [["All respondents", 1.0]])
        )
        p1, p2 = custom({"1.1": rows})
        with p1, p2, pytest.raises(EVAttitudesValidationError, match="Total Respondents"):
            ev.get_car_access()

    def test_title_without_grouping_raises(self, custom):
        rows = _stack(
            (
                f"Table 1.1a: {CAR_Q}",
                ["Respondent Group", "Yes (%)", "Total Respondents"],
                [["All respondents", 1.0, 5]],
            )
        )
        p1, p2 = custom({"1.1": rows})
        with p1, p2, pytest.raises(EVAttitudesValidationError, match="grouping"):
            ev.get_car_access()

    def test_table_without_rows_raises(self, custom):
        rows = _stack(
            (f"Table 1.1a: {CAR_Q} for All Respondents", ["Respondent Group", "Yes (%)", "Total Respondents"], [])
        )
        p1, p2 = custom({"1.1": rows})
        with p1, p2, pytest.raises(EVAttitudesValidationError, match="no data rows"):
            ev.get_car_access()

    @pytest.mark.parametrize("cell", ["lots", True])
    def test_unrecognised_percentage_cell_raises(self, custom, cell):
        rows = _stack(
            (
                f"Table 1.1a: {CAR_Q} for All Respondents",
                ["Respondent Group", "Yes (%)", "Total Respondents"],
                [["All respondents", cell, 5]],
            )
        )
        p1, p2 = custom({"1.1": rows})
        with p1, p2, pytest.raises(EVAttitudesValidationError):
            ev.get_car_access()

    def test_table_running_into_next_title_stops(self, custom):
        rows = [
            [f"Table 1.1a: {CAR_Q} for All Respondents"],
            ["Respondent Group", "Yes (%)", "Total Respondents"],
            ["All respondents", 1.0, 5],
            [f"Table 1.1c: {CAR_Q} by Sex"],
            ["Sex", "Yes (%)", "Total Respondents"],
            ["Male", 2.0, 6],
        ]
        p1, p2 = custom({"1.1": rows})
        with p1, p2:
            df = ev.get_car_access()
        assert set(df["table_id"]) == {"1.1a", "1.1c"}


class TestDiscovery:
    def test_single_excel_tables_link(self):
        links = [{"url": "https://x/a-excel-tables.xlsx"}, {"url": "https://x/other.xlsx"}]
        with patch.object(ev, "scrape_file_links", return_value=links):
            assert ev.get_data_file_url() == "https://x/a-excel-tables.xlsx"

    def test_single_xlsx_without_tables_wording(self):
        with patch.object(ev, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}]):
            assert ev.get_data_file_url() == "https://x/a.xlsx"

    @pytest.mark.parametrize("links", [[], [{"url": "https://x/a.xlsx"}, {"url": "https://x/b.xlsx"}]])
    def test_zero_or_ambiguous_links_raise(self, links):
        with patch.object(ev, "scrape_file_links", return_value=links), pytest.raises(EVAttitudesNotFoundError):
            ev.get_data_file_url()

    def test_page_failure_raises_not_found(self):
        with (
            patch.object(ev, "scrape_file_links", side_effect=RuntimeError("down")),
            pytest.raises(EVAttitudesNotFoundError, match="down"),
        ):
            ev.get_data_file_url()

    def test_unreadable_workbook_raises_not_found(self, tmp_path):
        bad = tmp_path / "bad.xlsx"
        bad.write_text("not a workbook")
        with (
            patch.object(ev, "get_data_file_url", return_value="u"),
            patch.object(ev, "download_file", return_value=bad),
            pytest.raises(EVAttitudesNotFoundError, match="Could not open"),
        ):
            ev.get_car_access()

    def test_download_failure_is_passed_through(self):
        with (
            patch.object(ev, "get_data_file_url", return_value="u"),
            patch.object(ev, "download_file", side_effect=EVAttitudesNotFoundError("gone")),
            pytest.raises(EVAttitudesNotFoundError, match="gone"),
        ):
            ev.get_car_access()


class TestValidate:
    @pytest.fixture
    def frame(self, workbook):
        return ev.get_purchase_timing()

    def test_missing_columns(self, frame):
        with pytest.raises(EVAttitudesValidationError, match="Missing"):
            ev.validate_data(frame.drop(columns=["pct"]))

    def test_empty(self, frame):
        with pytest.raises(EVAttitudesValidationError, match="No data"):
            ev.validate_data(frame.iloc[0:0])

    def test_out_of_range(self, frame):
        frame.loc[0, "pct"] = 140.0
        with pytest.raises(EVAttitudesValidationError, match="outside"):
            ev.validate_data(frame)

    def test_bad_base(self, frame):
        frame["base"] = frame["base"].astype("Int64")
        frame.loc[0, "base"] = 0
        with pytest.raises(EVAttitudesValidationError, match="positive"):
            ev.validate_data(frame)

    def test_suppressed_must_be_nan(self, frame):
        frame.loc[frame["suppressed"], "pct"] = 3.0
        with pytest.raises(EVAttitudesValidationError, match="Suppressed"):
            ev.validate_data(frame)


class TestCli:
    @pytest.mark.parametrize(
        "dataset",
        [
            "car-access",
            "ev-ownership",
            "purchase-likelihood",
            "purchase-timing",
            "encouragers",
            "discouragers",
            "charge-point-distance",
        ],
    )
    def test_datasets_csv(self, workbook, dataset):
        result = CliRunner().invoke(cli, ["dfi", "ev-attitudes", "--format", "csv", "--table", dataset])
        assert result.exit_code == 0, result.output
        assert "table_id" in result.output

    def test_breakdown_json_and_save(self, workbook, tmp_path):
        result = CliRunner().invoke(
            cli, ["dfi", "ev-attitudes", "--format", "csv", "--breakdown", "lgd", "--format", "json"]
        )
        assert result.exit_code == 0 and "North Down and Ards" in result.output
        for name in ("out.csv", "out.json"):
            target = tmp_path / name
            result = CliRunner().invoke(cli, ["dfi", "ev-attitudes", "--format", "csv", "--export", str(target)])
            assert result.exit_code == 0 and target.exists()

    def test_error_aborts(self):
        with patch.object(ev, "get_purchase_likelihood", side_effect=EVAttitudesNotFoundError("down")):
            result = CliRunner().invoke(cli, ["dfi", "ev-attitudes", "--format", "csv"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_latest_release():
    df = ev.get_ev_ownership(force_refresh=True)
    assert ev.validate_data(df)
    assert {"all", "age", "sex", "lgd"} <= set(df["breakdown"])
