"""Tests for dfe.further_education_activity.

Offline tests patch ``read_dataset`` with small fixtures shaped like the PxStat
CSVs; one light live smoke test reads the real matrices.
"""

from unittest.mock import patch

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfe import further_education_activity as fea
from bolster.data_sources.dfe._base import DfEDataNotFoundError, DfEValidationError
from bolster.data_sources.nisra.pxstat import PxStatError

_PATCH = "bolster.data_sources.dfe.further_education_activity.read_dataset"


def lgd_fixture(statistic="FEENROLn", scale=1.0, belfast_label="Belfast"):
    return pd.DataFrame(
        [
            {
                "STATISTIC": statistic,
                "TLIST(A1)": ay,
                "LGD2014": code,
                "Local Government District": label,
                "VALUE": value * scale,
            }
            for ay in ("2023/24", "2024/25")
            for code, label, value in (
                ("N09000003", belfast_label, 100.0),
                ("N09000001", "Antrim and Newtownabbey", 50.0),
                ("N92000002", "Northern Ireland", 160.0),
            )
        ]
    )


def aa_fixture(statistic="FEENROLn", scale=1.0):
    return pd.DataFrame(
        [
            {
                "STATISTIC": statistic,
                "TLIST(A1)": ay,
                "AA": code,
                "Assembly Area": label,
                "VALUE": value * scale,
            }
            for ay in ("2023/24", "2024/25")
            for code, label, value in (
                ("N06000001", "Belfast East", 5.0),
                ("N92000002", "Northern Ireland", 8.0),
            )
        ]
    )


def by_matrix(**frames):
    """A ``read_dataset`` stand-in that serves a fixture per matrix code."""
    return lambda matrix, **_: frames[matrix].copy()


class TestAccessors:
    def test_enrolments_by_lgd(self):
        with patch(_PATCH, return_value=lgd_fixture()):
            df = fea.get_enrolments_by_lgd()
        assert list(df.columns) == ["academic_year", "year_start", "lgd_code", "lgd", "enrolments"]
        assert set(df["year_start"]) == {2023, 2024}
        assert df.loc[df["lgd_code"] == "N09000003", "lgd"].iloc[0] == "Belfast"
        assert df.loc[df["lgd_code"] == fea.NI_CODE, "lgd"].iloc[0] == "Northern Ireland"

    def test_lgd_label_case_drift_does_not_change_code_join(self):
        """A label re-cased between publications still joins on the code and gets the canonical name."""
        with patch(_PATCH, return_value=lgd_fixture(belfast_label="BELFAST")):
            drifted = fea.get_enrolments_by_lgd()
        with patch(_PATCH, return_value=lgd_fixture()):
            original = fea.get_enrolments_by_lgd()
        merged = original.merge(drifted, on=["academic_year", "lgd_code"], suffixes=("_a", "_b"))
        assert len(merged) == len(original)
        assert (merged["lgd_a"] == merged["lgd_b"]).all()

    def test_enrolments_by_assembly_area(self):
        with patch(_PATCH, return_value=aa_fixture()):
            df = fea.get_enrolments_by_assembly_area()
        assert list(df.columns) == ["academic_year", "year_start", "aa_code", "assembly_area", "enrolments"]
        assert df.loc[df["aa_code"] == "N06000001", "enrolments"].tolist() == [5.0, 5.0]

    def test_achievements(self):
        with patch(_PATCH, return_value=lgd_fixture("FEACHMn")):
            assert "achievements" in fea.get_achievements_by_lgd().columns
        with patch(_PATCH, return_value=aa_fixture("FEACHMn")):
            assert "achievements" in fea.get_achievements_by_assembly_area().columns

    def test_activity_by_lgd_joins_on_codes(self):
        reader = by_matrix(
            FEENROLLGD=lgd_fixture(),
            FEACHMLGD=lgd_fixture("FEACHMn", scale=0.5, belfast_label="BELFAST"),
        )
        with patch(_PATCH, side_effect=reader):
            df = fea.get_activity_by_lgd()
        assert list(df.columns) == [
            "academic_year",
            "year_start",
            "lgd_code",
            "lgd",
            "enrolments",
            "achievements",
            "achievements_per_enrolment",
        ]
        assert len(df) == 6
        assert (df["achievements_per_enrolment"] == 0.5).all()
        assert df.loc[df["lgd_code"] == "N09000003", "lgd"].iloc[0] == "Belfast"

    def test_activity_by_assembly_area(self):
        reader = by_matrix(FEENROLAA=aa_fixture(), FEACHMAA=aa_fixture("FEACHMn", scale=0.25))
        with patch(_PATCH, side_effect=reader):
            df = fea.get_activity_by_assembly_area()
        assert (df["achievements_per_enrolment"] == 0.25).all()
        assert "assembly_area" in df.columns

    def test_activity_mismatched_keys_raise(self):
        achievements = lgd_fixture("FEACHMn")
        achievements = achievements[achievements["LGD2014"] != "N09000001"]
        reader = by_matrix(FEENROLLGD=lgd_fixture(), FEACHMLGD=achievements)
        with patch(_PATCH, side_effect=reader), pytest.raises(DfEValidationError, match="different"):
            fea.get_activity_by_lgd()


class TestErrors:
    def test_missing_matrix_raises_not_found(self):
        with (
            patch(_PATCH, side_effect=PxStatError("rejected")),
            pytest.raises(DfEDataNotFoundError, match="FEENROLLGD"),
        ):
            fea.get_enrolments_by_lgd()

    def test_empty_matrix_raises_not_found(self):
        with patch(_PATCH, return_value=pd.DataFrame()), pytest.raises(DfEDataNotFoundError, match="no rows"):
            fea.get_enrolments_by_assembly_area()

    def test_missing_column_raises_validation(self):
        with (
            patch(_PATCH, return_value=lgd_fixture().drop(columns=["LGD2014"])),
            pytest.raises(DfEValidationError, match="LGD2014"),
        ):
            fea.get_achievements_by_lgd()

    def test_negative_value_raises_validation(self):
        bad = aa_fixture()
        bad.loc[0, "VALUE"] = -1.0
        with patch(_PATCH, return_value=bad), pytest.raises(DfEValidationError, match="negative"):
            fea.get_achievements_by_assembly_area()

    def test_single_year_raises_validation(self):
        one_year = lgd_fixture()
        one_year = one_year[one_year["TLIST(A1)"] == "2024/25"]
        with patch(_PATCH, return_value=one_year), pytest.raises(DfEValidationError, match="distinct years"):
            fea.get_enrolments_by_lgd()


class TestValidateData:
    def test_valid(self):
        assert fea.validate_data(pd.DataFrame({"year_start": [1, 2], "achievements": [1.0, None]}))

    def test_empty(self):
        with pytest.raises(DfEValidationError, match="empty"):
            fea.validate_data(pd.DataFrame())

    def test_duplicate_keys(self):
        with pytest.raises(DfEValidationError, match="Duplicate"):
            fea.validate_data(
                pd.DataFrame({"year_start": [1, 2, 2], "enrolments": [1.0, 2.0, 3.0]}), key=["year_start"]
            )

    def test_negative(self):
        with pytest.raises(DfEValidationError, match="Negative"):
            fea.validate_data(pd.DataFrame({"year_start": [1, 2], "enrolments": [1.0, -2.0]}))


class TestCli:
    @pytest.mark.parametrize(
        "dataset",
        [
            "enrolments-lgd",
            "enrolments-assembly-area",
            "achievements-lgd",
            "achievements-assembly-area",
            "activity-lgd",
            "activity-assembly-area",
        ],
    )
    def test_datasets_csv(self, dataset):
        reader = by_matrix(
            FEENROLLGD=lgd_fixture(),
            FEACHMLGD=lgd_fixture("FEACHMn"),
            FEENROLAA=aa_fixture(),
            FEACHMAA=aa_fixture("FEACHMn"),
        )
        with patch(_PATCH, side_effect=reader):
            result = CliRunner().invoke(
                cli, ["dfe", "further-education-activity", "--format", "csv", "--dataset", dataset]
            )
        assert result.exit_code == 0, result.output
        assert "academic_year" in result.output

    def test_json_and_save(self, tmp_path):
        base = ["dfe", "further-education-activity", "--format", "csv", "--dataset", "enrolments-assembly-area"]
        with patch(_PATCH, return_value=aa_fixture()):
            out = tmp_path / "o.json"
            result = CliRunner().invoke(cli, [*base, "--save", str(out)])
            assert result.exit_code == 0, result.output
            assert out.read_text().startswith("[")
            csv_out = tmp_path / "o.csv"
            CliRunner().invoke(cli, [*base, "--save", str(csv_out)])
            assert csv_out.read_text().startswith("academic_year")
            result = CliRunner().invoke(cli, [*base, "--format", "json"])
            assert "[" in result.output

    def test_error_aborts(self):
        with patch(_PATCH, side_effect=PxStatError("nope")):
            result = CliRunner().invoke(cli, ["dfe", "further-education-activity", "--format", "csv"])
        assert result.exit_code != 0


def dea_fixture(statistic="FEENROLn", scale=1.0, label="Macedon"):
    return pd.DataFrame(
        [
            {
                "STATISTIC": statistic,
                "TLIST(A1)": ay,
                "DEA2014": code,
                "District Electoral Area": name,
                "VALUE": value * scale,
            }
            for ay in ("2023/24", "2024/25")
            for code, name, value in (("N10000106", label, 40.0), ("N92000002", "Northern Ireland", 160.0))
        ]
    )


def hsct_fixture(statistic="FEENROLn", scale=1.0, belfast_label="Belfast"):
    return pd.DataFrame(
        [
            {
                "STATISTIC": statistic,
                "TLIST(A1)": ay,
                "HSCT": code,
                "Health and Social Care Trust": name,
                "VALUE": value * scale,
            }
            for ay in ("2023/24", "2024/25")
            for code, name, value in (
                ("BHSCT", belfast_label, 60.0),
                ("SEHSCT", "South Eastern", 40.0),
                ("N92000002", "Northern Ireland", 160.0),
            )
        ]
    )


class TestDeaAndHsct:
    def test_dea_accessors_keep_published_label(self):
        with patch(_PATCH, return_value=dea_fixture(label="Macedon And Others")):
            df = fea.get_enrolments_by_dea()
        assert list(df.columns) == ["academic_year", "year_start", "dea_code", "dea", "enrolments"]
        assert df.loc[df["dea_code"] == "N10000106", "dea"].iloc[0] == "Macedon And Others"
        with patch(_PATCH, return_value=dea_fixture("FEACHMn")):
            assert "achievements" in fea.get_achievements_by_dea().columns

    def test_hsct_label_is_short_name_whatever_the_source_label(self):
        long_label = "Belfast Health and Social Care Trust"
        with patch(_PATCH, return_value=hsct_fixture("FEACHMn", belfast_label=long_label)):
            df = fea.get_achievements_by_hsct()
        assert list(df.columns) == ["academic_year", "year_start", "hsct_code", "hsct", "achievements"]
        assert df.loc[df["hsct_code"] == "BHSCT", "hsct"].iloc[0] == "Belfast"
        assert df.loc[df["hsct_code"] == "SEHSCT", "hsct"].iloc[0] == "South Eastern"
        assert df.loc[df["hsct_code"] == fea.NI_CODE, "hsct"].iloc[0] == "Northern Ireland"

    def test_hsct_enrolments(self):
        with patch(_PATCH, return_value=hsct_fixture()):
            assert "enrolments" in fea.get_enrolments_by_hsct().columns

    def test_activity_by_dea_and_hsct(self):
        reader = by_matrix(
            FEENROLDEA=dea_fixture(),
            FEACHMDEA=dea_fixture("FEACHMn", scale=0.5),
            FEENROLHSCT=hsct_fixture(),
            FEACHMHSCT=hsct_fixture("FEACHMn", scale=0.25),
        )
        with patch(_PATCH, side_effect=reader):
            dea = fea.get_activity_by_dea()
            hsct = fea.get_activity_by_hsct()
        assert (dea["achievements_per_enrolment"] == 0.5).all()
        assert (hsct["achievements_per_enrolment"] == 0.25).all()
        assert {"dea_code", "dea"} <= set(dea.columns)
        assert {"hsct_code", "hsct"} <= set(hsct.columns)

    def test_missing_dea_matrix_raises(self):
        with (
            patch(_PATCH, side_effect=PxStatError("rejected")),
            pytest.raises(DfEDataNotFoundError, match="FEENROLDEA"),
        ):
            fea.get_enrolments_by_dea()

    @pytest.mark.parametrize(
        "dataset",
        ["enrolments-dea", "achievements-dea", "activity-dea", "enrolments-hsct", "achievements-hsct", "activity-hsct"],
    )
    def test_cli(self, dataset):
        reader = by_matrix(
            FEENROLDEA=dea_fixture(),
            FEACHMDEA=dea_fixture("FEACHMn"),
            FEENROLHSCT=hsct_fixture(),
            FEACHMHSCT=hsct_fixture("FEACHMn"),
        )
        with patch(_PATCH, side_effect=reader):
            result = CliRunner().invoke(
                cli, ["dfe", "further-education-activity", "--format", "csv", "--dataset", dataset]
            )
        assert result.exit_code == 0, result.output
        assert "academic_year" in result.output


@pytest.mark.network
def test_live_smoke_activity_by_lgd():
    df = fea.get_activity_by_lgd()
    assert df["year_start"].min() <= 2017
    assert df.loc[df["lgd_code"] != fea.NI_CODE, "lgd_code"].nunique() == 11
    ni = df[df["lgd_code"] == fea.NI_CODE]
    assert ni["enrolments"].min() > 10_000
    assert (ni["achievements"] < ni["enrolments"]).all()
