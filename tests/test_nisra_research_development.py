"""Tests for the NISRA Research and Development module.

Offline tests build frames shaped like the PxStat matrices in code and patch out the network.
One light live smoke test at the bottom reads the real matrices.
"""

import json

import numpy as np
import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import research_development as rd
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError

GBP = "Pounds Sterling (£), Millions"
YEARS = (2024, 2025)


def _raw(statistics, years=YEARS, unit=GBP, extra=None):
    """Raw PxStat-shaped frame: one row per year and statistic (and per extra dimension value)."""
    rows = []
    for year in years:
        for number, statistic in enumerate(statistics):
            for code, label in (extra or {"x": None}).items():
                row = {
                    "STATISTIC": statistic,
                    "TLIST(A1)": year,
                    "Financial year": year,
                    "UNIT": unit,
                    "VALUE": float(number + 1 + (year - 2024)),
                }
                rows.append((row, code, label))
    return rows


def _frame(rows, dimension=None):
    out = []
    for row, code, label in rows:
        if dimension:
            row = {**row, dimension[0]: code, dimension[1]: label}
        out.append(row)
    return pd.DataFrame(out)


def _gerd_raw(**overrides):
    frame = _frame(_raw(["BERD", "HERD", "GovERD", "GERD"]))
    # BERD 1, HERD 2, GovERD 3 -> GERD must be 6 (2024); 2025 values are one higher each: 2+3+4 = 9
    frame.loc[frame["STATISTIC"] == "GERD", "VALUE"] = frame.loc[frame["STATISTIC"] == "GERD", "TLIST(A1)"].map(
        {2024: 6.0, 2025: 9.0}
    )
    for key, value in overrides.items():
        frame[key] = value
    return frame


def _sector_raw():
    codes = {
        "TRANSPORTMANUFACTURING": "Manufacture of transport equipment",
        "FOODMANUFACTURING": "Manufacture of food products",
        "TOTALMANUFACTURING": "Total manufacturing",
        "INFOANDCOMMS": "Information and communication",
        "TOTALSERVICES": "Total services",
        "MINING": "Mining and Quarrying",
        "TOTALOTHER": "Total other",
    }
    values = {
        "TRANSPORTMANUFACTURING": np.nan,  # suppressed
        "FOODMANUFACTURING": 4.0,
        "TOTALMANUFACTURING": 10.0,
        "INFOANDCOMMS": 5.0,
        "TOTALSERVICES": 5.0,
        "MINING": 1.0,
        "TOTALOTHER": 1.0,
    }
    rows = []
    for year in YEARS:
        for code, label in codes.items():
            rows.append(
                {
                    "STATISTIC": "BERD",
                    "TLIST(A1)": year,
                    "BERDSECTOR": code,
                    "Industry Subsection": label,
                    "UNIT": GBP,
                    "VALUE": values[code],
                }
            )
    return pd.DataFrame(rows)


def _lgd_raw(districts_total=None):
    area = {d.code: d.name for d in rd.LGDS}
    area[rd.NI_CODE] = "Northern Ireland"
    rows = []
    for year in YEARS:
        for code, name in area.items():
            value = 10.0 if code != rd.NI_CODE else (districts_total or 110.0)
            rows.append(
                {
                    "STATISTIC": "BERD",
                    "TLIST(A1)": year,
                    "LGD2014": code,
                    "Local Government Districts": name,
                    "UNIT": GBP,
                    "VALUE": value,
                }
            )
    return pd.DataFrame(rows)


def _fte_raw(total=100.0):
    rows = []
    for year in (2024, 2025):
        for statistic, value in (("RESEARCHERS", 50.0), ("TECHNICIANS", 30.0), ("OTHER", 20.0), ("ALL", total)):
            rows.append({"STATISTIC": statistic, "TLIST(A1)": year, "UNIT": "Number", "VALUE": value})
    return pd.DataFrame(rows)


def _hc_raw(years=(2024, 2025)):
    return pd.DataFrame(
        [{"STATISTIC": "TOTALHEADCOUNT", "TLIST(A1)": y, "UNIT": "Number", "VALUE": 150.0} for y in years]
    )


def _indicator_raw():
    return pd.DataFrame(
        [{"STATISTIC": "INDRESDEV", "TLIST(A1)": y, "UNIT": GBP, "VALUE": 8.0 + y - 2024} for y in YEARS]
    )


@pytest.fixture
def patched(monkeypatch):
    """Serve the fixture frames in place of PxStat; the dict can be edited per test."""
    frames = {
        "GERDCASH": _gerd_raw(),
        "BERDSECTOR": _sector_raw(),
        "BERDLGD": _lgd_raw(),
        "BERDEMPLOYMENTFTE": _fte_raw(),
        "BERDEMPLOYMENTHC": _hc_raw(),
        "INDRESDEVNI": _indicator_raw(),
    }
    monkeypatch.setattr(rd, "read_dataset", lambda matrix, **_: frames[matrix].copy())
    return frames


class TestGerd:
    def test_tidy_shape_and_codes(self, patched):
        df = rd.get_gerd()
        assert list(df.columns) == ["year", "sector", "sector_label", "value_gbp_m"]
        assert set(df["year"]) == set(YEARS)
        assert set(df["sector"]) == {"BERD", "HERD", "GovERD", "GERD"}
        assert rd.validate_data(df, "gerd")

    def test_year_selection(self, patched):
        assert set(rd.get_gerd(year="latest")["year"]) == {2025}
        assert set(rd.get_gerd(year=2024)["year"]) == {2024}
        assert rd.latest_year(rd.get_gerd()) == 2025

    def test_unpublished_year_is_an_error_not_a_substitute(self, patched):
        with pytest.raises(NISRADataNotFoundError, match="no data for 2030"):
            rd.get_gerd(year=2030)

    def test_bad_year_string(self, patched):
        with pytest.raises(ValueError, match="year must be"):
            rd.get_gerd(year="newest")

    def test_unknown_sector_raises(self, patched):
        patched["GERDCASH"].loc[0, "STATISTIC"] = "NEWSECTOR"
        with pytest.raises(NISRAValidationError, match="unexpected sectors"):
            rd.get_gerd()

    def test_unit_drift_raises(self, patched):
        patched["GERDCASH"]["UNIT"] = "Pounds Sterling (£), Thousands"
        with pytest.raises(NISRAValidationError, match="units"):
            rd.get_gerd()

    def test_unit_case_is_ignored(self, patched):
        patched["GERDCASH"]["UNIT"] = GBP.upper()
        assert not rd.get_gerd().empty

    def test_missing_column_raises(self, patched):
        patched["GERDCASH"] = patched["GERDCASH"].drop(columns="UNIT")
        with pytest.raises(NISRAValidationError, match="missing columns"):
            rd.get_gerd()

    def test_non_numeric_value_raises(self, patched):
        patched["GERDCASH"]["VALUE"] = patched["GERDCASH"]["VALUE"].astype(object)
        patched["GERDCASH"].loc[0, "VALUE"] = "n/a"
        with pytest.raises(NISRAValidationError, match="neither a number nor empty"):
            rd.get_gerd()

    def test_duplicate_cell_raises(self, patched):
        patched["GERDCASH"] = pd.concat([patched["GERDCASH"], patched["GERDCASH"].head(1)], ignore_index=True)
        with pytest.raises(NISRAValidationError, match="more than one row"):
            rd.get_gerd()

    def test_validate_catches_broken_sum(self, patched):
        df = rd.get_gerd()
        df.loc[(df["sector"] == "GERD") & (df["year"] == 2025), "value_gbp_m"] = 50.0
        assert not rd.validate_data(df, "gerd")

    def test_validate_skips_year_with_missing_sector(self, patched):
        df = rd.get_gerd()
        df = df[~((df["sector"] == "HERD") & (df["year"] == 2025))]
        assert rd.validate_data(df, "gerd")


class TestSector:
    def test_groups_totals_and_suppression_kept_as_nan(self, patched):
        df = rd.get_berd_by_sector(year="latest")
        transport = df[df["sector_code"] == "TRANSPORTMANUFACTURING"].iloc[0]
        assert np.isnan(transport["value_gbp_m"])
        assert transport["group"] == "manufacturing"
        assert not transport["is_total"]
        assert transport["sector"] == "Manufacture of transport equipment"
        totals = df[df["is_total"]]
        assert sorted(totals["group"]) == ["manufacturing", "other", "services"]
        assert rd.validate_data(df, "sector")

    def test_unknown_subsection_raises(self, patched):
        patched["BERDSECTOR"].loc[0, "BERDSECTOR"] = "SPACEMINING"
        with pytest.raises(NISRAValidationError, match="unexpected subsections"):
            rd.get_berd_by_sector()

    def test_validate_catches_parts_exceeding_total(self, patched):
        df = rd.get_berd_by_sector()
        df.loc[df["sector_code"] == "FOODMANUFACTURING", "value_gbp_m"] = 99.0
        assert not rd.validate_data(df, "sector")


class TestLgd:
    def test_codes_and_ni_row(self, patched):
        df = rd.get_berd_by_lgd(year=2025)
        assert set(df["lgd_code"]) == {d.code for d in rd.LGDS} | {rd.NI_CODE}
        assert df.loc[df["lgd_code"] == "N09000003", "lgd"].iloc[0] == "Belfast"
        assert rd.validate_data(df, "lgd")

    def test_unknown_area_raises(self, patched):
        patched["BERDLGD"].loc[0, "LGD2014"] = "N09000099"
        with pytest.raises(NISRAValidationError, match="unexpected area codes"):
            rd.get_berd_by_lgd()

    def test_validate_catches_districts_not_summing(self, patched):
        patched["BERDLGD"] = _lgd_raw(districts_total=500.0)
        assert not rd.validate_data(rd.get_berd_by_lgd(), "lgd")

    def test_validate_skips_frame_without_ni_row(self, patched):
        df = rd.get_berd_by_lgd()
        assert rd.validate_data(df[df["lgd_code"] != rd.NI_CODE], "lgd")


class TestEmployment:
    def test_both_bases(self, patched):
        df = rd.get_berd_employment(year="latest")
        assert set(df["basis"]) == {"fte", "headcount"}
        assert set(df.loc[df["basis"] == "headcount", "category"]) == {"all"}
        assert set(df.loc[df["basis"] == "fte", "category"]) == {"researchers", "technicians", "other", "all"}
        assert rd.validate_data(df, "employment")

    def test_unknown_category_raises(self, patched):
        patched["BERDEMPLOYMENTFTE"].loc[0, "STATISTIC"] = "ROBOTS"
        with pytest.raises(NISRAValidationError, match="unexpected categories"):
            rd.get_berd_employment()

    def test_year_missing_from_one_matrix_is_not_served_from_the_other(self, patched):
        patched["BERDEMPLOYMENTHC"] = _hc_raw(years=(2024,))
        # 2025 exists only in the FTE matrix: asking for it must not return a half-populated year.
        assert set(rd.get_berd_employment(year=2025)["basis"]) == {"fte"}
        assert rd.latest_year(rd.get_berd_employment()) == 2025

    def test_validate_catches_fte_not_summing(self, patched):
        patched["BERDEMPLOYMENTFTE"] = _fte_raw(total=500.0)
        assert not rd.validate_data(rd.get_berd_employment(), "employment")


class TestIndicator:
    def test_shape(self, patched):
        df = rd.get_gerd_indicator()
        assert list(df.columns) == ["year", "value_gbp_m"]
        assert rd.validate_data(df, "indicator")


class TestLatestAndHelpers:
    @pytest.mark.parametrize("table", ["gerd", "sector", "lgd", "employment", "indicator"])
    def test_get_latest_data(self, patched, table):
        df = rd.get_latest_data(table)
        assert set(df["year"]) == {2025}

    def test_get_latest_data_unknown_table(self):
        with pytest.raises(ValueError, match="table must be one of"):
            rd.get_latest_data("nope")

    def test_latest_year_empty(self):
        with pytest.raises(NISRADataNotFoundError):
            rd.latest_year(pd.DataFrame({"year": []}))


class TestValidateData:
    def test_unknown_table(self):
        assert not rd.validate_data(pd.DataFrame({"year": [1]}), "nope")

    def test_empty_and_none(self):
        assert not rd.validate_data(pd.DataFrame(), "gerd")
        assert not rd.validate_data(None, "gerd")

    def test_missing_columns(self):
        assert not rd.validate_data(pd.DataFrame({"year": [2025]}), "gerd")

    def test_negative_values(self):
        df = pd.DataFrame({"year": [2025], "sector": ["BERD"], "value_gbp_m": [-1.0]})
        assert not rd.validate_data(df, "gerd")
        emp = pd.DataFrame({"year": [2025], "basis": ["fte"], "category": ["all"], "value": [-1.0]})
        assert not rd.validate_data(emp, "employment")

    def test_indicator_has_no_identity_to_check(self):
        assert rd.validate_data(pd.DataFrame({"year": [2025], "value_gbp_m": [1.0]}), "indicator")


class TestCli:
    @pytest.fixture(autouse=True)
    def _patched(self, patched):
        return patched

    def _run(self, *args):
        return CliRunner().invoke(cli, ["nisra", "research-development", *args])

    def test_default_table(self):
        result = self._run()
        assert result.exit_code == 0, result.output
        assert "retrieved successfully" in result.output

    @pytest.mark.parametrize("table", ["gerd", "sector", "lgd", "employment", "indicator"])
    def test_every_table(self, table):
        result = self._run("--table", table, "--year", "all")
        assert result.exit_code == 0, result.output

    def test_csv_and_json(self):
        assert "year,sector" in self._run("--format", "csv").output
        out = self._run("--format", "json").output
        assert json.loads(out[out.index("[") :])[0]["year"] == 2025

    def test_save_csv_and_json(self, tmp_path):
        csv_path = tmp_path / "rd.csv"
        assert self._run("--save", str(csv_path)).exit_code == 0
        assert pd.read_csv(csv_path)["year"].eq(2025).all()
        json_path = tmp_path / "rd.json"
        assert self._run("--save", str(json_path)).exit_code == 0
        assert json.loads(json_path.read_text())[0]["year"] == 2025

    def test_bad_year(self):
        assert self._run("--year", "soon").exit_code != 0

    def test_year_not_published(self):
        assert self._run("--year", "1999").exit_code != 0

    def test_numeric_year(self):
        assert self._run("--year", "2024").exit_code == 0

    def test_error_aborts(self, monkeypatch):
        monkeypatch.setattr(rd, "read_dataset", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        assert self._run().exit_code != 0


@pytest.mark.network
class TestLiveSmoke:
    """One light read of the real matrices: shape and the published identities."""

    def test_latest_gerd_and_lgd(self):
        gerd = rd.get_gerd(year="latest")
        assert rd.latest_year(gerd) >= 2025
        assert rd.validate_data(gerd, "gerd")
        lgd = rd.get_berd_by_lgd(year="latest")
        assert rd.validate_data(lgd, "lgd")
        assert lgd["lgd_code"].nunique() == 12


class TestBerdBreakdown:
    """The workbook-only breakdowns, read from a generated workbook."""

    @pytest.fixture
    def workbook(self, tmp_path, monkeypatch):
        path = tmp_path / "rd.xlsx"
        rows = [
            ["Table 11: In-house expenditure by ownership", None, None, None, None],
            [None, 2024, None, 2025, None],
            ["Ownership", "£m spend", "% of total", "£m spend", "% of total"],
            ["Locally owned", 60, 0.6, 30, 0.25],
            ["Total         ", 100, 1, 120, 1],
            ["Totals may not sum due to rounding.", None, None, None, None],
        ]
        pd.DataFrame(rows).to_excel(path, header=False, index=False)
        monkeypatch.setattr(rd, "_workbook_url", lambda force_refresh=False: "https://example.invalid/rd.xlsx")
        monkeypatch.setattr(rd, "download_file", lambda *args, **kwargs: path)

    def test_rows_years_and_totals(self, workbook):
        df = rd.get_berd_breakdown("ownership", year="latest")

        assert df["category"].tolist() == ["Locally owned", "Total"]
        assert df["is_total"].tolist() == [False, True]
        assert df["value_gbp_m"].tolist() == [30, 120]
        assert df["share_pct"].tolist() == [25, 100]

    def test_missing_table_raises(self, workbook):
        with pytest.raises(rd.NISRADataNotFoundError, match="Company size"):
            rd.get_berd_breakdown("company_size")

    def test_unknown_breakdown_raises(self):
        with pytest.raises(ValueError, match="by must be one of"):
            rd.get_berd_breakdown("colour")


class TestWorkbookDiscovery:
    """Finding the reference workbook from the publication pages."""

    @staticmethod
    def _pages(monkeypatch, html, files):
        monkeypatch.setattr(rd, "fetch_soup", lambda *args, **kwargs: BeautifulSoup(html, "html.parser"))
        monkeypatch.setattr(rd, "scrape_file_links", lambda *args, **kwargs: [{"url": url} for url in files])

    _HUB = '<a href="/publications/northern-ireland-research-development-survey-2025">2025</a>'

    def test_picks_the_reference_tables_not_the_back_series(self, monkeypatch):
        wanted = "https://example.invalid/R%26D%202025%20Excel_0.xlsx"
        self._pages(monkeypatch, self._HUB, ["https://example.invalid/back-series.xlsx", wanted])

        assert rd._workbook_url() == wanted

    @pytest.mark.parametrize(
        ("html", "match"),
        [("<a href='/other'>x</a>", "No R&D survey publication"), (_HUB, "No 'R&D 2025 Excel' workbook")],
    )
    def test_missing_link_raises(self, monkeypatch, html, match):
        self._pages(monkeypatch, html, [])

        with pytest.raises(rd.NISRADataNotFoundError, match=match):
            rd._workbook_url()

    def test_fetch_failure_raises(self, monkeypatch):
        def fail(*args, **kwargs):
            raise OSError("offline")

        monkeypatch.setattr(rd, "fetch_soup", fail)

        with pytest.raises(rd.NISRADataNotFoundError, match="offline"):
            rd._workbook_url()
