"""Shared helper for the property-market snippets: builds the 11-district panel and the NI context series.

Run from a checkout of the repo with ``uv run --no-project --with-editable <repo> --python 3.12 <snippet>``.
Every loader reads the package cache by default; pass ``refresh=True`` (the snippets' ``--refresh``) to bypass it.
"""

import logging
import warnings

import pandas as pd

warnings.simplefilter("ignore")
logging.disable(logging.CRITICAL)

from bolster.data_sources import (  # noqa: E402
    boe_mortgage_market as boe,
    invest_ni as inv,
    ni_house_price_index as hpi,
    ons_private_rents as rents,
)
from bolster.data_sources.dfi import planning_statistics as pl  # noqa: E402
from bolster.data_sources.nisra import (  # noqa: E402
    ashe,
    deprivation,
    housing_indicators as hi,
    housing_stock as hs,
    mortgage_cases as mc,
    new_dwellings as nd,
    population,
    property_sales as ps,
    property_vacancy as pv,
)

DEPRIVED = "share_soas_most_deprived_20pct"
OUTLIERS = ("Belfast", "Derry City and Strabane")


def build_panel(refresh: bool = False) -> pd.DataFrame:
    """One row per local government district; every column is named for what it measures and when."""
    f = {"force_refresh": refresh}
    P = pd.DataFrame()
    stock = hs.get_latest_housing_stock(**f)
    stock = stock[stock["year"].astype(str) == "2025"].set_index("lgd_name")["total"].drop("Northern Ireland", errors="ignore")
    P["dwellings_2025"] = stock
    pop = population.get_latest_population(**f)
    pop = pop[(pop["sex"] == "All persons") & (pop["year"] == pop["year"].max())]
    P["population_2025"] = pop.groupby("area_name")["population"].sum().reindex(P.index)

    d24 = ps.get_price_statistics_by_accommodation_type(2024, **f)
    d24 = d24[d24["accommodation_type"] == "All"].set_index("lgd")
    P["median_price_2024"] = d24["median_price"]
    h = hpi.get_hpi_by_lgd_long(**f)
    h = h[h["measure"] == "Price"].assign(period=lambda x: x["period"].astype(str)).pivot(index="lgd", columns="period", values="value")
    for tag, per in (("now", "2026Q3"), ("1y", "2025Q3"), ("4y", "2022Q3")):
        P[f"hpi_price_{tag}"] = h[per]
    P["hpi_growth_1y_pct"] = (P["hpi_price_now"] / P["hpi_price_1y"] - 1) * 100
    P["hpi_growth_since2022_pct"] = (P["hpi_price_now"] / P["hpi_price_4y"] - 1) * 100

    def ashe_median(year):
        e = ashe.get_ashe_lgd_earnings(year=year, basis="residence", measure="annual_pay_gross", **f)
        return e[(e["sex"] == "All") & (e["work_pattern"] == "All")].set_index("lgd")["median"]

    P["earn_median_2022"], P["earn_median_2026"] = ashe_median(2022), ashe_median(2026)
    P["earn_growth_since2022_pct"] = (P["earn_median_2026"] / P["earn_median_2022"] - 1) * 100
    P["price_to_earnings_2026"] = P["hpi_price_now"] / P["earn_median_2026"]

    vs = ps.get_verified_sales_by_lgd(**f)
    vs = vs[~vs["is_total"]]
    P["sales_per_1000_dwellings_2025"] = vs[vs["year"] == 2025].groupby("lgd")["verified_sales"].sum() / P["dwellings_2025"] * 1000

    def yearly(df, col, years, **kw):
        df = df[~df["is_total"]].assign(year=lambda x: x["year"].astype(int))
        return df[df["year"].isin(years)].groupby("lgd")[col].sum()

    y3 = [2022, 2023, 2024]
    comp = yearly(nd.get_completions_by_lgd(development_type="all", **f), "completions", y3)
    starts = yearly(nd.get_starts_by_lgd(development_type="all", **f), "starts", y3)
    social = yearly(nd.get_completions_by_lgd(development_type="social", **f), "completions", y3)
    P["completions_per_1000_dwellings_2022_24_avg"] = comp / 3 / P["dwellings_2025"] * 1000
    P["starts_per_1000_dwellings_2022_24_avg"] = starts / 3 / P["dwellings_2025"] * 1000
    P["social_share_of_completions_2022_24_pct"] = social / comp * 100
    comp_2016_18 = yearly(nd.get_completions_by_lgd(development_type="all", **f), "completions", [2016, 2017, 2018])
    P["completions_change_2016_18_to_2022_24_pct"] = (comp / comp_2016_18 - 1) * 100

    v = pv.get_vacancy_rates(**f)
    v = v[(v["period"].astype(str) == "2026Q3") & (~v["is_total"])]
    for sector, tag in (("Domestic", "domestic"), ("Non-domestic", "nondomestic")):
        P[f"vacancy_{tag}_pct_2026Q3"] = v[v["sector"] == sector].set_index("lgd")["vacancy_rate_pct"]

    stress = hi.get_housing_stress(**f)
    stress = stress[(stress["period"].astype(str) == "2025/26") & (~stress["is_total"])].set_index("lgd")["households_in_housing_stress"]
    P["housing_stress_per_1000_dwellings"] = stress / P["dwellings_2025"] * 1000
    cases = mc.get_mortgage_cases_by_lgd(**f)
    cases = cases[~cases["is_total"]].assign(year=lambda x: x["year"].astype(int))
    P["mortgage_cases_per_10000_dwellings_per_year"] = cases[cases["year"].isin([2023, 2024, 2025])].groupby("lgd")["cases_received"].sum() / 3 / P["dwellings_2025"] * 10000

    plan = pl.get_activity_by_council(by="stats_category", **f)
    plan = plan[(~plan["is_total"]) & plan["year_start"].astype(int).isin(y3)]
    P["residential_approved_per_1000_dwellings_per_year_2022_24"] = (
        plan[plan["stats_category"].astype(str).str.contains("Residential")].groupby("lgd")["applications_approved"].sum() / 3 / P["dwellings_2025"] * 1000
    )
    offers = inv.get_offers_by_lgd(**f)
    offers = offers[(~offers["is_total"]) & (offers["ownership"] == "All")].groupby("lgd")[["offers", "investment_promoted_gbp"]].sum()
    P["invest_ni_offers_per_10000_pop_5y"] = offers["offers"] / P["population_2025"] * 10000
    P["invest_ni_investment_promoted_per_head_gbp_5y"] = offers["investment_promoted_gbp"] / P["population_2025"]

    soas = deprivation.get_latest_data(**f).groupby("lgd")
    P[DEPRIVED] = soas["mdm_rank"].apply(lambda x: (x <= 178).mean() * 100)
    P["mean_mdm_rank"] = soas["mdm_rank"].mean()
    return P.sort_index()


def spearman_with_robustness(P: pd.DataFrame, x: str, y: str) -> dict:
    """Rank correlation over the districts with both values, plus the leave-one-out range and the n=9 value without Belfast and Derry."""
    d = P[[x, y]].dropna()
    full = d[x].corr(d[y], method="spearman")
    loo = [d.drop(i)[x].corr(d.drop(i)[y], method="spearman") for i in d.index]
    rest = d.drop([i for i in d.index if i in OUTLIERS])
    return {"n": len(d), "rho": round(full, 2), "loo_min": round(min(loo), 2), "loo_max": round(max(loo), 2), "rho_without_belfast_derry": round(rest[x].corr(rest[y], method="spearman"), 2)}


def ni_context(refresh: bool = False) -> pd.DataFrame:
    """Northern Ireland house price, rent, earnings, mortgage-rate and sales series for 2021-2026 (one row per year)."""
    f = {"force_refresh": refresh}
    avg = hpi.get_average_prices(**f).assign(Period=lambda x: x["Period"].astype(str)).set_index("Period")["Standardised Price (HPI)"]
    r = rents.get_private_rents(**f)
    r = r[r["area"] == "Northern Ireland"].assign(period=lambda x: x["period"].astype(str)).set_index("period")["index"]
    q = boe.get_quoted_mortgage_rates(**f)
    q = q[q["series_code"] == "IUMBV34"].assign(period=lambda x: x["period"].astype(str)).set_index("period")["rate_pct"]
    sales = ps.get_verified_sales_by_lgd(**f)
    sales = sales[sales["is_total"]].groupby("year")["verified_sales"].sum()
    earn = {}
    for y in range(2021, 2027):
        h = ashe.get_ashe_headline_results(year=y, **f)
        earn[y] = float(h[(h["measure"] == "annual_pay_gross") & (h["sex"] == "All") & (h["work_pattern"] == "All")]["median"].iloc[0])
    rows = []
    for y in range(2021, 2027):
        rows.append({
            "year": y, "ni_standardised_price_gbp_Q3": avg.get(f"{y}Q3"), "ni_rent_index_Sep": r.get(f"{y}-09"),
            "ni_median_annual_pay_gbp": earn[y], "boe_2y_fixed_75ltv_pct_Sep": q.get(f"{y}-09"), "ni_verified_sales_year": sales.get(y),
        })
    return pd.DataFrame(rows).set_index("year")
