"""Tests for the YPBAS 2025 gambling and substance use readers (health_ni).

Offline tests build small workbooks in code with the layouts of the real workbooks (counts, percent/base, grouped,
trend and comparison blocks, stacked sub-tables, masked cells, an uncached formula); one light live smoke test per
workbook reads the real file.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.health_ni import _ypbas, ypbas_gambling, ypbas_substance_use
from bolster.data_sources.health_ni._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.excel import ExcelFile, read_excel

_COUNT_HEAD = [None, "Weighted count", "Unweighted  count", "Percentage", "Lower 95% C.I.", "Upper 95% C.I."]
_BASE_HEAD = [
    None,
    "Weighted count",
    "Unweighted  count",
    "Weighted Base",
    "Percentage",
    "Lower 95% C.I.",
    "Upper 95% C.I.",
]
_LOW = "Please note that the base number is low for this follow-up question and caution should be exercised."
_BACK = ["← Contents page"]


def _workbook(tmp_path, sheets, year=2025):
    book = openpyxl.Workbook()
    book.remove(book.active)
    contents = book.create_sheet("Contents")
    contents.append([f"Young Persons' Behaviour and Attitudes Survey {year}"])
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    path = tmp_path / "ypbas.xlsx"
    book.save(path)
    return ExcelFile(path)


def _raw(rows):
    width = max(len(r) for r in rows)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in rows])


COUNTS = [
    ["Table 2: Have you ever smoked tobacco?"],
    [],
    _COUNT_HEAD,
    ["Yes", 40.0, 41, 0.25, 20.0, 30.0],
    ["No", 120.0, 119, 0.75, 70.0, 80.0],
    ["Total", 160.0, 160, 1, None, None],
]

STACKED = [
    ["Table 3: Of those who smoke… How often?"],
    [_LOW],
    [None, "Weighted count", "Unweighted  count", "Percentage", "Lower 95% C.I.", "Upper 95% C.I."],
    ["Every day", 7.0, 7, 0.5, 40.0, 60.0],
    ["Sometimes", 7.0, 7, 0.5, 40.0, 60.0],
    ["Total", 14.0, 14, 1, None, None],
    [],
    ["Current smoker"],
    _BASE_HEAD,
    ["All", 21.0, 20, 140.0, 0.15, 10.0, 20.0],
    [],
    ["Boys", 9.0, 9, 70.0, 0.1286, 5.0, 20.0],
    ["Girls", 12.0, 11, 70.0, 0.1714, 8.0, 26.0],
    [],
    ["Year 8 & 9", "<5", "<5", 50.0, "*", "-", "-"],
    ["Most Deprived", 3.0, 3, 30.0, 0.1, 0.0, 22.0],
    ["Urban", 9.0, 9, 60.0, 0.15, 3.0, 27.0],
    ["Rural", 0, 0, 10.0, 0, None, None],
    ["*Current smoker includes everyone."],
    _BACK,
]

PERCENT_BASE = [
    ["Table 4: Gambled in the last 12 months? By deprivation quintile of the pupil"],
    [],
    [None, "%", "Weighted Base", "Lower 95% C.I.", "Upper 95% C.I."],
    ["Boys", 0.3, 100.0, 28.0, 33.0],
    ["Girls", 0.2, 90.0, 16.0, 21.0],
    ['* Note - a small number of respondents (1.8%) responded "don\'t know"; they have been excluded.'],
]

GROUPED = [
    ["Table 5: How often?"],
    ["Asked of those who had gambled"],
    [],
    [None, "Boys", None, None, "Girls", None, None],
    [None, "%", "Lower 95% C.I.", "Upper 95% C.I.", "%", "Lower 95% C.I.", "Upper 95% C.I."],
    ["Never", 0.8, 70.0, 90.0, 0.9, 80.0, 95.0],
    ["Often", 0.2, 10.0, 30.0, "*", None, None],
    ["Weighted Base", 40.0, None, None, 30.0, None, None],
    ["* A footnote closes the block."],
]

COMPARISON = [
    ["Table 6 comparison: Types 2022 & 2025"],
    [],
    [
        None,
        2022,
        "Lower 95% C.I.",
        "Upper 95% C.I.",
        2025,
        "Lower 95% C.I.",
        "Upper 95% C.I.",
        "Significant difference 2022 & 2025",
    ],
    ["Slots", 0.13, 12.0, 14.0, 0.09, 8.0, 10.0, "↓"],
    ["Weighted Base", 3000.0, None, None, 2800.0, None, None, None],
]

TREND = [
    ["Table 7: Smoking trends"],
    [],
    ["Ever smoked"],
    [None, 2019, 2022, 2025],
    ["All", 0.1, 0.08, 0.06],
    [],
    ["Boys", 0.11, None, 0.07],
    ["*Note- a footnote."],
    [],
    ["Indicator", "2022*", "2025*"],
    ["Lifetime use", 0.04, 0.0286],
]

AGES = [
    ["Table 8: What age were you when you first smoked?"],
    ["Please note that the base number is low for this follow-up question and caution should be exercised."],
    _COUNT_HEAD,
    ["Under 10", 15.0, 15, 0.1, 5.0, 15.0],
    [10, 5.0, 5, 0.03, 0.4, 5.8],
    ["Total", 20.0, 20, 1, None, None],
    ["* A small number of respondents indicated a very young age which may be an error."],
]

SHEETS = {
    "Table 2": COUNTS,
    "Table 3 a,b": STACKED,
    "Table 4": PERCENT_BASE,
    "Table 5": GROUPED,
    "Table 6 comparison": COMPARISON,
    "Table 7": TREND,
    "Table 8": AGES,
}


@pytest.fixture
def book(tmp_path):
    return _workbook(tmp_path, SHEETS)


def parse(rows, name="Table 2"):
    return _ypbas.parse_table_sheet(_raw(rows), name, 2025)


class TestParser:
    def test_counts_block_takes_total_as_base(self):
        df = parse(COUNTS)
        assert list(df["category"]) == ["Yes", "No"]
        yes = df.iloc[0]
        assert yes["percent"] == pytest.approx(25.0)
        assert (yes["ci_lower"], yes["ci_upper"]) == (20.0, 30.0)
        assert yes["weighted_base"] == 160.0
        assert yes["unweighted_base"] == 160
        assert yes["group_type"] == "all" and yes["group"] == "All pupils"
        assert yes["survey_year"] == 2025 and yes["table"] == "2"
        assert yes["sub_table"] == "Have you ever smoked tobacco?"

    def test_stacked_blocks_titles_groups_and_flags(self):
        df = parse(STACKED, "Table 3 a,b")
        assert list(df["sub_table"].unique()) == ["Of those who smoke… How often?", "Current smoker"]
        assert df["low_base_caution"].all()
        groups = df[df["sub_table"] == "Current smoker"].set_index("group")
        assert set(groups.index) == {"All pupils", "Boys", "Girls", "Year 8 & 9", "Most Deprived", "Urban", "Rural"}
        assert groups.loc["Boys", "group_type"] == "sex"
        assert groups.loc["Most Deprived", "group_type"] == "deprivation_quintile"
        assert groups.loc["Urban", "group_type"] == "urban_rural"
        assert groups.loc["Boys", "weighted_base"] == 70.0
        assert groups.loc["Boys", "category"] == "Current smoker"
        assert "Current smoker includes everyone" in groups["notes"].iloc[0]

    def test_masked_cells_are_nan_never_zero(self):
        df = parse(STACKED, "Table 3 a,b").set_index("group")
        masked = df.loc["Year 8 & 9"]
        assert masked["suppressed"]
        assert pd.isna(masked["percent"]) and pd.isna(masked["weighted_count"]) and pd.isna(masked["ci_lower"])
        assert masked["weighted_base"] == 50.0

    def test_published_zero_without_interval_is_kept_as_zero(self):
        rural = parse(STACKED, "Table 3 a,b").set_index("group").loc["Rural"]
        assert rural["percent"] == 0.0 and not rural["suppressed"] and pd.isna(rural["ci_lower"])

    def test_negative_published_limit_is_kept(self):
        rows = [COUNTS[0], [], _COUNT_HEAD, ["Yes", 4.0, 4, 0.01, -0.5, 2.0], ["Total", 4.0, 4, 1, None, None]]
        assert parse(rows)["ci_lower"].iloc[0] == -0.5

    def test_percent_base_layout_and_dont_know_note(self):
        df = parse(PERCENT_BASE, "Table 4")
        assert list(df["group"]) == ["Boys", "Girls"]
        assert list(df["group_type"]) == ["sex", "sex"]
        assert df["percent"].tolist() == pytest.approx([30.0, 20.0])
        assert df["weighted_base"].tolist() == [100.0, 90.0]
        assert df["unweighted_base"].isna().all()
        assert "excluded" in df["notes"].iloc[0]
        assert not df["low_base_caution"].any()

    def test_grouped_layout(self):
        df = parse(GROUPED, "Table 5")
        assert len(df) == 4
        never = df[df["category"] == "Never"].set_index("group")
        assert never.loc["Boys", "percent"] == pytest.approx(80.0)
        assert never.loc["Girls", "weighted_base"] == 30.0
        assert never.loc["Boys", "group_type"] == "sex"
        often_girls = df[(df["category"] == "Often") & (df["group"] == "Girls")].iloc[0]
        assert often_girls["suppressed"] and pd.isna(often_girls["percent"])
        assert df["sub_table"].iloc[0] == "Asked of those who had gambled"

    def test_grouped_layout_with_blank_row_and_no_footer(self):
        rows = [row for row in GROUPED if not (row and str(row[0]).startswith("*"))]
        rows.insert(-2, [])
        assert len(parse(rows, "Table 5")) == 4

    def test_comparison_layout(self):
        df = parse(COMPARISON, "Table 6 comparison")
        assert df["table"].unique().tolist() == ["6 comparison"]
        assert df["survey_year"].tolist() == [2022, 2025]
        assert df["weighted_base"].tolist() == [3000.0, 2800.0]
        assert df["published_change"].tolist() == ["↓", "↓"]
        assert df["ci_upper"].tolist() == [14.0, 10.0]

    def test_trend_layout_has_no_intervals(self):
        df = parse(TREND, "Table 7")
        ever = df[df["sub_table"] == "Ever smoked"]
        assert sorted(ever["survey_year"].unique()) == [2019, 2022, 2025]
        assert ever["ci_lower"].isna().all() and ever["weighted_base"].isna().all()
        boys = ever[ever["group"] == "Boys"]
        assert boys["survey_year"].tolist() == [2025, 2019] or sorted(boys["survey_year"]) == [2019, 2025]
        lifetime = df[df["category"] == "Lifetime use"]
        assert sorted(lifetime["survey_year"]) == [2022, 2025]
        assert lifetime.loc[lifetime["survey_year"] == 2025, "percent"].iloc[0] == pytest.approx(2.86)

    def test_numeric_age_labels_and_respondent_error_flag(self):
        df = parse(AGES, "Table 8")
        assert list(df["category"]) == ["Under 10", "10"]
        assert list(df["probable_respondent_error"]) == [True, False]
        assert df["low_base_caution"].all()

    def test_heading_over_repeated_stack_names_the_group(self):
        rows = [
            ["Table 9: How often?"],
            _COUNT_HEAD,
            ["Never", 5.0, 5, 0.5, 40.0, 60.0],
            ["Total", 10.0, 10, 1, None, None],
            ["Boys"],
            _COUNT_HEAD,
            ["Never", 3.0, 3, 0.6, 40.0, 70.0],
            ["Year 8", 2.0, 2, 0.4, 20.0, 60.0],
            ["Total", 5.0, 5, 1, None, None],
        ]
        df = parse(rows, "Table 9")
        assert list(df["group"]) == ["All pupils", "Boys", "Year 8"]
        assert list(df["group_type"]) == ["all", "sex", "year_group"]
        assert df["sub_table"].nunique() == 1

    def test_header_directly_after_data_and_stray_indicator_row(self):
        rows = [
            ["Table 9: How often?"],
            ["Indicator", "Notes", "More"],
            _COUNT_HEAD,
            ["Never", 5.0, 5, 0.5, 40.0, 60.0],
            ["Total", 10.0, 10, 1, None, None],
            _COUNT_HEAD,
            ["Always", 5.0, 5, 0.5, 40.0, 60.0],
            ["Total", 10.0, 10, 1, None, None],
        ]
        assert list(parse(rows, "Table 9")["category"]) == ["Never", "Always"]

    def test_uncached_formula_raises(self, tmp_path):
        sheets = {
            "Table 2": [COUNTS[0], [], _COUNT_HEAD, ["Yes", 40.0, 41, 0.25, "=1+1", "=2+2"], ["Total", 40.0, 41, 1]]
        }
        book = _workbook(tmp_path, sheets)
        sheet = read_excel(book, sheet_name="Table 2", header=None)
        with pytest.raises(NISRAValidationError, match="no cached confidence limit"):
            _ypbas.parse_table_sheet(sheet, "Table 2", 2025)

    def test_row_without_label_raises(self):
        rows = [COUNTS[0], [], _COUNT_HEAD, [None, 1.0, 1, 0.5, 1.0, 2.0], ["Total", 1.0, 1, 1]]
        with pytest.raises(NISRAValidationError, match="no label"):
            parse(rows)

    def test_unreadable_cell_raises(self):
        rows = [COUNTS[0], [], _COUNT_HEAD, ["Yes", "abc", 1, 0.5, 1.0, 2.0], ["Total", 1.0, 1, 1]]
        with pytest.raises(NISRAValidationError, match="Unreadable"):
            parse(rows)

    def test_title_and_name_checks(self):
        with pytest.raises(NISRAValidationError, match="titled"):
            parse([["Table 3: Something"], *COUNTS[1:]], "Table 2")
        with pytest.raises(NISRAValidationError, match="not a table sheet"):
            parse([["Contents"]], "Table 2")
        with pytest.raises(NISRAValidationError, match="not a table sheet"):
            _ypbas.parse_table_sheet(_raw([["Table 2: x"]]), "Metadata", 2025)
        with pytest.raises(NISRAValidationError, match="no estimate block"):
            parse([["Table 2: Nothing here"], ["just a note"]])

    def test_helpers(self):
        assert _ypbas.classify_group("All") == "all"
        assert _ypbas.classify_group("Female") == "sex"
        assert _ypbas.classify_group("Year 10") == "year_group"
        assert _ypbas.classify_group("Quintile 2") == "deprivation_quintile"
        assert _ypbas.classify_group("Other") == "other"
        assert _ypbas._wave_year("2019*") == 2019 and _ypbas._wave_year(2022.0) == 2022
        assert _ypbas._wave_year("2.5") is None and _ypbas._wave_year(5) is None


class TestWorkbook:
    def test_table_sheets_and_list(self, book):
        assert _ypbas.table_sheets(book)["3"] == "Table 3 a,b"
        assert "6 comparison" in _ypbas.table_sheets(book)
        listing = _ypbas.list_tables(book)
        assert set(listing.columns) == {"table", "sheet", "title"}
        assert listing.set_index("table").loc["2", "title"] == "Have you ever smoked tobacco?"

    def test_year_checks(self, book, tmp_path):
        assert _ypbas.workbook_survey_year(book) == 2025
        assert _ypbas.check_year(book, None) == 2025
        with pytest.raises(NISRADataNotFoundError, match="not published"):
            _ypbas.check_year(book, 2022)
        no_year = _workbook(tmp_path, {}, year="x")
        with pytest.raises(NISRAValidationError, match="survey year"):
            _ypbas.workbook_survey_year(no_year)
        bare = tmp_path / "bare.xlsx"
        wb = openpyxl.Workbook()
        wb.active.title = "Other"
        wb.save(bare)
        with pytest.raises(NISRAValidationError, match="Contents"):
            _ypbas.workbook_survey_year(ExcelFile(bare))

    def test_read_table_checks_title_and_presence(self, book):
        assert len(_ypbas.read_table(book, "2", "smoked tobacco", 2025)) == 2
        with pytest.raises(NISRAValidationError, match="expected it to mention"):
            _ypbas.read_table(book, "2", "alcohol", 2025)
        with pytest.raises(NISRADataNotFoundError, match="not in the workbook"):
            _ypbas.read_table(book, "99", "x", 2025)

    def test_read_tables_registry_errors_and_empty(self, book):
        with patch.object(_ypbas, "open_workbook", return_value=book):
            df = _ypbas.read_tables("page", {"2": "smoked", "4": "gambled"}, {"9": "no label"})
            assert sorted(df["table"].unique()) == ["2", "4"]
            assert _ypbas.read_tables("page", {"2": "smoked"}, {}, tables=[]).empty
            with pytest.raises(NISRADataNotFoundError, match="not read"):
                _ypbas.read_tables("page", {"2": "smoked"}, {"9": "no label"}, tables=["9"])
            with pytest.raises(NISRADataNotFoundError, match="Unknown table"):
                _ypbas.read_tables("page", {"2": "smoked"}, {}, tables=["7"])
            with pytest.raises(NISRADataNotFoundError, match="not published"):
                _ypbas.read_tables("page", {"2": "smoked"}, {}, survey_year=2019)


class TestDiscovery:
    def test_single_workbook_link(self):
        links = [{"url": "https://example.org/a.xlsx", "text": "t"}, {"url": "https://example.org/a.xlsx", "text": "t"}]
        with patch.object(_ypbas, "scrape_file_links", return_value=links):
            assert _ypbas.find_workbook_url("page") == "https://example.org/a.xlsx"

    def test_zero_or_many_links_raise(self):
        with (
            patch.object(_ypbas, "scrape_file_links", return_value=[]),
            pytest.raises(NISRADataNotFoundError, match="found 0"),
        ):
            _ypbas.find_workbook_url("page")
        two = [{"url": "https://e.org/a.xlsx", "text": ""}, {"url": "https://e.org/b.xlsx", "text": ""}]
        with (
            patch.object(_ypbas, "scrape_file_links", return_value=two),
            pytest.raises(NISRADataNotFoundError, match="found 2"),
        ):
            _ypbas.find_workbook_url("page")

    def test_unreadable_page_raises(self):
        with (
            patch.object(_ypbas, "scrape_file_links", side_effect=RuntimeError("down")),
            pytest.raises(NISRADataNotFoundError, match="Could not read"),
        ):
            _ypbas.find_workbook_url("page")

    def test_open_workbook_downloads_the_scraped_link(self, tmp_path):
        with (
            patch.object(_ypbas, "find_workbook_url", return_value="https://e.org/a.xlsx") as find,
            patch.object(_ypbas, "load_workbook", return_value="book") as load,
        ):
            assert _ypbas.open_workbook("page", force_refresh=True) == "book"
        find.assert_called_once_with("page", force_refresh=True)
        assert load.call_args.args[0] == "https://e.org/a.xlsx"

    def test_clear_cache(self):
        with patch.object(_ypbas._downloader, "clear", return_value=3):
            assert _ypbas.clear_cache() == 3
            assert ypbas_gambling.clear_cache() == 3
            assert ypbas_substance_use.clear_cache() == 3


class TestValidation:
    def test_valid_frame(self):
        assert ypbas_gambling.validate_data(parse(COUNTS))

    def test_invalid_frames(self):
        df = parse(COUNTS)
        with pytest.raises(NISRAValidationError, match="Missing columns"):
            _ypbas.validate_frame(df.drop(columns=["percent"]))
        with pytest.raises(NISRAValidationError, match="expected at least"):
            ypbas_substance_use.validate_data(df, min_records=5)
        bad = df.copy()
        bad.loc[0, "percent"] = 120.0
        with pytest.raises(NISRAValidationError, match="outside 0-100"):
            _ypbas.validate_frame(bad)
        bad = df.copy()
        bad.loc[0, "suppressed"] = True
        with pytest.raises(NISRAValidationError, match="suppressed row"):
            _ypbas.validate_frame(bad)


class TestSurfaces:
    def test_registries(self):
        assert "29" not in ypbas_substance_use.TABLES and "29" in ypbas_substance_use.SKIPPED
        assert len(ypbas_substance_use.TABLES) == 49
        assert len(ypbas_gambling.TABLES) == 15
        themed = sum(ypbas_substance_use.THEMES.values(), [])
        assert sorted(themed, key=int) == sorted(ypbas_substance_use.TABLES, key=int)

    def test_gambling_accessors(self, book):
        with patch.object(_ypbas, "open_workbook", return_value=book):
            assert ypbas_gambling.list_tables()["table"].tolist()[0] == "2"
            one = ypbas_gambling.get_table("4")
            assert one["table"].unique().tolist() == ["4"]
        with patch.object(_ypbas, "open_workbook", return_value=book), pytest.raises(NISRADataNotFoundError):
            ypbas_gambling.get_participation()  # table 1 is not in the fixture workbook
            with pytest.raises(NISRADataNotFoundError):
                ypbas_gambling.get_table("2", survey_year=2022)

    def test_gambling_comparison_and_participation_use_expected_tables(self):
        with patch.object(ypbas_gambling, "get_tables", return_value="frame") as get:
            assert ypbas_gambling.get_participation(2025, True) == "frame"
            get.assert_called_with(["1", "2", "3", "4"], 2025, True)
            ypbas_gambling.get_comparison()
            assert get.call_args.args[0] == ["1 comparison", "5 comparison", "7 comparison", "11 comparison"]

    def test_substance_accessors(self):
        with patch.object(ypbas_substance_use, "get_tables", return_value="frame") as get:
            assert ypbas_substance_use.get_trends() == "frame"
            assert get.call_args.args[0] == ["1", "21", "22", "34"]
            ypbas_substance_use.get_theme("alcohol")
            assert "29" not in get.call_args.args[0]
            ypbas_substance_use.get_table("2")
            assert get.call_args.args[0] == ["2"]
        with pytest.raises(NISRADataNotFoundError, match="Unknown theme"):
            ypbas_substance_use.get_theme("nope")
        with pytest.raises(NISRADataNotFoundError, match="not read"):
            ypbas_substance_use.get_tables(["29"])

    def test_substance_list_tables(self, book):
        with patch.object(_ypbas, "open_workbook", return_value=book):
            assert "title" in ypbas_substance_use.list_tables().columns


class TestCli:
    def test_gambling_variants(self):
        runner = CliRunner()
        frame = parse(COUNTS)
        with patch.object(ypbas_gambling, "get_participation", return_value=frame) as part:
            result = runner.invoke(cli, ["nisra", "ypbas-gambling", "--format", "csv"])
            assert result.exit_code == 0, result.output
            assert "Yes" in result.output
            part.assert_called_once()
        with patch.object(ypbas_gambling, "get_tables", return_value=frame) as get:
            assert (
                runner.invoke(
                    cli, ["nisra", "ypbas-gambling", "--format", "csv", "--all-tables", "--format", "json"]
                ).exit_code
                == 0
            )
            assert runner.invoke(cli, ["nisra", "ypbas-gambling", "--format", "csv", "--table", "2"]).exit_code == 0
            assert get.call_count == 2
        with patch.object(ypbas_gambling, "list_tables", return_value=frame):
            assert runner.invoke(cli, ["nisra", "ypbas-gambling", "--format", "csv", "--list-tables"]).exit_code == 0
        with patch.object(ypbas_gambling, "get_participation", side_effect=NISRADataNotFoundError("gone")):
            assert runner.invoke(cli, ["nisra", "ypbas-gambling", "--format", "csv"]).exit_code != 0

    def test_substance_variants_and_save(self, tmp_path):
        runner = CliRunner()
        frame = parse(COUNTS)
        with (
            patch.object(ypbas_substance_use, "get_trends", return_value=frame),
            patch.object(ypbas_substance_use, "get_theme", return_value=frame) as theme,
            patch.object(ypbas_substance_use, "get_tables", return_value=frame),
            patch.object(ypbas_substance_use, "list_tables", return_value=frame),
        ):
            assert runner.invoke(cli, ["nisra", "ypbas-substance-use", "--format", "csv"]).exit_code == 0
            assert (
                runner.invoke(cli, ["nisra", "ypbas-substance-use", "--format", "csv", "--theme", "drugs"]).exit_code
                == 0
            )
            theme.assert_called_once()
            assert (
                runner.invoke(cli, ["nisra", "ypbas-substance-use", "--format", "csv", "--table", "2"]).exit_code == 0
            )
            assert (
                runner.invoke(cli, ["nisra", "ypbas-substance-use", "--format", "csv", "--list-tables"]).exit_code == 0
            )
            csv_path, json_path = tmp_path / "o.csv", tmp_path / "o.json"
            assert (
                runner.invoke(
                    cli, ["nisra", "ypbas-substance-use", "--format", "csv", "--save", str(csv_path)]
                ).exit_code
                == 0
            )
            assert (
                runner.invoke(
                    cli, ["nisra", "ypbas-substance-use", "--format", "csv", "--save", str(json_path)]
                ).exit_code
                == 0
            )
            assert csv_path.exists() and json_path.exists()


@pytest.mark.network
class TestLiveSmoke:
    def test_gambling_workbook(self):
        df = ypbas_gambling.get_table("2", force_refresh=True)
        assert ypbas_gambling.validate_data(df, min_records=2)
        boys = df[df["group"] == "Boys"].iloc[0]
        assert 0 < boys["ci_lower"] < boys["percent"] < boys["ci_upper"] < 100
        assert boys["weighted_base"] > 500
        assert df["survey_year"].unique().tolist() == [2025]

    def test_substance_use_workbook(self):
        df = ypbas_substance_use.get_tables(["2", "6"], force_refresh=True)
        assert ypbas_substance_use.validate_data(df, min_records=10)
        masked = df[df["suppressed"]]
        assert len(masked) > 0 and masked["percent"].isna().all()
        assert df[df["table"] == "6"]["low_base_caution"].all()
