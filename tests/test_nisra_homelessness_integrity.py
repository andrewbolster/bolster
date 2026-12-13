"""Integrity tests for NISRA Homelessness Bulletin module.

Validates real data quality, structure, and consistency for NI homelessness
statistics published by the Department for Communities NI (DfC) / NIHE.

Data is sourced from Excel workbooks downloaded directly from:
https://www.communities-ni.gov.uk/articles/northern-ireland-homelessness-bulletin

Coverage: biannual (Apr–Sep and Oct–Mar), 2018/19 to present.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pandas as pd
import pytest

from bolster.data_sources.nisra import homelessness
from bolster.data_sources.nisra._base import NISRAValidationError

if TYPE_CHECKING:
    from pathlib import Path

_ELEVEN_LGDS = {
    "Antrim and Newtownabbey",
    "Ards and North Down",
    "Armagh City, Banbridge and Craigavon",
    "Belfast",
    "Causeway Coast and Glens",
    "Derry City and Strabane",
    "Fermanagh and Omagh",
    "Lisburn and Castlereagh",
    "Mid and East Antrim",
    "Mid Ulster",
    "Newry, Mourne and Down",
}

# Known Apr–Sep 2025 figures from the DfC bulletin
_NI_APR_SEP_2025_PRESENTATIONS = 8_217
_NI_APR_SEP_2025_ACCEPTANCES = 5_813  # equals Apr-Jun + Jul-Sep 2025/26 in nisra.housing_bulletin
_ANCHOR_TOLERANCE = 0.05  # ±5%


class TestPresentationsIntegrity:
    """Integrity tests for homelessness presentations data."""

    @pytest.fixture(scope="class")
    def df(self) -> pd.DataFrame:
        return homelessness.get_latest_data(section="presentations")

    def test_returns_dataframe(self, df: pd.DataFrame) -> None:
        assert isinstance(df, pd.DataFrame)
        assert not df.empty

    def test_required_columns(self, df: pd.DataFrame) -> None:
        assert {"year", "period", "lgd", "presentations", "rate_per_1000"}.issubset(set(df.columns))

    def test_ni_total_present(self, df: pd.DataFrame) -> None:
        assert "Northern Ireland" in df["lgd"].values

    def test_eleven_lgds_present(self, df: pd.DataFrame) -> None:
        names = set(df["lgd"].unique())
        missing = _ELEVEN_LGDS - names
        assert not missing, f"Missing LGDs: {missing}"

    def test_covers_both_periods(self, df: pd.DataFrame) -> None:
        periods = set(df["period"].unique())
        assert "Apr-Sep" in periods
        assert "Oct-Mar" in periods

    def test_historical_coverage_from_2018(self, df: pd.DataFrame) -> None:
        years = set(df["year"].unique())
        assert any(y.startswith("2018") for y in years), f"No 2018/19 data in: {sorted(years)}"

    def test_no_negative_presentations(self, df: pd.DataFrame) -> None:
        assert (df["presentations"].dropna() >= 0).all()

    def test_ni_total_apr_sep_2025_anchor(self, df: pd.DataFrame) -> None:
        """NI total Apr–Sep 2025 presentations should be ~8,217."""
        ni_row = df[(df["lgd"] == "Northern Ireland") & (df["year"] == "2025/26") & (df["period"] == "Apr-Sep")]
        if ni_row.empty:
            pytest.skip("Apr–Sep 2025/26 data not present")
        count = ni_row["presentations"].iloc[0]
        assert abs(count - _NI_APR_SEP_2025_PRESENTATIONS) / _NI_APR_SEP_2025_PRESENTATIONS <= _ANCHOR_TOLERANCE, (
            f"NI presentations {count:,} not within 5% of expected {_NI_APR_SEP_2025_PRESENTATIONS:,}"
        )

    def test_belfast_is_largest_lgd(self, df: pd.DataFrame) -> None:
        """Belfast should have the highest presentations among individual LGDs."""
        lgd_only = df[df["lgd"] != "Northern Ireland"]
        by_lgd = lgd_only.groupby("lgd")["presentations"].sum()
        if by_lgd.empty:
            pytest.skip("No LGD data")
        assert by_lgd.idxmax() == "Belfast", f"Expected Belfast largest, got {by_lgd.idxmax()}"

    def test_validation_passes(self, df: pd.DataFrame) -> None:
        assert homelessness.validate_data(df, section="presentations") is True


class TestAcceptancesIntegrity:
    """Integrity tests for homelessness acceptances data."""

    @pytest.fixture(scope="class")
    def df(self) -> pd.DataFrame:
        return homelessness.get_latest_data(section="acceptances")

    @pytest.fixture(scope="class")
    def presentations_df(self) -> pd.DataFrame:
        return homelessness.get_latest_data(section="presentations")

    def test_returns_dataframe(self, df: pd.DataFrame) -> None:
        assert isinstance(df, pd.DataFrame)
        assert not df.empty

    def test_required_columns(self, df: pd.DataFrame) -> None:
        assert list(df.columns) == ["year", "period", "lgd", "acceptances", "lgd_code"]

    def test_ni_total_present(self, df: pd.DataFrame) -> None:
        assert "Northern Ireland" in df["lgd"].values

    def test_no_negative_acceptances(self, df: pd.DataFrame) -> None:
        assert (df["acceptances"].dropna() >= 0).all()

    def test_ni_total_apr_sep_2025_anchor(self, df: pd.DataFrame) -> None:
        """NI total Apr–Sep 2025 acceptances should be ~5,813."""
        ni_row = df[(df["lgd"] == "Northern Ireland") & (df["year"] == "2025/26") & (df["period"] == "Apr-Sep")]
        if ni_row.empty:
            pytest.skip("Apr–Sep 2025/26 data not present")
        count = ni_row["acceptances"].iloc[0]
        assert abs(count - _NI_APR_SEP_2025_ACCEPTANCES) / _NI_APR_SEP_2025_ACCEPTANCES <= _ANCHOR_TOLERANCE, (
            f"NI acceptances {count:,} not within 5% of expected {_NI_APR_SEP_2025_ACCEPTANCES:,}"
        )

    def test_acceptances_lte_presentations(self, df: pd.DataFrame, presentations_df: pd.DataFrame) -> None:
        """NI-level acceptances must not exceed presentations in any period."""
        ni_pres = presentations_df[presentations_df["lgd"] == "Northern Ireland"].set_index(["year", "period"])[
            "presentations"
        ]
        ni_acc = df[df["lgd"] == "Northern Ireland"].set_index(["year", "period"])["acceptances"]
        shared = ni_pres.index.intersection(ni_acc.index)
        for idx in shared:
            assert ni_acc[idx] <= ni_pres[idx], (
                f"{idx}: acceptances ({ni_acc[idx]:,}) > presentations ({ni_pres[idx]:,})"
            )

    def test_every_presentations_period_has_acceptances(self, df: pd.DataFrame, presentations_df: pd.DataFrame) -> None:
        """The acceptances sheet has one column per period, so no period may be skipped."""
        assert set(zip(df["year"], df["period"], strict=True)) == set(
            zip(presentations_df["year"], presentations_df["period"], strict=True)
        )

    def test_validation_passes(self, df: pd.DataFrame) -> None:
        assert homelessness.validate_data(df, section="acceptances") is True


class TestCombinedIntegrity:
    """Integrity tests for section='all' combined output."""

    @pytest.fixture(scope="class")
    def df(self) -> pd.DataFrame:
        return homelessness.get_latest_data(section="all")

    def test_has_section_column(self, df: pd.DataFrame) -> None:
        assert "section" in df.columns

    def test_both_sections_present(self, df: pd.DataFrame) -> None:
        assert set(df["section"].unique()) == {"presentations", "acceptances"}

    def test_count_column_present(self, df: pd.DataFrame) -> None:
        assert "count" in df.columns

    def test_no_negative_counts(self, df: pd.DataFrame) -> None:
        assert (df["count"].dropna() >= 0).all()


class TestHousingStockCrossValidation:
    """Cross-validate homelessness rates against housing stock data."""

    @pytest.fixture(scope="class")
    def presentations(self) -> pd.DataFrame:
        return homelessness.get_latest_data(section="presentations")

    @pytest.fixture(scope="class")
    def housing_stock_df(self) -> pd.DataFrame:
        from bolster.data_sources.nisra import housing_stock

        return housing_stock.get_latest_housing_stock(geo="lgd")

    def test_presentations_per_1000_dwellings_plausible(
        self, presentations: pd.DataFrame, housing_stock_df: pd.DataFrame
    ) -> None:
        """NI total presentations-per-1000-dwellings should be in [5, 50] for each overlapping year."""

        def _first_year(y: str) -> int | None:
            m = re.match(r"(\d{4})", y)
            return int(m.group(1)) if m else None

        ni_pres = presentations[presentations["lgd"] == "Northern Ireland"].copy()
        ni_pres["stock_year"] = ni_pres["year"].map(_first_year)
        ni_annual = ni_pres.groupby("stock_year")["presentations"].sum()

        ni_hs = housing_stock_df[housing_stock_df["lgd_name"] == "Northern Ireland"].set_index("year")["total"]

        shared_years = ni_annual.index.intersection(ni_hs.index)
        assert len(shared_years) >= 3, f"Too few overlapping years: {sorted(shared_years)}"

        for yr in shared_years:
            rate = ni_annual[yr] / ni_hs[yr] * 1000
            assert 5 <= rate <= 50, (
                f"Year {yr}: presentations-per-1000-dwellings={rate:.1f} outside expected 5–50 range"
            )


class TestValidationEdgeCases:
    """Unit tests for validate_data() edge cases — no network calls."""

    def _make_base_df(self, section: str = "presentations") -> pd.DataFrame:
        rows = []
        lgds = list(_ELEVEN_LGDS) + ["Northern Ireland"]
        for year in ("2023/24", "2024/25", "2025/26"):
            for period in ("Apr-Sep", "Oct-Mar"):
                for lgd in lgds:
                    rows.append({"year": year, "period": period, "lgd": lgd, section: 500, "rate_per_1000": 1.5})
        return pd.DataFrame(rows)

    def test_validate_empty_dataframe(self) -> None:
        with pytest.raises(NISRAValidationError, match="empty"):
            homelessness.validate_data(pd.DataFrame())

    def test_validate_none(self) -> None:
        with pytest.raises(NISRAValidationError, match="empty"):
            homelessness.validate_data(None)  # type: ignore[arg-type]

    def test_validate_missing_columns(self) -> None:
        df = self._make_base_df().drop(columns=["lgd"])
        with pytest.raises(NISRAValidationError, match="Missing required columns"):
            homelessness.validate_data(df)

    def test_validate_too_few_rows(self) -> None:
        df = self._make_base_df().head(3)
        with pytest.raises(NISRAValidationError, match="Too few rows"):
            homelessness.validate_data(df)

    def test_validate_missing_ni_total(self) -> None:
        df = self._make_base_df()
        df = df[df["lgd"] != "Northern Ireland"].copy()
        with pytest.raises(NISRAValidationError, match="Northern Ireland"):
            homelessness.validate_data(df)

    def test_validate_negative_values(self) -> None:
        df = self._make_base_df()
        df.loc[0, "presentations"] = -1
        with pytest.raises(NISRAValidationError, match="Negative"):
            homelessness.validate_data(df)

    def test_validate_implausibly_low_ni_total(self) -> None:
        df = self._make_base_df()
        # Set all NI rows to 1 — well below the >1000 sanity threshold
        df.loc[df["lgd"] == "Northern Ireland", "presentations"] = 1
        with pytest.raises(NISRAValidationError, match="implausibly low"):
            homelessness.validate_data(df)

    def test_validate_invalid_section(self) -> None:
        with pytest.raises(ValueError):
            homelessness.get_latest_data(section="invalid")

    def test_validate_passes_on_synthetic_data(self) -> None:
        df = self._make_base_df()
        # NI rows need to be > 1000 to pass the sanity check
        df.loc[df["lgd"] == "Northern Ireland", "presentations"] = 5000
        assert homelessness.validate_data(df, section="presentations") is True


class TestNormalisePeriod:
    """Unit tests for _normalise_period() — no network calls."""

    def test_april_september(self) -> None:
        assert homelessness._normalise_period("April-September") == "Apr-Sep"

    def test_october_march(self) -> None:
        assert homelessness._normalise_period("October-March") == "Oct-Mar"

    def test_jul_dec(self) -> None:
        assert homelessness._normalise_period("July-December") == "Jul-Dec"

    def test_jan_jun(self) -> None:
        assert homelessness._normalise_period("January-June") == "Jan-Jun"

    def test_footnote_stripped(self) -> None:
        assert homelessness._normalise_period("April-September¹") == "Apr-Sep"

    def test_apr_jun_financial_year(self) -> None:
        result = homelessness._normalise_period("Apr-Jun (Financial year Q1)")
        assert result == "Apr-Jun"

    def test_passthrough_unknown(self) -> None:
        result = homelessness._normalise_period("Unknown Period")
        assert result == "Unknown Period"


def _presentations_sheet() -> pd.DataFrame:
    """Sheet 1.3 layout: year, period, description rows, then LGD rows; count + rate per period."""
    count = "Households presenting as homeless"
    rate = "Households presenting as homeless per 1,000 population"
    nan = float("nan")
    return pd.DataFrame(
        [
            ["1.3 Households presenting as homeless by local government district1", nan, nan, nan, nan],
            [nan, "2023/242", nan, "2024/25", nan],
            [nan, "October-March", nan, "Apr-Jun (Financial year Q1)\u00b2", nan],
            ["Local government district (LGD)", count, rate, count, rate],
            ["Belfast", 1000, 2.5, "*", "*"],
            [nan, nan, nan, nan, nan],
            ["Northern Ireland", "8,000", 4.25, 4000, "n/a"],
            ["1. Population statistics taken from the most recent NISRA mid-year estimates.", nan, nan, nan, nan],
        ]
    )


def _acceptances_sheet() -> pd.DataFrame:
    """Sheet 2.3 layout: year row, then period row as header; one count column per period."""
    nan = float("nan")
    return pd.DataFrame(
        [
            ["2.3 Households accepted as homeless by local government district", nan, nan, nan],
            [nan, "2023/242", "2024/25", "2024/25"],
            ["Local government district (LGD)", "Oct-Mar", "Apr-Sep", "Oct-Mar"],
            ["Belfast", 700, 650, "x"],
            ["Northern Ireland", 5000, 5100, 4900],
            ["Source: DfC", nan, nan, nan],
            ["Note: revised", nan, nan, nan],
        ]
    )


class TestParseLgdPeriodSheet:
    """Offline tests pinning what each column of the presentations and acceptances sheets means."""

    def test_presentations_pairs_count_with_per_1000_rate(self) -> None:
        df = homelessness._parse_lgd_period_sheet(
            _presentations_sheet(), "presentations", "1_3", "presenting", with_rate=True
        )
        assert list(df.columns) == ["year", "period", "lgd", "presentations", "rate_per_1000", "lgd_code"]
        assert df.astype(object).where(df.notna(), None).to_dict("records") == [
            {
                "year": "2023/24",
                "period": "Oct-Mar",
                "lgd": "Belfast",
                "presentations": 1000,
                "rate_per_1000": 2.5,
                "lgd_code": "N09000003",
            },
            {
                "year": "2023/24",
                "period": "Oct-Mar",
                "lgd": "Northern Ireland",
                "presentations": 8000,
                "rate_per_1000": 4.25,
                "lgd_code": None,
            },
            {
                "year": "2024/25",
                "period": "Apr-Jun",
                "lgd": "Northern Ireland",
                "presentations": 4000,
                "rate_per_1000": None,
                "lgd_code": None,
            },
        ]

    def test_acceptances_has_one_count_column_per_period_and_no_rate(self) -> None:
        df = homelessness._parse_lgd_period_sheet(
            _acceptances_sheet(), "acceptances", "2_3", "accepted", with_rate=False
        )
        assert list(df.columns) == ["year", "period", "lgd", "acceptances", "lgd_code"]
        ni = df[df["lgd"] == "Northern Ireland"]
        assert list(zip(ni["year"], ni["period"], ni["acceptances"], strict=True)) == [
            ("2023/24", "Oct-Mar", 5000),
            ("2024/25", "Apr-Sep", 5100),
            ("2024/25", "Oct-Mar", 4900),
        ]
        # the unparseable Belfast value is skipped, not shifted into another period
        assert len(df[df["lgd"] == "Belfast"]) == 2

    def test_wrong_title_raises(self) -> None:
        with pytest.raises(NISRAValidationError, match="does not mention 'accepted'"):
            homelessness._parse_lgd_period_sheet(_presentations_sheet(), "acceptances", "2_3", "accepted", False)

    def test_missing_header_row_raises(self) -> None:
        sheet = _acceptances_sheet()
        sheet.iat[2, 0] = "Area"
        with pytest.raises(NISRAValidationError, match="no 'Local government district' header"):
            homelessness._parse_lgd_period_sheet(sheet, "acceptances", "2_3", "accepted", False)

    def test_header_rows_missing_above_raises(self) -> None:
        sheet = _presentations_sheet().drop(index=[1, 2]).reset_index(drop=True)
        with pytest.raises(NISRAValidationError, match="header rows are missing"):
            homelessness._parse_lgd_period_sheet(sheet, "presentations", "1_3", "presenting", True)

    def test_column_without_year_period_raises(self) -> None:
        sheet = _acceptances_sheet()
        sheet.iat[1, 1] = float("nan")
        with pytest.raises(NISRAValidationError, match="no year/period header"):
            homelessness._parse_lgd_period_sheet(sheet, "acceptances", "2_3", "accepted", False)

    def test_presentations_count_without_rate_raises(self) -> None:
        sheet = _presentations_sheet().iloc[:, :4]
        with pytest.raises(NISRAValidationError, match="not a count followed by a rate"):
            homelessness._parse_lgd_period_sheet(sheet, "presentations", "1_3", "presenting", True)

    def test_presentations_starting_with_rate_raises(self) -> None:
        sheet = _presentations_sheet()
        sheet.iat[3, 1] = "per 1,000 population"
        with pytest.raises(NISRAValidationError, match="not a count followed by a rate"):
            homelessness._parse_lgd_period_sheet(sheet, "presentations", "1_3", "presenting", True)

    def test_acceptances_with_rate_column_raises(self) -> None:
        sheet = _acceptances_sheet()
        sheet.iat[2, 3] = "Households accepted per 1,000 population"
        with pytest.raises(NISRAValidationError, match="unexpected rate column"):
            homelessness._parse_lgd_period_sheet(sheet, "acceptances", "2_3", "accepted", False)

    def test_sheet_without_period_columns_raises(self) -> None:
        sheet = _acceptances_sheet().iloc[:, :1]
        with pytest.raises(NISRAValidationError, match="no period columns"):
            homelessness._parse_lgd_period_sheet(sheet, "acceptances", "2_3", "accepted", False)


class TestParseWorkbook:
    """Offline tests for the workbook-level parsers using small workbooks written to disk."""

    @staticmethod
    def _workbook(path: Path, sheets: dict[str, pd.DataFrame]) -> Path:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            for name, sheet in sheets.items():
                sheet.to_excel(writer, sheet_name=name, header=False, index=False)
        return path

    def test_parse_both_sections(self, tmp_path: Path) -> None:
        path = self._workbook(tmp_path / "wb.xlsx", {"1_3": _presentations_sheet(), "2_3": _acceptances_sheet()})
        pres = homelessness.parse_presentations(path)
        acc = homelessness.parse_acceptances(path)
        assert "rate_per_1000" in pres.columns
        assert "rate_per_1000" not in acc.columns
        assert acc.loc[acc["lgd"] == "Northern Ireland", "acceptances"].tolist() == [5000, 5100, 4900]

    def test_missing_sheet_raises(self, tmp_path: Path) -> None:
        path = self._workbook(tmp_path / "wb.xlsx", {"1_3": _presentations_sheet()})
        with pytest.raises(NISRAValidationError, match="no sheet '2_3'"):
            homelessness.parse_acceptances(path)
