"""Tests for dfe.apprenticeships_ni.

Offline tests patch ``read_dataset`` with small fixtures shaped like the PxStat
CSVs; one light live smoke test reads the real matrix.
"""

from unittest.mock import patch

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfe import apprenticeships_ni as ani
from bolster.data_sources.dfe._base import DfEDataNotFoundError, DfEValidationError
from bolster.data_sources.nisra.pxstat import PxStatError

_PATCH = "bolster.data_sources.dfe.apprenticeships_ni.read_dataset"


def lgd_fixture(belfast_label="Belfast"):
    rows = []
    for year in (2023, 2024):
        for code, label in (
            ("N09000003", belfast_label),
            ("N92000002", "Northern Ireland"),
            ("Unknown", "Unknown"),
        ):
            for level, level_label, value in (("Level2", "Level 2", 10.0), ("LevelNA", "Level not assigned", None)):
                rows.append(
                    {
                        "STATISTIC": "APPSNI",
                        "TLIST(A1)": year,
                        "LGD2014": code,
                        "Local Government District": label,
                        "Level": level,
                        "Level Label": level_label,
                        "VALUE": value,
                    }
                )
    return pd.DataFrame(rows)


def aa_fixture():
    return pd.DataFrame(
        [
            {
                "STATISTIC": "APPSNI",
                "TLIST(A1)": y,
                "AA": "N06000001",
                "Assembly Area": "Belfast East",
                "Level": "All",
                "Level Label": "All",
                "VALUE": v,
            }
            for y, v in ((2023, 5.0), (2024, 7.0))
        ]
    )


def type_fixture():
    return pd.DataFrame(
        [
            {
                "STATISTIC": stat,
                "TLIST(A1)": ay,
                "LGD": "N09000001",
                "Local Government District": "Antrim and Newtownabbey",
                "APPTYPE": "APPSNI",
                "Type of apprenticeship": "ApprenticeshipsNI",
                "VALUE": 3.0,
            }
            for stat in ("START", "ALL")
            for ay in ("2023/24", "2024/25")
        ]
    )


def stem_fixture():
    return pd.DataFrame(
        [
            {
                "STATISTIC": "ALL",
                "TLIST(A1)": ay,
                "APPTYPE": "HLAFE",
                "Type of apprenticeship": "HLA FE",
                "SEX": sex,
                "Sex Label": label,
                "VALUE": v,
            }
            for ay in ("2023/24", "2024/25")
            for sex, label, v in (("1", "Females", 1.0), ("2", "Males", 4.0), ("ALL", "All persons", 5.0))
        ]
    )


class TestAccessors:
    def test_lgd_columns_and_names(self):
        with patch(_PATCH, return_value=lgd_fixture()):
            df = ani.get_occupancy_by_lgd()
        assert list(df.columns) == ["year", "lgd_code", "lgd", "level_code", "level", "occupancy"]
        assert set(df["year"]) == {2023, 2024}
        assert df.loc[df["lgd_code"] == "N09000003", "lgd"].iloc[0] == "Belfast"
        assert df.loc[df["lgd_code"] == ani.NI_CODE, "lgd"].iloc[0] == "Northern Ireland"
        assert df.loc[df["lgd_code"] == ani.UNKNOWN_CODE, "lgd"].iloc[0] == "Unknown"
        assert df["occupancy"].isna().sum() == 6

    def test_lgd_label_case_drift_does_not_change_code_join(self):
        """A label re-cased between publications still joins on the code and gets the canonical name."""
        with patch(_PATCH, return_value=lgd_fixture("BELFAST")):
            drifted = ani.get_occupancy_by_lgd()
        with patch(_PATCH, return_value=lgd_fixture("Belfast")):
            original = ani.get_occupancy_by_lgd()
        merged = original.merge(drifted, on=["year", "lgd_code", "level_code"], suffixes=("_a", "_b"))
        assert len(merged) == len(original)
        assert (merged["lgd_a"] == merged["lgd_b"]).all()

    def test_assembly_area(self):
        with patch(_PATCH, return_value=aa_fixture()):
            df = ani.get_occupancy_by_assembly_area()
        assert list(df.columns) == ["year", "aa_code", "assembly_area", "level_code", "level", "occupancy"]
        assert df["occupancy"].tolist() == [5.0, 7.0]

    def test_lgd_by_type(self):
        with patch(_PATCH, return_value=type_fixture()):
            df = ani.get_by_lgd_and_type()
        assert set(df["academic_year"]) == {"2023/24", "2024/25"}
        assert set(df["year_start"]) == {2023, 2024}
        assert set(df["measure_code"]) == {"START", "ALL"}
        assert df["lgd"].iloc[0] == "Antrim and Newtownabbey"

    def test_stem_by_sex(self):
        with patch(_PATCH, return_value=stem_fixture()):
            df = ani.get_stem_by_sex()
        assert set(df["sex_code"]) == {"1", "2", "ALL"}
        assert df.groupby("academic_year")["value"].sum().tolist() == [10.0, 10.0]


class TestErrors:
    def test_missing_matrix_raises_not_found(self):
        with patch(_PATCH, side_effect=PxStatError("rejected")), pytest.raises(DfEDataNotFoundError, match="APPSNILGD"):
            ani.get_occupancy_by_lgd()

    def test_empty_matrix_raises_not_found(self):
        with patch(_PATCH, return_value=pd.DataFrame()), pytest.raises(DfEDataNotFoundError, match="no rows"):
            ani.get_occupancy_by_assembly_area()

    def test_missing_column_raises_validation(self):
        missing = type_fixture().drop(columns=["APPTYPE"])
        with patch(_PATCH, return_value=missing), pytest.raises(DfEValidationError, match="APPTYPE"):
            ani.get_by_lgd_and_type()

    def test_negative_value_raises_validation(self):
        bad = stem_fixture()
        bad.loc[0, "VALUE"] = -1.0
        with patch(_PATCH, return_value=bad), pytest.raises(DfEValidationError, match="negative"):
            ani.get_stem_by_sex()


class TestValidateData:
    def test_valid(self):
        assert ani.validate_data(pd.DataFrame({"year": [1, 2], "value": [1.0, None]}))

    def test_year_start_column_is_used(self):
        assert ani.validate_data(pd.DataFrame({"year_start": [1, 2], "value": [1.0, 2.0]}))

    def test_empty(self):
        with pytest.raises(DfEValidationError, match="empty"):
            ani.validate_data(pd.DataFrame())

    def test_too_few_years(self):
        with pytest.raises(DfEValidationError, match="distinct years"):
            ani.validate_data(pd.DataFrame({"year": [1, 1], "value": [1.0, 2.0]}))

    def test_duplicate_keys(self):
        with pytest.raises(DfEValidationError, match="Duplicate"):
            ani.validate_data(pd.DataFrame({"year": [1, 2, 2], "value": [1.0, 2.0, 3.0]}), key=["year"])

    def test_negative(self):
        with pytest.raises(DfEValidationError, match="Negative"):
            ani.validate_data(pd.DataFrame({"year": [1, 2], "occupancy": [1.0, -2.0]}))


class TestCli:
    @pytest.mark.parametrize(
        "dataset, fixture",
        [("lgd", lgd_fixture), ("assembly-area", aa_fixture), ("lgd-by-type", type_fixture), ("stem", stem_fixture)],
    )
    def test_datasets_csv(self, dataset, fixture):
        with patch(_PATCH, return_value=fixture()):
            result = CliRunner().invoke(cli, ["dfe", "apprenticeships-ni", "--format", "csv", "--table", dataset])
        assert result.exit_code == 0, result.output
        assert "year" in result.output or "academic_year" in result.output

    def test_json_and_save(self, tmp_path):
        out = tmp_path / "o.json"
        with patch(_PATCH, return_value=aa_fixture()):
            result = CliRunner().invoke(
                cli, ["dfe", "apprenticeships-ni", "--format", "csv", "--table", "assembly-area", "--export", str(out)]
            )
            assert result.exit_code == 0, result.output
            assert out.read_text().startswith("[")
            csv_out = tmp_path / "o.csv"
            CliRunner().invoke(
                cli,
                ["dfe", "apprenticeships-ni", "--format", "csv", "--table", "assembly-area", "--export", str(csv_out)],
            )
            assert csv_out.read_text().startswith("year")
            result = CliRunner().invoke(
                cli, ["dfe", "apprenticeships-ni", "--format", "csv", "--table", "assembly-area", "--format", "json"]
            )
            assert result.output.lstrip().startswith("[") or "[" in result.output

    def test_error_aborts(self):
        with patch(_PATCH, side_effect=PxStatError("nope")):
            result = CliRunner().invoke(cli, ["dfe", "apprenticeships-ni", "--format", "csv"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_lgd_occupancy():
    df = ani.get_occupancy_by_lgd()
    ni_total = df[(df["lgd_code"] == ani.NI_CODE) & (df["level_code"] == "All")]
    assert ni_total["year"].min() <= 2019
    assert ni_total["occupancy"].min() > 5000
    assert df.loc[df["lgd_code"] != ani.NI_CODE, "lgd_code"].nunique() >= 11
