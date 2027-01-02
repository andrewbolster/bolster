"""Tests for dfe.traineeships_ni.

Offline tests build small workbooks in code with the layouts of the real tables; one light live smoke test reads
the real workbook.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfe import traineeships_ni as tni
from bolster.data_sources.dfe._base import DfEDataNotFoundError, DfEValidationError
from bolster.utils.geography import lgd_name

_DISTRICTS = [lgd_name(f"N09{i:06d}") for i in range(1, 12)]
_EDITION = "2025/26"
_YEARS = ["2024/25", "2025/26"]


def _year_header(first, years=_YEARS, gap=False):
    header = [first]
    for year in years:
        header += [f"{year} (No.)", f"{year}  (%)" if gap else f"{year} (%)"]
    return header


def _yearly(title, first, labels, years=_YEARS, header=None, cell=100):
    rows = [[title], ["This worksheet contains 1 table."], header or _year_header(first, years, gap=True)]
    for i, label in enumerate(labels):
        rows.append([label, *[cell + i, 10 + i] * len(years)])
    rows.append(["Total", *[1000, 100] * len(years)])
    return rows


def _starts_rows(suffix, first, labels, **kwargs):
    return _yearly(
        f"Table A1: Traineeship Starts by {suffix}, Academic Years 2024/25 to 2025/26 [notes 1, 2]",
        first,
        labels,
        **kwargs,
    )


def _tables():
    t = "Table {}: {}, Academic Years 2024/25 to 2025/26 [notes 1, 2, 3]"
    return {
        "A1": _yearly(
            t.format("A1", "Traineeship Starts by Further Education (FE) College"), "FE College", ["BMC", "NRC"]
        ),
        "A2": _yearly(t.format("A2", "Traineeship Starts by Sex"), "Sex", ["Female", "Male"]),
        "A3": _yearly(t.format("A3", "Traineeship Starts by Age Group"), "Age Group", ["18 years and under"]),
        "A5": _yearly(t.format("A5", "Traineeship Starts by STEM Indicator"), "STEM Indicator", ["Broad STEM"]),
        "A6": _yearly(
            t.format("A6", "Northern Ireland domiciled Traineeship Starts by Deprivation Quintile"),
            "Deprivation Quintile",
            ["1 - Most Deprived", "2"],
        ),
        "A7": _yearly(
            t.format("A7", "Northern Ireland domiciled Traineeship Starts by Local Government District"),
            "Local Government District",
            _DISTRICTS,
        ),
        "A9": _yearly(t.format("A9", "Traineeship Starts by Programme length"), "Expected Length", ["One year"]),
        "B2": _yearly(t.format("B2", "Traineeship Participants by Sex"), "Sex", ["Female", "Male"]),
        "B7": _yearly(
            t.format("B7", "Northern Ireland domiciled Traineeship Participants by Local Government District"),
            "Local Government District",
            _DISTRICTS,
        ),
        "B9": _yearly(
            t.format("B9", "Grouped Reasons for Leaving the Traineeship Programme"), "Reason for Leaving", ["Other"]
        ),
        "C1": _performance_rows(),
        "C2": _single_year(
            "C2: Performance Rates for Vocational Qualification (main component) of Final Year Traineeship Students",
            ["Academic Year", *tni._VOCATIONAL_COLUMNS],
            [[_EDITION, 2950, 2430, 2145, 200, 82, 97, 80]],
        ),
        **{
            key: _single_year(
                f"{key}: Performance Rates of Final Year Essential Skills {subject} Traineeship Enrolments by Level",
                ["Level", *tni._ESSENTIAL_SKILLS_COLUMNS],
                [["Level 1", 330, 265, 200, 0, 81, 77, 62], ["Total", 330, 265, 200, 0, 81, 77, 62]],
            )
            for key, subject in (("C3", "Literacy"), ("C4", "Numeracy"))
        },
        "S5": _yearly(
            t.format("S5", "Religion Brought Up of Traineeship Participants"),
            "Religion Brought Up In",
            ["Catholic", "None", "Unknown"],
        ),
    }


def _single_year(title, header, rows):
    return [[f"Table {title}, Academic Year 2025/26 [notes 1]"], ["This worksheet contains 1 table."], header, *rows]


_PERFORMANCE_HEADER = [
    "Academic Year",
    "Final Year Students (No.)",
    "Final Year Completers (No.)",
    "Final Year Diploma (No.)",
    "Final Year Certificate (No.)",
    "Final Year Award (No.)",
    "Final Year Components (No.)",
    "Retention Rate (%)",
    "Achievement Rate (%)",
    "Success Rate (%)",
]


def _performance_rows(header=None, year=_EDITION):
    return [
        [
            "Table C1: Performance Rates for Traineeship Qualification of Final Year Traineeship Students, Academic Year 2025/26 [notes 1, 10]"
        ],
        ["This worksheet contains 1 table."],
        header or _PERFORMANCE_HEADER,
        [year, 2950, 2430, 1105, 565, 60, 630, 82, 97, 80],
        ["Source: FE Learner Management System"],
    ]


def _workbook(tmp_path, overrides=None, extra=None, drop=()):
    """A workbook shaped like the publication, with tables under deliberately different sheet names."""
    sheets = {"Cover sheet": [["Traineeships (Level 2), Northern Ireland"]], "Notes": [["Notes table"]], "Empty": []}
    sheets.update({f"Table_{key}": rows for key, rows in _tables().items()})
    sheets.update(overrides or {})
    sheets.update(extra or {})
    for name in drop:
        del sheets[name]
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    path = tmp_path / "traineeships.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def serve(tmp_path):
    """Patch discovery and download so readers open a workbook built by ``_workbook``."""

    def _serve(edition=_EDITION, **kwargs):
        path = _workbook(tmp_path, **kwargs)
        return (
            patch.object(tni, "_locate", return_value=("https://example.org/t.xlsx", edition)),
            patch.object(tni, "download_file", return_value=path),
        )

    return _serve


def _run(serve, call, **kwargs):
    url_patch, download_patch = serve(**kwargs)
    with url_patch, download_patch:
        return call()


class TestStartsBy:
    @pytest.mark.parametrize(
        ("by", "column", "rows"),
        [
            ("college", "college", 6),
            ("sex", "sex_code", 6),
            ("age_group", "age_group", 4),
            ("stem", "stem_indicator", 4),
            ("deprivation", "deprivation_quintile", 6),
            ("lgd", "lgd_code", 24),
            ("programme_length", "expected_length", 4),
        ],
    )
    def test_each_dimension(self, serve, by, column, rows):
        df = _run(serve, lambda: tni.get_starts_by(by))
        assert {"academic_year", "year_start", column, "starts", "share_pct"} <= set(df.columns)
        assert len(df) == rows
        assert set(df["academic_year"]) == set(_YEARS)
        assert set(df["year_start"]) == {2024, 2025}

    def test_values_come_from_the_right_cells(self, serve):
        df = _run(serve, lambda: tni.get_starts_by("college"))
        row = df[(df["college"] == "NRC") & (df["academic_year"] == "2025/26")].iloc[0]
        assert (row["starts"], row["share_pct"]) == (101.0, 11.0)

    def test_sex_codes(self, serve):
        df = _run(serve, lambda: tni.get_starts_by("sex"))
        assert dict(zip(df["sex_code"], df["sex"], strict=True)) == {"F": "Female", "M": "Male", "ALL": "Total"}

    def test_lgd_codes_and_total(self, serve):
        df = _run(serve, lambda: tni.get_starts_by("lgd"))
        assert set(df["lgd_code"]) - {tni.NI_CODE} == {f"N09{i:06d}" for i in range(1, 12)}
        total = df[df["lgd_code"] == tni.NI_CODE].iloc[0]
        assert total["lgd"] == "Northern Ireland"

    def test_unknown_district_raises(self, serve):
        rows = _tables()["A7"]
        rows[3][0] = "Atlantis"
        with pytest.raises(DfEValidationError, match="Unrecognised district"):
            _run(serve, lambda: tni.get_starts_by("lgd"), overrides={"Table_A7": rows})

    def test_missing_district_raises(self, serve):
        rows = _tables()["A7"]
        del rows[3]
        with pytest.raises(DfEValidationError, match="Expected 11 districts"):
            _run(serve, lambda: tni.get_starts_by("lgd"), overrides={"Table_A7": rows})

    def test_unknown_sex_raises(self, serve):
        rows = _tables()["A2"]
        rows[3][0] = "Other"
        with pytest.raises(DfEValidationError, match="Unrecognised sex"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_suppressed_is_nan_never_zero(self, serve):
        rows = _tables()["A1"]
        rows[3][1] = "-"
        rows[4][3] = "#"
        rows[3][2] = None
        df = _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})
        assert df["starts"].isna().sum() == 2
        assert df["share_pct"].isna().sum() == 1
        assert (df["starts"].dropna() > 0).all()

    def test_other_text_raises(self, serve):
        rows = _tables()["A1"]
        rows[3][1] = "abc"
        with pytest.raises(DfEValidationError, match="non-numeric"):
            _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})

    def test_negative_raises(self, serve):
        rows = _tables()["A1"]
        rows[3][1] = -5
        with pytest.raises(DfEValidationError, match="Negative"):
            _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})

    def test_found_by_title_not_sheet_name_or_period(self, serve):
        rows = _tables()["A2"]
        rows[0] = ["Table Z9: Traineeship Starts by Sex, Academic Years 2020/21 to 2025/26 [notes 1]"]
        df = _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})
        assert len(df) == 6

    def test_missing_table_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="No table titled"):
            _run(serve, lambda: tni.get_starts_by("sex"), drop=("Table_A2",))

    def test_duplicate_title_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="matches several sheets"):
            _run(serve, lambda: tni.get_starts_by("sex"), extra={"Dup": _tables()["A2"]})

    def test_missing_header_raises(self, serve):
        rows = _tables()["A2"]
        rows[2][0] = "Gender"
        with pytest.raises(DfEValidationError, match="header row"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_unrecognised_column_raises(self, serve):
        rows = _tables()["A2"]
        rows[2][1] = "Starts"
        with pytest.raises(DfEValidationError, match="Unrecognised column"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_unpaired_year_raises(self, serve):
        rows = [r[:4] for r in _tables()["A2"]]
        with pytest.raises(DfEValidationError, match="number and a percentage"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_non_consecutive_years_raise(self, serve):
        rows = _yearly(
            "Table A2: Traineeship Starts by Sex, Academic Years 2022/23 to 2025/26",
            "Sex",
            ["Female", "Male"],
            years=["2022/23", "2025/26"],
        )
        with pytest.raises(DfEValidationError, match="not consecutive"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_latest_year_must_be_the_publication_year(self, serve):
        with pytest.raises(DfEValidationError, match="but the publication is for 2026/27"):
            _run(serve, lambda: tni.get_starts_by("sex"), edition="2026/27")

    def test_total_row_required(self, serve):
        rows = _tables()["A2"][:-1]
        with pytest.raises(DfEValidationError, match="expected 1"):
            _run(serve, lambda: tni.get_starts_by("sex"), overrides={"Table_A2": rows})

    def test_duplicate_rows_raise(self, serve):
        rows = _tables()["A1"]
        rows.insert(4, list(rows[3]))
        with pytest.raises(DfEValidationError, match="Duplicate rows"):
            _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})

    def test_no_data_rows_raises(self, serve):
        rows = _tables()["A1"][:3]
        with pytest.raises(DfEValidationError, match="expected 1"):
            _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})

    def test_source_line_ends_table(self, serve):
        rows = _tables()["A1"] + [["Source: FE Learner Management System"], ["Stray", 1, 2, 3, 4]]
        df = _run(serve, lambda: tni.get_starts_by("college"), overrides={"Table_A1": rows})
        assert len(df) == 6

    def test_academic_year_filter(self, serve):
        df = _run(serve, lambda: tni.get_starts_by("sex", academic_year="2024/25"))
        assert set(df["academic_year"]) == {"2024/25"}
        assert list(df.index) == [0, 1, 2]

    def test_unpublished_year_is_an_error_not_a_substitute(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="not published"):
            _run(serve, lambda: tni.get_starts_by("sex", academic_year="2026/27"))

    def test_unknown_dimension_raises(self):
        with pytest.raises(ValueError, match="Unknown dimension"):
            tni.get_starts_by("religion")


class TestParticipantsLeaversPerformance:
    def test_participants_by_sex_and_lgd(self, serve):
        sex = _run(serve, lambda: tni.get_participants_by("sex"))
        assert "participants" in sex.columns
        assert "starts" not in sex.columns
        lgd = _run(serve, lambda: tni.get_participants_by("lgd", academic_year="2025/26"))
        assert len(lgd) == 12

    def test_leaving_reasons(self, serve):
        df = _run(serve, lambda: tni.get_leaving_reasons())
        assert {"reason", "leavers", "share_pct"} <= set(df.columns)
        assert (
            _run(serve, lambda: tni.get_leaving_reasons(academic_year="2025/26"))["academic_year"].eq("2025/26").all()
        )

    def test_performance_rates(self, serve):
        df = _run(serve, tni.get_performance_rates)
        assert len(df) == 1
        row = df.iloc[0]
        assert (row["academic_year"], row["year_start"]) == ("2025/26", 2025)
        assert (row["final_year_students"], row["success_rate_pct"]) == (2950.0, 80.0)

    def test_performance_wrong_columns_raise(self, serve):
        rows = _performance_rows(header=_PERFORMANCE_HEADER[:-1])
        with pytest.raises(DfEValidationError, match="expected"):
            _run(serve, tni.get_performance_rates, overrides={"Table_C1": rows})

    def test_performance_wrong_year_raises(self, serve):
        with pytest.raises(DfEValidationError, match="is for '2024/25'"):
            _run(serve, tni.get_performance_rates, overrides={"Table_C1": _performance_rows(year="2024/25")})

    def test_performance_without_rows_raises(self, serve):
        rows = _performance_rows()
        del rows[3]
        with pytest.raises(DfEValidationError, match="No data rows"):
            _run(serve, tni.get_performance_rates, overrides={"Table_C1": rows})


class TestEqualityAndOtherPerformance:
    def test_none_is_a_category_not_a_blank(self, serve):
        df = _run(serve, lambda: tni.get_participants_by("religion_brought_up", academic_year="2025/26"))
        assert df["religion_brought_up"].tolist() == ["Catholic", "None", "Unknown", "Total"]

    def test_vocational_performance(self, serve):
        row = _run(serve, tni.get_vocational_performance_rates).iloc[0]
        assert (row["final_year_full_achievement"], row["success_rate_pct"]) == (2145.0, 80.0)

    def test_essential_skills_by_subject_and_level(self, serve):
        df = _run(serve, tni.get_essential_skills_performance)
        assert df[["subject", "level"]].to_numpy().tolist() == [
            ["literacy", "Level 1"],
            ["literacy", "Total"],
            ["numeracy", "Level 1"],
            ["numeracy", "Total"],
        ]
        assert df["final_year_enrolments"].tolist() == [330.0] * 4


class TestListTables:
    def test_lists_only_table_sheets(self, serve):
        df = _run(serve, tni.list_tables)
        assert list(df.columns) == ["sheet", "title"]
        assert len(df) == len(_tables())
        assert df["title"].str.startswith("Table ").all()

    def test_no_tables_raises(self, serve):
        overrides = {f"Table_{key}": [] for key in _tables()}
        with pytest.raises(DfEDataNotFoundError, match="no table sheets"):
            _run(serve, tni.list_tables, overrides=overrides)


class _Soup:
    def __init__(self, hrefs):
        self._hrefs = hrefs

    def find_all(self, name, href=True):
        return [{"href": h} for h in self._hrefs]


_PAGE = "/publications/traineeships-level-2-ni-academic-year-{}"


class TestLocate:
    def test_picks_latest_edition_and_ignores_other_publications(self):
        hrefs = [
            _PAGE.format("202425"),
            _PAGE.format("202526"),
            "/publications/level-2-traineeships-ni-academic-year-202223",
            "/publications/traineeships-ad-hoc-tables",
            "/publications/management-information-level-2-traineeship-programme-202122",
            "/publications/traineeships-level-2-ni-academic-year-202727",
        ]
        with (
            patch.object(tni, "fetch_soup", return_value=_Soup(hrefs)),
            patch.object(tni, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}, {"url": "b"}]) as scrape,
        ):
            assert tni._locate() == ("https://x/a.xlsx", "2025/26")
            assert tni.get_workbook_url(force_refresh=True) == "https://x/a.xlsx"
        assert scrape.call_args.args[0] == "https://www.economy-ni.gov.uk" + _PAGE.format("202526")

    def test_absolute_href_and_trailing_slash(self):
        href = "https://www.economy-ni.gov.uk" + _PAGE.format("202526") + "/"
        with (
            patch.object(tni, "fetch_soup", return_value=_Soup([href])),
            patch.object(tni, "scrape_file_links", return_value=[{"url": "u"}]) as scrape,
        ):
            assert tni._locate()[1] == "2025/26"
        assert scrape.call_args.args[0] == href

    def test_no_publication_raises(self):
        with (
            patch.object(tni, "fetch_soup", return_value=_Soup(["/articles/other"])),
            pytest.raises(DfEDataNotFoundError, match="No Traineeships publication"),
        ):
            tni._locate()

    def test_hub_failure_raises(self):
        with (
            patch.object(tni, "fetch_soup", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="statistics page"),
        ):
            tni._locate()

    def test_publication_failure_raises(self):
        with (
            patch.object(tni, "fetch_soup", return_value=_Soup([_PAGE.format("202526")])),
            patch.object(tni, "scrape_file_links", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="publication page"),
        ):
            tni._locate()

    def test_no_excel_raises(self):
        with (
            patch.object(tni, "fetch_soup", return_value=_Soup([_PAGE.format("202526")])),
            patch.object(tni, "scrape_file_links", return_value=[]),
            pytest.raises(DfEDataNotFoundError, match="No Excel file"),
        ):
            tni._locate()


class TestValidateData:
    def test_valid(self):
        assert tni.validate_data(pd.DataFrame({"year_start": [2024], "starts": [5.0]}), key=["year_start"])

    def test_empty_duplicate_negative(self):
        with pytest.raises(DfEValidationError, match="empty"):
            tni.validate_data(pd.DataFrame())
        with pytest.raises(DfEValidationError, match="Duplicate"):
            tni.validate_data(pd.DataFrame({"k": [1, 1], "starts": [5.0, 5.0]}), key=["k"])
        with pytest.raises(DfEValidationError, match="Negative"):
            tni.validate_data(pd.DataFrame({"k": [1], "starts": [-5.0]}))


class TestCli:
    @pytest.mark.parametrize(
        "dataset",
        [
            "starts-college",
            "starts-sex",
            "starts-age-group",
            "starts-stem",
            "starts-deprivation",
            "starts-lgd",
            "starts-programme-length",
            "participants-sex",
            "participants-lgd",
            "leaving-reasons",
            "performance",
            "tables",
        ],
    )
    def test_each_dataset(self, serve, dataset):
        url_patch, download_patch = serve()
        with url_patch, download_patch:
            result = CliRunner().invoke(
                cli, ["dfe", "traineeships-ni", "--format", "csv", "--table", dataset, "--force-refresh"]
            )
        assert result.exit_code == 0, result.output
        assert result.output.strip(), result.output

    def test_json_and_save(self, serve, tmp_path):
        url_patch, download_patch = serve()
        out = tmp_path / "out.json"
        with url_patch, download_patch:
            result = CliRunner().invoke(
                cli,
                [
                    "dfe",
                    "traineeships-ni",
                    "--format",
                    "csv",
                    "--table",
                    "starts-sex",
                    "--period",
                    "2025/26",
                    "--export",
                    str(out),
                ],
            )
            as_json = CliRunner().invoke(
                cli, ["dfe", "traineeships-ni", "--format", "csv", "--table", "starts-sex", "--format", "json"]
            )
            as_csv = CliRunner().invoke(
                cli,
                [
                    "dfe",
                    "traineeships-ni",
                    "--format",
                    "csv",
                    "--table",
                    "starts-sex",
                    "--export",
                    str(tmp_path / "o.csv"),
                ],
            )
        assert result.exit_code == 0
        assert pd.read_json(out)["academic_year"].eq("2025/26").all()
        assert as_json.exit_code == 0
        assert as_csv.exit_code == 0

    def test_error_aborts(self):
        with patch.object(tni, "_locate", side_effect=DfEDataNotFoundError("none")):
            result = CliRunner().invoke(cli, ["dfe", "traineeships-ni", "--format", "csv", "--table", "starts-sex"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_tables():
    sex = tni.get_starts_by("sex")
    latest = sex[(sex["academic_year"] == sex["academic_year"].max()) & (sex["sex_code"] == "ALL")]
    assert latest["starts"].iloc[0] > 0
    assert tni.get_workbook_url().endswith(".xlsx")
