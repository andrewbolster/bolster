"""Tests for DfC Benefit Statistics Summary duration-of-claim and extract-date readers.

The offline tests build small workbooks in code, so they need no network. A single light
live smoke test is marked ``integration``.
"""

import datetime as dt
import math

import openpyxl
import pandas as pd
import pytest

from bolster.data_sources.dfc import benefit_statistics_summary as bss

QUARTERS = [dt.datetime(2025, 8, 31), dt.datetime(2025, 11, 30), dt.datetime(2026, 2, 28), dt.datetime(2026, 5, 31)]
HEADER = [
    "Date",
    "Under 3 months",
    "3 to under 6 months",
    "6 to under 12 months",
    "1 to under 2 years",
    "2 to under 5 years",
    "5 years or over",
    "Total",
]
DURATION_TITLE = (
    "Table 9: Carer's Allowance Claimants Time Series by Duration of Claim, August 2025 to May 2026 [note 1]"
)


def _workbook(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, title, rows in sheets:
        ws = wb.create_sheet(name)
        ws.append([title])
        ws.append(["This worksheet contains one table."])
        ws.append(["Return to table of contents"])
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


def _series_rows():
    rows = [HEADER]
    for i, q in enumerate(QUARTERS):
        vals = [100, 200, 300, 400, 500, 1000 + i * 10]
        rows.append([q, *vals, sum(vals)])
    return rows


def _series_path(tmp_path, rows):
    return _workbook(tmp_path / "w.xlsx", [("T", DURATION_TITLE, rows)])


class TestTitleLookup:
    @pytest.mark.parametrize("number", [9, 4])
    def test_table_found_by_title_whatever_its_number(self, tmp_path, number):
        title = DURATION_TITLE.replace("Table 9", f"Table {number}")
        path = _workbook(
            tmp_path / "w.xlsx",
            [
                ("Table 1", "Table 1: Carer's Allowance Claimants and Recipients Time Series", [["x"]]),
                (f"Table {number}", title, _series_rows()),
            ],
        )
        df = bss.parse_duration_of_claim(path, "carers-allowance", "2026-05")
        assert len(df) == 24
        assert list(df.columns) == [
            "release",
            "benefit",
            "date",
            "duration_band",
            "band_order",
            "lower_bound_months",
            "claimants",
        ]
        assert df["claimants"].sum() == sum(2500 + i * 10 for i in range(4))

    def test_recipients_table_is_not_mistaken_for_claimants(self, tmp_path):
        title = "Table 12: Disability Living Allowance Recipients Time Series by Duration of Claim, August 2021"
        path = _workbook(tmp_path / "w.xlsx", [("Table 12", title, _series_rows())])
        with pytest.raises(bss.BenefitTableNotFoundError, match="2026-05 dla workbook"):
            bss.parse_duration_of_claim(path, "dla", "2026-05")

    def test_missing_table_error_names_release_and_benefit(self, tmp_path):
        title = "Table 1: Pension Credit Claimants Time Series by Type of Claim"
        path = _workbook(tmp_path / "w.xlsx", [("Table 1", title, [["x"]])])
        with pytest.raises(bss.BenefitTableNotFoundError, match=r"2024-02 pension-credit workbook has no table"):
            bss.parse_duration_of_claim(path, "pension-credit", "2024-02")


class TestBandsAndSuppression:
    @pytest.mark.parametrize(
        ("label", "band"),
        [
            ("Duration of Claim:\nUnder 3 months", "Under 3 months"),
            ("Up to 3 months", "Under 3 months"),
            ("3 months up to 6 months", "3-6 months"),
            ("Claim Duration:\n6 to under 12 months", "6-12 months"),
            ("6 months up to 1 year", "6-12 months"),
            ("1 year up to 2 years", "1-2 years"),
            ("Duration of Claim:\n2 to 5 years", "2-5 years"),
            ("Duration of Claim:\nOver 5 years", "5+ years"),
            ("5 years and over", "5+ years"),
            ("Claim Duration:\n2 years and over", "2+ years"),
            ("Claim Duration:\n2 years or over", "2+ years"),
            ("Unknown", "Unknown"),
        ],
    )
    def test_normalise_band(self, label, band):
        assert bss.normalise_band(label) == band

    def test_unrecognised_band_raises(self):
        with pytest.raises(bss.BenefitDataError, match="Unrecognised duration band"):
            bss.normalise_band("7 to 9 fortnights")

    def test_band_order_and_lower_bound(self, tmp_path):
        df = bss.parse_duration_of_claim(_series_path(tmp_path, _series_rows()), "carers-allowance", "2026-05")
        first = df[df["date"] == df["date"].min()]
        assert list(first["band_order"]) == [0, 1, 2, 3, 4, 5]
        assert list(first["lower_bound_months"]) == [0, 3, 6, 12, 24, 60]

    def test_suppression_symbols_become_nan(self, tmp_path):
        rows = _series_rows()
        rows[1][2] = "[x]"
        rows[2][3] = "-"
        rows[3][4] = "*"
        df = bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")
        assert df["claimants"].isna().sum() == 3

    def test_unrecognised_cell_raises_instead_of_dropping(self):
        with pytest.raises(bss.BenefitDataError, match="Unrecognised cell value"):
            bss.parse_count("n.k.")
        assert math.isnan(bss.parse_count("[c]"))
        assert bss.parse_count("1,230 [note 3]") == 1230

    def test_total_mismatch_raises(self, tmp_path):
        rows = _series_rows()
        rows[1][-1] = 9999
        with pytest.raises(bss.BenefitDataError, match="bands sum to"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")

    def test_non_contiguous_quarters_raise(self, tmp_path):
        rows = _series_rows()
        rows[2][0] = dt.datetime(2026, 1, 31)
        with pytest.raises(bss.BenefitDataError, match="not contiguous quarters"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")


class TestEsaSnapshot:
    def _path(self, tmp_path):
        age = [
            [
                "Age Band",
                "Up to 3 months",
                "3 months up to 6 months",
                "6 months up to 1 year",
                "1 year up to 2 years",
                "2 years up to 5 years",
                "5 years and over",
                "Total",
            ],
            ["(a) Under 18", 0, 0, 0, 0, 0, 0, 10],
            ["(c) 25-34", 160, 280, 320, 230, 480, 630, 2100],
            ["Total", 160, 280, 320, 230, 480, 630, 2100],
        ]
        phase = [
            ["Duration of Claim", "Unknown/Credits Only", "Assessment Phase", "Support Group", "Total"],
            ["Up to 3 months", 100, 520, 3610, 4230],
            ["5 years and over", 1280, 50, 22980, 24310],
            ["Total", 1380, 570, 26590, 28540],
        ]
        prefix = "Employment and Support Allowance Claimants by"
        return _workbook(
            tmp_path / "esa.xlsx",
            [
                ("Table 3", f"Table 3: {prefix} Age and Duration of Claim, August 2026 [note 1]", age),
                ("Table 4", f"Table 4: {prefix} Phase and Duration of Claim, August 2026 [note 1]", phase),
            ],
        )

    def test_age_snapshot(self, tmp_path):
        df = bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="age")
        assert set(df["category"]) == {"Under 18", "25-34"}
        assert set(df["as_at"]) == {pd.Timestamp("2026-08-31")}
        row = df[(df["category"] == "25-34") & (df["duration_band"] == "5+ years")]
        assert row["claimants"].item() == 630

    def test_phase_snapshot_transposes(self, tmp_path):
        df = bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="phase")
        assert set(df["category"]) == {"Unknown/Credits Only", "Assessment Phase", "Support Group"}
        row = df[(df["category"] == "Support Group") & (df["duration_band"] == "5+ years")]
        assert row["claimants"].item() == 22980

    def test_bad_by_and_missing_table(self, tmp_path):
        with pytest.raises(ValueError, match="by must be"):
            bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="sex")
        title = "Table 2: Employment and Support Allowance Claimants by Age and Gender, August 2026"
        other = _workbook(tmp_path / "o.xlsx", [("Table 2", title, [["x"]])])
        with pytest.raises(bss.BenefitTableNotFoundError, match="2026-08 esa workbook"):
            bss.parse_esa_duration_snapshot(other, "2026-08", by="age")


class TestRetainedShare:
    def _series(self, band_values):
        records = []
        for i, date in enumerate(pd.date_range("2024-02-29", periods=10, freq="3ME")):
            for band, value in band_values.items():
                records.append({"date": date, "duration_band": band, "claimants": value + 0 * i})
        return pd.DataFrame(records)

    def test_cohort_window(self):
        assert bss._cohort_steps("3-6 months", "1-2 years") == (3, 6)
        assert bss._cohort_steps("3-6 months", "6-12 months") == (1, 2)

    def test_ratio(self):
        df = self._series({"3-6 months": 100.0, "1-2 years": 360.0})
        out = bss._retained_from_series(df, "carers-allowance", "3-6 months", "1-2 years", (3, 6))
        assert len(out) == 4
        assert out["cohort_claimants"].eq(400).all()
        assert out["retained_share"].eq(0.9).all()

    @pytest.mark.parametrize(
        "benefit", ["pension-credit", "dla", "jobseekers-allowance", "income-support", "esa", "pip"]
    )
    def test_refuses_where_not_meaningful(self, benefit):
        with pytest.raises(bss.BenefitCohortError, match="not meaningful"):
            bss.retained_share(benefit)

    def test_refuses_undercounted_entry_band_and_open_bands(self):
        with pytest.raises(bss.BenefitCohortError):
            bss._cohort_steps("Under 3 months", "1-2 years")
        with pytest.raises(bss.BenefitCohortError):
            bss._cohort_steps("3-6 months", "5+ years")


class TestExtractDates:
    def _path(self, tmp_path):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        sheets = [
            (
                "Carer's Allowance",
                "Carer's Allowance Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2026, 1, 1), 75200), (dt.datetime(2026, 2, 1), "-")],
            ),
            (
                "Pension Credit",
                "Pension Credit Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2026, 1, 1), 59600)],
            ),
            (
                "State Pension",
                "State Pension Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2020, 6, 1), 298100)],
            ),
            (
                "Personal Independence Payments",
                "Personal Independence Payment Claims in Payment by Extract Date",
                "Claims in Payment",
                [(dt.datetime(2026, 1, 31), 233200)],
            ),
        ]
        for name, title, header, rows in sheets:
            ws = wb.create_sheet(name)
            ws.append([None, title])
            ws.append([])
            ws.append([None, "Extract Date", header])
            for date, value in rows:
                ws.append([None, date, value])
            ws.append([None, "Figures are rounded."])
        path = tmp_path / "extract.xlsx"
        wb.save(path)
        return path

    def test_single_benefit_with_suppression(self, tmp_path):
        df = bss.parse_claimants_by_extract_date(self._path(tmp_path), "carers-allowance")
        assert list(df["claimants"].fillna(-1)) == [75200, -1]
        assert set(df["measure"]) == {"claimants"}

    def test_pip_is_claims_in_payment(self, tmp_path):
        df = bss.parse_claimants_by_extract_date(self._path(tmp_path), "pip")
        assert df["measure"].iloc[0] == "claims_in_payment"

    def test_missing_sheet_raises_when_all_requested(self, tmp_path):
        with pytest.raises(bss.BenefitTableNotFoundError, match="extract-date workbook has 0 sheets"):
            bss.parse_claimants_by_extract_date(self._path(tmp_path))

    def test_unknown_benefit(self, tmp_path):
        with pytest.raises(ValueError, match="Unknown benefit"):
            bss.parse_claimants_by_extract_date(self._path(tmp_path), "child-benefit")


class TestApi:
    def test_list_benefits(self):
        df = bss.list_benefits()
        assert set(df.loc[df["duration"] == "snapshot", "benefit"]) == {"esa"}
        assert "pip" in set(df["benefit"])

    @pytest.mark.parametrize("benefit", ["esa", "state-pension", "pip"])
    def test_no_series_for_benefit(self, benefit):
        with pytest.raises(ValueError, match="no quarterly duration"):
            bss.get_duration_of_claim(benefit)

    def test_unknown_benefit(self):
        with pytest.raises(ValueError, match="Unknown benefit"):
            bss.get_duration_of_claim("child-benefit")


@pytest.mark.integration
def test_live_pension_credit_duration_smoke():
    try:
        df = bss.get_duration_of_claim("pension-credit")
    except bss.BenefitDataNotFoundError as e:
        pytest.skip(f"communities-ni.gov.uk unavailable: {e}")
    assert df["date"].nunique() >= 20
    assert {"Under 3 months", "5+ years"} <= set(df["duration_band"])
    assert (df["claimants"].dropna() >= 0).all()


def test_cli_list_needs_no_network():
    from click.testing import CliRunner

    from bolster.cli import cli

    result = CliRunner().invoke(cli, ["dfc", "benefit-durations", "--list"])
    assert result.exit_code == 0
    assert "pension-credit" in result.output


def test_cli_duration_requires_benefit():
    from click.testing import CliRunner

    from bolster.cli import cli

    result = CliRunner().invoke(cli, ["dfc", "benefit-durations"])
    assert result.exit_code != 0
    assert "--benefit is required" in result.output
