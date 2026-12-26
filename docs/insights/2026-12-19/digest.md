# Housing and building across Northern Ireland's districts, in context

A sub-regional look at house prices, rents, mortgage finance, building activity and investment across the 11 local government districts, set against the UK, Ireland and the EU. Everything here comes from the property-market modules added in #2546 plus the existing `ashe`, `deprivation`, `population` and `housing_stock` modules, re-run against live data with the cache bypassed on 2026-12-19. The district panel has only 11 rows, so the statistics are rank correlations with their leave-one-out range, never p-values, and every one is an association between area-level figures, not a statement about households.

**Vintages differ and are stated per figure**: prices to 2026 Q3, rents to September 2026, earnings 2026, vacancy 2026 Q3, waiting-list stress 2025/26, planning 2022-24, new dwellings 2022-24 (the LPS series ends 2025 Q3), deprivation NIMDM 2017.

## At a glance

| Finding | Latest | Comparator | Change | Confidence |
| --- | --- | --- | --- | --- |
| 1. House price to residents' median pay, by district | 5.6 (Mid and East Antrim) to 7.7 (Ards and North Down), 2026 | NI price £207,272 against NI median pay £32,000 | No rank relationship with deprivation (rho -0.12) | Medium |
| 2. NI prices, rents and pay, 2021 to 2026 | Prices +37.7%, rents +38.2%, pay +32.8% | UK house prices +1.1% and rents +3.6% in the latest year | NI prices +7.4% and rents +0.4% in the latest year | High for the figures, medium for the reading |
| 3. Non-domestic vacancy against deprivation | rho +0.76 (n=11) | rho +0.67 without Belfast and Derry (n=9) | Belfast 19.4%, Derry 14.8% against 11.3% in Lisburn and Castlereagh | Medium |
| 4. Waiting-list stress against social housebuilding | rho +0.85 (n=11) | rho +0.72 without Belfast and Derry | Stress runs from 27.9 to 78.4 per 1,000 dwellings | Medium |
| 5. New dwellings against the 2018 peak | 6,023 completions in 2024 | 7,641 in 2018 | -21%, uneven by district (-38% to +30%) | High for the figures |

## 1. Prices cost 5.6 to 7.7 years of median pay, and the gap is not a deprivation gap

![House prices cost 5.6 to 7.7 years of median pay depending on the district](img/1-affordability-by-district.svg)

| District | Median sale price 2024 | Standardised price 2026 Q3 | Price change since 2022 Q3 | Median pay of residents 2026 | Pay change since 2022 | Price to pay |
| --- | --- | --- | --- | --- | --- | --- |
| Mid and East Antrim | £159,950 | £181,122 | +24.1% | £32,190 | +32.2% | 5.63 |
| Belfast | £163,000 | £191,127 | +23.8% | £31,559 | +22.4% | 6.06 |
| Antrim and Newtownabbey | £181,500 | £210,688 | +25.0% | £34,131 | +27.1% | 6.17 |
| Armagh City, Banbridge and Craigavon | £172,500 | £194,132 | +25.3% | £31,407 | +24.5% | 6.18 |
| Derry City and Strabane | £160,500 | £191,816 | +29.1% | £30,878 | +42.8% | 6.21 |
| Mid Ulster | £168,250 | £200,727 | +26.9% | £30,824 | +27.0% | 6.51 |
| Lisburn and Castlereagh | £215,000 | £244,983 | +24.6% | £37,574 | +36.9% | 6.52 |
| Fermanagh and Omagh | £173,000 | £201,356 | +27.7% | £29,946 | +23.5% | 6.72 |
| Newry, Mourne and Down | £187,500 | £228,504 | +25.5% | £30,804 | +27.0% | 7.42 |
| Causeway Coast and Glens | £182,500 | £221,580 | +20.2% | £29,858 | +22.9% | 7.42 |
| Ards and North Down | £195,000 | £230,467 | +22.6% | £29,807 | +26.3% | 7.73 |

Snippet: `uv run --no-project --with-editable <repo> --python 3.12 docs/insights/2026-12-19/snippets/01-affordability.py`

The ratio is the LPS standardised price divided by the median annual gross pay of employees who live in the district (ASHE, residence basis). It is highest along the coast and in Newry, Mourne and Down, and lowest in Mid and East Antrim and Belfast. Prices rose 20% to 29% since 2022 in every district; pay rose 22% to 43%, and the district pay changes are sample estimates (Derry's +42.8% and Lisburn and Castlereagh's +36.9% are the extremes and should be read loosely).

Hypotheses: the highest ratios may reflect demand from households whose earnings are made elsewhere. A check supports part of this: Lisburn and Castlereagh residents earn £5,852 more than the local jobs pay (residence £37,574, workplace £31,722) and Newry, Mourne and Down residents £2,750 more, while Belfast jobs pay £4,075 more than its residents earn. Using workplace pay instead leaves the ranking almost unchanged (rank correlation 0.90 between the two bases; the top three are the same districts), so the commuter effect changes the levels more than the order.

Caveat: this is the price of a typical home against one employee's median pay, not household income and not a mortgage affordability measure. `GDHIPH` household income per head exists only for NI as a whole, so no district household-income denominator is available. The standardised price is mix-adjusted and the median sale price is not (2024 medians are shown for reference).

Confidence: medium. The district ordering is stable to the choice of pay basis; the size of the gaps depends on sample-based pay estimates.

## 2. NI prices and rents outran pay over five years, and in 2026 the three have separated

![Northern Ireland house prices and rents each rose about 38% in five years, pay 33%](img/2-ni-price-rent-earnings.svg)

| Year | Standardised price (Q3) | Rent index (Sep, Jan 2023=100) | Median annual pay | 2-year fixed, 75% LTV (Sep) | Verified sales in the year |
| --- | --- | --- | --- | --- | --- |
| 2021 | £150,563 | 89.3 | £24,099 | 1.2% | 30,774 |
| 2022 | £166,363 | 97.8 | £25,419 | 4.2% | 25,320 |
| 2023 | £169,726 | 106.1 | £26,789 | 5.9% | 22,052 |
| 2024 | £180,467 | 115.5 | £28,759 | 4.6% | 23,677 |
| 2025 | £193,080 | 122.9 | £31,049 | 4.2% | 24,705 |
| 2026 | £207,272 | 123.4 | £32,000 | 5.1% | 16,977 (Q1 to Q3 only) |

![Northern Ireland sales have eased as quoted mortgage rates climbed back above 5%](img/3-sales-and-mortgage-rate.svg)

| Latest published value | Northern Ireland | UK | Ireland | EU / euro area |
| --- | --- | --- | --- | --- |
| House prices, annual change | +7.4% (UK HPI, NI quarterly series to Q3) | +1.1% (Oct, provisional) | +4.4% (CSO RPPI, Oct) | +4.7% EU, +4.0% euro area, Ireland +6.0% (Eurostat, 2026 Q2) |
| Private rents, annual change | +0.4% (ONS, Sep) | +3.6% (Nov) | +6.7% (Eurostat HICP rents, Nov) | +2.8% EU, +2.5% euro area |
| New-mortgage rate | 5.30% (BoE quoted 2-year fixed, 75% LTV, Nov; the UK has no NI-specific series) | same | 3.49% (ECB new business, Oct) | 3.71% euro area |
| Residential transactions | 2,470 in Oct 2026, -10.5% on Oct 2025 (HMRC, provisional) | NI is 2.3% of UK | - | - |

Snippets: `snippets/01-affordability.py` (first table) and `snippets/05-context.py` (second table); chart 3 is drawn by `snippets/04-charts.py`.

Over the five years prices rose 37.7%, rents 38.2% and median pay 32.8%. Quoted two-year fixed mortgage rates went from 1.2% (September 2021) to a peak of 6.22% in July 2023, eased to 3.9% in January 2026 and rose to 5.3% by November 2026. Over the most recent year NI house prices rose 7.4% while rents rose 0.4%, and NI residential transactions in October 2026 were 10.5% below a year earlier. UK-wide, house-purchase approvals were 54,419 in October 2026, 16% below October 2025.

Hypotheses: the 2026 rise in mortgage rates may be weighing on activity before it shows in prices, which would fit falling sales alongside still-rising prices; rents flattening while prices rise would then be the renters-versus-buyers market moving apart. The NI rent series is advertised new lets, which can lag or lead achieved rents.

Caveat: NI rents lag the other nations by two months (September against November); NI's UK HPI figure is the LPS quarterly series carried forward; 2026 sales cover three quarters. Sales and mortgage rate are shown together, not as cause and effect.

Confidence: high for the figures (each reconciled to its publisher), medium for the reading.

## 3. Non-domestic vacancy rises with deprivation across districts; the price to pay ratio does not

![Non-domestic vacancy rises with deprivation across districts](img/4-deprivation-gradient.svg)

Deprivation here is the share of a district's small areas (super output areas) ranked in the most deprived 20% in NIMDM 2017 (Derry 42.7%, Belfast 40.8%, down to Lisburn and Castlereagh 1.5%).

| Indicator | rho | Leave-one-out range | rho without Belfast and Derry (n=9) |
| --- | --- | --- | --- |
| Non-domestic vacancy rate, 2026 Q3 | +0.76 | 0.68 to 0.83 | +0.67 |
| New starts per 1,000 dwellings a year, 2022-24 | -0.65 | -0.76 to -0.53 | -0.43 |
| Sales per 1,000 dwellings, 2025 | -0.53 | -0.85 to -0.39 | -0.57 |
| Housing stress per 1,000 dwellings, 2025/26 | +0.61 | 0.48 to 0.73 | +0.28 |
| Median sale price, 2024 | -0.43 | -0.56 to -0.24 | -0.13 |
| Social share of completions, 2022-24 | +0.44 | 0.25 to 0.62 | -0.03 |
| Price to pay ratio, 2026 | -0.12 | -0.21 to 0.07 | +0.22 |
| Invest NI investment promoted per head, five years | +0.50 | 0.35 to 0.73 | +0.10 |
| Invest NI offers per 10,000 residents, five years | +0.11 | -0.01 to 0.44 | +0.07 |
| Residential planning approvals per 1,000 dwellings a year, 2022-24 | -0.25 | -0.41 to -0.02 | +0.35 |

Snippet: `snippets/02-deprivation-gradient.py` (prints all 15 indicators).

Non-domestic vacancy (Belfast 19.4%, Newry, Mourne and Down 15.7%, Derry 14.8%, down to Lisburn and Castlereagh 11.3%), sales turnover and new starts per dwelling hold their direction when any single district, or Belfast and Derry together, is dropped. Housing stress, the social share of completions, median price and Invest NI investment per head look related only because Belfast and Derry are far from the rest; they are not findings. Affordability, measured as price to pay, has no deprivation gradient at all.

Hypotheses: more deprived districts carrying more empty commercial space may reflect weaker demand for non-domestic premises, with Belfast's large stock a separate factor; lower turnover and starts per dwelling there may reflect smaller private markets. Invest NI investment per head is dominated by a few large Belfast projects (£1.14 billion promoted in Belfast over five years). Neither hypothesis is tested here.

Caveat: NIMDM 2017 is nine years old and uses 2017 area boundaries; the share of areas in the most deprived 20% is a count of areas, not people. About 70 rank correlations were examined in total (15 indicators against two deprivation measures, six investment variables and a 36-pair supply matrix); with 11 districts several look strong by chance, which is why only results surviving the leave-one-out and Belfast-and-Derry checks are reported.

Confidence: medium for non-domestic vacancy, low for the others in the table.

## 4. Waiting-list stress is highest where the most social housing is being built

![Districts with the highest waiting-list stress are building the most social housing](img/5-stress-and-social-housing.svg)

"Housing stress" in this indicator is the number of social-housing waiting-list applicants with 30 or more Common Selection Scheme points (Department for Communities administrative data), not household finances.

| District | Stress per 1,000 dwellings, 2025/26 | Social share of completions, 2022-24 | Completions per 1,000 dwellings a year, 2022-24 |
| --- | --- | --- | --- |
| Derry City and Strabane | 78.4 | 43.6% | 8.4 |
| Belfast | 73.2 | 39.4% | 3.8 |
| Antrim and Newtownabbey | 44.6 | 12.6% | 11.0 |
| Newry, Mourne and Down | 43.1 | 5.9% | 7.8 |
| Mid and East Antrim | 41.0 | 17.4% | 7.7 |
| Causeway Coast and Glens | 39.0 | 11.5% | 6.2 |
| Ards and North Down | 32.7 | 1.1% | 6.2 |
| Lisburn and Castlereagh | 31.5 | 1.6% | 8.5 |
| Fermanagh and Omagh | 31.1 | 0.0% | 6.6 |
| Armagh City, Banbridge and Craigavon | 30.9 | 0.7% | 9.4 |
| Mid Ulster | 27.9 | 2.2% | 8.1 |

Snippet: `snippets/03-supply-and-stress.py`.

The rank correlation is +0.85 (leave-one-out 0.79 to 0.92; +0.72 without Belfast and Derry). The one district building the most dwellings per head, Antrim and Newtownabbey (11.0 per 1,000), has middling stress, and Belfast builds the fewest (3.8) while having the second-highest stress. Across NI the stress count was 39,008 households on the waiting list with 30 or more points in 2025/26, up from 21,586 in 2013/14.

Hypotheses: social completions may be responding to need, or need may be concentrated where social housing is already the main supply. A lagged check cannot separate these: stress in 2013/14 correlates +0.85 with the social share of completions in 2016-18 and +0.76 in 2022-24, and stress in 2025/26 correlates +0.76 and +0.85, so the pattern has been persistent for a decade.

Caveat: waiting-list counts depend on the allocation system and who applies; the completion shares come from the LPS dataset (Building Control), which differs from the Housing Bulletin's own social-housing programme figures (for 2024/25 it reports 1,413 self-contained new-build starts against 825 for social development in LPS), so the social share would differ on that basis.

Confidence: medium.

## 5. Building is below its 2018 peak, unevenly, and planning approvals and investment show no deprivation gradient

| District | Completions per 1,000 dwellings a year, 2022-24 | Change in completions since 2016-18 | Starts per 1,000 a year | Residential planning approvals per 1,000 a year | Invest NI investment promoted per head, five years | Non-domestic vacancy, 2026 Q3 |
| --- | --- | --- | --- | --- | --- | --- |
| Antrim and Newtownabbey | 11.0 | +29.7% | 9.6 | 5.8 | £592 | 12.3% |
| Armagh City, Banbridge and Craigavon | 9.4 | -8.9% | 9.6 | 6.8 | £1,055 | 14.5% |
| Lisburn and Castlereagh | 8.5 | -29.8% | 9.7 | 6.2 | £914 | 11.3% |
| Derry City and Strabane | 8.4 | +7.4% | 6.6 | 5.6 | £1,590 | 14.8% |
| Mid Ulster | 8.1 | -35.0% | 9.3 | 13.2 | £1,484 | 14.3% |
| Newry, Mourne and Down | 7.8 | -13.6% | 8.4 | 9.1 | £1,155 | 15.7% |
| Mid and East Antrim | 7.7 | +11.5% | 7.5 | 6.8 | £596 | 14.1% |
| Fermanagh and Omagh | 6.6 | +1.7% | 7.4 | 11.0 | £715 | 16.7% |
| Ards and North Down | 6.2 | -38.1% | 6.6 | 7.5 | £358 | 13.0% |
| Causeway Coast and Glens | 6.2 | -28.2% | 6.3 | 9.0 | £840 | 12.9% |
| Belfast | 3.8 | -6.7% | 4.6 | 3.6 | £3,247 | 19.4% |

Snippet: `snippets/03-supply-and-stress.py`.

NI new dwelling completions were 5,445 in 2015, 7,641 in 2018 and 6,023 in 2024 (starts 6,875, 8,624 and 6,432). Planning applications received fell from 13,600 in 2021/22 to 9,641 in 2025/26, while the approval share stayed near 94.5% (8,302 of 8,773 decided applications in 2025/26). Mid Ulster and Fermanagh and Omagh have the highest approvals per dwelling, largely because of rural single-dwelling approvals, but their completions per dwelling are not the highest: approvals and completions do not line up by district.

Hypotheses: the countryside single-dwelling approvals that dominate in the west may convert to completions slowly or not at all, and Belfast's low completions per dwelling reflect a large existing stock rather than low building. Neither is tested here.

Caveat: the LPS starts and completions series ends at 2025 Q3 (about 14 months behind), so 2022-24 is the latest complete window; Invest NI figures are letters of offer, not payments, and the five-year per-head figure counts projects in the district where the business was located when the offer was made.

Confidence: high for the figures; there is no robust relationship with deprivation to report.

## Comparisons tried

About 70 rank correlations across the exploration: 15 indicators against two deprivation measures, six planning and investment variables, a 36-pair supply and affordability matrix, and 5 checks reported in finding 4. Results that did not survive the leave-one-out and Belfast-and-Derry checks are named in finding 3. Dead ends: price to pay against deprivation (no relationship); mortgage possession cases per dwelling (rho +0.23, range -0.03 to 0.38: noise); planning approval rate (no relationship); earnings growth against deprivation (-0.30 and unstable).

## Skipped sources

| Source | Why |
| --- | --- |
| Housing Executive local housing allowance rates and landlord registration counts | NIHE and nidirect pages return 403 to our session; no equivalent file found on OpenDataNI |
| Bank of England effective mortgage rates and net secured lending | No series could be verified from the Bank's own pages |
| UK HPI district series for NI | Same figures as the LPS index already in `ni_house_price_index` |
| Parliamentary-constituency vacancy files | Different geography |
| Household income by district | `GDHIPH` is NI-level only; no district series on PxStat |

## Joins considered and rejected

| Join | Why rejected |
| --- | --- |
| Broad rental market areas to districts | The eight NI BRMAs have no official mapping to the 11 districts; kept separate (Sep 2026 average rents run from £663 in the South West to £1,143 in Belfast) |
| HMRC residential transactions to LPS verified sales | Different definitions (SDLT returns at £40,000 or more against LPS verified sales): HMRC counts about 16% more on average; direction of quarterly change agrees in 89% of quarters, so used for context only |
| Housing Bulletin social starts to LPS social starts | Different basis (programme records against Building Control): not comparable |
| Price to individual pay as household affordability | Individual median pay is not household income; presented as a ratio of typical price to typical pay only |
| Euro-denominated Irish rents against NI rents | Different currency and basis; only growth rates are compared |
| 2017 deprivation against 2026 prices | Vintage mismatch accepted and stated; not a change analysis |

## Reproduce

Every table above is printed by a snippet in `snippets/`, and the charts are drawn by `snippets/04-charts.py`. Run each from a checkout of the repository with `uv run --no-project --with-editable <repo> --python 3.12 <snippet>`; add `--refresh` to bypass the package cache.
