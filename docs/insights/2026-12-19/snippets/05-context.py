# /// script
# requires-python = ">=3.12"
# dependencies = ["bolster", "matplotlib"]
# ///
# bolster is run from a checkout of the repo: uv run --no-project --with-editable <repo> --python 3.12 <this file> [--refresh]
"""Finding 2 context table: Northern Ireland against the UK, Ireland and the EU (latest published value of each series)."""

import sys

import pandas as pd

from _panel import boe
from bolster.data_sources import (
    cso_property_market as cso,
    ecb_mortgage_rates as ecb,
    eurostat_housing as eu,
    hmrc_property_transactions as hmrc,
    ons_private_rents as rents,
    uk_house_price_index as ukhpi,
)

refresh = "--refresh" in sys.argv
f = {"force_refresh": refresh}
rows = []


def latest(df, value, label, series, unit):
    d = df.dropna(subset=[value]).sort_values("period")
    last = d.iloc[-1]
    rows.append({"series": series, "area": label, "period": str(last["period"]), "value": round(float(last[value]), 2), "unit": unit})


h = ukhpi.get_house_price_index(**f)
for area in ("Northern Ireland", "United Kingdom", "England"):
    latest(h[h["area"] == area], "annual_change_pct", area, "House prices, annual change (UK HPI)", "%")
r = cso.get_residential_property_price_index(**f)
latest(r[r["area"] == "National - all residential properties"], "change_12m_pct", "Ireland", "House prices, annual change (CSO RPPI)", "%")
hp = eu.get_house_price_index(areas=["EU27_2020", "EA", "IE"], **f)
for code, label in (("EU27_2020", "EU"), ("EA", "Euro area"), ("IE", "Ireland")):
    latest(hp[(hp["area_code"] == code) & (hp["purchase_code"] == "TOTAL") & (hp["measure"] == "change_a_pct")], "value", label, "House prices, annual change (Eurostat)", "%")
pr = rents.get_private_rents(**f)
for area in ("Northern Ireland", "United Kingdom", "England", "Wales", "Scotland"):
    latest(pr[pr["area"] == area], "annual_change_pct", area, "Private rents, annual change (ONS)", "%")
rh = eu.get_rental_hicp(areas=["EU27_2020", "EA", "IE"], **f)
for code, label in (("EU27_2020", "EU"), ("EA", "Euro area"), ("IE", "Ireland")):
    latest(rh[(rh["area_code"] == code) & (rh["measure"] == "change_a_pct")], "value", label, "Rents, annual change (Eurostat HICP)", "%")
q = boe.get_quoted_mortgage_rates(**f)
for code, label in (("IUMBV34", "UK 2-year fixed, 75% LTV"), ("IUMB482", "UK 2-year fixed, 90% LTV")):
    latest(q[q["series_code"] == code], "rate_pct", label, "Mortgage rate (Bank of England, quoted)", "%")
er = ecb.get_house_purchase_rates(**f)
for code, label in (("IE", "Ireland"), ("U2", "Euro area")):
    latest(er[er["area_code"] == code], "rate_pct", label, "Mortgage rate (ECB, new business)", "%")
t = hmrc.get_property_transactions(property_type="residential", seasonally_adjusted=False, **f) if "seasonally_adjusted" in hmrc.get_property_transactions.__code__.co_varnames else hmrc.get_property_transactions(property_type="residential", **f)
t = t[~t["seasonally_adjusted"]]
ni = t[t["area"] == "Northern Ireland"].set_index("period")["transactions"]
uk = t[t["area"] == "United Kingdom"].set_index("period")["transactions"]
last = ni.dropna().index.max()
prev = f"{int(last[:4]) - 1}{last[4:]}"
rows.append({"series": "Residential transactions, year on year (HMRC, provisional)", "area": "Northern Ireland", "period": last, "value": round((ni[last] / ni[prev] - 1) * 100, 1), "unit": "%"})
rows.append({"series": "Residential transactions, share of UK (HMRC)", "area": "Northern Ireland", "period": last, "value": round(ni[last] / uk[last] * 100, 1), "unit": "%"})
pd.set_option("display.width", 200)
print(pd.DataFrame(rows).to_string(index=False))
