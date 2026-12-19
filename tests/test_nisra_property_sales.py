"""Tests for sub-regional property sales and price statistics (PxStat NIHPIVS* and NIDHPS* cubes).

Offline tests build PxStat-shaped frames in code; one live smoke test reconciles the real cubes.
"""

from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import property_sales as ps
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError

LGDS = [("N09000001", "Antrim and Newtownabbey", 10), ("N09000003", "Belfast", 20)]


def _sales_cube(area_col, label_col, areas, periods=("2025Q4", "2026Q1")):
    rows = []
    for period in periods:
        total = 0
        for code, label, value in areas:
            rows.append({"TLIST(Q1)": period, area_col: code, label_col: label, "VALUE": value})
            total += value
        rows.append({"TLIST(Q1)": period, area_col: ps.NI_CODE, label_col: "Northern Ireland", "VALUE": total})
    return pd.DataFrame(rows)


def _price_cube(area_col, label_col, cat_col, cat_label, cats, years=(2023, 2024)):
    """cats: (code, label, sales, price or None for unpublished)."""
    rows = []
    for year in years:
        for code, label, _name in [*LGDS, ("W1", "Ward One", 0)] if area_col == "WARD2014" else LGDS:
            for cat, cat_name, sales, price in cats:
                stats = {"VS": sales}
                for stat, offset in zip(("MIN", "LQ", "MEDIAN", "MEAN", "UQ", "MAX"), range(6), strict=True):
                    stats[stat] = None if price is None else float(price + offset)
                if sales == 0:
                    stats.update(dict.fromkeys(("MIN", "LQ", "MEDIAN", "MEAN", "UQ", "MAX"), 0.0))
                for stat, value in stats.items():
                    rows.append(
                        {
                            "STATISTIC": stat,
                            "TLIST(A1)": year,
                            area_col: code,
                            label_col: label,
                            cat_col: cat,
                            cat_label: cat_name,
                            "VALUE": value,
                        }
                    )
    return pd.DataFrame(rows)


def _acc_cube():
    cats = [("1", "Apartment", 40, 100000), ("2", "Detached", 10, None), ("All", "All", 50, 120000)]
    return _price_cube("LGD2014", "Local Government District", "ACCTYPE", "Accommodation type", cats)


def _patch(frame):
    return patch.object(ps, "read_dataset", return_value=frame)


class TestVerifiedSales:
    def test_by_lgd_tidy_and_totals(self):
        with _patch(_sales_cube("LGD2014", "Local Government District", LGDS)) as read:
            df = ps.get_verified_sales_by_lgd(force_refresh=True)
        read.assert_called_once_with("NIHPIVSLGD", force_refresh=True)
        assert list(df.columns) == ["period", "year", "quarter", "lgd", "verified_sales", "is_total", "lgd_code"]
        assert df["period"].tolist() == sorted(df["period"])
        first = df[df["period"] == "2025Q4"]
        assert first["year"].unique().tolist() == [2025]
        assert first["quarter"].unique().tolist() == ["Q4"]
        ni = first[first["is_total"]]
        assert ni["verified_sales"].iloc[0] == first[~first["is_total"]]["verified_sales"].sum()
        assert ni["lgd_code"].isna().all()
        assert first[~first["is_total"]]["lgd_code"].tolist() == ["N09000001", "N09000003"]
        assert str(df["verified_sales"].dtype) == "Int64"

    def test_period_filter_and_unpublished_period_lists_available(self):
        cube = _sales_cube("LGD2014", "Local Government District", LGDS)
        with _patch(cube):
            assert set(ps.get_verified_sales_by_lgd(period="2026Q1")["period"]) == {"2026Q1"}
            with pytest.raises(NISRADataNotFoundError, match=r"2026Q4.*\['2025Q4', '2026Q1'\]"):
                ps.get_verified_sales_by_lgd(period="2026Q4")

    def test_urban_rural(self):
        cube = _sales_cube("UR2015", "Urban Rural", [("URBAN", "Urban", 70), ("RURAL", "Rural", 30)])
        with _patch(cube) as read:
            df = ps.get_verified_sales_by_urban_rural()
            filtered = ps.get_verified_sales_by_urban_rural(period="2025Q4")
        assert read.call_args_list[0].args == ("NIHPIVSUR",)
        assert list(df.columns) == [
            "period",
            "year",
            "quarter",
            "urban_rural",
            "urban_rural_code",
            "verified_sales",
            "is_total",
        ]
        ni = df[df["is_total"]]
        assert ni["urban_rural"].unique().tolist() == ["Northern Ireland"]
        assert (ni["verified_sales"].to_numpy() == 100).all()
        assert len(filtered) == 3
        with _patch(cube), pytest.raises(NISRADataNotFoundError):
            ps.get_verified_sales_by_urban_rural(period="1999Q1")


class TestPriceStatistics:
    def test_accommodation_type_shape_and_suppression(self):
        with _patch(_acc_cube()) as read:
            df = ps.get_price_statistics_by_accommodation_type(force_refresh=True)
        read.assert_called_once_with("NIDHPSATLGD", force_refresh=True)
        assert list(df.columns) == [
            "year",
            "lgd",
            "accommodation_type",
            "accommodation_type_code",
            "is_total",
            "verified_sales",
            *ps.PRICE_COLUMNS,
            "lgd_code",
        ]
        assert len(df) == 2 * 2 * 3
        assert df[df["is_total"]]["accommodation_type"].unique().tolist() == ["All"]
        detached = df[df["accommodation_type"] == "Detached"]
        assert detached[ps.PRICE_COLUMNS].isna().all().all()
        assert (detached["verified_sales"] == 10).all()
        apartment = df[(df["accommodation_type"] == "Apartment") & (df["lgd"] == "Belfast") & (df["year"] == 2024)]
        assert apartment["median_price"].iloc[0] == 100002.0
        assert apartment["lgd_code"].iloc[0] == "N09000003"
        assert df["year"].is_monotonic_increasing

    def test_year_filter_and_unpublished_year(self):
        with _patch(_acc_cube()):
            assert set(ps.get_price_statistics_by_accommodation_type(year=2023)["year"]) == {2023}
            with pytest.raises(NISRADataNotFoundError, match=r"2025.*\[2023, 2024\]"):
                ps.get_price_statistics_by_accommodation_type(year=2025)

    def test_sale_type(self):
        cats = [("1", "Existing dwelling", 30, 90000), ("2", "New dwelling", 5, None), ("All", "All", 35, 95000)]
        cube = _price_cube("LGD2014", "Local Government District", "SALETYPE", "Sale type", cats)
        with _patch(cube) as read:
            df = ps.get_price_statistics_by_sale_type(year=2024)
        assert read.call_args.args == ("NIDHPSSTLGD",)
        assert list(df.columns)[:6] == ["year", "lgd", "sale_type", "sale_type_code", "is_total", "verified_sales"]
        assert sorted(df["sale_type"].unique()) == ["All", "Existing dwelling", "New dwelling"]
        assert df[df["sale_type"] == "New dwelling"]["mean_price"].isna().all()

    def test_ward_zero_sales_prices_are_nan_not_zero(self):
        cats = [("1", "Apartment", 0, 0), ("All", "All", 45, 150000)]
        cube = _price_cube("WARD2014", "Ward", "ACCTYPE", "Accommodation type", cats, years=(2024,))
        with _patch(cube) as read:
            df = ps.get_price_statistics_by_ward()
        assert read.call_args.args == ("NIDHPSATWARD",)
        assert list(df.columns)[:6] == [
            "year",
            "ward_code",
            "ward",
            "accommodation_type",
            "accommodation_type_code",
            "is_total",
        ]
        assert "lgd_code" not in df.columns
        empty = df[(df["accommodation_type"] == "Apartment")]
        assert (empty["verified_sales"] == 0).all()
        assert empty[ps.PRICE_COLUMNS].isna().all().all()
        assert (df[df["is_total"]][ps.PRICE_COLUMNS] > 0).all().all()
        assert set(df["ward_code"]) == {"N09000001", "N09000003", "W1"}

    def test_changed_statistics_raise(self):
        cube = _acc_cube()
        for frame, message in [
            (cube[cube["STATISTIC"] != "MEAN"], "missing \\['MEAN'\\]"),
            (cube.assign(STATISTIC=cube["STATISTIC"].replace("MAX", "P99")), "unexpected \\['P99'\\]"),
        ]:
            with _patch(frame), pytest.raises(NISRAValidationError, match=message):
                ps.get_price_statistics_by_accommodation_type()


@pytest.mark.integration
class TestLiveSmoke:
    """Live reconciliations, split so each test stays inside the 120 s per-test timeout on a cold cache.

    The ward cube is not read live: it is about 35 MB and takes minutes to download, so its loader is covered by
    the offline tests and by a manual reconciliation recorded in the pull request.
    """

    def test_sales_counts_reconcile(self):
        from bolster.data_sources import ni_house_price_index as hpi

        lgd = ps.get_verified_sales_by_lgd()
        total = lgd[lgd["is_total"]].set_index("period")["verified_sales"]
        districts = lgd[~lgd["is_total"]].groupby("period")["verified_sales"].sum()
        assert (total == districts).all()
        assert lgd["lgd_code"][~lgd["is_total"]].notna().all()
        assert (total.astype(int) == hpi.get_sales_volumes().set_index("Period")["Total"].reindex(total.index)).all()

        ur = ps.get_verified_sales_by_urban_rural()
        ur_total = ur[ur["is_total"]].set_index("period")["verified_sales"]
        assert (ur[~ur["is_total"]].groupby("period")["verified_sales"].sum() == ur_total).all()
        assert (ur_total == total).all()

    def test_price_statistics_reconcile(self):
        lgd = ps.get_verified_sales_by_lgd()
        acc = ps.get_price_statistics_by_accommodation_type()
        sale = ps.get_price_statistics_by_sale_type()
        by_year = lambda df: df[df["is_total"]].groupby("year")["verified_sales"].sum()  # noqa: E731
        assert (by_year(acc) == by_year(sale)).all()
        quarterly = lgd[lgd["is_total"]].groupby("year")["verified_sales"].sum().reindex(by_year(acc).index)
        assert ((by_year(acc) - quarterly).abs() / quarterly).max() < 0.01
        assert (acc[ps.PRICE_COLUMNS].dropna() > 0).all().all()
        with pytest.raises(NISRADataNotFoundError):
            ps.get_price_statistics_by_sale_type(year=1999)
