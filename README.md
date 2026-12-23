# Bolster

![PyPI](https://img.shields.io/pypi/v/bolster?style=for-the-badge)
![Python](https://img.shields.io/pypi/pyversions/bolster?style=for-the-badge)
![License](https://img.shields.io/pypi/l/bolster?style=for-the-badge)
![GitHub Actions](https://img.shields.io/github/actions/workflow/status/andrewbolster/bolster/pytest.yml?branch=main&style=for-the-badge)
![Code Coverage](https://img.shields.io/codecov/c/github/andrewbolster/bolster?style=for-the-badge)
![Documentation](https://img.shields.io/readthedocs/bolster?style=for-the-badge)
[![Ruff](https://img.shields.io/badge/Code%20Quality-Ruff-red?logo=ruff&logoColor=white&style=for-the-badge)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/badge/Package%20Manager-uv-green?logo=python&logoColor=white&style=for-the-badge)](https://github.com/astral-sh/uv)

A Python library for accessing Northern Ireland and UK government open data.
Covers population, health, crime, economy, transport, housing, and more —
each source normalised into a clean pandas DataFrame with a matching CLI command.

**Full documentation**: [bolster.readthedocs.io](https://bolster.readthedocs.io)

______________________________________________________________________

## Installation

```bash
pip install bolster
```

Requires Python 3.11+.

______________________________________________________________________

## What can you do with it?

A few examples using real data:

**Who is claiming UC/JSA, and where?**

```python
from bolster.data_sources.nisra import claimant_count

df = claimant_count.get_latest_claimant_count("lgd")
# 33,930 claimants across NI as of May 2026
# Derry City & Strabane has the highest rate at 4.1%
print(
    df[df["date"] == df["date"].max()].sort_values("claimant_rate_total_pct", ascending=False)[
        ["geography", "claimants_total", "claimant_rate_total_pct"]
    ]
)
```

**How many people are on the hypertension register at each GP practice?**

```python
from bolster.data_sources.health_ni import disease_prevalence

# NI-wide: 304,952 patients on the hypertension register in 2024/25
summary = disease_prevalence.get_latest_disease_prevalence(level="ni")

# GP-practice level: ~360 practices across ~17 financial years
gp = disease_prevalence.get_latest_gp_prevalence()
print(gp[gp["disease"] == "Hypertension"].groupby("financial_year")["registered_patients"].sum())
```

**How does GP list size vary by Trust, and how has it changed?**

```python
from bolster.data_sources.health_ni import gms

df = gms.get_list_size(level="trust")
# Western Trust has the largest lists at 1,619.8 patients/GP in 2025/26,
# Belfast the smallest at 1,277.0 -- both up from five years earlier
latest = df[df["period"] == df["period"].max()].sort_values("list_size")
print(latest)
```

**How has the security situation in NI changed since the Troubles?**

```python
from bolster.data_sources.psni import security_situation

df = security_situation.get_deaths()
# 470 deaths in 1972, the worst year on record; 0 in both 2023 and 2025 --
# a dramatic long-term decline, though the series hasn't reached zero every year
print(df[["year", "total"]].sort_values("total", ascending=False).head(3))
print(df[df["year"] >= 2020][["year", "total"]])
```

**How is NI's economy tracking against pre-pandemic levels?**

```python
from bolster.data_sources.nisra import composite_index

df = composite_index.get_latest_nicei()
# NICEI at 105.9 in Q1 2026 (base 100 = 2016)
# Breakdown by sector: services, production, construction, agriculture
print(df.tail(4)[["year", "quarter", "nicei", "services", "production"]])
```

**What are A&E waiting times doing across HSC Trusts?**

```python
from bolster.data_sources.health_ni import emergency_care_waiting_times

df = emergency_care_waiting_times.get_latest_data()
# Monthly attendance and % seen within 4 hours by Trust and department type
latest = df[df["date"] == df["date"].max()]
print(latest.groupby("trust")["pct_within_4hrs"].mean().sort_values())
```

**What is the median full-time weekly wage in NI?**

```python
from bolster.data_sources.nisra import ashe

df = ashe.get_latest_ashe_timeseries("weekly")
# £754.40 median full-time weekly earnings in 2026 (provisional)
print(df[df["work_pattern"] == "Full-time"].tail(5)[["year", "median_weekly_earnings"]])
```

______________________________________________________________________

## Data sources

Sources are organised by publisher. Each module follows the same pattern:
`get_latest_*()` returns a tidy DataFrame; `bolster <command> --help` gives
CLI access.

Two things to know before summing a frame. First, `births.get_latest_births()`
returns a DataFrame of registrations by default, but
`event_type="both"` returns a `dict` (`{"registration": df, "occurrence": df}`);
`births.get_latest_births_frame()` stacks both into one DataFrame. Second, many published tables
print totals and sub-totals beside their categories, so `groupby().sum()` over
the whole frame double counts. Where a frame mixes them it carries an
`is_total` column (or `level`, with `'parent'`, `'child'` and `'total'`, where
rows nest); filter `df[~df.is_total]` or `df[df.level == "parent"]` to add
categories, and read `df[df.is_total]` to reconcile to the published total.

### NISRA — NI Statistics and Research Agency

People and society:
[`population`](https://bolster.readthedocs.io/en/latest/data_sources.html#population),
[`births`](https://bolster.readthedocs.io/en/latest/data_sources.html#births),
[`deaths`](https://bolster.readthedocs.io/en/latest/data_sources.html#deaths),
[`marriages`](https://bolster.readthedocs.io/en/latest/data_sources.html#marriages),
[`stillbirths`](https://bolster.readthedocs.io/en/latest/data_sources.html#stillbirths),
[`suicide_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#suicide-statistics) (annual suicides registered by sex, age, marital status, district, HSC Trust, constituency, urban/rural, deprivation quintile, method and year of occurrence; publisher's guidance in the module docstring),
[`migration`](https://bolster.readthedocs.io/en/latest/data_sources.html#migration),
[`population_projections`](https://bolster.readthedocs.io/en/latest/data_sources.html#population-projections),
[`baby_names`](https://bolster.readthedocs.io/en/latest/data_sources.html#baby-names),
[`registrar_general`](https://bolster.readthedocs.io/en/latest/data_sources.html#registrar-general-quarterly-tables),
[`deprivation`](https://bolster.readthedocs.io/en/latest/data_sources.html#deprivation-nimdm-2017) (incl. `summarise_by_lgd`),
[`wellbeing`](https://bolster.readthedocs.io/en/latest/data_sources.html#wellbeing),
[`public_confidence`](https://bolster.readthedocs.io/en/latest/data_sources.html#public-confidence-in-official-statistics),
[`gender_based_violence`](https://bolster.readthedocs.io/en/latest/data_sources.html#gender-based-violence-statistics),
[`racial_equality_indicators`](https://bolster.readthedocs.io/en/latest/data_sources.html#racial-equality-indicators),
[`pxstat`](https://bolster.readthedocs.io/en/latest/data_sources.html#pxstat-matrix-discovery),
[`respect_index`](https://bolster.readthedocs.io/en/latest/data_sources.html#respect-index),
[`drug_related_deaths`](https://bolster.readthedocs.io/en/latest/data_sources.html#drug-related-deaths),
[`armed_forces_veterans`](https://bolster.readthedocs.io/en/latest/data_sources.html#census-2021-uk-armed-forces-veterans),
[`census_health`](https://bolster.readthedocs.io/en/latest/data_sources.html#census-2021-health-and-disability),
[`life_expectancy`](https://bolster.readthedocs.io/en/latest/data_sources.html#life-expectancy)

Economy and labour:
[`labour_market`](https://bolster.readthedocs.io/en/latest/data_sources.html#labour-market),
[`claimant_count`](https://bolster.readthedocs.io/en/latest/data_sources.html#claimant-count),
[`ashe`](https://bolster.readthedocs.io/en/latest/data_sources.html#annual-survey-of-hours-and-earnings-ashe),
[`nics_pay`](https://bolster.readthedocs.io/en/latest/data_sources.html#ni-civil-service-pay-statistics),
[`quarterly_employment_survey`](https://bolster.readthedocs.io/en/latest/data_sources.html#quarterly-employment-survey),
[`public_expenditure`](https://bolster.readthedocs.io/en/latest/data_sources.html#public-expenditure),
[`economic_trade_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#economic-trade-statistics-niets),
[`research_development`](https://bolster.readthedocs.io/en/latest/data_sources.html#research-and-development),
[`material_footprint`](https://bolster.readthedocs.io/en/latest/data_sources.html#material-footprint),
[`composite_index`](https://bolster.readthedocs.io/en/latest/data_sources.html#composite-economic-index-nicei),
[`index_of_production`](https://bolster.readthedocs.io/en/latest/data_sources.html#index-of-production-services),
[`index_of_services`](https://bolster.readthedocs.io/en/latest/data_sources.html#index-of-production-services),
[`construction_output`](https://bolster.readthedocs.io/en/latest/data_sources.html#construction-output),
[`business_register`](https://bolster.readthedocs.io/en/latest/data_sources.html#business-register-idbr),
[`annual_business_inquiry`](https://bolster.readthedocs.io/en/latest/data_sources.html#annual-business-inquiry-abi),
[`planning_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#planning-statistics),
[`housing_stock`](https://bolster.readthedocs.io/en/latest/data_sources.html#housing-stock),
[`housing_bulletin`](https://bolster.readthedocs.io/en/latest/data_sources.html#housing-bulletin) (quarterly supply, waiting lists, and homelessness presentations and acceptances by reason and household type),
[`housing_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#housing-statistics-annual) (annual dwelling stock by tenure and district, Table 1.2a),
[`property_sales`](https://bolster.readthedocs.io/en/latest/data_sources.html#property-sales-and-prices-sub-regional) (quarterly verified residential sales by district and urban/rural; annual descriptive sale-price statistics by district, accommodation type, sale type and ward),
[`new_dwellings`](https://bolster.readthedocs.io/en/latest/data_sources.html#new-dwellings) (quarterly new dwelling starts and completions by district, development type and property type, 2005 onward; LPS via OpenDataNI),
[`property_vacancy`](https://bolster.readthedocs.io/en/latest/data_sources.html#property-vacancy) (quarterly property vacancy rates by district and sector; PxStat first, OpenDataNI for the other quarters),
[`housing_indicators`](https://bolster.readthedocs.io/en/latest/data_sources.html#district-housing-indicators) (PfG district indicators: share of households spending 30%+ of income on housing (FRS, 3-year windows), housing stress (waiting-list count), satisfaction with home (CHS, with 95% CI)),
[`household_income`](https://bolster.readthedocs.io/en/latest/data_sources.html#household-income-gdhi) (GDHI per head, UK and nations, 1997-2022),
[`mortgage_cases`](https://bolster.readthedocs.io/en/latest/data_sources.html#mortgage-cases-by-district) (annual High Court mortgage cases and final orders by district, 2012 onward),
[`census_tenure`](https://bolster.readthedocs.io/en/latest/data_sources.html#census-tenure) (Census households by tenure incl. private renting, by district 2011 and 2021; NI 1981-2021),
[`homelessness`](https://bolster.readthedocs.io/en/latest/data_sources.html#homelessness) (biannual presentations and acceptances by district: households tables from the newest release that has them, individuals tables from Apr-Sep 2026),
[`tourism`](https://bolster.readthedocs.io/en/latest/data_sources.html#tourism-occupancy),
[`work_quality`](https://bolster.readthedocs.io/en/latest/data_sources.html#id1),
[`workless_households`](https://bolster.readthedocs.io/en/latest/data_sources.html#working-and-workless-households),
[`neet`](https://bolster.readthedocs.io/en/latest/data_sources.html#young-people-neet)

Education:
[`teacher_workforce`](https://bolster.readthedocs.io/en/latest/data_sources.html#teacher-workforce),
[`teacher_vacancies_absence`](https://bolster.readthedocs.io/en/latest/data_sources.html#teacher-vacancies-sickness-absence-and-substitution),
[`school_enrolments`](https://bolster.readthedocs.io/en/latest/data_sources.html#school-enrolments) (pupils at grant-aided primary, post-primary and special schools by LGD, Assembly Area, DEA and HSCT, an equality-group profile, and the provisional newest-year headline),
[`school_level_enrolments`](https://bolster.readthedocs.io/en/latest/data_sources.html#school-level-enrolments) (primary schools one row per school by DE reference, 2009/10 onward: pupils by year group, free school meal entitlement, special educational needs, unfilled places and available places, and a per-school history),
[`school_leavers`](https://bolster.readthedocs.io/en/latest/data_sources.html#school-leavers-survey),
[`highest_qualification`](https://bolster.readthedocs.io/en/latest/data_sources.html#highest-qualification-and-participation)

### Department of Health NI (`health_ni`)

[`disease_prevalence`](https://bolster.readthedocs.io/en/latest/data_sources.html#disease-prevalence) (NI / LGD / HSCT / GP-practice level),
[`cancer_waiting_times`](https://bolster.readthedocs.io/en/latest/data_sources.html#cancer-waiting-times),
[`diagnostic_waiting_times`](https://bolster.readthedocs.io/en/latest/data_sources.html#diagnostic-waiting-times),
[`elective_waiting_times`](https://bolster.readthedocs.io/en/latest/data_sources.html#elective-waiting-times),
[`hospital_activity`](https://bolster.readthedocs.io/en/latest/data_sources.html#inpatient-and-day-case-activity) (beds, independent-sector activity, theatre usage),
[`emergency_care_waiting_times`](https://bolster.readthedocs.io/en/latest/data_sources.html#emergency-care-waiting-times),
[`child_protection`](https://bolster.readthedocs.io/en/latest/data_sources.html#child-protection),
[`health_visiting_reviews`](https://bolster.readthedocs.io/en/latest/data_sources.html#health-visiting-reviews) (pre-school health visitor reviews by HSC Trust),
[`hsc_workforce`](https://bolster.readthedocs.io/en/latest/data_sources.html#hsc-workforce) / [`hsc_recruitment`](https://bolster.readthedocs.io/en/latest/data_sources.html#hsc-workforce),
[`gms`](https://bolster.readthedocs.io/en/latest/data_sources.html#ni-general-medical-services-gms-statistics) (GP practices/GPs/patients by trust, LGD or GP federation, funding, access equity),
[`ophthalmic_services`](https://bolster.readthedocs.io/en/latest/data_sources.html#ni-general-ophthalmic-and-dental-services-statistics) (sight tests, vouchers, repairs, practices and practitioners by trust, LGD or age/sex; quarterly and annual),
[`dental_services`](https://bolster.readthedocs.io/en/latest/data_sources.html#ni-general-ophthalmic-and-dental-services-statistics) (dental registrations, treatments, practices and dentists by trust, LGD, assembly area or age/sex; quarterly and annual),
[`direct_payments`](https://bolster.readthedocs.io/en/latest/data_sources.html#direct-payments) (quarterly social care Direct Payments: number and amount paid by HSC Trust and client group, 2016 Q4 onwards),
[`smoking_cessation`](https://bolster.readthedocs.io/en/latest/data_sources.html#smoking-cessation-services) (stop smoking service quit dates and 4/52 week outcomes: NI series, HSC Trust by sex/age, provider type, deprivation quintile, age/sex, month, pregnant women, cigarettes smoked; PxStat, plus the 2025/26 Excel bulletin's national series, Trust outcomes and 52 week tables, read separately),
[`ypbas_gambling`](https://bolster.readthedocs.io/en/latest/data_sources.html#young-persons-behaviour-and-attitudes-survey-2025-health) (YPBAS 2025 gambling module: types of gambling, by sex/school year/deprivation, reasons, family gambling; percent of pupils with the publisher's bases and 95% intervals, 2022 comparison sheets),
[`ypbas_substance_use`](https://bolster.readthedocs.io/en/latest/data_sources.html#young-persons-behaviour-and-attitudes-survey-2025-health) (YPBAS 2025 smoking, e-cigarette, alcohol and drug tables 1-50 except 29, plus 2000-2025 trend tables; percent of pupils with the publisher's bases, intervals and low-base/masking flags)

### PSNI — Police Service of Northern Ireland

[`crime_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#crime-statistics) (historical),
[`road_traffic_collisions`](https://bolster.readthedocs.io/en/latest/data_sources.html#road-traffic-collisions),
[`stop_and_search`](https://bolster.readthedocs.io/en/latest/data_sources.html#stop-and-search),
[`pace`](https://bolster.readthedocs.io/en/latest/data_sources.html#pace-statistics),
[`police_ombudsman`](https://bolster.readthedocs.io/en/latest/data_sources.html#police-ombudsman),
[`motoring_offences`](https://bolster.readthedocs.io/en/latest/data_sources.html#motoring-offences),
[`road_safety_partnership`](https://bolster.readthedocs.io/en/latest/data_sources.html#road-safety-partnership) (safety camera detections),
[`security_situation`](https://bolster.readthedocs.io/en/latest/data_sources.html#security-situation-statistics) (deaths, incidents, paramilitary attacks, arrests, 1969-present),
[`breath_tests`](https://bolster.readthedocs.io/en/latest/data_sources.html#preliminary-breath-tests) (preliminary breath tests conducted, 2010-present),
[`hate_crime`](https://bolster.readthedocs.io/en/latest/data_sources.html#hate-motivated-incidents-and-crimes) (sexual orientation, racist and sectarian incidents and crimes by area down to ward, 2004/05-present),
[`use_of_force`](https://bolster.readthedocs.io/en/latest/data_sources.html#police-use-of-force) (officer-recorded uses of force by type, policing district, location, incident type and duty type; rolling Oct-Sep year from 2026, April-March years before),
[`anti_social_behaviour`](https://bolster.readthedocs.io/en/latest/data_sources.html#anti-social-behaviour-incidents) (police-recorded ASB incidents: rolling 12 months and monthly counts by policing district from the PSNI workbook; annual financial-year counts by area from PxStat, 2008/09-present)

### Department of Justice (`justice`)

[`prosecutions_convictions`](https://bolster.readthedocs.io/en/latest/data_sources.html#prosecutions-convictions-and-out-of-court-disposals),
[`first_time_entrants`](https://bolster.readthedocs.io/en/latest/data_sources.html#first-time-entrants),
[`nicts_quarterly`](https://bolster.readthedocs.io/en/latest/data_sources.html#quarterly-court-business-figures),
[`legal_aid`](https://bolster.readthedocs.io/en/latest/data_sources.html#legal-aid-statistics) (legal aid applications granted and authorised expenditure by category of service, solicitor firms and applications by LGD and deprivation quintile, 2019/20-present),
[`mortgages`](https://bolster.readthedocs.io/en/latest/data_sources.html#mortgage-possession-actions),
[`pbni_caseload`](https://bolster.readthedocs.io/en/latest/data_sources.html#pbni-caseload),
[`pps_statistical_bulletin`](https://bolster.readthedocs.io/en/latest/data_sources.html#justice-pps-statistical-bulletin),
[`pps_thematic_bulletins`](https://bolster.readthedocs.io/en/latest/data_sources.html#justice-pps-thematic-bulletins) (PPS cases involving sexual offences and hate crime, 2015/16-present),
[`reoffending`](https://bolster.readthedocs.io/en/latest/data_sources.html#adult-and-youth-reoffending) (one-year proven reoffending rates by cohort, 2010/11-present),
[`safe_community_survey`](https://bolster.readthedocs.io/en/latest/data_sources.html#northern-ireland-safe-community-survey) (NISCS victimisation with confidence intervals, reporting to police, worry about crime, perceptions of crime and anti-social behaviour, confidence in the police and justice system; NI, 2020/21-2024/25),
[`yja_workload`](https://bolster.readthedocs.io/en/latest/data_sources.html#youth-justice-agency-workload-statistics) (Youth Justice Agency referrals and custody, 2008/09-present),
[`youth_engagement`](https://bolster.readthedocs.io/en/latest/data_sources.html#youth-engagement-statistics) (cases of 10-17 year olds prosecuted by the PPS: referral decision, clinic outcomes, stage durations, legal representation and victim involvement; counts of cases not people; 2021/22-2025/26)

### Other sources

| Source | Module | What it covers |
|--------|--------|----------------|
| DVA | `dva` | Vehicle, driver, and theory test statistics (monthly) |
| NI Water | `ni_water` | Drinking water quality by supply zone and postcode |
| NI House Price Index | `ni_house_price_index` | Quarterly house price index and sales volumes |
| NI Assembly | `niassembly` | MLAs, oral/written questions, votes (2007–present) |
| EONI | `eoni` | Assembly election results (2016, 2022) |
| Translink | `translink` | Live departures and vehicle positions, direct journeys between stops, local fuzzy stop search, and lateness statistics from locally polled snapshots |
| ONS | `ons_cpi` | CPI / CPIH / RPI inflation indices |
| ONS | [`ons_private_rents`](https://bolster.readthedocs.io/en/latest/data_sources.html#private-rents-pipr) | Price Index of Private Rents: index, monthly and annual change and average rent (GBP) for the UK, nations, English regions, local authorities and the eight Northern Ireland Broad Rental Market Areas, monthly from 2015, and chain-linked from 2005 for nations and regions |
| ONS | [`uk_house_price_index`](https://bolster.readthedocs.io/en/latest/data_sources.html#uk-house-price-index) | UK House Price Index by country and region (index, average price, annual and seasonally adjusted monthly change) and Northern Ireland district prices; the NI series is the quarterly LPS index copied forward |
| Bank of England | `boe_base_rate` | Official Bank Rate (1694–present) |
| Bank of England | [`boe_mortgage_market`](https://bolster.readthedocs.io/en/latest/data_sources.html#mortgage-rates-and-approvals) | Quoted 2- and 5-year fixed household mortgage rates by loan-to-value and mortgage approvals for house purchase and remortgaging (UK; no NI breakdown), monthly |
| European Central Bank | [`ecb_interest_rates`](https://bolster.readthedocs.io/en/latest/data_sources.html#european-central-bank) | Eurozone key policy rates (MRR, DFR, MLFR), 1999–present |
| European Central Bank | [`ecb_mortgage_rates`](https://bolster.readthedocs.io/en/latest/data_sources.html#ecb-mortgage-rates) | New-business interest rate and volume of loans to households for house purchase, Ireland and euro area, monthly from 2003 |
| CSO (Ireland) | [`cso_property_market`](https://bolster.readthedocs.io/en/latest/data_sources.html#cso-ireland-property-market) | Republic of Ireland context in euro: Residential Property Price Index (national, Dublin, regions, houses and apartments, new and existing; monthly and quarterly), RTB average new-tenancy rent by location, bedrooms and property type (annual, half-yearly, quarterly) and new dwelling completions (national quarterly, by local authority, annual), via CSO PxStat |
| Eurostat | [`eurostat_housing`](https://bolster.readthedocs.io/en/latest/data_sources.html#eurostat-housing) | House price index (index and annual/quarterly change, new and existing dwellings, quarterly), HICP actual rentals for housing (monthly) and housing cost overburden rate (annual) for the EU, euro area, Ireland and large member states, with Eurostat observation flags |
| HMRC | [`hmrc_property_transactions`](https://bolster.readthedocs.io/en/latest/data_sources.html#hmrc-property-transactions) | Monthly residential and non-residential property transactions of GBP 40,000 or more for the UK, England, Scotland, Wales and Northern Ireland (SDLT-based), from April 2005; seasonally adjusted for the UK |
| Invest NI | [`invest_ni`](https://bolster.readthedocs.io/en/latest/data_sources.html#invest-ni-financial-offers) | Offers of financial assistance to businesses by district and financial year, 2021/22 to 2025/26 (OpenDataNI): number of offers, assistance offered, investment promoted and jobs to be created, from the total tables (including undisclosed offers) and the disclosed-offer detail by sector, support type, ownership and size; an offer is not a payment |
| Companies House | `companies_house` | UK company data |
| Gender Pay Gap | `gender_pay_gap` | UK GPG reporting (250+ employees, 2017–present) |
| DAERA | `daera_waste`, [`daera_agricultural_census`](https://bolster.readthedocs.io/en/latest/data_sources.html#agricultural-census), [`daera_greenhouse_gas`](https://bolster.readthedocs.io/en/latest/data_sources.html#greenhouse-gas-inventory), [`daera_air_quality`](https://bolster.readthedocs.io/en/latest/data_sources.html#air-quality-statistics) | NI municipal waste statistics; June agricultural and horticultural census (farms, land, livestock, labour by district, ward, DEA, assembly area; 1999-2026); greenhouse gas emissions inventory; NO2/PM10/PM2.5 air quality |
| Communities (DfC) | [`family_resources_survey`](https://bolster.readthedocs.io/en/latest/data_sources.html#family-resources-survey-dfc), [`child_maintenance`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-child-maintenance-service), [`neighbourhood_renewal_profiles`](https://bolster.readthedocs.io/en/latest/data_sources.html#neighbourhood-renewal-area-profiles-dfc), [`employment_vacancies`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-employment-vacancies), [`gambling_licensing`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-gambling-licensing-and-industry-data), [`young_people_culture_sport`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-young-people-culture-arts-heritage-and-sport), [`pension_credit_takeup`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-pension-credit-take-up), [`personal_independence_payment`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-personal-independence-payment), [`benefit_statistics_summary`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-benefit-duration-of-claim), [`universal_credit`](https://bolster.readthedocs.io/en/latest/data_sources.html#communities-universal-credit) | Household income/food security/tenure; Child Maintenance Service statistics; profiles of the 36 Neighbourhood Renewal Areas; vacancies notified to DfC; gambling licences, permits, businesses, employment, turnover and duty; young people's culture, arts, heritage and sport (YPBAS, triennial); annual Pension Credit take-up estimates (caseload and expenditure) by year, family type, age, district and unclaimed-amount band; quarterly Personal Independence Payment claims by district and age/sex, plus monthly registrations, clearances, award rates and award levels; benefit duration of claim (Carer's Allowance, DLA, Pension Credit, Income Support, JSA, ESA) and claimants by extract date incl. PIP; quarterly Universal Credit claimants by district and age band, households, family types, payments, advances and sanctions, Move to UC notifications and claims, the benefit cap tables, claimants by conditionality regime, additional elements, housing support and Local Housing Allowance by Broad Rental Market Area |
| Infrastructure (DfI) | [`planning_statistics`](https://bolster.readthedocs.io/en/latest/data_sources.html#planning-statistics-dfi), [`school_travel`](https://bolster.readthedocs.io/en/latest/data_sources.html#travel-to-and-from-school-ypbas), [`mais3_road_casualties`](https://bolster.readthedocs.io/en/latest/data_sources.html#clinically-seriously-injured-mais-3-road-casualties), [`ev_attitudes`](https://bolster.readthedocs.io/en/latest/data_sources.html#attitudes-towards-electric-vehicles) | Planning applications received, decided, approved, withdrawn and live by council, financial year and development category (Residential is housing), counted from the application-level annual datasets on OpenDataNI; Young Persons' Behaviour and Attitudes Survey travel module; Continuous Household Survey attitudes towards electric vehicles (car access, ownership, purchase likelihood and timing, encouragers, discouragers, charge point distance); clinically seriously injured (MAIS 3+) road casualties beside PSNI serious injuries, by sex, age, age and sex, road user type and severity, with three-year rolling averages |
| Economy (DfE) | [`apprenticeships_ni`](https://bolster.readthedocs.io/en/latest/data_sources.html#apprenticeshipsni), [`further_education_activity`](https://bolster.readthedocs.io/en/latest/data_sources.html#further-education-sector-activity), [`further_education_outcomes`](https://bolster.readthedocs.io/en/latest/data_sources.html#further-education-outcomes), [`electricity_renewables`](https://bolster.readthedocs.io/en/latest/data_sources.html#electricity-consumption-and-renewable-generation), [`higher_education_enrolments`](https://bolster.readthedocs.io/en/latest/data_sources.html#higher-education-enrolments), [`higher_education_qualifications`](https://bolster.readthedocs.io/en/latest/data_sources.html#higher-education-qualifications), [`higher_level_apprenticeships`](https://bolster.readthedocs.io/en/latest/data_sources.html#higher-level-apprenticeships), [`traineeships_ni`](https://bolster.readthedocs.io/en/latest/data_sources.html#traineeships-level-2) | ApprenticeshipsNI occupancy, starts and STEM (PxStat) plus bulletin starts by level and provider, quarterly participants and participants by district and constituency to April 2026; FE regulated enrolments and achievements by district, Assembly Area, DEA and HSCT (PxStat) plus college-level bulletin tables to 2025/26; What FE leavers do next; electricity consumption and renewable generation progress; NI/UK HEI enrolments (HESA); NI/UK HEI qualifications gained (HESA); HLA starts/participants/qualifiers; Traineeships (Level 2) starts, participants, leavers and performance to 2025/26 |
| Met Office | `metoffice` | UK precipitation maps (requires API key) |

______________________________________________________________________

## CLI

Every data source has a matching CLI command:

```bash
bolster nisra deaths                        # latest weekly deaths
bolster nisra claimant-count --breakdown lgd
bolster nisra composite-index
bolster nisra lgd-boundaries --output lgd.geojson  # 11 NI district boundaries
bolster health-ni disease-prevalence --level gp
bolster psni stop-and-search
bolster translink departures "Europa Buscentre"
bolster translink board "Cambria Street"
bolster translink route "Central Library" "Flax Street"
bolster translink lateness                  # needs `bolster translink poll` data
bolster water-quality BT1 5GS
bolster dva vehicle-tests
bolster --help                              # full command list
```

______________________________________________________________________

## Utilities

Bolster also includes general-purpose helpers used internally:

- **`poolmap()`** — ThreadPoolExecutor with progress bar and error handling
- **`backoff()`** — exponential backoff retry decorator
- **`memoize()`** — instance method cache with hit/miss tracking
- **`get_recursively()`** / **`flatten_dict()`** — nested dict navigation
- **`CachedDownloader`** — disk-cached HTTP download with TTL
- **`lgd_code()`** / **`lgd_name()`** / **`get_lgd_boundaries()`** — NI local government district lookup (`bolster.utils.geography`) and GeoJSON boundaries
- **`session`** — shared `requests.Session` with retry/jitter logic

```python
import bolster

results = bolster.poolmap(lambda x: x**2, range(1000), max_workers=4)


@bolster.backoff(Exception, tries=3, delay=1, backoff=2)
def unreliable(): ...
```

______________________________________________________________________

## Development

```bash
git clone https://github.com/andrewbolster/bolster.git
cd bolster
uv sync --all-extras --dev
uv run pre-commit install
uv run pytest tests/ -q --no-cov        # quick run
uv run pytest tests/ --cov=src/bolster  # with coverage
```

See [AGENTS.md](AGENTS.md) for the data source development workflow,
[CONTRIBUTING.rst](CONTRIBUTING.rst) for contribution guidelines, and
[STYLE_GUIDE.md](STYLE_GUIDE.md) for code conventions.

______________________________________________________________________

## License

[GNU General Public License v3](https://github.com/andrewbolster/bolster/blob/main/LICENSE)
