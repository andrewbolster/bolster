"""Tests for the bulletin tables of dfe.apprenticeships_ni.

Offline tests build small workbooks in code with the layouts of the real bulletin tables; one light live smoke
test reads the real workbook.
"""

from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfe import apprenticeships_ni as ani
from bolster.data_sources.dfe._base import DfEDataNotFoundError, DfEValidationError
from bolster.utils.geography import lgd_name

_DISTRICTS = [lgd_name(f"N09{i:06d}") for i in range(1, 12)]
_CONSTITUENCIES = [f"Constituency {i}" for i in range(18)]
_ANNOTATION = "An annotation is used in these tables: [p] is part year, until end April 2026"
_QUARTERS = ["Aug-Oct 25", "Nov-Jan 26", "Feb-Apr 26"]
_PARTICIPANT_HEADER = [
    f"{level} {sex}" for level in ("Overall", "Level 2", "Level 2/3", "Level 3") for sex in ("Total", "Male", "Female")
]


def _starts_level_rows(header=None, years=("2024/25", "2025/26 [p]"), cell=100):
    rows = [
        ["Table 1.2: ApprenticeshipsNI Starts by Level (2019/20 to 2025/26)"],
        ["This worksheet contains 1 table."],
        [_ANNOTATION],
        header or ["Academic Year", "Total", "Level 2", "Level 2/3", "Level 3"],
    ]
    for i, year in enumerate(years):
        rows.append([year, cell + 10 * i, 40, 10, 50])
    return rows


_PROVIDER_HEADER = [
    "Academic Year",
    "Level 2 Non-FE College",
    "Level 2 FE College",
    "Level 2 Total",
    "Level 2/3 Non-FE College",
    "Level 2/3 FE College",
    "Level 2/3 Total",
    "Level 3 Non-FE College",
    "Level 3 FE College",
    "Level 3 Total",
    "Total Non-FE College",
    "Total FE College",
    "Overall Total",
]


def _provider_rows(header=None, years=("2024/25", "2025/26 [p]")):
    rows = [
        ["Table 1.3: ApprenticeshipsNI Starts by Level and Type of Provider (2019/20 to 2025/26)"],
        [_ANNOTATION],
        header or _PROVIDER_HEADER,
    ]
    for year in years:
        rows.append([year, *range(1, 12), 12])
    rows.append(["Source: Trainee and Apprentice Management System"])
    return rows


def _quarterly_rows(header=None, quarters=_QUARTERS, first_value=1000, blank_after=True):
    rows = [
        ["Table 2.1: All Participants on ApprenticeshipsNI by Sex (August 2019 to April 2026)"],
        ["This worksheet contains 1 table."],
        header or ["Quarter", *_PARTICIPANT_HEADER],
    ]
    for i, quarter in enumerate(quarters):
        rows.append([quarter, *[first_value + i + j for j in range(12)]])
    if blank_after:
        rows += [[None], ["Stray text below the table"]]
    return rows


def _geography_rows(title, first_label, names, header=None, suppress=False, unknown="Unknown"):
    rows = [
        [title],
        ["This worksheet contains 1 table."],
        ["'Unknown' includes those clients for whom postcode is not known."],
        header or [first_label, "Level 2", "Level 2/3", "Level 3", "Total"],
    ]
    for i, name in enumerate(names):
        rows.append([name, 10 + i, 1, 20 + i, 31 + i])
    rows.append([unknown, "-" if suppress else 5, 0, 6, 11])
    rows.append(["Total", 500, 20, 600, 1120])
    return rows


def _lgd_rows(**kwargs):
    names = kwargs.pop("names", _DISTRICTS)
    return _geography_rows(
        "Table 2.4: All Participants on ApprenticeshipsNI by Local Government District (April 2026)",
        "Local Government District",
        names,
        **kwargs,
    )


def _constituency_rows(**kwargs):
    names = kwargs.pop("names", _CONSTITUENCIES)
    title = kwargs.pop(
        "title", "Table 2.5: All Participants on ApprenticeshipsNI by Parliamentary Constituency (April 2026)"
    )
    return _geography_rows(title, "Parliamentary Constituency", names, **kwargs)


def _workbook(tmp_path, overrides=None, extra=None, drop=()):
    """A workbook shaped like the bulletin, with tables under deliberately wrong sheet names."""
    sheets = {
        "Cover sheet": [["ApprenticeshipsNI Bulletin Statistical Tables"]],
        "S1": _starts_level_rows(),
        "S2": _provider_rows(),
        "S3": [["Table 1.1: ApprenticeshipsNI Starts by Age and Gender (2019/20 to 2025/26), [note 1]"]],
        "S4": _quarterly_rows(),
        "S5": _lgd_rows(),
        "S6": _constituency_rows(),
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
            patch.object(ani, "get_bulletin_url", return_value="https://example.org/tables.xlsx"),
            patch.object(ani, "download_file", return_value=path),
        )

    return _serve


def _run(serve, call, **kwargs):
    url_patch, download_patch = serve(**kwargs)
    with url_patch, download_patch:
        return call()


class TestStartsByLevel:
    def test_shape_and_part_year(self, serve):
        df = _run(serve, ani.get_bulletin_starts_by_level)
        assert list(df.columns) == ["academic_year", "year_start", "part_year", "level_code", "level", "starts"]
        assert len(df) == 8
        assert set(df["level_code"]) == {"All", "Level2", "Level2-3", "Level3"}
        latest = df[df["academic_year"] == "2025/26"]
        assert latest["part_year"].all()
        assert not df[df["academic_year"] == "2024/25"]["part_year"].any()
        assert df[(df["academic_year"] == "2025/26") & (df["level_code"] == "All")]["starts"].iloc[0] == 110.0

    def test_suppressed_is_nan_never_zero(self, serve):
        rows = _starts_level_rows()
        rows[4][2] = "-"
        rows[5][3] = "#"
        df = _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})
        assert df["starts"].isna().sum() == 2
        assert (df["starts"].dropna() > 0).all()

    def test_found_by_title_with_notes_and_other_period(self, serve):
        rows = _starts_level_rows()
        rows[0] = ["Table 9.9: ApprenticeshipsNI Starts by Level (2020/21 to 2026/27), [notes 1, 3]"]
        df = _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})
        assert len(df) == 8

    def test_missing_table_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="No table titled"):
            _run(serve, ani.get_bulletin_starts_by_level, drop=("S1",))

    def test_duplicate_title_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="matches several sheets"):
            _run(serve, ani.get_bulletin_starts_by_level, extra={"Dup": _starts_level_rows()})

    def test_missing_header_raises(self, serve):
        rows = _starts_level_rows(header=["Year", "Total", "Level 2", "Level 2/3", "Level 3"])
        with pytest.raises(DfEValidationError, match="header row"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_wrong_column_count_raises(self, serve):
        rows = _starts_level_rows(header=["Academic Year", "Total", "Level 2", "Level 3"])
        with pytest.raises(DfEValidationError, match="expected 4"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    @pytest.mark.parametrize("label", ["Level 4", "Overall"])
    def test_unrecognised_level_raises(self, serve, label):
        rows = _starts_level_rows(header=["Academic Year", "Total", "Level 2", "Level 2/3", label])
        with pytest.raises(DfEValidationError, match="Unrecognised level column"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_bad_year_raises(self, serve):
        rows = _starts_level_rows(years=("2024/25", "next year"))
        with pytest.raises(DfEValidationError, match="Unrecognised academic year"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_year_gap_raises(self, serve):
        rows = _starts_level_rows(years=("2022/23", "2025/26 [p]"))
        with pytest.raises(DfEValidationError, match="not consecutive"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_duplicate_year_raises(self, serve):
        rows = _starts_level_rows(years=("2024/25", "2024/25"))
        with pytest.raises(DfEValidationError, match="not consecutive"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_no_rows_raises(self, serve):
        rows = _starts_level_rows(years=())
        with pytest.raises(DfEValidationError, match="No data rows"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_text_cell_raises(self, serve):
        rows = _starts_level_rows()
        rows[4][1] = "about 100"
        with pytest.raises(DfEValidationError, match="non-numeric"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_negative_raises(self, serve):
        rows = _starts_level_rows()
        rows[4][1] = -3
        with pytest.raises(DfEValidationError, match="Negative value"):
            _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})

    def test_blank_cell_is_nan(self, serve):
        rows = _starts_level_rows()
        rows[4][1] = None
        df = _run(serve, ani.get_bulletin_starts_by_level, overrides={"S1": rows})
        assert df["starts"].isna().sum() == 1


class TestStartsByProvider:
    def test_shape(self, serve):
        df = _run(serve, ani.get_bulletin_starts_by_provider)
        assert list(df.columns) == [
            "academic_year",
            "year_start",
            "part_year",
            "level_code",
            "level",
            "provider_code",
            "starts",
        ]
        assert len(df) == 24
        assert set(df["provider_code"]) == {"FE", "NON_FE", "ALL"}
        overall = df[(df["level_code"] == "All") & (df["provider_code"] == "ALL") & (df["academic_year"] == "2024/25")]
        assert overall["starts"].tolist() == [12.0]

    def test_source_row_ends_table(self, serve):
        rows = _provider_rows()
        rows.append(["2026/27", *range(12)])
        df = _run(serve, ani.get_bulletin_starts_by_provider, overrides={"S2": rows})
        assert "2026/27" not in set(df["academic_year"])

    def test_unrecognised_column_raises(self, serve):
        header = [*_PROVIDER_HEADER[:-1], "Grand Total"]
        with pytest.raises(DfEValidationError, match="Unrecognised level and provider column"):
            _run(serve, ani.get_bulletin_starts_by_provider, overrides={"S2": _provider_rows(header=header)})

    def test_column_count_raises(self, serve):
        with pytest.raises(DfEValidationError, match="expected 12"):
            _run(
                serve,
                ani.get_bulletin_starts_by_provider,
                overrides={"S2": _provider_rows(header=_PROVIDER_HEADER[:-1])},
            )

    def test_duplicate_column_raises(self, serve):
        header = [*_PROVIDER_HEADER[:-2], "Total Total", "Overall Total"]
        with pytest.raises(DfEValidationError, match="Duplicate rows"):
            _run(serve, ani.get_bulletin_starts_by_provider, overrides={"S2": _provider_rows(header=header)})


class TestQuarterly:
    def test_shape(self, serve):
        df = _run(serve, ani.get_participants_by_quarter)
        assert list(df.columns) == ["quarter", "quarter_end_month", "level_code", "level", "sex_code", "participants"]
        assert len(df) == 36
        assert df["quarter_end_month"].tolist()[0] == "2025-10"
        assert df["quarter_end_month"].tolist()[-1] == "2026-04"
        assert set(df["sex_code"]) == {"ALL", "M", "F"}
        assert "Stray text below the table" not in set(df["quarter"])
        first = df[(df["quarter"] == "Aug-Oct 25") & (df["level_code"] == "All") & (df["sex_code"] == "M")]
        assert first["participants"].tolist() == [1001.0]

    def test_suppressed_is_nan(self, serve):
        rows = _quarterly_rows()
        rows[3][2] = "-"
        df = _run(serve, ani.get_participants_by_quarter, overrides={"S4": rows})
        assert df["participants"].isna().sum() == 1

    @pytest.mark.parametrize("label", ["Spring 26", "Fob-Apr 26", "Feb-Foo 26"])
    def test_unrecognised_quarter_raises(self, serve, label):
        rows = _quarterly_rows(quarters=[*_QUARTERS[:2], label])
        with pytest.raises(DfEValidationError, match="Unrecognised quarter"):
            _run(serve, ani.get_participants_by_quarter, overrides={"S4": rows})

    def test_quarter_span_raises(self, serve):
        rows = _quarterly_rows(quarters=[*_QUARTERS[:2], "Jan-Apr 26"])
        with pytest.raises(DfEValidationError, match="three months"):
            _run(serve, ani.get_participants_by_quarter, overrides={"S4": rows})

    def test_quarter_gap_raises(self, serve):
        rows = _quarterly_rows(quarters=["Aug-Oct 25", "Feb-Apr 26"])
        with pytest.raises(DfEValidationError, match="not consecutive"):
            _run(serve, ani.get_participants_by_quarter, overrides={"S4": rows})

    def test_quarter_across_year_end_is_consecutive(self, serve):
        rows = _quarterly_rows(quarters=["Aug-Oct 25", "Nov-Jan 26"])
        df = _run(serve, ani.get_participants_by_quarter, overrides={"S4": rows})
        assert df["quarter_end_month"].iloc[-1] == "2026-01"

    def test_unrecognised_column_raises(self, serve):
        header = ["Quarter", *_PARTICIPANT_HEADER[:-1], "Level 3 Other"]
        with pytest.raises(DfEValidationError, match="Unrecognised level and sex column"):
            _run(serve, ani.get_participants_by_quarter, overrides={"S4": _quarterly_rows(header=header)})

    def test_column_count_raises(self, serve):
        header = ["Quarter", *_PARTICIPANT_HEADER[:-1]]
        with pytest.raises(DfEValidationError, match="expected 12"):
            _run(serve, ani.get_participants_by_quarter, overrides={"S4": _quarterly_rows(header=header)})


class TestGeography:
    def test_lgd_shape_and_codes(self, serve):
        df = _run(serve, ani.get_participants_by_lgd)
        assert list(df.columns) == ["reference_month", "lgd_code", "lgd", "level_code", "level", "participants"]
        assert set(df["reference_month"]) == {"2026-04"}
        assert len(df) == 13 * 4
        assert {"N92000002", "Unknown", "N09000003"} <= set(df["lgd_code"])
        assert df[df["lgd_code"] == "N92000002"]["lgd"].iloc[0] == "Northern Ireland"
        belfast = df[(df["lgd_code"] == "N09000003") & (df["level_code"] == "All")]
        assert belfast["lgd"].tolist() == ["Belfast"]

    def test_lgd_label_spelling_resolves_to_code(self, serve):
        names = [n.replace(" and ", " & ") for n in _DISTRICTS]
        df = _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(names=names)})
        assert set(df["lgd_code"]) - {"N92000002", "Unknown"} == {f"N09{i:06d}" for i in range(1, 12)}

    def test_suppressed_is_nan_never_zero(self, serve):
        df = _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(suppress=True)})
        unknown = df[(df["lgd_code"] == "Unknown") & (df["level_code"] == "Level2")]
        assert unknown["participants"].isna().all()
        zero = df[(df["lgd_code"] == "Unknown") & (df["level_code"] == "Level2-3")]
        assert zero["participants"].tolist() == [0.0]

    def test_unrecognised_district_raises(self, serve):
        names = [*_DISTRICTS[:-1], "Atlantis"]
        with pytest.raises(DfEValidationError, match="Unrecognised district 'Atlantis'"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(names=names)})

    def test_missing_district_raises(self, serve):
        with pytest.raises(DfEValidationError, match="Expected 11 districts"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(names=_DISTRICTS[:-1])})

    def test_wrong_columns_raise(self, serve):
        header = ["Local Government District", "Level 2", "Level 3", "Total"]
        with pytest.raises(DfEValidationError, match="expected"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(header=header)})

    def test_no_reference_month_raises(self, serve):
        rows = _lgd_rows()
        rows[0] = ["Table 2.4: All Participants on ApprenticeshipsNI by Local Government District"]
        with pytest.raises(DfEValidationError, match="No reference month"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": rows})

    def test_bad_reference_month_raises(self, serve):
        rows = _lgd_rows()
        rows[0] = ["Table 2.4: All Participants on ApprenticeshipsNI by Local Government District (Smarch 2026)"]
        with pytest.raises(DfEValidationError, match="No reference month"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": rows})

    def test_duplicate_district_raises(self, serve):
        names = [*_DISTRICTS[:-1], _DISTRICTS[0]]
        with pytest.raises(DfEValidationError, match="Duplicate rows"):
            _run(serve, ani.get_participants_by_lgd, overrides={"S5": _lgd_rows(names=names)})

    def test_constituency_shape(self, serve):
        df = _run(serve, ani.get_participants_by_constituency)
        assert list(df.columns) == ["reference_month", "constituency", "level_code", "level", "participants"]
        assert len(df) == 20 * 4
        assert {"Northern Ireland", "Unknown", "Constituency 0"} <= set(df["constituency"])
        assert "Total" not in set(df["constituency"])

    def test_constituency_count_raises(self, serve):
        with pytest.raises(DfEValidationError, match="Expected 18 constituencies"):
            _run(
                serve,
                ani.get_participants_by_constituency,
                overrides={"S6": _constituency_rows(names=_CONSTITUENCIES[:-1])},
            )


class TestListTables:
    def test_lists_table_sheets_only(self, serve):
        df = _run(serve, ani.list_bulletin_tables)
        assert list(df.columns) == ["sheet", "title"]
        assert len(df) == 6
        assert "Cover sheet" not in set(df["sheet"])
        assert df["title"].str.startswith("Table").all()

    def test_no_tables_raises(self, serve):
        with pytest.raises(DfEDataNotFoundError, match="no table sheets"):
            _run(
                serve,
                ani.list_bulletin_tables,
                overrides={"S1": [], "S2": [], "S4": [], "S5": [], "S6": []},
                drop=("S3",),
            )


class _Soup:
    def __init__(self, hrefs):
        self._hrefs = hrefs

    def find_all(self, name, href=True):
        return [{"href": h} for h in self._hrefs]


_PUB = "/publications/apprenticeshipsni-statistics-{}"


class TestBulletinUrl:
    def test_picks_latest_edition_and_first_workbook(self):
        hrefs = [
            _PUB.format("august-2019-january-2026"),
            _PUB.format("august-2019-april-2026"),
            _PUB.format("august-2019-october-2025"),
            _PUB.format("august-2019-smarch-2027"),
            "/publications/apprenticeshipsni-ad-hoc-tables",
        ]
        with (
            patch.object(ani, "fetch_soup", return_value=_Soup(hrefs)),
            patch.object(
                ani, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}, {"url": "https://x/b.xlsx"}]
            ) as scrape,
        ):
            assert ani.get_bulletin_url() == "https://x/a.xlsx"
        assert scrape.call_args.args[0] == "https://www.economy-ni.gov.uk" + _PUB.format("august-2019-april-2026")

    def test_absolute_publication_link(self):
        href = "https://www.economy-ni.gov.uk" + _PUB.format("august-2019-april-2026") + "/"
        with (
            patch.object(ani, "fetch_soup", return_value=_Soup([href])),
            patch.object(ani, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx"}]) as scrape,
        ):
            ani.get_bulletin_url()
        assert scrape.call_args.args[0] == href

    def test_no_publication_raises(self):
        with (
            patch.object(ani, "fetch_soup", return_value=_Soup(["/articles/other"])),
            pytest.raises(DfEDataNotFoundError, match="No ApprenticeshipsNI statistics publication"),
        ):
            ani.get_bulletin_url()

    def test_hub_failure_raises(self):
        with (
            patch.object(ani, "fetch_soup", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="Could not read the ApprenticeshipsNI statistics page"),
        ):
            ani.get_bulletin_url()

    def test_publication_failure_raises(self):
        with (
            patch.object(ani, "fetch_soup", return_value=_Soup([_PUB.format("august-2019-april-2026")])),
            patch.object(ani, "scrape_file_links", side_effect=RuntimeError("boom")),
            pytest.raises(DfEDataNotFoundError, match="Could not read the ApprenticeshipsNI publication page"),
        ):
            ani.get_bulletin_url()

    def test_no_workbook_raises(self):
        with (
            patch.object(ani, "fetch_soup", return_value=_Soup([_PUB.format("august-2019-april-2026")])),
            patch.object(ani, "scrape_file_links", return_value=[]),
            pytest.raises(DfEDataNotFoundError, match="No Excel file"),
        ):
            ani.get_bulletin_url()


class TestCli:
    @pytest.mark.parametrize(
        ("dataset", "column"),
        [
            ("bulletin-starts-level", "starts"),
            ("bulletin-starts-provider", "provider_code"),
            ("bulletin-quarterly", "quarter"),
            ("bulletin-lgd", "lgd_code"),
            ("bulletin-constituency", "constituency"),
        ],
    )
    def test_bulletin_datasets(self, serve, dataset, column):
        url_patch, download_patch = serve()
        with url_patch, download_patch:
            result = CliRunner().invoke(
                cli, ["dfe", "apprenticeships-ni", "--format", "csv", "--table", dataset, "--force-refresh"]
            )
        assert result.exit_code == 0, result.output
        assert column in result.output

    def test_missing_workbook_aborts(self):
        with patch.object(ani, "get_bulletin_url", side_effect=DfEDataNotFoundError("none")):
            result = CliRunner().invoke(
                cli, ["dfe", "apprenticeships-ni", "--format", "csv", "--table", "bulletin-lgd"]
            )
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_bulletin_tables():
    lgd = ani.get_participants_by_lgd(force_refresh=True)
    totals = lgd[(lgd["lgd_code"] == ani.NI_CODE) & (lgd["level_code"] == "All")]["participants"]
    quarterly = ani.get_participants_by_quarter()
    latest = quarterly[(quarterly["level_code"] == "All") & (quarterly["sex_code"] == "ALL")].iloc[-1]
    assert latest["participants"] == totals.iloc[0]
    starts = ani.get_bulletin_starts_by_level()
    assert starts["year_start"].max() >= 2025
    assert isinstance(pd.Timestamp(latest["quarter_end_month"] + "-01"), pd.Timestamp)
