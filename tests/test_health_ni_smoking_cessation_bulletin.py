"""Tests for the bulletin tables of health_ni.smoking_cessation.

Offline tests build small workbooks and sheets in code with the layouts of the real 2025/26 tables (Table 3,
Table 8 and the stacked Table 22a,b,c); one light live smoke test reads the real workbook.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.health_ni import smoking_cessation as sc
from bolster.data_sources.health_ni._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.excel import ExcelFile

_PAGE_LINKS = "bolster.data_sources.health_ni.smoking_cessation.scrape_file_links"
_OPEN = "bolster.data_sources.health_ni.smoking_cessation._open"
_URL = "https://example.org/sites/default/files/2026-11/data-smoking-cessation-database-25-26.xlsx"

_YEARS = ["2023/24", "2024/25", "2025/26"]


def national_rows(years=None, drop=None, extra=None):
    years = years or _YEARS
    rows = [
        ["Table 3: Comparison of Key Statistics (2023/24 - 2025/26)", None, None, None, "Return to Contents page"],
        [],
        ["Key statistics", *years],
        ["Number setting a quit date", 9196, 9587, 9257],
        ["Number quit at 4 week follow-up (based on self-report)", 5553, 5631, 5545],
        ["% quit at 4 week follow-up (based on self-report)", 60.38, 58.73, 59.9],
        ["% not quit at 4 week follow-up", 19.86, 18.73, 18.4],
        [],
        ["% not known/lost to follow-up", 19.74, 22.53, 21.69],
        [],
        ["Notes:"],
        ["1. A client is counted as having successfully quit."],
    ]
    if drop is not None:
        rows = [r for r in rows if not (r and str(r[0]).startswith(drop))]
    if extra is not None:
        rows.insert(3, extra)
    return rows


def trust_rows(title_year="2025/26", survey="Cigarette smoking prevalence 2024/251 (%)", ci="11.2 to 13.5", skip=None):
    rows = [
        [
            f"Table 8: Outcome at 4 weeks of people setting a quit date (based on self-report) by Health & Social Care Trust {title_year}"
        ],
        [],
        [
            None,
            "Number of people setting a quit date",
            "% who had successfully quit",
            "% who had not quit",
            "% not known/ lost to follow-up",
            survey,
            "Cigarette smoking prevalence 2024/25 95% confidence intervals",
        ],
        ["Total, all Health & Social Care Trusts", 9257, 59.9, 18.4, 21.7, 12.3, ci],
        [],
        ["Belfast", 2035, 56.0, 17.4, 26.6, 14.1, "11.2 to 17.0"],
        ["Northern", 1735, 58.3, 15.5, 26.2, 13.4, "-"],
        ["South Eastern", 1381, "<0.1", 16.2, 18.3, 9.1, None],
        ["Southern", 2186, 58.7, 24.4, 16.9, 11.8, "9.3 to 14.3"],
        ["Western", 1920, 62.8, 16.9, 20.3, 13.2, "10.2 to 16.1"],
        [],
        ["Notes:"],
        ["1. Source: Health Survey Northern Ireland 2024/25"],
    ]
    if skip:
        rows = [r for r in rows if not (r and r[0] == skip)]
    return rows


_FU_HEADER = [
    None,
    "Number that set an Initial Quit date in 2024-25",
    "Successfully quit at 4 weeks",
    "Followed up at 52 weeks",
    "% of those who had quit at 4 weeks still not smoking at 52 weeks",
    "% of those who had quit at 4 weeks that had resumed smoking at 52 weeks",
    "% of those who had quit at 4 weeks subsequently lost to follow up",
    "Successfully quit at 52 weeks",
    "% quit at 52 weeks of those who set an initial quit date",
]


def _fu_row(label, scale):
    return [label, 1000 * scale, 600 * scale, 350 * scale, 37.5, 20.5, 42.0, 220 * scale, 22.0]


def follow_up_rows(
    trust_label="Belfast", quintile_labels=("Most deprived", 2, 3, 4, "Least deprived"), drop_ni_c=False
):
    rows = [
        [
            "Table 22a: Quit success at 4 and 52 week follow ups (2010/11-2024/25)",
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            "Return",
        ],
        [
            "Year",
            "Number that set an Initial Quit date",
            "Successfully quit at 4 weeks",
            "Followed up at 52 weeks",
            "a",
            "b",
            "c",
            "d",
            "e",
        ],
        ["2024/25", 9946, 5858, 3449, 37.6, 20.3, 41.9, 2209, 22.2],
        [],
        ["Table 22b: Quit success at 4 and 52 week follow ups by Trust (2024/25)"],
        [],
        _FU_HEADER,
        _fu_row("Northern Ireland", 10),
        _fu_row(trust_label, 2),
        _fu_row("Northern", 2),
        _fu_row("South Eastern", 1),
        _fu_row("Southern", 2),
        _fu_row("Western", 2),
        [],
        ["Table 22c: Quit success at 4 and 52 week follow ups by deprivation quintile (2024/25)"],
        [],
        _FU_HEADER,
    ]
    if not drop_ni_c:
        rows.append(_fu_row("Northern Ireland", 10))
    rows += [_fu_row(label, 2) for label in quintile_labels]
    rows += [[], [], ["Notes:"], ["1. Please note that these figures are extracted from a live system."]]
    return rows


def sheet(rows):
    """Raw sheet cells, rows padded with blanks to a common width of at least two columns."""
    width = max(2, *(len(r) for r in rows))
    return pd.DataFrame([[*r, *([None] * (width - len(r)))] for r in rows])


def write_workbook(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)
    return ExcelFile(path)


@pytest.fixture
def workbook(tmp_path):
    return write_workbook(
        tmp_path / "wb.xlsx",
        {
            "Cover sheet": [],
            "Contents": [["Statistics on Smoking Cessation Services in Northern Ireland 2025/26"], [], ["Table 1: x"]],
            "Table 3": national_rows(),
            "Table 8": trust_rows(),
            "Table 22a,b,c": follow_up_rows(),
            "Metadata": [["Notes"], [], ["Impact of COVID-19"]],
        },
    )


class TestUrlDiscovery:
    def test_finds_workbook_and_forces_refresh(self):
        links = [{"url": "https://example.org/x.xlsx", "text": "other"}, {"url": _URL, "text": "x"}]
        with patch(_PAGE_LINKS, return_value=links) as scrape:
            assert sc.get_bulletin_url(force_refresh=True) == _URL
        assert scrape.call_args.kwargs["force_refresh"] is True

    def test_duplicate_links_to_one_file_are_one_workbook(self):
        with patch(_PAGE_LINKS, return_value=[{"url": _URL, "text": "a"}, {"url": _URL, "text": "b"}]):
            assert sc.get_bulletin_url() == _URL

    def test_other_edition_is_not_substituted(self):
        other = _URL.replace("25-26", "24-25")
        with patch(_PAGE_LINKS, return_value=[{"url": other, "text": "old"}]), pytest.raises(NISRADataNotFoundError):
            sc.get_bulletin_url()

    def test_several_workbooks(self):
        links = [{"url": _URL, "text": "a"}, {"url": _URL.replace("2026-11", "2026-12"), "text": "b"}]
        with patch(_PAGE_LINKS, return_value=links), pytest.raises(NISRADataNotFoundError, match="Several"):
            sc.get_bulletin_url()

    def test_unreadable_page(self):
        with patch(_PAGE_LINKS, side_effect=RuntimeError("down")), pytest.raises(NISRADataNotFoundError, match="down"):
            sc.get_bulletin_url()

    def test_open_downloads_the_discovered_url(self):
        with (
            patch.object(sc, "get_bulletin_url", return_value=_URL) as url,
            patch.object(sc, "load_workbook", return_value="wb") as load,
        ):
            assert sc._open(True) == "wb"
        url.assert_called_once_with(force_refresh=True)
        assert load.call_args.args[0] == _URL
        assert load.call_args.kwargs == {"force_refresh": True}


class TestWorkbook:
    def test_list_tables(self, workbook):
        with patch(_OPEN, return_value=workbook):
            tables = sc.list_bulletin_tables()
        assert list(tables["sheet"]) == ["Contents", "Table 3", "Table 8", "Table 22a,b,c"][1:]
        assert tables["title"].iloc[-1].startswith("Table 22a")

    def test_list_tables_none(self, tmp_path):
        empty = write_workbook(tmp_path / "e.xlsx", {"Cover sheet": [], "Metadata": [["Notes"]]})
        with patch(_OPEN, return_value=empty), pytest.raises(NISRADataNotFoundError):
            sc.list_bulletin_tables()

    def test_read_table_missing_and_ambiguous(self, tmp_path):
        two = write_workbook(
            tmp_path / "t.xlsx",
            {
                "A": [["Table 3: Comparison of Key Statistics (2011/12 - 2025/26)"]],
                "B": [["Table 4: Comparison of Key Statistics"]],
            },
        )
        with pytest.raises(NISRADataNotFoundError, match="several"):
            sc._read_table(two, "comparison of key statistics")
        with pytest.raises(NISRADataNotFoundError, match="No table titled"):
            sc._read_table(two, "something else")

    def test_tables_found_by_title_not_sheet_name(self, tmp_path):
        wb = write_workbook(
            tmp_path / "r.xlsx",
            {"Renamed": national_rows(), "Another": trust_rows(), "Third": follow_up_rows()},
        )
        with patch(_OPEN, return_value=wb):
            assert sc.get_bulletin_national_series()["financial_year"].iloc[-1] == "2025/26"
            assert len(sc.get_bulletin_by_trust()) == 6
            assert len(sc.get_bulletin_52w_by_trust()) == 6

    def test_trust_table_missing(self, tmp_path):
        wb = write_workbook(tmp_path / "m.xlsx", {"Table 3": national_rows()})
        with patch(_OPEN, return_value=wb), pytest.raises(NISRADataNotFoundError):
            sc.get_bulletin_by_trust()


class TestNumber:
    @pytest.mark.parametrize("marker", ["-", "–", "<0.1", " - "])
    def test_markers_are_nan(self, marker):
        assert pd.isna(sc._number(marker, "x"))

    def test_blank_is_nan_and_zero_is_zero(self):
        assert pd.isna(sc._number(None, "x"))
        assert pd.isna(sc._number(float("nan"), "x"))
        assert sc._number(0, "x") == 0.0

    def test_other_text_and_negatives_raise(self):
        with pytest.raises(NISRAValidationError, match="non-numeric"):
            sc._number("n/a", "x")
        with pytest.raises(NISRAValidationError, match="Negative"):
            sc._number(-1, "x")

    def test_labels(self):
        assert sc._label(2) == "2"
        assert sc._label(2.0) == "2"
        assert sc._label(2.5) == "2.5"
        assert sc._label(" Most  deprived ") == "Most deprived"
        assert sc._label(None) == ""
        assert sc._label(float("nan")) == ""


class TestNational:
    def test_parses(self, workbook):
        with patch(_OPEN, return_value=workbook):
            df = sc.get_bulletin_national_series()
        assert list(df.columns) == [
            "financial_year",
            "year_start",
            "quit_dates",
            "quit_4w",
            "pct_quit_4w",
            "pct_not_quit_4w",
            "pct_lost_to_follow_up",
            "source",
        ]
        assert list(df["financial_year"]) == _YEARS
        assert list(df["quit_dates"]) == [9196.0, 9587.0, 9257.0]
        assert set(df["source"]) == {sc.BULLETIN_SOURCE}

    def test_suppressed_cell_is_nan_not_zero(self):
        rows = national_rows()
        rows[3][2] = "-"
        df = sc._national_table(sheet(rows))
        assert pd.isna(df.loc[df["financial_year"] == "2024/25", "quit_dates"]).all()

    def test_year_columns_end_at_a_non_year_cell_and_table_at_the_last_row(self):
        rows = [[*r, "Footnote"] if r[:1] == ["Key statistics"] else r for r in national_rows()[:9]]
        assert list(sc._national_table(sheet(rows))["financial_year"]) == _YEARS

    def test_years_running_to_the_last_column(self):
        rows = national_rows()
        rows[0] = rows[0][:1]
        assert list(sc._national_table(sheet(rows))["financial_year"]) == _YEARS

    def test_header_missing(self):
        with pytest.raises(NISRAValidationError, match="header"):
            sc._national_table(sheet([["Table 3"], ["Something"]]))

    def test_no_years(self):
        with pytest.raises(NISRAValidationError, match="not consecutive"):
            sc._national_table(sheet([["Key statistics", "Note"]]))

    def test_years_not_consecutive(self):
        with pytest.raises(NISRAValidationError, match="consecutive"):
            sc._national_table(sheet(national_rows(years=["2023/24", "2025/26", "2026/27"])))

    def test_missing_edition_year_is_an_error(self):
        rows = national_rows(years=["2022/23", "2023/24", "2024/25"])
        with pytest.raises(NISRAValidationError, match="does not end at 2025/26"):
            sc._national_table(sheet(rows))

    def test_unexpected_duplicate_and_missing_rows(self):
        with pytest.raises(NISRAValidationError, match="Unexpected row"):
            sc._national_table(sheet(national_rows(extra=["Number of clinics", 1, 2, 3])))
        with pytest.raises(NISRAValidationError, match="twice"):
            sc._national_table(sheet(national_rows(extra=["Number setting a quit date", 1, 2, 3])))
        with pytest.raises(NISRAValidationError, match="missing rows"):
            sc._national_table(sheet(national_rows(drop="% not known")))


class TestTrust:
    def test_parses(self, workbook):
        with patch(_OPEN, return_value=workbook):
            df = sc.get_bulletin_by_trust()
        assert list(df["trust_code"]) == ["BHSCT", sc.NI_CODE, "NHSCT", "SEHSCT", "SHSCT", "WHSCT"]
        ni = df[df["trust_code"] == sc.NI_CODE].iloc[0]
        assert ni["trust"] == "Northern Ireland" and ni["quit_dates"] == 9257.0
        assert ni["pct_prevalence_ci_low"] == 11.2 and ni["pct_prevalence_ci_high"] == 13.5
        assert set(df["prevalence_year"]) == {"2024/25"}
        assert set(df["financial_year"]) == {"2025/26"}

    def test_withheld_cells_are_nan(self, workbook):
        with patch(_OPEN, return_value=workbook):
            df = sc.get_bulletin_by_trust().set_index("trust_code")
        assert pd.isna(df.loc["NHSCT", "pct_prevalence_ci_low"]) and pd.isna(df.loc["NHSCT", "pct_prevalence_ci_high"])
        assert pd.isna(df.loc["SEHSCT", "pct_quit_4w"])
        assert pd.isna(df.loc["SEHSCT", "pct_prevalence_ci_low"])

    def test_other_year_is_an_error(self):
        with pytest.raises(NISRAValidationError, match="not 2025/26"):
            sc._trust_table(sheet(trust_rows(title_year="2024/25")), trust_rows(title_year="2024/25")[0][0])

    @pytest.mark.parametrize("title", ["Table 8: Outcome by Trust", "Table 8: Outcome by Trust 2025/27"])
    def test_title_year_errors(self, title):
        with pytest.raises(NISRAValidationError, match="financial year"):
            sc._trust_table(sheet(trust_rows()), title)

    def test_header_missing(self):
        with pytest.raises(NISRAValidationError, match="header row"):
            sc._trust_table(sheet([["Table 8"], [None, "x"]]), "Table 8: Trust 2025/26")

    def test_survey_year_missing(self):
        rows = trust_rows(survey="Cigarette smoking prevalence (%)")
        with pytest.raises(NISRAValidationError, match="survey year"):
            sc._trust_table(sheet(rows), rows[0][0])

    def test_unrecognised_trust(self):
        rows = trust_rows()
        rows[5][0] = "Elsewhere"
        with pytest.raises(NISRAValidationError, match="Unrecognised HSC Trust"):
            sc._trust_table(sheet(rows), rows[0][0])

    def test_table_ending_without_notes(self):
        rows = trust_rows()[:11]
        assert len(sc._trust_table(sheet(rows), rows[0][0])) == 6

    def test_missing_trust(self):
        rows = trust_rows(skip="Western")
        with pytest.raises(NISRAValidationError, match="does not cover"):
            sc._trust_table(sheet(rows), rows[0][0])

    @pytest.mark.parametrize("bad", ["around 11", 12.5])
    def test_bad_interval(self, bad):
        rows = trust_rows(ci=bad)
        with pytest.raises(NISRAValidationError, match="confidence interval"):
            sc._trust_table(sheet(rows), rows[0][0])

    def test_interval_helper(self):
        assert sc._ci_bounds("1.5 to 2", "x") == (1.5, 2.0)
        low, high = sc._ci_bounds(None, "x")
        assert pd.isna(low) and pd.isna(high)
        assert pd.isna(sc._ci_bounds("<0.1", "x")[0])

    def test_columns_must_match(self):
        header = pd.Series([None, "Number of people setting a quit date", "Something new"])
        with pytest.raises(NISRAValidationError, match="Unexpected column"):
            sc._match_columns(header, sc._TRUST_HEADERS, "t")
        twice = pd.Series([None, "% not known", "% not known/ lost"])
        with pytest.raises(NISRAValidationError, match="twice"):
            sc._match_columns(twice, sc._TRUST_HEADERS, "t")
        with pytest.raises(NISRAValidationError, match="missing columns"):
            sc._match_columns(pd.Series([None, "% not known"]), sc._TRUST_HEADERS, "t")


class TestFollowUp:
    def test_trust(self, workbook):
        with patch(_OPEN, return_value=workbook):
            df = sc.get_bulletin_52w_by_trust()
        assert list(df.columns) == [
            "financial_year",
            "year_start",
            "trust_code",
            "trust",
            *sc._FOLLOW_UP_COLUMNS,
            "source",
        ]
        assert set(df["financial_year"]) == {"2024/25"}
        assert set(df["trust_code"]) == {"BHSCT", "NHSCT", "SEHSCT", "SHSCT", "WHSCT", sc.NI_CODE}
        belfast = df[df["trust_code"] == "BHSCT"].iloc[0]
        assert belfast["quit_dates"] == 2000.0 and belfast["pct_quit_52w"] == 22.0

    def test_deprivation_with_numeric_labels(self, workbook):
        with patch(_OPEN, return_value=workbook):
            df = sc.get_bulletin_52w_by_deprivation()
        assert list(df["quintile_code"]) == ["1", "2", "3", "4", "5", "ALL"]
        assert list(df["quintile"]) == ["Most deprived", "2", "3", "4", "Least deprived", "Northern Ireland"]
        assert df["year_start"].eq(2024).all()

    def test_stacked_tables_do_not_leak(self, workbook):
        with patch(_OPEN, return_value=workbook):
            trust = sc.get_bulletin_52w_by_trust()
            quintile = sc.get_bulletin_52w_by_deprivation()
        assert len(trust) == 6 and len(quintile) == 6

    def test_withheld_cell_is_nan(self):
        rows = follow_up_rows()
        rows[8][3] = "-"
        df = sc._follow_up_table(sheet(rows), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")
        assert pd.isna(df.loc[df["trust_code"] == "BHSCT", "followed_up_52w"]).all()

    def test_title_missing_or_repeated(self):
        rows = follow_up_rows()
        with pytest.raises(NISRADataNotFoundError, match="found 0"):
            sc._follow_up_table(sheet(rows[:13]), sc._FOLLOW_UP_QUINTILE_TITLE, "quintile_code", "quintile")
        with pytest.raises(NISRADataNotFoundError, match="found 2"):
            sc._follow_up_table(sheet(rows + rows[4:7]), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")

    def test_header_missing(self):
        rows = [
            ["Table 22b: Quit success at 4 and 52 week follow ups by Trust (2024/25)"],
            [],
            [],
            [],
            [],
        ]
        with pytest.raises(NISRAValidationError, match="header row"):
            sc._follow_up_table(sheet(rows), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")

    def test_unrecognised_row_and_missing_row(self):
        with pytest.raises(NISRAValidationError, match="Unrecognised row"):
            sc._follow_up_table(
                sheet(follow_up_rows(trust_label="Elsewhere")), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust"
            )
        with pytest.raises(NISRAValidationError, match="does not cover"):
            sc._follow_up_table(
                sheet(follow_up_rows(drop_ni_c=True)), sc._FOLLOW_UP_QUINTILE_TITLE, "quintile_code", "quintile"
            )

    def test_table_ending_at_the_last_row(self):
        rows = follow_up_rows()[4:13]
        assert len(sc._follow_up_table(sheet(rows), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")) == 6

    def test_notes_end_the_table(self):
        rows = follow_up_rows()[4:13] + [["Notes:"], _fu_row("Elsewhere", 1)]
        df = sc._follow_up_table(sheet(rows), sc._FOLLOW_UP_TRUST_TITLE, "trust_code", "trust")
        assert len(df) == 6


class TestCompare:
    def _matrix(self, quit_dates):
        return pd.DataFrame(
            {
                "financial_year": ["2023/24", "2024/25"],
                "year_start": [2023, 2024],
                "quit_dates": quit_dates,
                "quit_4w": [5553.0, 5631.0],
            }
        )

    def test_overlap_and_difference(self, workbook):
        with (
            patch(_OPEN, return_value=workbook),
            patch.object(sc, "get_national_series", return_value=self._matrix([9196.0, 9500.0])),
        ):
            out = sc.compare_national_series()
        assert list(out["financial_year"]) == ["2023/24", "2024/25"]
        assert list(out["quit_dates_diff"]) == [0.0, 87.0]
        assert list(out["quit_4w_diff"]) == [0.0, 0.0]

    def test_no_overlap(self, workbook):
        matrix = self._matrix([1.0, 2.0]).assign(financial_year=["2001/02", "2002/03"])
        with (
            patch(_OPEN, return_value=workbook),
            patch.object(sc, "get_national_series", return_value=matrix),
            pytest.raises(NISRAValidationError, match="share no"),
        ):
            sc.compare_national_series()


class TestCli:
    @pytest.mark.parametrize(
        ("dataset", "getter"),
        [
            ("bulletin-national", "get_bulletin_national_series"),
            ("bulletin-trust", "get_bulletin_by_trust"),
            ("bulletin-52w-trust", "get_bulletin_52w_by_trust"),
            ("bulletin-52w-deprivation", "get_bulletin_52w_by_deprivation"),
        ],
    )
    def test_bulletin_datasets_pass_force_refresh(self, dataset, getter):
        frame = pd.DataFrame({"financial_year": ["2025/26"], "source": [sc.BULLETIN_SOURCE]})
        with patch.object(sc, getter, return_value=frame) as mocked:
            result = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--dataset", dataset, "--force-refresh"])
        assert result.exit_code == 0, result.output
        assert "bulletin_2025_26" in result.output
        mocked.assert_called_once_with(force_refresh=True)

    def test_error_aborts(self):
        with patch.object(sc, "get_bulletin_by_trust", side_effect=NISRADataNotFoundError("gone")):
            result = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--dataset", "bulletin-trust"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_bulletin_tables():
    national = sc.get_bulletin_national_series(force_refresh=True)
    assert national["financial_year"].iloc[-1] == "2025/26"
    trust = sc.get_bulletin_by_trust()
    assert (
        trust.loc[trust["trust_code"] != sc.NI_CODE, "quit_dates"].sum()
        == trust.loc[trust["trust_code"] == sc.NI_CODE, "quit_dates"].iloc[0]
    )
    assert set(sc.get_bulletin_52w_by_deprivation()["quintile_code"]) == {"1", "2", "3", "4", "5", "ALL"}
    assert (sc.compare_national_series()[["quit_dates_diff", "quit_4w_diff"]] == 0).all().all()
