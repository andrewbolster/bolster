# /// script
# requires-python = ">=3.12"
# dependencies = ["bolster", "matplotlib"]
# ///
# bolster is run from a checkout of the repo: uv run --no-project --with-editable <repo> --python 3.12 <this file> [--refresh]

"""Finding 4 and 5 tables: housing stress, social housing supply, price growth and turnover, and the investment measures."""

import sys

import pandas as pd

from _panel import build_panel, spearman_with_robustness

refresh = "--refresh" in sys.argv
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)
P = build_panel(refresh)
pairs = [
    ("housing_stress_per_1000_dwellings", "social_share_of_completions_2022_24_pct"),
    ("housing_stress_per_1000_dwellings", "residential_approved_per_1000_dwellings_per_year_2022_24"),
    ("hpi_growth_since2022_pct", "sales_per_1000_dwellings_2025"),
    ("earn_growth_since2022_pct", "completions_per_1000_dwellings_2022_24_avg"),
    ("price_to_earnings_2026", "completions_per_1000_dwellings_2022_24_avg"),
]
print(pd.DataFrame([{"x": a, "y": b, **spearman_with_robustness(P, a, b)} for a, b in pairs]).to_string(index=False))
print()
cols = ["completions_change_2016_18_to_2022_24_pct", "housing_stress_per_1000_dwellings", "social_share_of_completions_2022_24_pct", "completions_per_1000_dwellings_2022_24_avg", "starts_per_1000_dwellings_2022_24_avg", "residential_approved_per_1000_dwellings_per_year_2022_24", "invest_ni_offers_per_10000_pop_5y", "invest_ni_investment_promoted_per_head_gbp_5y", "vacancy_domestic_pct_2026Q3", "vacancy_nondomestic_pct_2026Q3", "mortgage_cases_per_10000_dwellings_per_year"]
print(P[cols].round(1).to_string())
