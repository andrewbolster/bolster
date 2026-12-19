# /// script
# requires-python = ">=3.12"
# dependencies = ["bolster", "matplotlib"]
# ///
# bolster is run from a checkout of the repo: uv run --no-project --with-editable <repo> --python 3.12 <this file> [--refresh]
"""Draws the five SVG charts used in the digest into ../img/ from live data."""

import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from _panel import DEPRIVED, boe, build_panel, ni_context, ps, spearman_with_robustness  # noqa: E402

refresh = "--refresh" in sys.argv
IMG = Path(__file__).resolve().parent.parent / "img"
IMG.mkdir(exist_ok=True)
SURFACE, INK, MUTED, GRID, ACCENT, GREY = "#fcfcfb", "#2b2b2b", "#6b6b6b", "#e4e4e0", "#0b6e8f", "#8a8a85"
BOX = dict(boxstyle="round,pad=0.35", facecolor=SURFACE, alpha=0.85, edgecolor="none")
plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE, "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10, "svg.hashsalt": "bolster-property-market", "svg.fonttype": "path"})


def save(fig, name):
    fig.savefig(IMG / name, format="svg", bbox_inches="tight", metadata={"Date": None})
    if os.environ.get("CHART_PNG_DIR"):  # optional preview for checking the rendered file
        fig.savefig(Path(os.environ["CHART_PNG_DIR"]) / name.replace(".svg", ".png"), dpi=110, bbox_inches="tight")
    plt.close(fig)
    print("wrote", IMG / name)


P = build_panel(refresh)
C = ni_context(refresh)

# 1. price to earnings by district
d = P["price_to_earnings_2026"].sort_values()
fig, ax = plt.subplots(figsize=(8, 4.6))
ax.barh(d.index, d.values, color=ACCENT, height=0.62)
for y, v in enumerate(d.values):
    ax.text(v + 0.06, y, f"{v:.1f}", va="center", bbox=BOX, fontsize=9)
ax.set_xlim(0, d.max() * 1.12)
ax.set_xlabel("Standardised house price (2026 Q3) divided by median annual gross pay of residents (2026)")
ax.grid(axis="y", visible=False)
ax.set_title("House prices cost 5.6 to 7.7 years of median pay depending on the district", loc="left", fontsize=11)
save(fig, "1-affordability-by-district.svg")

# 2. NI price, rent, earnings indexed
idx = (C[["ni_standardised_price_gbp_Q3", "ni_rent_index_Sep", "ni_median_annual_pay_gbp"]] / C.loc[2021, ["ni_standardised_price_gbp_Q3", "ni_rent_index_Sep", "ni_median_annual_pay_gbp"]]) * 100
fig, ax = plt.subplots(figsize=(8, 4.4))
for col, colour, label, lw, dy in (("ni_standardised_price_gbp_Q3", ACCENT, "House price (standardised, Q3)", 2.2, -1.6), ("ni_rent_index_Sep", INK, "Private rent index (September)", 1.6, 1.3), ("ni_median_annual_pay_gbp", GREY, "Median annual pay", 1.6, 0.0)):
    ax.plot(idx.index, idx[col], color=colour, lw=lw, marker="o", ms=4, label=label)
    ax.text(2026.1, idx[col].iloc[-1] + dy, f"{idx[col].iloc[-1]:.1f}", va="center", bbox=BOX, fontsize=9)
ax.set_xticks(list(idx.index)); ax.set_xlim(2020.8, 2026.7); ax.set_ylabel("Index, 2021 = 100"); ax.legend(frameon=False, loc="upper left")
ax.set_title("Northern Ireland house prices and rents each rose about 38% in five years, pay 33%", loc="left", fontsize=11)
save(fig, "2-ni-price-rent-earnings.svg")

# 3. sales and mortgage rate
vs = ps.get_verified_sales_by_lgd(force_refresh=refresh)
q = vs[vs["is_total"]].set_index("period")["verified_sales"]; q.index = pd.PeriodIndex(q.index.astype(str), freq="Q").to_timestamp()
rate = boe.get_quoted_mortgage_rates(force_refresh=refresh); rate = rate[rate["series_code"] == "IUMBV34"].set_index("date")["rate_pct"]; rate.index = pd.to_datetime(rate.index); rate = rate[rate.index >= "2005-01-01"]
fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 5.6), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
a1.plot(q.index, q.values, color=ACCENT, lw=1.8); a1.set_ylabel("Verified sales per quarter"); a1.set_ylim(0, 11000)
a1.text(q.index[-1], q.values[-1] + 700, f"{int(q.values[-1]):,}", ha="center", bbox=BOX, fontsize=9)
a2.plot(rate.index, rate.values, color=INK, lw=1.4); a2.set_ylabel("2-year fixed, 75% LTV (%)")
a2.text(rate.index[-1], rate.values[-1] + 0.7, f"{rate.values[-1]:.2f}", ha="center", bbox=BOX, fontsize=9)
fig.suptitle("Northern Ireland sales have eased as quoted mortgage rates climbed back above 5%", x=0.01, ha="left", fontsize=11, y=0.96)
save(fig, "3-sales-and-mortgage-rate.svg")

# 4. deprivation gradient
panels = [("vacancy_nondomestic_pct_2026Q3", "Non-domestic vacancy rate, 2026 Q3 (%)"), ("sales_per_1000_dwellings_2025", "Sales per 1,000 dwellings, 2025"),
          ("starts_per_1000_dwellings_2022_24_avg", "New starts per 1,000 dwellings a year, 2022-24"), ("price_to_earnings_2026", "Price to earnings ratio, 2026")]
fig, axes = plt.subplots(2, 2, figsize=(9, 6.6))
for ax, (col, label), (rx, ry, ha, va) in zip(axes.ravel(), panels, ((0.04, 0.95, "left", "top"), (0.96, 0.95, "right", "top"), (0.04, 0.05, "left", "bottom"), (0.96, 0.95, "right", "top"))):
    ax.scatter(P[DEPRIVED], P[col], color=ACCENT, s=38, zorder=3)
    for name in ("Belfast", "Derry City and Strabane"):
        ax.text(P.loc[name, DEPRIVED] - 1.2, P.loc[name, col], name.split(" ")[0], ha="right", va="center", bbox=BOX, fontsize=8)
    r = spearman_with_robustness(P, DEPRIVED, col)
    ax.text(rx, ry, f"rho {r['rho']:+.2f}", transform=ax.transAxes, ha=ha, va=va, bbox=BOX, fontsize=9)
    ax.set_ylabel(label, fontsize=8.5); ax.set_xlabel("Share of small areas in the most deprived 20% (%)", fontsize=8.5)
fig.suptitle("Non-domestic vacancy rises with deprivation across districts; the price to earnings ratio does not", x=0.01, ha="left", fontsize=11, y=0.995)
fig.tight_layout()
save(fig, "4-deprivation-gradient.svg")

# 5. stress and social housing
fig, ax = plt.subplots(figsize=(8, 4.8))
ax.scatter(P["social_share_of_completions_2022_24_pct"], P["housing_stress_per_1000_dwellings"], color=ACCENT, s=42, zorder=3)
for name, row in P.iterrows():
    short = name.split(",")[0].replace(" City", "").replace(" and ", " & ")
    if name in ("Belfast", "Derry City and Strabane", "Mid and East Antrim", "Antrim and Newtownabbey", "Newry, Mourne and Down"):
        ax.text(row["social_share_of_completions_2022_24_pct"] + 0.9, row["housing_stress_per_1000_dwellings"], short, va="center", bbox=BOX, fontsize=8)
r = spearman_with_robustness(P, "housing_stress_per_1000_dwellings", "social_share_of_completions_2022_24_pct")
ax.text(0.04, 0.95, f"rho {r['rho']:+.2f}", transform=ax.transAxes, va="top", bbox=BOX, fontsize=9)
ax.set_xlabel("Social housing share of new completions, 2022-24 (%)"); ax.set_ylabel("Waiting-list applicants with 30+ points per 1,000 dwellings, 2025/26")
ax.set_title("Districts with the highest waiting-list stress are building the most social housing", loc="left", fontsize=11)
save(fig, "5-stress-and-social-housing.svg")
