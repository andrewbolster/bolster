"""Tests for the bulletin tables of dfe.further_education_activity.

Offline tests build small workbooks in code with the layouts of the real bulletin tables; one light live smoke
test reads the real workbook.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfe import further_education_activity as fea
from bolster.data_sources.dfe._base import DfEDataNotFoundError, DfEValidationError

_YEARS = ["2024/25", "2025/26"]
_CODES = list(fea.COLLEGES)


def _college_rows(title, values=None, header_label="FE College", total_label="FE Sector Total"):
    """A colleges-by-year sheet: title, header, year row, six colleges, total, source and notes."""
    rows = [
        [title, None, None, None, "Back to Index"],
        [header_label, "Academic Year", None, None, None],
        [None, *_YEARS, None, None],
    ]
    for i, code in enumerate(_CODES):
        rows.append([code, *(values[i] if values else [100 + i, 200 + i])])
    rows.append([total_label, 600, 1200])
    rows += [["Source: Consolidated Data Return (CDR)"], ["Notes:"], ["For further details see the metadata."]]
    return rows


def _status_rows():
    rows = [
        ["Table A1: Number of enrolments and students by regulated status (2021/22 to 2025/26)"],
        [None, "Regulated Status", "Academic Year"],
        [None, None, *_YEARS],
    ]
    for metric, triples in (
        ("Number of enrolments", [(50, 60), (900, 910), (950, 970)]),
        ("Number of students", [(40, 45), (500, 520), (530, 560)]),
        ("Enrolments per student", [(1.2, 1.3), (1.8, 1.7), (1.8, 1.7)]),
    ):
        for i, (status, pair) in enumerate(zip(("Non-regulated", "Regulated", "Total"), triples, strict=True)):
            rows.append([metric if i == 0 else None, status, *pair])
    rows.append(["Source: Consolidated Data Return (CDR)"])
    return rows


_PERF_HEADER = [
    "Academic Year",
    "FE College",
    "Final Year Enrolments",
    "Final Year Completers",
    "Retention Rate",
    "Achievements",
    "Achievement Rate",
    "Success Rate",
]


def _perf_rows(suppress_first=False, header=None, college="Belfast Metropolitan College"):
    rows = [
        ["Table A30: Performance rates of final year regulated enrolments by FE College (2021/22 to 2025/26)"],
        header or _PERF_HEADER,
    ]
    for year in _YEARS:
        first = True
        for name in [*fea.COLLEGES.values(), "Total"]:
            label = college if (first and name == "Belfast Metropolitan College") else name
            rates = ["-", "-", "-"] if (suppress_first and first) else [0.9, 0.85, 0.77]
            rows.append([year if first else None, label, 100, 90, rates[0], 80, rates[1], rates[2]])
            first = False
    rows.append(["Source: Consolidated Data Return (CDR)"])
    return rows


def _workbook(tmp_path, overrides=None, extra=None, drop=()):
    """A workbook shaped like the bulletin, with tables under deliberately wrong sheet names."""
    sheets = {
        "Index": [["INDEX OF TABLES"]],
        "Metadata": [["Academic Year"]],
        "S1": _college_rows("Table 1: All enrolments by FE College (2021/22 to 2025/26)"),
        "S2": _college_rows("Table 2: All enrolments by age band and FE College (2021/22 to 2025/26)"),
        "S3": _college_rows("Table 6: All students enrolled by FE College (2021/22 to 2025/26)"),
        "S4": _college_rows("Table 10: Students enrolled on regulated courses by FE College (2021/22 to 2025/26)"),
        "S5": _college_rows("Table 5: Number of qualifications achieved by FE College (2021/22 to 2025/26)"),
        "S6": _status_rows(),
        "S7": _perf_rows(),
        "Empty": [],
    }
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
    path = tmp_path / "bulletin.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def serve(tmp_path):
    """Patch URL discovery and download so readers open a workbook built by ``_workbook``."""

    def _serve(**kwargs):
        path = _workbook(tmp_path, **kwargs)
        return (
            patch.object(fea, "get_bulletin_url", return_value="https://example.org/tables.xlsx"),
            patch.object(fea, "download_file", return_value=path),
        )

    return _serve


def _run(serve, call, **kwargs):
    url_patch, download_patch = serve(**kwargs)
    with url_patch, download_patch:
        return call()


class TestCollegeTables:
    @pytest.mark.parametrize(
        ("getter", "column", "first"),
        [
            (fea.get_college_enrolments, "enrolments", 100),
            (fea.get_college_students, "students", 100),
            (fea.get_college_regulated_students, "regulated_students", 100),
            (fea.get_college_achievements, "achievements", 100),
        ],
    )
    def test_shape(self, serve, getter, column, first):
        df = _run(serve, getter)
        assert list(df.columns) == ["academic_year", "year_start", "college_code", "college", column]
        assert len(df) == 14
        bmc = df[(df["college_code"] == "BMC") & (df["year_start"] == 2024)]
        assert bmc[column].iloc[0] == first
        assert bmc["college"].iloc[0] == "Belfast Metropolitan College"
        total = df[(df["college_code"] == fea.TOTAL_CODE) & (df["year_start"] == 2025)]
        assert total[column].iloc[0] == 1200
        assert total["college"].iloc[0] == "FE Sector Total"

    def test_title_not_sheet_number_selects_table(self, serve):
        """The age-band table, which shares a stem prefix, is not mistaken for the all-enrolments table."""
        values = [[1, 2]] * 6
        df = _run(
            serve,
            fea.get_college_enrolments,
            overrides={"S2": _college_rows("Table 2: All enrolments by age band and FE College", values)},
        )
        assert df["enrolments"].iloc[0] == 100

    def test_suppressed_cell_is_nan_not_zero(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College (2021/22 to 2025/26)")
        rows[3][1] = "-"
        df = _run(serve, fea.get_college_enrolments, overrides={"S1": rows})
        cell = df[(df["college_code"] == "BMC") & (df["year_start"] == 2024)]["enrolments"].iloc[0]
        assert pd.isna(cell)

    def test_blank_cell_is_nan(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[3][2] = None
        df = _run(serve, fea.get_college_enrolments, overrides={"S1": rows})
        assert pd.isna(df[(df["college_code"] == "BMC") & (df["year_start"] == 2025)]["enrolments"].iloc[0])

    def test_blank_spacer_row_is_skipped(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows.insert(5, [None, None, None])
        assert len(_run(serve, fea.get_college_enrolments, overrides={"S1": rows})) == 14

    def test_non_numeric_cell_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[3][1] = "abc"
        with pytest.raises(DfEValidationError, match="non-numeric"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_negative_cell_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[3][1] = -5
        with pytest.raises(DfEValidationError, match="Negative"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_unrecognised_college_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[3][0] = "XYZ"
        with pytest.raises(DfEValidationError, match="Unrecognised FE college"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_missing_college_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        del rows[3]
        with pytest.raises(DfEValidationError, match="does not cover"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_no_data_rows_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")[:3]
        with pytest.raises(DfEValidationError, match="does not cover"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_missing_header_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College", header_label="Provider")
        with pytest.raises(DfEValidationError, match="header"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_header_without_year_row_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")[:2]
        with pytest.raises(DfEValidationError, match="No year row"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_no_year_columns_raises(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[2] = [None, "Total", "Other"]
        with pytest.raises(DfEValidationError, match="No academic-year columns"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_non_consecutive_years_raise(self, serve):
        rows = _college_rows("Table 1: All enrolments by FE College")
        rows[2] = [None, "2022/23", "2025/26"]
        with pytest.raises(DfEValidationError, match="not consecutive"):
            _run(serve, fea.get_college_enrolments, overrides={"S1": rows})

    def test_missing_table_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="all students enrolled by fe college"):
            _run(serve, fea.get_college_students, drop=("S3",))

    def test_duplicate_title_raises(self, serve):
        extra = {"S9": _college_rows("Table 99: All enrolments by FE College (2021/22 to 2025/26)")}
        with pytest.raises(DfEDataNotFoundError, match="several sheets"):
            _run(serve, fea.get_college_enrolments, extra=extra)


class TestRegulatedStatus:
    def test_shape(self, serve):
        df = _run(serve, fea.get_enrolments_and_students_by_regulated_status)
        assert list(df.columns) == [
            "academic_year",
            "year_start",
            "regulated_status",
            "enrolments",
            "students",
            "enrolments_per_student",
        ]
        assert len(df) == 6
        row = df[(df["regulated_status"] == "regulated") & (df["year_start"] == 2025)].iloc[0]
        assert (row["enrolments"], row["students"], row["enrolments_per_student"]) == (910, 520, 1.7)
        assert set(df["regulated_status"]) == {"non_regulated", "regulated", "total"}

    def test_missing_header_raises(self, serve):
        rows = _status_rows()
        rows[1][1] = "Status"
        with pytest.raises(DfEValidationError, match="header"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": rows})

    def test_header_without_year_row_raises(self, serve):
        with pytest.raises(DfEValidationError, match="No year row"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": _status_rows()[:2]})

    def test_unrecognised_row_raises(self, serve):
        rows = _status_rows()
        rows[4][1] = "Mystery"
        with pytest.raises(DfEValidationError, match="Unrecognised row"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": rows})

    def test_missing_metric_raises(self, serve):
        rows = _status_rows()[:6] + [["Source: x"]]
        with pytest.raises(DfEValidationError, match="does not carry"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": rows})

    def test_no_rows_raises(self, serve):
        with pytest.raises(DfEValidationError, match="does not carry"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": _status_rows()[:3]})

    def test_duplicate_row_raises(self, serve):
        rows = _status_rows()
        rows.insert(-1, [None, "Total", 1, 2])
        with pytest.raises(DfEValidationError, match="Duplicate"):
            _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": rows})

    def test_blank_status_row_skipped(self, serve):
        rows = _status_rows()
        rows.insert(5, [None, None, None, None])
        df = _run(serve, fea.get_enrolments_and_students_by_regulated_status, overrides={"S6": rows})
        assert len(df) == 6


class TestPerformance:
    def test_shape(self, serve):
        df = _run(serve, fea.get_college_performance)
        assert list(df.columns) == [
            "academic_year",
            "year_start",
            "college_code",
            "college",
            "final_year_enrolments",
            "final_year_completers",
            "retention_rate",
            "achievements",
            "achievement_rate",
            "success_rate",
        ]
        assert len(df) == 14
        row = df[(df["college_code"] == "SWC") & (df["year_start"] == 2025)].iloc[0]
        assert row["retention_rate"] == 0.9
        assert row["achievements"] == 80
        total = df[df["college_code"] == fea.TOTAL_CODE]
        assert set(total["college"]) == {"FE Sector Total"}

    def test_withheld_rates_are_nan_and_counts_kept(self, serve):
        df = _run(serve, fea.get_college_performance, overrides={"S7": _perf_rows(suppress_first=True)})
        rows = df[(df["college_code"] == "BMC") & (df["year_start"] == 2024)].iloc[0]
        assert rows[["retention_rate", "achievement_rate", "success_rate"]].isna().all()
        assert rows["final_year_enrolments"] == 100
        assert rows["final_year_completers"] == 90

    def test_missing_header_raises(self, serve):
        rows = _perf_rows(header=["Year", "College"])
        with pytest.raises(DfEValidationError, match="header"):
            _run(serve, fea.get_college_performance, overrides={"S7": rows})

    def test_missing_column_raises(self, serve):
        rows = _perf_rows(header=[*_PERF_HEADER[:-1], "Something Else"])
        with pytest.raises(DfEValidationError, match="Success Rate"):
            _run(serve, fea.get_college_performance, overrides={"S7": rows})

    def test_bad_year_raises(self, serve):
        rows = _perf_rows()
        rows[2][0] = "FY24"
        with pytest.raises(DfEValidationError, match="academic year"):
            _run(serve, fea.get_college_performance, overrides={"S7": rows})

    def test_row_without_year_raises(self, serve):
        rows = _perf_rows()
        rows[2][0] = None
        with pytest.raises(DfEValidationError, match="no academic year"):
            _run(serve, fea.get_college_performance, overrides={"S7": rows})

    def test_unknown_college_raises(self, serve):
        with pytest.raises(DfEValidationError, match="Unrecognised FE college"):
            _run(serve, fea.get_college_performance, overrides={"S7": _perf_rows(college="Mystery College")})

    def test_table_without_source_line_still_parses(self, serve):
        rows = _perf_rows()[:-1]
        assert len(_run(serve, fea.get_college_performance, overrides={"S7": rows})) == 14

    def test_blank_college_row_skipped(self, serve):
        rows = _perf_rows()
        rows.insert(4, [None, None, None])
        assert len(_run(serve, fea.get_college_performance, overrides={"S7": rows})) == 14

    def test_missing_table_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="performance rates"):
            _run(serve, fea.get_college_performance, drop=("S7",))


class TestListTables:
    def test_lists_table_sheets_only(self, serve):
        df = _run(serve, fea.list_bulletin_tables)
        assert list(df.columns) == ["sheet", "title"]
        assert len(df) == 7
        assert "Index" not in set(df["sheet"])
        assert df["title"].str.startswith("Table").all()

    def test_no_tables_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="no table sheets"):
            _run(
                serve, fea.list_bulletin_tables, overrides={"S1": [], "S2": [], "S3": []}, drop=("S4", "S5", "S6", "S7")
            )


class _Soup:
    def __init__(self, hrefs):
        self._hrefs = hrefs

    def find_all(self, name, href=True):
        return [{"href": h} for h in self._hrefs]


_PUB = "/publications/further-education-sector-activity-northern-ireland-{}"


class TestBulletinUrl:
    def test_picks_latest_edition_and_first_workbook(self):
        hrefs = [
            _PUB.format("202021-202425"),
            "/articles/other",
            _PUB.format("202122-202526"),
            "/articles/further-education-sector-activity-northern-ireland-historical",
        ]
        with (
            patch.object(fea, "fetch_soup", return_value=_Soup(hrefs)),
            patch.object(
                fea, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}, {"url": "https://x/b.xlsx"}]
            ) as scrape,
        ):
            assert fea.get_bulletin_url() == "https://x/a.xlsx"
        assert scrape.call_args.args[0] == "https://www.economy-ni.gov.uk" + _PUB.format("202122-202526")

    def test_absolute_publication_link(self):
        href = "https://www.economy-ni.gov.uk" + _PUB.format("202122-202526") + "/"
        with (
            patch.object(fea, "fetch_soup", return_value=_Soup([href])),
            patch.object(fea, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}]) as scrape,
        ):
            fea.get_bulletin_url()
        assert scrape.call_args.args[0] == href

    def test_no_publication_raises(self):
        with (
            patch.object(fea, "fetch_soup", return_value=_Soup(["/articles/other"])),
            pytest.raises(DfEDataNotFoundError, match="No FE Sector Activity publication"),
        ):
            fea.get_bulletin_url()

    def test_hub_failure_raises(self):
        with (
            patch.object(fea, "fetch_soup", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="Could not read the FE college statistics page"),
        ):
            fea.get_bulletin_url()

    def test_publication_failure_raises(self):
        with (
            patch.object(fea, "fetch_soup", return_value=_Soup([_PUB.format("202122-202526")])),
            patch.object(fea, "scrape_file_links", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="Could not read the FE Sector Activity publication page"),
        ):
            fea.get_bulletin_url()

    def test_no_workbook_raises(self):
        with (
            patch.object(fea, "fetch_soup", return_value=_Soup([_PUB.format("202122-202526")])),
            patch.object(fea, "scrape_file_links", return_value=[]),
            pytest.raises(DfEDataNotFoundError, match="No Excel file"),
        ):
            fea.get_bulletin_url()


class TestCli:
    @pytest.mark.parametrize(
        "dataset",
        [
            "college-enrolments",
            "college-students",
            "college-regulated-students",
            "college-achievements",
            "college-regulated-status",
            "college-performance",
        ],
    )
    def test_college_datasets(self, serve, dataset):
        url_patch, download_patch = serve()
        with url_patch, download_patch:
            result = CliRunner().invoke(
                cli, ["dfe", "further-education-activity", "--format", "csv", "--dataset", dataset, "--force-refresh"]
            )
        assert result.exit_code == 0, result.output
        assert "academic_year" in result.output

    def test_missing_workbook_aborts(self):
        with patch.object(fea, "get_bulletin_url", side_effect=DfEDataNotFoundError("none")):
            result = CliRunner().invoke(
                cli, ["dfe", "further-education-activity", "--format", "csv", "--dataset", "college-performance"]
            )
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_college_performance():
    df = fea.get_college_performance(force_refresh=True)
    assert set(df["college_code"]) == {*fea.COLLEGES, fea.TOTAL_CODE}
    assert df["year_start"].max() >= 2025
    assert df["retention_rate"].dropna().between(0, 1).all()
