"""Integrity and validation tests for nisra.deprivation.

Network tests download the live NIMDM2017 SOA-level results file from NISRA.
Validation unit tests run entirely in-process (no network calls).
"""

import pandas as pd
import pytest

from bolster.data_sources.nisra import deprivation
from bolster.data_sources.nisra._base import NISRAValidationError


class TestDeprivationIntegrity:
    """Integration tests against the live NIMDM2017 SOA results file."""

    @pytest.fixture(scope="class")
    def latest_data(self) -> pd.DataFrame:
        return deprivation.get_latest_data()

    def test_required_columns(self, latest_data: pd.DataFrame) -> None:
        required = {
            "lgd",
            "urban_rural",
            "soa_code",
            "soa_name",
            "mdm_rank",
            "income_rank",
            "employment_rank",
            "health_disability_rank",
            "education_rank",
            "access_to_services_rank",
            "living_environment_rank",
            "crime_disorder_rank",
        }
        assert required <= set(latest_data.columns), f"Missing columns: {required - set(latest_data.columns)}"

    def test_not_empty(self, latest_data: pd.DataFrame) -> None:
        assert len(latest_data) > 0

    def test_soa_count(self, latest_data: pd.DataFrame) -> None:
        assert latest_data["soa_code"].nunique() >= 880, f"Expected ~890 SOAs, got {latest_data['soa_code'].nunique()}"

    def test_soa_codes_unique(self, latest_data: pd.DataFrame) -> None:
        assert not latest_data["soa_code"].duplicated().any()

    def test_mdm_rank_is_complete_permutation(self, latest_data: pd.DataFrame) -> None:
        ranks = sorted(latest_data["mdm_rank"].dropna().tolist())
        assert ranks == list(range(1, len(latest_data) + 1))

    def test_domain_ranks_within_range(self, latest_data: pd.DataFrame) -> None:
        n = len(latest_data)
        domain_cols = [
            "income_rank",
            "employment_rank",
            "health_disability_rank",
            "education_rank",
            "access_to_services_rank",
            "living_environment_rank",
            "crime_disorder_rank",
        ]
        for col in domain_cols:
            values = latest_data[col].dropna()
            assert values.min() >= 1
            assert values.max() <= n

    def test_multiple_lgds_present(self, latest_data: pd.DataFrame) -> None:
        assert latest_data["lgd"].nunique() >= 8

    def test_validate_data_passes(self, latest_data: pd.DataFrame) -> None:
        assert deprivation.validate_data(latest_data) is True


class TestValidation:
    """Unit tests for validation edge cases - no network calls needed."""

    def _valid_df(self, n: int = 890) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "soa_code": [f"SOA{i:04d}" for i in range(n)],
                "soa_name": [f"Area_{i}" for i in range(n)],
                "lgd": ["Belfast"] * n,
                "urban_rural": ["Urban"] * n,
                "mdm_rank": list(range(1, n + 1)),
                "income_rank": list(range(1, n + 1)),
                "employment_rank": list(range(1, n + 1)),
                "health_disability_rank": list(range(1, n + 1)),
                "education_rank": list(range(1, n + 1)),
                "access_to_services_rank": list(range(1, n + 1)),
                "living_environment_rank": list(range(1, n + 1)),
                "crime_disorder_rank": list(range(1, n + 1)),
            }
        )

    def test_validate_empty_dataframe(self) -> None:
        df = self._valid_df(0)
        with pytest.raises(NISRAValidationError, match="empty"):
            deprivation.validate_data(df)

    def test_validate_missing_columns(self) -> None:
        df = self._valid_df().drop(columns=["mdm_rank"])
        with pytest.raises(NISRAValidationError, match="Missing required columns"):
            deprivation.validate_data(df)

    def test_validate_too_few_soas(self) -> None:
        df = self._valid_df(100)
        with pytest.raises(NISRAValidationError, match="Expected ~890 SOAs"):
            deprivation.validate_data(df)

    def test_validate_duplicate_soa_codes(self) -> None:
        df = self._valid_df()
        df.loc[1, "soa_code"] = df.loc[0, "soa_code"]
        with pytest.raises(NISRAValidationError, match="Duplicate soa_code"):
            deprivation.validate_data(df)

    def test_validate_rank_out_of_range(self) -> None:
        df = self._valid_df()
        df.loc[0, "mdm_rank"] = 0
        with pytest.raises(NISRAValidationError, match="outside the expected"):
            deprivation.validate_data(df)

    def test_validate_rank_above_range(self) -> None:
        df = self._valid_df()
        df.loc[0, "mdm_rank"] = len(df) + 100
        with pytest.raises(NISRAValidationError, match="outside the expected"):
            deprivation.validate_data(df)

    def test_validate_non_unique_ranks(self) -> None:
        df = self._valid_df()
        df["mdm_rank"] = 1
        with pytest.raises(NISRAValidationError, match="near-.unique ranks"):
            deprivation.validate_data(df)

    def test_validate_valid_data_passes(self) -> None:
        df = self._valid_df()
        assert deprivation.validate_data(df) is True


class TestSummariseByLgd:
    """Offline unit tests for summarise_by_lgd using a synthetic 890-SOA frame."""

    def _frame(self) -> pd.DataFrame:
        n = 890
        ranks = list(range(1, n + 1))
        # Belfast holds ranks 1-100 (most deprived); the rest are spread over the other 10 districts.
        others = sorted(deprivation._EXPECTED_LGDS - {"Belfast"})
        lgd = ["Belfast"] * 100 + [others[i % 10] for i in range(n - 100)]
        data = {"soa_code": [f"S{i:04d}" for i in ranks], "lgd": lgd}
        data.update(dict.fromkeys(deprivation._RANK_COLUMNS, ranks))
        return pd.DataFrame(data)

    def test_one_row_per_district(self) -> None:
        out = deprivation.summarise_by_lgd(self._frame())
        assert len(out) == 11
        assert out["soa_count"].sum() == 890

    def test_cutoffs_and_rank_direction(self) -> None:
        out = deprivation.summarise_by_lgd(self._frame()).set_index("lgd")
        # Belfast has ranks 1-100: 89 within the top 10% (<=89), all 100 within the top 20% (<=178).
        assert out.loc["Belfast", "n_most_deprived_10pct"] == 89
        assert out.loc["Belfast", "n_most_deprived_20pct"] == 100
        assert out.loc["Belfast", "share_most_deprived_10pct"] == pytest.approx(0.89)
        assert out.loc["Belfast", "share_most_deprived_20pct"] == pytest.approx(1.0)
        assert out["n_most_deprived_10pct"].sum() == 89
        assert out["n_most_deprived_20pct"].sum() == 178
        # Rank 1 is most deprived, so Belfast has the lowest mean rank.
        assert out["mean_mdm_rank"].idxmin() == "Belfast"
        assert out.loc["Belfast", "mean_mdm_rank"] == pytest.approx(50.5)
        assert out.loc["Belfast", "median_mdm_rank"] == pytest.approx(50.5)

    def test_domain_mean_columns(self) -> None:
        out = deprivation.summarise_by_lgd(self._frame())
        for col in deprivation._RANK_COLUMNS[1:]:
            assert f"mean_{col}" in out.columns

    def test_wrong_soa_count_raises(self) -> None:
        with pytest.raises(NISRAValidationError, match="Expected 890 unique SOAs"):
            deprivation.summarise_by_lgd(self._frame().iloc[:800])

    def test_missing_district_raises(self) -> None:
        df = self._frame()
        df.loc[0, "lgd"] = None
        with pytest.raises(NISRAValidationError, match="no district name"):
            deprivation.summarise_by_lgd(df)

    def test_unexpected_district_raises(self) -> None:
        df = self._frame()
        df.loc[df["lgd"] == "Belfast", "lgd"] = "Atlantis"
        with pytest.raises(NISRAValidationError, match="Atlantis"):
            deprivation.summarise_by_lgd(df)

    def test_alternative_spellings_are_reported_under_canonical_names(self) -> None:
        df = self._frame()
        df["lgd"] = df["lgd"].replace(
            {"Derry City and Strabane": "Derry City & Strabane", "Mid and East Antrim": "mid & east antrim"}
        )
        out = deprivation.summarise_by_lgd(df)
        assert set(out["lgd"]) == deprivation._EXPECTED_LGDS

    def test_district_missing_after_normalisation_raises(self) -> None:
        df = self._frame()
        df.loc[df["lgd"] == "Mid Ulster", "lgd"] = "Belfast"
        with pytest.raises(NISRAValidationError, match="Mid Ulster"):
            deprivation.summarise_by_lgd(df)

    def test_missing_column_raises(self) -> None:
        with pytest.raises(NISRAValidationError, match="Missing required columns"):
            deprivation.summarise_by_lgd(self._frame().drop(columns=["lgd"]))


class TestSummariseByLgdLive:
    """Light live smoke test against the real NIMDM file."""

    def test_live_summary(self) -> None:
        out = deprivation.summarise_by_lgd()
        assert len(out) == 11
        assert out["soa_count"].sum() == 890
        assert out["n_most_deprived_20pct"].sum() == 178
