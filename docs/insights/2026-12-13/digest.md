# Insights Digest - 2026-12-13

Week ending 2026-12-13. Starting points: NISRA monthly births and marriages (November 2026, published 2026-12-11) and DVA monthly tests (November 2026, published 2026-12-11). All numbers come from code run on 2026-12-13 against live data.

## At a glance

| # | Metric | Latest | Comparator | Change | Confidence |
|---|--------|--------|------------|--------|------------|
| 1 | Births registered, Jan-Nov | 17,537 | 22,556 (2013) | -22.3%; -1.2% vs 2025 (17,749) | High |
| 2 | Marriages registered, Jan-Nov | 7,157 | 6,697 (2025) | +6.9%; +4.7% vs 2019; -11.9% vs 2022 | Medium |
| 3 | DVA theory tests, rolling 12 months to Nov | 103,303 | 92,611 (Nov 2025) | +11.6% (driver tests +1.7%) | Medium |

## 1. Births are at the lowest Jan-Nov level in the 2013-2026 run

| Year | 2013 | 2016 | 2019 | 2022 | 2023 | 2024 | 2025 | 2026 |
|------|------|------|------|------|------|------|------|------|
| Births, Jan-Nov | 22,556 | 22,377 | 20,989 | 19,432 | 18,638 | 18,137 | 17,749 | 17,537 |
| Change on prior year | -4.6% | -0.2% | -1.7% | -5.5% | -4.1% | -2.7% | -2.1% | -1.2% |

![Births Jan-Nov](img/1-births-ytd.svg)

```python
from bolster.data_sources.nisra import births
r = births.get_latest_births()["registration"]
r = r[r.sex == "Persons"].set_index("month").births
r = r[r.index.month <= 11]
print(r.groupby(r.index.year).sum().loc[2013:])
```

Hypotheses: a smaller or later-childbearing cohort would predict a steady decline like this one; fewer marriages would predict the same sign. Test: the year-on-year change in marriages against the change in births, 2007-2025 excluding 2020-2022, gives a correlation of 0.60 at lag 0, 0.07 at lag 1, -0.44 at lag 2 and -0.04 at lag 3 (n about 16, annual series). Marriages do not lead births here. The contemporaneous link is most likely a shared shock, such as the 2008-09 downturn.

Caveat: these are registrations, not occurrences (the module also has occurrence data), and a registration delay can shift counts between months. The 2026 year-on-year fall is the smallest since 2014 and may be slowing.

Confidence: High on the level, low on any explanation.

## 2. Marriages are up 6.9% on 2025, but still below the post-COVID 2022 peak

| Year | 2019 | 2022 | 2023 | 2024 | 2025 | 2026 |
|------|------|------|------|------|------|------|
| Marriages, Jan-Nov | 6,836 | 8,123 | 7,084 | 6,793 | 6,697 | 7,157 |

November alone: 483 in 2026 against 400 in 2025 (+20.8%) and 412 in 2024. November 2026 has 21 weekdays against 20 in 2025.

![Marriages Jan-Nov](img/2-marriages-ytd.svg)

```python
from bolster.data_sources.nisra import marriages
m = marriages.get_latest_marriages().dropna().set_index("date").marriages
m = m[m.index.month <= 11]
print(m.groupby(m.index.year).sum().loc[2013:])
```

Hypotheses: more weekday working days in a month would predict more registrations, which accounts for a small part of the +20.8% in November (one weekday in 20 is 5%). A rebound after three years of decline would predict this direction too. Not tested further.

Caveat: the module covers registered marriages (civil and religious) by registration month. The rise sits against falling births (finding 1), and the two series do not need to move together (see the lag test above). Marriage counts are not rates, and no population denominator was applied.

Confidence: Medium. One year of increase after three of decline.

## 3. Theory tests hit a record while practical driver tests stay flat

| Nov, rolling 12 months | 2019 | 2022 | 2024 | 2025 | 2026 |
|------------------------|------|------|------|------|------|
| Theory | 72,412 | 92,326 | 89,407 | 92,611 | 103,303 |
| Driver (practical) | 57,506 | 69,611 | 67,253 | 68,108 | 69,242 |
| Vehicle | 956,527 | 950,760 | 980,981 | 982,405 | 959,459 |
| Theory per driver test | 1.26 | 1.33 | 1.33 | 1.36 | 1.49 |

Year-on-year to Nov 2026: theory +11.6%, driver +1.7%, vehicle -2.3%. The 2026 theory total is the highest in the series since 2014 (checked over every month).

![DVA theory tests](img/3-dva-theory.svg)

```python
from bolster.data_sources import dva
d = dva.get_latest_all_tests()
x = {k: d[k].set_index("date").rolling_12_month_total for k in ("theory", "driver", "vehicle")}
for k, s in x.items(): print(k, s[s.index.month == 11].loc["2019":])
```

Hypotheses: if theory tests are rising ahead of practical tests, driver tests should rise 6 to 12 months later (positive lag). Test: the correlation of year-on-year changes in the two series (2013 onward, excluding 2020-03 to 2022-06) is 0.83 at lag 0, 0.46 at lag 2, 0.20 at lag 4 and about 0 or below from lag 6. There is no evidence of a lead, so the gap is not explained by a simple pipeline. Alternatives, untested: more repeat theory attempts, or a practical-test capacity limit.

Caveat: the series count tests conducted, not candidates or pass rates, so the 1.49 ratio is not a repeat-attempt rate. Rolling totals are the publisher's figures; a sum of the monthly column did not reconcile with them (the monthly series has missing months), so the rolling figures were used as published.

Confidence: Medium. The numbers are clear, the explanation is open.

## Joins considered and rejected

| Join | Why rejected |
|------|--------------|
| Weekly deaths (to 2026-12-04) against earlier years | Weekly totals start in 2024, giving two prior years only. Weeks 40-49: 3,438 deaths against 3,368 (2025) and 3,413 (2024), a 2% difference with the 5-year expected figure moving (3,609 vs 3,755), too weak to report |
| DVA tests against PSNI collisions | Different definitions (tests conducted vs collisions by driver age) and no cohort link, so nothing would be tested |
| Births against marriages by lag | Done in finding 1; null |

## Skipped sources

| Source | Reason |
|--------|--------|
| Stillbirths, civil partnerships | Not examined; no time budget this run |
| Other fresh releases (YPBAS, HSC workforce, homelessness, school enrolments, traineeships) | Not examined; not paired this run |
| PSNI sources | Not run; none needed |
