"""Tests for DfC Personal Independence Payment statistics.

Offline tests build small workbooks that mirror the layout of the published ones (an ODS in the
current layout, and an XLSX in the 2023 layout where the district table is numbered differently), so
parsing, title-based table lookup, suppression handling and the ``history`` walk run without a
network. One light live smoke test follows the repo's integration-test style.
"""

import math

import openpyxl
import pandas as pd
import pytest

from bolster.data_sources.dfc import personal_independence_payment as pip

_LGD_ROWS = [
    ["Antrim and Newtownabbey", "8,790", "7%", "16,340", "7%"],
    ["Ards and North Down", "9,210", "8%", "16,680", "7%"],
    ["Armagh City, Banbridge and Craigavon", "12,290", "10%", "23,660", "10%"],
    ["Belfast", "26,520", "22%", "52,080", "23%"],
    ["Causeway Coast and Glens", "9,400", "8%", "17,020", "7%"],
    ["Derry City and Strabane", "13,850", "12%", "25,900", "11%"],
    ["Fermanagh and Omagh", "6,090", "5%", "13,790", "6%"],
    ["Lisburn and Castlereagh", "7,210", "6%", "13,270", "6%"],
    ["Mid Ulster", "7,470", "6%", "15,570", "7%"],
    ["Mid and East Antrim", "8,610", "7%", "15,350", "7%"],
    ["Newry, Mourne and Down", "10,420", "9%", "21,110", "9%"],
    ["Not Listed", "380", "0%", "630", "0%"],
    ["Total", "120,230", "100%", "231,390", "100%"],
]
_LGD_HEADER = ["Local Government District", "New Claims", "% of New Claims", "Total Claims", "% of Total Claims"]
_AGE_HEADER = ["Age Band (years)", "Female", "Male", "Total"]
_AGE_ROWS = [
    ["(a) 16-24", "7,760", "11,440", "19,200"],
    ["(b) 25-34", "11,750", "12,240", "23,990"],
    ["(c) 35-44", "18,080", "14,940", "33,020"],
    ["(d) 45-54", "22,790", "17,420", "40,200"],
    ["(e) 55-65", "39,580", "30,830", "70,410"],
    ["(f) 66+", "24,370", "20,210", "44,570"],
    ["Total", "124,330", "107,060", "231,390"],
]


def _front_matter(title, subtitle):
    return [[title], [subtitle], ["This worksheet contains one table."], ["Link to Contents Page"]]


def _snapshot_sheet(number, title, subtitle, header, rows):
    return (f"Table_{number}", _front_matter(f"Table {number}: {title}", subtitle) + [header] + rows)


def _write_ods(path, sheets):
    """Write ``[(name, rows)]`` as an ODS workbook (cells are plain text, as in the published files)."""
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets:
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, header=False, index=False)


def _write_xlsx(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)


def _current_sheets(lgd_number=9):
    series_head = ["Date"]
    return [
        ("Contents", [["Personal Independence Payment (PIP) NI Statistics - August 2026"]]),
        _snapshot_sheet(
            1,
            "PIP Registrations by Rules Employed (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules Registrations", "SREL Registrations", "Total Registrations"],
            [["Jul 2026", "2,900", "20", "2,920"], ["Aug 2026", "2,770", "40", "2,800"]],
        ),
        _snapshot_sheet(
            2,
            "PIP Clearances by Rules Employed (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules Clearances", "SREL Clearances", "Total Clearances"],
            [["Aug 2026", "1", "1", "2"]],
        ),
        _snapshot_sheet(
            3,
            "PIP Clearances Summary: Award Outcomes and Clearance Times (weeks registration to clearance)",
            "(5-year Time Series), September 2021 to August 2026",
            series_head
            + [
                "Claims Awarded",
                "Claims Disallowed",
                "Claims Withdrawn",
                "Clearances Total",
                "Average Weeks to Clear (registration to clearance)",
            ],
            [["Jul 2026", "890", "1,560", "110", "2,560", "20"], ["Aug 2026", "830", "1,680", "-", "2,550", "21"]],
        ),
        _snapshot_sheet(
            5,
            "PIP Award Rates (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules, New Claims (Including Withdrawn)", "ALL Claims (Excluding Withdrawn)"],
            [["Jul 2026", "30%", "36%"], ["Aug 2026", "29%", "33%"]],
        ),
        _snapshot_sheet(
            6,
            "PIP Claims in Payment by Level of Award - All Claims (5-year Time Series)",
            "September 2021 to August 2026 [note 2]",
            series_head + ["Enhanced DL & Enhanced Mob", "Standard DL Only", "Total"],
            [["Jul 2026", "97,380", "26,190", "230,880"], ["Aug 2026", "97,500", "26,320", "231,390"]],
        ),
        _snapshot_sheet(
            7, "PIP Claims in Payment by Age and Gender", "at 31 August 2026 [note 11]", _AGE_HEADER, _AGE_ROWS
        ),
        _snapshot_sheet(
            lgd_number,
            "PIP Claims in Payment by Local Government District",
            "at 31 August 2026 [note 12]",
            _LGD_HEADER,
            _LGD_ROWS,
        ),
    ]


@pytest.fixture
def current_ods(tmp_path):
    path = tmp_path / "current.ods"
    _write_ods(path, _current_sheets())
    return path


class TestTitleLookup:
    def test_district_table_found_by_title_whatever_its_number(self, tmp_path):
        """The 2023 workbooks number the district table 25 and put it behind a differently named sheet."""
        path = tmp_path / "feb2023.xlsx"
        header = [
            "Local Government District",
            "New Claims",
            "% of New Claims",
            "Reassessment Claims",
            "% of Reassessment Claims",
            "Total Claims",
            "% of Total Claims",
        ]
        rows = [[r[0], r[1], 0.07, 100, 0.1, r[3].replace(",", ""), 0.07] for r in _LGD_ROWS[:-2]]
        rows.append(["Not Listed", 190, 0, 190, 0, 190, 0])
        rows.append(["Total", 1, 1, 1, 1, "231390", 1])
        _write_xlsx(
            path,
            [
                (
                    "Table 24",
                    _front_matter("Table 24: PIP Claims in Payment by Age and Gender,", "as at 28 February 2023"),
                ),
                (
                    "Table 25",
                    _front_matter(
                        "Table 25: PIP Claims in Payment by Local Government District and DLA Reassessment Indicator",
                        "as at 28 February 2023 [note 18]",
                    )
                    + [header]
                    + rows,
                ),
            ],
        )
        sheets = pip.read_sheets(path)
        table = pip.find_table(sheets, pip._TITLE_LGD, "2023-02", "district")
        df = pip.parse_lgd_table(table, "2023-02")
        assert df["as_at"].iloc[0] == pd.Timestamp("2023-02-28")
        assert df.loc[df["lgd_name"] == "Belfast", "total_claims"].iloc[0] == 52080
        assert df.loc[df["lgd_name"] == "Belfast", "reassessment_claims"].iloc[0] == 100
        assert df.attrs["published_total"] == 231390

    def test_same_title_different_table_number_in_ods(self, tmp_path):
        a, b = tmp_path / "a.ods", tmp_path / "b.ods"
        _write_ods(a, _current_sheets(lgd_number=9))
        _write_ods(b, _current_sheets(lgd_number=25))
        frames = []
        for path in (a, b):
            sheets = pip.read_sheets(path)
            frames.append(pip.parse_lgd_table(pip.find_table(sheets, pip._TITLE_LGD, "x", "district"), "x"))
        pd.testing.assert_frame_equal(frames[0], frames[1])

    def test_missing_table_names_release(self, current_ods):
        sheets = [s for s in pip.read_sheets(current_ods) if s[0] != "Table_9"]
        with pytest.raises(pip.PIPTableNotFoundError, match="2022-11"):
            pip.find_table(sheets, pip._TITLE_LGD, "2022-11", "claims by district")

    def test_ambiguous_title_raises(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        sheets.append(("Dup", [["Table 99: PIP Claims in Payment by Local Government District"]]))
        with pytest.raises(pip.PIPTableNotFoundError, match="several"):
            pip.find_table(sheets, pip._TITLE_LGD, "x", "district")

    def test_development_prefix_is_ignored(self):
        rows = [["Official statistics in development - Table 15: PIP claims award review outcome rates"]]
        assert pip._title_of(rows) == "pip claims award review outcome rates"


class TestParsing:
    def test_read_sheets_handles_ods_and_xlsx(self, current_ods, tmp_path):
        xlsx = tmp_path / "x.xlsx"
        _write_xlsx(xlsx, [("S", [["a", 1], ["b", 2.0]])])
        assert pip.read_sheets(xlsx)[0][1] == [["a", "1"], ["b", "2"]]
        assert {name for name, _ in pip.read_sheets(current_ods)} >= {"Table_9", "Table_7"}

    def test_lgd_frame(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        df = pip.parse_lgd_table(pip.find_table(sheets, pip._TITLE_LGD, "2026-08", "district"), "2026-08")
        assert list(df.columns) == [
            "release",
            "as_at",
            "district",
            "lgd_name",
            "new_claims",
            "reassessment_claims",
            "total_claims",
        ]
        assert set(df["lgd_name"].dropna()) == set(pip.LGD_NAMES)
        assert len(df) == 12 and df["lgd_name"].isna().sum() == 1
        assert df["reassessment_claims"].isna().all()
        assert pip.validate_data(df)

    def test_age_frame(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        df = pip.parse_age_sex_table(pip.find_table(sheets, pip._TITLE_AGE_SEX, "2026-08", "age"), "2026-08")
        assert list(df["age_band"]) == ["16-24", "25-34", "35-44", "45-54", "55-65", "66+"]
        assert df["total"].sum() == 231390
        assert pip.validate_data(df)

    def test_unknown_district_raises(self):
        rows = _front_matter("Table 9: PIP Claims in Payment by Local Government District", "at 31 August 2026") + [
            _LGD_HEADER,
            ["Atlantis", "1", "0%", "1", "0%"],
        ]
        with pytest.raises(pip.PIPDataError, match="Atlantis"):
            pip.parse_lgd_table(rows, "x")

    def test_missing_district_raises(self):
        rows = _front_matter("Table 9: PIP Claims in Payment by Local Government District", "at 31 August 2026") + [
            _LGD_HEADER,
            ["Belfast", "1", "0%", "1", "0%"],
            ["Total", "1", "0%", "1", "0%"],
        ]
        with pytest.raises(pip.PIPDataError, match="missing districts"):
            pip.parse_lgd_table(rows, "x")

    def test_suppression_symbols_become_nan(self):
        for symbol in ("-", "*", "[x]", "[c]", "", "..", "N/A"):
            assert math.isnan(pip.parse_count(symbol))
        assert pip.parse_count("1,230 [note 3]") == 1230
        assert pip.parse_count("33%") == 33.0

    def test_unrecognised_cell_raises(self):
        with pytest.raises(pip.PIPDataError):
            pip.parse_count("about 10")

    def test_normalise_lgd(self):
        assert pip.normalise_lgd("Newry, Mourne & Down") == "Newry, Mourne and Down"
        assert pip.normalise_lgd("BELFAST") == "Belfast"

    def test_as_at_missing_raises(self):
        with pytest.raises(pip.PIPDataError):
            pip.parse_as_at([["Table 9"], ["no date"]], "x")

    def test_as_at_two_digit_year(self):
        assert pip.parse_as_at([["t"], ["as at 28 February 23"]], "x") == pd.Timestamp("2023-02-28")


class TestPublicApi:
    @pytest.fixture
    def offline(self, current_ods, monkeypatch):
        monkeypatch.setattr(
            pip, "_open_release", lambda release, force_refresh: ("2026-08", pip.read_sheets(current_ods))
        )

    def test_monthly_flows(self, offline):
        df = pip.get_monthly_flows()
        assert list(df["month"]) == [pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-01")]
        assert (df["total_registrations"] == [2920, 2800]).all()
        assert math.isnan(df["claims_withdrawn"].iloc[1])
        assert df["award_rate_all_claims_excluding_withdrawn_pct"].tolist() == [36.0, 33.0]
        assert set(df["release"]) == {"2026-08"}

    def test_award_levels_selects_all_claims_series(self, offline):
        df = pip.get_award_levels()
        assert {"enhanced_dl_enhanced_mob", "standard_dl_only", "total"} <= set(df.columns)
        assert df["total"].iloc[-1] == 231390

    def test_get_claims(self, offline):
        assert (
            pip.get_claims_by_lgd()["total_claims"].sum() == 231400
        )  # rounded rows sum to 10 above the published total
        assert pip.get_claims_by_age_sex()["total"].sum() == 231390

    def test_history_walks_releases_and_names_missing_release(self, tmp_path, monkeypatch):
        good = tmp_path / "good.ods"
        _write_ods(good, _current_sheets())
        bad = tmp_path / "bad.ods"
        _write_ods(bad, [s for s in _current_sheets() if s[0] != "Table_9"])
        files = {"2026-05": good, "2026-08": good, "2026-02": bad}
        publications = [{"release": r, "year": int(r[:4]), "month": int(r[5:]), "url": r} for r in files]
        monkeypatch.setattr(pip, "list_publications", lambda force_refresh=False: publications)
        monkeypatch.setattr(
            pip, "_publication_file_url", lambda publication, force_refresh=False: publication["release"]
        )
        monkeypatch.setattr(pip, "download_file", lambda url, force_refresh=False: files[url])

        df = pip.history("lgd", since="2026-05")
        assert list(df["release"].unique()) == ["2026-05", "2026-08"]
        with pytest.raises(pip.PIPTableNotFoundError, match="2026-02"):
            pip.history("lgd", since="2026-02")
        assert pip.history("age_sex", since="2026-05", until="2026-05")["release"].nunique() == 1
        with pytest.raises(pip.PIPDataError, match="Unknown table"):
            pip.history("constituency")  # type: ignore[arg-type]
        with pytest.raises(pip.PIPDataNotFoundError):
            pip.history("lgd", since="2030-01")


class TestValidation:
    def _frame(self, **overrides):
        df = pd.DataFrame({"release": ["x", "x"], "total_claims": [100.0, 100.0]})
        df.attrs["published_total"] = 200.0
        for key, value in overrides.items():
            df.attrs[key] = value
        return df

    def test_ok(self):
        assert pip.validate_data(self._frame())

    def test_empty(self):
        with pytest.raises(pip.PIPValidationError):
            pip.validate_data(pd.DataFrame(columns=["release", "total_claims"]))

    def test_mismatch(self):
        with pytest.raises(pip.PIPValidationError, match="published total"):
            pip.validate_data(self._frame(published_total=300.0))

    def test_missing_total(self):
        with pytest.raises(pip.PIPValidationError, match="no published total"):
            pip.validate_data(self._frame(published_total=None))

    def test_multiple_releases(self):
        df = pd.concat([self._frame(), self._frame().assign(release="y")])
        with pytest.raises(pip.PIPValidationError, match="single release"):
            pip.validate_data(df)


@pytest.mark.integration
class TestLiveSmoke:
    """One light live check: the latest release's district and age tables reconcile."""

    @pytest.fixture(scope="class")
    def latest(self):
        try:
            return pip.find_latest_publication()
        except pip.PIPDataNotFoundError as e:
            pytest.skip(f"communities-ni.gov.uk unavailable: {e}")

    def test_latest_district_and_age_tables(self, latest):
        lgd = pip.get_claims_by_lgd(latest["release"])
        age = pip.get_claims_by_age_sex(latest["release"])
        assert pip.validate_data(lgd) and pip.validate_data(age)
        assert set(lgd["lgd_name"].dropna()) == set(pip.LGD_NAMES)
        assert lgd.attrs["published_total"] == age.attrs["published_total"]


class TestCli:
    def test_history_rejects_flow_tables(self):
        from click.testing import CliRunner

        from bolster.cli import cli

        result = CliRunner().invoke(cli, ["dfc", "pip", "--table", "flows", "--history"])
        assert result.exit_code != 0
        assert "lgd and age-sex" in result.output

    def test_csv_output(self, monkeypatch, current_ods):
        from click.testing import CliRunner

        from bolster.cli import cli

        monkeypatch.setattr(
            pip, "_open_release", lambda release, force_refresh: ("2026-08", pip.read_sheets(current_ods))
        )
        result = CliRunner().invoke(cli, ["dfc", "pip", "--table", "age-sex"])
        assert result.exit_code == 0, result.output
        assert "16-24" in result.output and "66+" in result.output
