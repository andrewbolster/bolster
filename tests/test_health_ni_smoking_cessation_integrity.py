"""Tests for health_ni.smoking_cessation.

Offline tests patch ``read_dataset`` with small fixtures shaped like the PxStat
CSVs; one light live smoke test reads the real matrices.
"""

from unittest.mock import patch

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.health_ni import smoking_cessation as sc
from bolster.data_sources.health_ni._base import NISRADataNotFoundError, NISRAValidationError
from bolster.data_sources.nisra.pxstat import PxStatError

_PATCH = "bolster.data_sources.health_ni.smoking_cessation.read_dataset"


def national_fixture():
    rows = []
    for fy, qd, q4 in (("2023/24", 100.0, 60.0), ("2024/25", 120.0, 66.0)):
        for stat, value in (
            ("QUITDATE", qd),
            ("QUIT4W", q4),
            ("PER_QUIT4", q4 / qd * 100),
            ("PER_NQUIT4", 20.0),
            ("PER_NKL", 100 - 20 - q4 / qd * 100),
        ):
            rows.append({"STATISTIC": stat, "TLIST(A1)": fy, "NI": "N92000002", "VALUE": value})
    return pd.DataFrame(rows)


def trust_fixture(belfast_label="Belfast"):
    stats = {
        "QUITDATE": 200.0,
        "QUIT4W": 100.0,
        "FU52W": 60.0,
        "QUIT52W": 40.0,
        "PER_QUIT52W": 20.0,
        "PER_4QUIT52": 40.0,
    }
    rows = []
    for code, label in (("BHSCT", belfast_label), ("WHSCT", "Western"), ("N92000002", "Northern Ireland")):
        for stat, value in stats.items():
            rows.append(
                {
                    "STATISTIC": stat,
                    "TLIST(A1)": "2023/24",
                    "HSCT": code,
                    "Health and Social Care Trust": label,
                    "VALUE": value,
                }
            )
    return pd.DataFrame(rows)


def provider_fixture():
    return pd.DataFrame(
        [
            {
                "STATISTIC": "PER_QUIT4",
                "TLIST(A1)": fy,
                "PROV_TYPE": code,
                "Provider type": label,
                "VALUE": value,
            }
            for fy in ("2023/24", "2024/25")
            for code, label, value in (("3", "Hospital", 73.0), ("4", "Pharmacist", 55.0), ("TOTAL", "Total", 59.0))
        ]
    )


def quintile_fixture():
    return pd.DataFrame(
        [
            {
                "STATISTIC": "PER_QUITDATE_18+",
                "TLIST(A1)": "2024/25",
                "DEP_QUINTILE": code,
                "Deprivation quintile": label,
                "VALUE": value,
            }
            for code, label, value in (("1", "Most deprived", 31.0), ("5", "Least deprived", 9.0))
        ]
    )


def age_sex_fixture():
    stats = {
        "QUITDATE": 50.0,
        "PER_QUITDATE": 100.0,
        "QUIT4W": 30.0,
        "PER_QUIT4": 60.0,
        "NQUIT4": 10.0,
        "PER_NQUIT4": 20.0,
        "NKL": 10.0,
        "PER_NKL": 20.0,
    }
    return pd.DataFrame(
        [
            {
                "STATISTIC": stat,
                "TLIST(A1)": "2024/25",
                "GENDER": "ALL",
                "Gender Label": "All persons",
                "AGE": age,
                "Age band": label,
                "VALUE": value,
            }
            for age, label in (("ALL", "All ages"), ("1", "Age 11-17"))
            for stat, value in stats.items()
        ]
    )


class TestAccessors:
    def test_national_series(self):
        with patch(_PATCH, return_value=national_fixture()):
            df = sc.get_national_series()
        assert list(df.columns) == [
            "financial_year",
            "year_start",
            "quit_dates",
            "quit_4w",
            "pct_quit_4w",
            "pct_not_quit_4w",
            "pct_lost_to_follow_up",
        ]
        assert list(df["year_start"]) == [2023, 2024]
        assert df["quit_dates"].iloc[-1] == 120.0
        assert df["pct_quit_4w"].iloc[-1] == pytest.approx(55.0)

    def test_trust(self):
        with patch(_PATCH, return_value=trust_fixture()):
            df = sc.get_by_trust()
        assert set(df["trust_code"]) == {"BHSCT", "WHSCT", sc.NI_CODE}
        assert (df["pct_quit_4w"] == 50.0).all()
        assert df.loc[df["trust_code"] == "BHSCT", "trust"].iloc[0] == "Belfast"

    def test_trust_label_case_drift_does_not_change_code_join(self):
        with patch(_PATCH, return_value=trust_fixture(belfast_label="BELFAST")):
            drifted = sc.get_by_trust()
        with patch(_PATCH, return_value=trust_fixture()):
            original = sc.get_by_trust()
        merged = original.merge(drifted, on=["financial_year", "trust_code"], suffixes=("_a", "_b"), validate="1:1")
        assert len(merged) == len(original) == 3
        assert (merged["quit_dates_a"] == merged["quit_dates_b"]).all()
        assert merged.loc[merged["trust_code"] == "BHSCT", "trust_b"].iloc[0] == "BELFAST"

    def test_provider(self):
        with patch(_PATCH, return_value=provider_fixture()):
            df = sc.get_by_provider_type()
        assert list(df.columns) == ["financial_year", "year_start", "provider_code", "provider_type", "pct_quit_4w"]
        assert set(df["provider_code"]) == {"3", "4", "TOTAL"}
        assert df["year_start"].nunique() == 2

    def test_deprivation(self):
        with patch(_PATCH, return_value=quintile_fixture()):
            df = sc.get_by_deprivation()
        assert list(df["quintile_code"]) == ["1", "5"]
        assert df["pct_of_quit_dates_18plus"].sum() == 40.0

    def test_age_sex(self):
        with patch(_PATCH, return_value=age_sex_fixture()):
            df = sc.get_by_age_sex()
        assert set(df["age_code"]) == {"ALL", "1"}
        assert {"quit_dates", "quit_4w", "not_quit_4w", "lost_to_follow_up", "pct_quit_4w"} <= set(df.columns)
        assert (df["quit_4w"] + df["not_quit_4w"] + df["lost_to_follow_up"] == df["quit_dates"]).all()


class TestErrors:
    def test_missing_matrix_raises_not_found(self):
        with (
            patch(_PATCH, side_effect=PxStatError("no such matrix")),
            pytest.raises(NISRADataNotFoundError, match="SMKCES03"),
        ):
            sc.get_national_series()

    def test_empty_matrix_raises_not_found(self):
        with (
            patch(_PATCH, return_value=national_fixture().iloc[0:0]),
            pytest.raises(NISRADataNotFoundError, match="no rows"),
        ):
            sc.get_national_series()

    def test_missing_column_raises_validation(self):
        with (
            patch(_PATCH, return_value=trust_fixture().drop(columns=["HSCT"])),
            pytest.raises(NISRAValidationError, match="missing columns"),
        ):
            sc.get_by_trust()

    def test_negative_value_raises_validation(self):
        df = national_fixture()
        df.loc[0, "VALUE"] = -1.0
        with patch(_PATCH, return_value=df), pytest.raises(NISRAValidationError, match="negative"):
            sc.get_national_series()

    def test_missing_statistic_raises_validation(self):
        df = national_fixture()
        df = df[df["STATISTIC"] != "QUIT4W"]
        with patch(_PATCH, return_value=df), pytest.raises(NISRAValidationError, match="missing statistics"):
            sc.get_national_series()

    def test_duplicate_rows_raise_validation(self):
        df = pd.concat([provider_fixture(), provider_fixture().iloc[:1]])
        with patch(_PATCH, return_value=df), pytest.raises(NISRAValidationError, match="duplicate"):
            sc.get_by_provider_type()

    def test_single_year_national_raises_validation(self):
        df = national_fixture()
        df = df[df["TLIST(A1)"] == "2024/25"]
        with patch(_PATCH, return_value=df), pytest.raises(NISRAValidationError, match="Fewer than 2"):
            sc.get_national_series()


class TestValidateData:
    def test_valid(self):
        assert sc.validate_data(pd.DataFrame({"year_start": [2024], "quit_dates": [1.0], "pct_quit_4w": [50.0]}))

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            sc.validate_data(pd.DataFrame({"year_start": []}))

    def test_duplicate_keys(self):
        df = pd.DataFrame({"year_start": [2024, 2024], "k": ["a", "a"]})
        with pytest.raises(NISRAValidationError, match="Duplicate"):
            sc.validate_data(df, key=["year_start", "k"])

    def test_negative_count(self):
        with pytest.raises(NISRAValidationError, match="Negative"):
            sc.validate_data(pd.DataFrame({"year_start": [2024], "quit_dates": [-1.0]}))

    def test_percentage_above_100(self):
        with pytest.raises(NISRAValidationError, match="above 100"):
            sc.validate_data(pd.DataFrame({"year_start": [2024], "pct_quit_4w": [101.0]}))


def _by_matrix(code):
    return {
        "SMKCES03": national_fixture(),
        "SMKCES23B": trust_fixture(),
        "SMKCES10": provider_fixture(),
        "SMKCES13": quintile_fixture(),
        "SMKCES0104": age_sex_fixture(),
    }[code]


class TestCli:
    @pytest.mark.parametrize("dataset", ["national", "trust", "provider", "deprivation", "age-sex"])
    def test_datasets_csv(self, dataset):
        with patch(_PATCH, side_effect=_by_matrix):
            result = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--dataset", dataset])
        assert result.exit_code == 0, result.output
        assert "financial_year" in result.output

    def test_json_and_save(self, tmp_path):
        out = tmp_path / "out.json"
        with patch(_PATCH, side_effect=_by_matrix):
            result = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--format", "json"])
            saved = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--save", str(out)])
            saved_csv = CliRunner().invoke(cli, ["nisra", "smoking-cessation", "--save", str(tmp_path / "o.csv")])
        assert result.exit_code == 0 and '"quit_dates"' in result.output
        assert saved.exit_code == 0 and out.exists()
        assert saved_csv.exit_code == 0 and (tmp_path / "o.csv").exists()

    def test_error_aborts(self):
        with patch(_PATCH, side_effect=PxStatError("down")):
            result = CliRunner().invoke(cli, ["nisra", "smoking-cessation"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_national_and_trust():
    national = sc.get_national_series()
    assert national["year_start"].min() <= 2011
    assert national["quit_dates"].min() > 1_000
    assert (national["quit_4w"] <= national["quit_dates"]).all()
    trust = sc.get_by_trust()
    assert trust.loc[trust["trust_code"] != sc.NI_CODE, "trust_code"].nunique() == 5
