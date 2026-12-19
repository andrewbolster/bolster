"""Tests for district housing indicators, GDHI per head and mortgage cases (PxStat cubes).

Offline tests build PxStat-shaped frames in code; one live smoke test per module reconciles the real cubes.
"""

from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import household_income as gi
from bolster.data_sources.nisra import housing_indicators as hi
from bolster.data_sources.nisra import mortgage_cases as mc
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.geography import LGDS

NAMES = [lgd.name for lgd in LGDS]


def _districts(periods, stats, value=lambda p, i, s: 10.0 + i):
    """11 real districts per period and statistic."""
    rows = []
    for p in periods:
        for i, name in enumerate(NAMES):
            for s in stats:
                rows.append(
                    {
                        "STATISTIC": s,
                        "TLIST(A1)": p,
                        "Local Government District": name,
                        "VALUE": value(p, i, s),
                    }
                )
    return pd.DataFrame(rows)


def _ni(periods, stats, value=lambda p, s: 100.0):
    return pd.DataFrame(
        [
            {"STATISTIC": s, "TLIST(A1)": p, "EQUALGROUPS": hi.NI_CODE, "VALUE": value(p, s)}
            for p in periods
            for s in stats
        ]
        + [{"STATISTIC": stats[0], "TLIST(A1)": periods[0], "EQUALGROUPS": "1", "VALUE": 5.0}]
    )


def _reader(**cubes):
    return patch.object(hi, "read_dataset", side_effect=lambda matrix, **kw: cubes[matrix])


class TestParsePeriod:
    @pytest.mark.parametrize(
        ("label", "expected"),
        [
            ("2013/14", (2013, 2014)),
            ("2009/10 - 2011/12", (2009, 2012)),
            ("2002/03-2004/05", (2002, 2005)),
            ("1999/00", (1999, 2000)),
        ],
    )
    def test_parse(self, label, expected):
        assert hi.parse_period(label) == expected

    @pytest.mark.parametrize("label", ["nonsense", "2013/15"])
    def test_bad_label_raises(self, label):
        with pytest.raises(NISRAValidationError):
            hi.parse_period(label)


class TestHousingCost:
    def test_district_frame_with_suppressed_cell(self):
        cube = _districts(["2009/10 - 2011/12", "2010/11 - 2012/13"], ["INDHOUSCT"])
        cube.loc[0, "VALUE"] = float("nan")
        with _reader(INDHOUSCTLGD=cube) as read:
            df = hi.get_housing_cost_burden(force_refresh=True)
        read.assert_called_once_with("INDHOUSCTLGD", force_refresh=True)
        assert list(df.columns) == [
            "period",
            "year_start",
            "year_ending",
            "lgd",
            "households_30pct_income_pct",
            "is_total",
            "lgd_code",
        ]
        assert df["households_30pct_income_pct"].isna().sum() == 1
        assert not df["is_total"].any()
        assert df["lgd_code"].notna().all()
        assert df.loc[0, "year_ending"] == 2012
        assert len(df) == 22

    def test_period_filter_and_unpublished(self):
        cube = _districts(["2009/10 - 2011/12", "2010/11 - 2012/13"], ["INDHOUSCT"])
        with _reader(INDHOUSCTLGD=cube):
            assert set(hi.get_housing_cost_burden(period="2010/11 - 2012/13")["period"]) == {"2010/11 - 2012/13"}
            with pytest.raises(NISRADataNotFoundError, match=r"2030/31.*2009/10 - 2011/12"):
                hi.get_housing_cost_burden(period="2030/31")

    def test_not_eleven_districts_raises(self):
        cube = _districts(["2009/10 - 2011/12"], ["INDHOUSCT"]).iloc[:5]
        with _reader(INDHOUSCTLGD=cube), pytest.raises(NISRAValidationError, match="11 districts"):
            hi.get_housing_cost_burden()

    def test_ni_single_years(self):
        with _reader(INDHOUSCTEQ=_ni(["2010/11", "2009/10"], ["INDHOUSCT"], lambda p, s: 11.0)):
            df = hi.get_housing_cost_burden_ni()
            one = hi.get_housing_cost_burden_ni(period="2010/11")
        assert df["period"].tolist() == ["2009/10", "2010/11"]
        assert one["households_30pct_income_pct"].tolist() == [11.0]
        assert list(df.columns) == ["period", "year_start", "year_ending", "households_30pct_income_pct"]

    def test_ni_row_missing_raises(self):
        cube = _ni(["2009/10"], ["INDHOUSCT"]).assign(EQUALGROUPS="1")
        with _reader(INDHOUSCTEQ=cube), pytest.raises(NISRAValidationError, match="N92000002"):
            hi.get_housing_cost_burden_ni()


class TestHousingStress:
    def test_districts_plus_ni(self):
        periods = ["2013/14", "2014/15"]
        cubes = {
            "INDHOUSTRSLGD": _districts(periods, ["INDHOUSTRS"], lambda p, i, s: 100 + i),
            "INDHOUSTRSEQ": _ni(["2012/13", *periods], ["INDHOUSTRS"], lambda p, s: 1111),
        }
        with _reader(**cubes):
            df = hi.get_housing_stress()
            one = hi.get_housing_stress(period="2014/15")
            with pytest.raises(NISRADataNotFoundError):
                hi.get_housing_stress(period="2012/13")
        assert str(df["households_in_housing_stress"].dtype) == "Int64"
        assert df["is_total"].sum() == 2
        assert df.loc[df["is_total"], "lgd_code"].isna().all()
        assert set(df["period"]) == set(periods)
        assert len(one) == 12
        assert df["households_in_housing_stress"].notna().all()


class TestSuitableHousing:
    STATS = ["INDSUITHOUS", "LCI", "UCI"]

    def _cubes(self, stats=None):
        stats = stats or self.STATS
        value = lambda p, i, s: {"INDSUITHOUS": 90.0, "LCI": 85.5, "UCI": 94.5}.get(s, 1.0)  # noqa: E731
        return {
            "INDSUITHOUSLGD": _districts(["2024/25", "2025/26"], stats, value),
            "INDSUITHOUSEQ": _ni(["2024/25", "2025/26"], stats, lambda p, s: value(p, 0, s)),
        }

    def test_estimate_and_interval(self):
        with _reader(**self._cubes()):
            df = hi.get_suitable_housing()
            one = hi.get_suitable_housing(period="2025/26")
            with pytest.raises(NISRADataNotFoundError):
                hi.get_suitable_housing(period="2020/21")
        assert list(df.columns) == [
            "period",
            "year_start",
            "year_ending",
            "lgd",
            "households_satisfied_pct",
            "ci_lower_pct",
            "ci_upper_pct",
            "is_total",
            "lgd_code",
        ]
        assert (df["ci_lower_pct"] <= df["households_satisfied_pct"]).all()
        assert (df["households_satisfied_pct"] <= df["ci_upper_pct"]).all()
        assert len(one) == 12
        assert one["is_total"].sum() == 1

    def test_changed_statistics_raise(self):
        with _reader(**self._cubes(["INDSUITHOUS", "LCI"])), pytest.raises(NISRAValidationError, match="UCI"):
            hi.get_suitable_housing()


def _gdhi():
    rows = []
    for year in (2021, 2022):
        for code, name, value in [
            ("1", "United Kingdom", 22000),
            ("2", "England", 23000),
            ("5", "Northern Ireland", 18000),
        ]:
            rows.append({"TLIST(A1)": year, "REGION": code, "Region Label": name, "VALUE": value + year - 2021})
    return pd.DataFrame(rows)


class TestGdhi:
    def test_frame(self):
        with patch.object(gi, "read_dataset", return_value=_gdhi()) as read:
            df = gi.get_gdhi_per_head(force_refresh=True)
            one = gi.get_gdhi_per_head(year=2022)
            with pytest.raises(NISRADataNotFoundError, match=r"1999.*\[2021, 2022\]"):
                gi.get_gdhi_per_head(year=1999)
        assert read.call_args_list[0].args == ("GDHIPH",)
        assert list(df.columns) == ["year", "region", "region_code", "gdhi_per_head_gbp", "is_total", "is_ni"]
        assert str(df["gdhi_per_head_gbp"].dtype) == "Int64"
        assert one["is_total"].sum() == 1
        assert one["is_ni"].sum() == 1
        assert one["year"].unique().tolist() == [2022]

    def test_missing_region_raises(self):
        with patch.object(gi, "read_dataset", return_value=_gdhi().iloc[:2]), pytest.raises(NISRAValidationError):
            gi.get_gdhi_per_head()


def _mort(order_cube=False, suppress=False):
    rows = []
    areas = [("N09000001", "Antrim and Newtownabbey"), ("N09000003", "Belfast"), (mc.NI_CODE, "NI")]
    for year in (2024, 2025):
        for code, name in areas:
            base = {"TLIST(A1)": year, "LGD2014": code, "Local Government District": name}
            if order_cube:
                for suffix, value in [("PSPO", 5), ("SPCO", 3), ("FOO", 2), ("ALL", 10)]:
                    cell = float("nan") if suppress and suffix == "SPCO" and code == "N09000001" else value
                    rows.append({**base, "STATISTIC": "MORTDISORD", "MORTDISORD": "MORTDISORD" + suffix, "VALUE": cell})
            else:
                rows.append({**base, "STATISTIC": "MORTCASEREC", "VALUE": 20})
                rows.append({**base, "STATISTIC": "MORTCASEDIS", "VALUE": 10})
    return pd.DataFrame(rows)


class TestMortgageCases:
    def test_cases(self):
        with patch.object(mc, "read_dataset", return_value=_mort()) as read:
            df = mc.get_mortgage_cases_by_lgd(force_refresh=True)
            one = mc.get_mortgage_cases_by_lgd(year=2025)
            with pytest.raises(NISRADataNotFoundError, match=r"1999.*\[2024, 2025\]"):
                mc.get_mortgage_cases_by_lgd(year=1999)
        read.assert_called_with("MORTCASELGD", force_refresh=False)
        assert list(df.columns) == ["year", "lgd", "cases_received", "cases_disposed", "is_total", "lgd_code"]
        assert df["lgd"].iloc[-1] == "Northern Ireland"
        assert df.loc[df["is_total"], "lgd_code"].isna().all()
        assert len(one) == 3
        assert str(df["cases_received"].dtype) == "Int64"

    def test_cases_changed_statistics_raise(self):
        cube = _mort()
        cube.loc[cube["STATISTIC"] == "MORTCASEDIS", "STATISTIC"] = "OTHER"
        with patch.object(mc, "read_dataset", return_value=cube), pytest.raises(NISRAValidationError):
            mc.get_mortgage_cases_by_lgd()

    def test_orders_suppressed_is_na_not_zero(self):
        with patch.object(mc, "read_dataset", return_value=_mort(order_cube=True, suppress=True)):
            df = mc.get_mortgage_final_orders_by_lgd()
            one = mc.get_mortgage_final_orders_by_lgd(year=2024)
            with pytest.raises(NISRADataNotFoundError):
                mc.get_mortgage_final_orders_by_lgd(year=1999)
        assert set(df["order_type"]) == set(mc.ORDER_TYPES.values())
        assert df["orders"].isna().sum() == 2
        assert (df["orders"].dropna() > 0).all()
        assert df["is_all_orders"].sum() == 6
        assert len(one) == 12

    def test_orders_changed_types_raise(self):
        cube = _mort(order_cube=True)
        cube["MORTDISORD"] = cube["MORTDISORD"].replace("MORTDISORDFOO", "MORTDISORDNEW")
        with patch.object(mc, "read_dataset", return_value=cube), pytest.raises(NISRAValidationError):
            mc.get_mortgage_final_orders_by_lgd()


@pytest.mark.integration
class TestHousingIndicatorsLive:
    def test_reconciles(self):
        stress = hi.get_housing_stress()
        total = stress[stress["is_total"]].set_index("period")["households_in_housing_stress"]
        assert (stress[~stress["is_total"]].groupby("period")["households_in_housing_stress"].sum() == total).all()
        costs = hi.get_housing_cost_burden()
        assert costs["lgd_code"].notna().all()
        assert costs.groupby("period").size().eq(11).all()
        suit = hi.get_suitable_housing()
        assert (suit["ci_lower_pct"] <= suit["households_satisfied_pct"]).all()
        assert hi.get_housing_cost_burden_ni()["period"].iloc[-1] == "2023/24"


@pytest.mark.integration
class TestHouseholdIncomeLive:
    def test_nations(self):
        df = gi.get_gdhi_per_head()
        assert set(df["region"]) == {"United Kingdom", "England", "Wales", "Scotland", "Northern Ireland"}
        ni = df[df["is_ni"]].set_index("year")["gdhi_per_head_gbp"]
        uk = df[df["is_total"]].set_index("year")["gdhi_per_head_gbp"]
        assert (ni < uk).all()


@pytest.mark.integration
class TestMortgageCasesLive:
    def test_reconciles(self):
        cases = mc.get_mortgage_cases_by_lgd()
        orders = mc.get_mortgage_final_orders_by_lgd()
        ni = cases[cases["is_total"]].set_index("year")
        districts = cases[~cases["is_total"]].groupby("year")[["cases_received", "cases_disposed"]].sum()
        assert ((districts / ni[["cases_received", "cases_disposed"]]) > 0.9).all().all()
        assert (districts <= ni[["cases_received", "cases_disposed"]]).all().all()
        all_orders = orders[orders["is_all_orders"] & orders["is_total"]].set_index("year")["orders"]
        assert (all_orders == ni["cases_disposed"]).all()
