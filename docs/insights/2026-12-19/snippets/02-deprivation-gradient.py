# /// script
# requires-python = ">=3.12"
# dependencies = ["bolster", "matplotlib"]
# ///
# bolster is run from a checkout of the repo: uv run --no-project --with-editable <repo> --python 3.12 <this file> [--refresh]

"""Finding 3 table: rank correlation of district indicators with the share of small areas in the most deprived 20%."""

import sys

import pandas as pd

from _panel import DEPRIVED, build_panel, spearman_with_robustness

refresh = "--refresh" in sys.argv
pd.set_option("display.width", 220)
P = build_panel(refresh)
indicators = [
    "median_price_2024", "price_to_earnings_2026", "hpi_growth_since2022_pct", "earn_growth_since2022_pct", "sales_per_1000_dwellings_2025",
    "starts_per_1000_dwellings_2022_24_avg", "completions_per_1000_dwellings_2022_24_avg", "social_share_of_completions_2022_24_pct",
    "vacancy_domestic_pct_2026Q3", "vacancy_nondomestic_pct_2026Q3", "housing_stress_per_1000_dwellings", "mortgage_cases_per_10000_dwellings_per_year",
    "residential_approved_per_1000_dwellings_per_year_2022_24", "invest_ni_offers_per_10000_pop_5y", "invest_ni_investment_promoted_per_head_gbp_5y",
]
rows = [{"indicator": i, **spearman_with_robustness(P, DEPRIVED, i)} for i in indicators]
print("Spearman rho of each indicator with -style deprivation (n districts; leave-one-out range; n=9 without Belfast and Derry):")
print(pd.DataFrame(rows).to_string(index=False))
print()
print(P[[DEPRIVED, "mean_mdm_rank", "vacancy_nondomestic_pct_2026Q3", "sales_per_1000_dwellings_2025", "starts_per_1000_dwellings_2022_24_avg"]].sort_values(DEPRIVED, ascending=False).round(1).to_string())
