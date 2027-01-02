# /// script
# requires-python = ">=3.12"
# dependencies = ["bolster", "matplotlib"]
# ///
# bolster is run from a checkout of the repo: uv run --no-project --with-editable <repo> --python 3.12 <this file> [--refresh]

"""Finding 1 and 2 tables: district price-to-earnings and the NI price, rent, earnings and mortgage-rate context."""

import sys

import pandas as pd

from _panel import build_panel, ni_context

refresh = "--refresh" in sys.argv
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)
P = build_panel(refresh)
cols = ["dwellings_2025", "median_price_2024", "hpi_price_now", "hpi_growth_since2022_pct", "earn_median_2026", "earn_growth_since2022_pct", "price_to_earnings_2026"]
print("District affordability (standardised price 2026Q3 / residence-based median annual gross pay 2026):")
print(P[cols].sort_values("price_to_earnings_2026").round(2).to_string())
print()
C = ni_context(refresh)
print("Northern Ireland, 2021-2026:")
print(C.round(1).to_string())
base = C.loc[2021]
print("\nChange 2021 -> 2026 (%):", {k: round((C.loc[2026, k] / base[k] - 1) * 100, 1) for k in ("ni_standardised_price_gbp_Q3", "ni_rent_index_Sep", "ni_median_annual_pay_gbp")})
