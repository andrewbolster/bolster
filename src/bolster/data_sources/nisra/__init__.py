"""NISRA (Northern Ireland Statistics and Research Agency) Data Sources.

This package provides access to statistical datasets published by NISRA,
including births, deaths, labour market, population, migration, economic indicators,
and tourism statistics.

Available modules:
    - annual_business_inquiry: Annual Business Inquiry (ABI) — turnover, purchases and approximate GVA by industry, with confidence intervals
    - armed_forces_veterans: Census 2021 UK Armed Forces Veterans for Northern Ireland (one-off static snapshot)
    - ashe: Annual Survey of Hours and Earnings (employee earnings statistics)
    - births: Monthly birth registrations by registration and occurrence date
    - business_register: NI Business Register (IDBR) — annual VAT/PAYE business counts by industry, legal status, LGD
    - census_tenure: Census household tenure (including private renting) by LGD, 2011 and 2021, and NI history from 1981
    - census_health: Census 2021 long-term health problem or disability and general health by LGD, DEA, HSCT and NI
    - claimant_count: Monthly Claimant Count (UC + JSA) by sex, age, and geography
    - composite_index: Northern Ireland Composite Economic Index (experimental quarterly economic indicator)
    - construction_output: Quarterly construction output statistics (all work, new work, repair & maintenance)
    - deaths: Weekly death registrations with demographic, geographic, and place breakdowns
    - deprivation: NI Multiple Deprivation Measure 2017 (NIMDM) — SOA-level overall and domain deprivation ranks
    - drug_related_deaths: Annual drug-related and drug misuse deaths by year, age, gender, and substance
    - economic_trade_statistics: Annual sales and purchases by trade partner, industry, size band and LGD (NIETS)
    - gender_based_violence: Police recorded, survey and court-processing figures from the gender-based violence PxStat cubes
    - highest_qualification: Highest qualification level held & lifelong learning participation (LFS, annual)
    - index_of_services: Quarterly Index of Services (IOS) — canonical module
    - index_of_production: Quarterly Index of Production (IOP) — canonical module
    - labour_market: Quarterly Labour Force Survey statistics (employment, economic inactivity)
    - life_expectancy: Period life expectancy (rolling three-year windows) by geography and sex, with a workbook-only newest window and deprivation gap
    - marriages: Monthly marriage registrations
    - material_footprint: Consumption-based material footprint (total, four material groups, per capita), annual from 2001
    - migration: Official and derived migration estimates (demographic components)
    - neet: Young people (16-24) not in education, employment or training (NEET)
    - nics_pay: NI Civil Service pay statistics (median/quartile pay, gender and community pay gaps) from the NISRA datavis report
    - population: Annual mid-year population estimates by age, sex, and geography
    - planning_statistics: NI Planning Activity Statistics - quarterly applications, by council
    - population_projections: Population projections by age, sex, and geography (2022-2072)
    - public_expenditure: NI Executive spending by department, spending area and expenditure category (financial years)
    - registrar_general: Registrar General Quarterly Tables (quarterly births, deaths, marriages, LGD breakdowns)
    - research_development: Annual R&D expenditure (GERD/BERD/HERD/GovERD), BERD by sector and LGD, R&D staff
    - school_enrolments: Pupils at grant-aided primary, post-primary and special schools by LGD/Assembly Area/DEA/HSCT and equality group, plus the provisional newest-year headline
    - school_level_enrolments: Primary schools one row per school (DE reference), 2009/10 onward: pupils by year group, free school meals, special educational needs, unfilled places and available places
    - school_leavers: School Leavers Survey - attainment and destinations by geography and equality group
    - suicide_statistics: Suicides registered in NI (annual tables) by sex, age, marital status, district, HSC Trust, constituency, urban/rural, deprivation, method and occurrence year
    - teacher_vacancies_absence: Teacher vacancies, sickness absence and substitution costs (DE datavis report)
    - teacher_workforce: Teachers in grant-aided schools — headcount, FTE and pupil:teacher ratios by LGD
    - baby_names: Annual baby name registrations (1997–present) by sex and rank
    - tourism: Tourism statistics including occupancy surveys, visitor stats (subpackage)
    - wellbeing: Individual wellbeing statistics (life satisfaction, happiness, anxiety, loneliness)
    - work_quality: Work Quality NI — seventeen indicators of job quality for employees
    - workless_households: Working/mixed/workless households (LFS) — NI series since 1996
    - homelessness: NI Homelessness Bulletin — biannual presentations/acceptances by LGD (DfC/NIHE)
    - housing_bulletin: NI Housing Bulletin — quarterly social housing supply, stock, waiting list, homelessness, sales (DfC)
    - housing_statistics: NI Housing Statistics (annual) — estimated dwelling stock by tenure and district (DfC)
    - housing_stock: NI Housing Stock annual statistics by property type (DoF/LPS)
    - new_dwellings: New dwelling starts and completions (quarterly, by LGD, development type and property type; LPS via OpenDataNI)
    - household_income: Gross disposable household income per head, NI vs UK nations (ONS via PxStat GDHIPH)
    - housing_indicators: PfG district housing indicators: housing-cost share (FRS), housing stress (waiting list), satisfaction with home (CHS)
    - mortgage_cases: Annual High Court mortgage cases received/disposed and final orders by LGD (NICTS)
    - property_vacancy: Quarterly property vacancy rates by LGD and sector (LPS; PxStat first, OpenDataNI for other quarters)
    - property_sales: Sub-regional verified residential sales (quarterly) and descriptive sale-price statistics (annual) by LGD, ward and urban/rural (LPS)
    - public_confidence: Public Awareness of and Trust in Official Statistics (PCOS)

Note:
    Health and Social Care (DoH) data sources previously in this package have been
    moved to ``bolster.data_sources.health_ni``:
    cancer_waiting_times, child_protection, diagnostic_waiting_times,
    disease_prevalence, elective_waiting_times, emergency_care_waiting_times.

Examples:
    >>> from bolster.data_sources.nisra import claimant_count
    >>> cc_df = claimant_count.get_latest_claimant_count("lgd")
    >>> "claimants_total" in cc_df.columns
    True

    >>> from bolster.data_sources.nisra import ashe
    >>> earnings_df = ashe.get_latest_ashe_timeseries('weekly')
    >>> 'median_weekly_earnings' in earnings_df.columns
    True

    >>> from bolster.data_sources.nisra import births
    >>> birth_data = births.get_latest_births(event_type='both')
    >>> 'births' in birth_data['registration'].columns
    True

    >>> from bolster.data_sources.nisra import composite_index
    >>> nicei_df = composite_index.get_latest_nicei()
    >>> 'nicei' in nicei_df.columns
    True

    >>> from bolster.data_sources.nisra import construction_output
    >>> construction_df = construction_output.get_latest_construction_output()
    >>> 'all_work_index' in construction_df.columns
    True

    >>> from bolster.data_sources.nisra import deaths
    >>> df = deaths.get_latest_deaths(dimension='demographics')
    >>> 'deaths' in df.columns
    True

    >>> from bolster.data_sources.nisra import deprivation
    >>> df = deprivation.get_latest_data()
    >>> 'mdm_rank' in df.columns
    True

    >>> from bolster.data_sources.nisra import index_of_services as ios
    >>> ios_df = ios.get_latest_ios()
    >>> 'ni_index' in ios_df.columns
    True

    >>> from bolster.data_sources.nisra import labour_market
    >>> emp_df = labour_market.get_latest_employment()
    >>> 'percentage' in emp_df.columns
    True

    >>> from bolster.data_sources.nisra import marriages
    >>> marriages_df = marriages.get_latest_marriages()
    >>> 'marriages' in marriages_df.columns
    True

    >>> from bolster.data_sources.nisra.tourism import occupancy
    >>> occ_df = occupancy.get_latest_hotel_occupancy()
    >>> 'room_occupancy' in occ_df.columns
    True

    >>> from bolster.data_sources.nisra import migration
    >>> migration_df = migration.get_latest_migration()
    >>> 'net_migration' in migration_df.columns
    True

    >>> from bolster.data_sources.nisra import registrar_general
    >>> data = registrar_general.get_quarterly_vital_statistics()
    >>> sorted(data.keys())
    ['births', 'deaths', 'lgd']

    >>> from bolster.data_sources.nisra import population
    >>> pop_df = population.get_latest_population(area='Northern Ireland')
    >>> 'population' in pop_df.columns
    True

    >>> from bolster.data_sources.nisra import wellbeing
    >>> df = wellbeing.get_latest_personal_wellbeing()
    >>> 'life_satisfaction' in df.columns
    True

    >>> from bolster.data_sources.nisra import business_register
    >>> df = business_register.get_latest_data()
    >>> 'businesses' in df.columns
    True

    >>> from bolster.data_sources.nisra import teacher_workforce
    >>> df = teacher_workforce.get_headcount()
    >>> 'all_teachers' in set(df['statistic'])
    True

"""

from . import (
    annual_business_inquiry,
    armed_forces_veterans,
    ashe,
    baby_names,
    births,
    business_register,
    census_tenure,
    claimant_count,
    composite_index,
    construction_output,
    deaths,
    deprivation,
    drug_related_deaths,
    economic_trade_statistics,
    gender_based_violence,
    highest_qualification,
    homelessness,
    household_income,
    housing_bulletin,
    housing_indicators,
    housing_statistics,
    housing_stock,
    index_of_production,
    index_of_services,
    labour_market,
    life_expectancy,
    marriages,
    material_footprint,
    migration,
    mortgage_cases,
    neet,
    new_dwellings,
    nics_pay,
    planning_statistics,
    population,
    population_projections,
    property_sales,
    property_vacancy,
    public_confidence,
    public_expenditure,
    quarterly_employment_survey,
    racial_equality_indicators,
    registrar_general,
    research_development,
    respect_index,
    school_enrolments,
    school_leavers,
    school_level_enrolments,
    stillbirths,
    suicide_statistics,
    teacher_vacancies_absence,
    teacher_workforce,
    tourism,
    wellbeing,
    work_quality,
    workless_households,
)

__all__ = [
    "annual_business_inquiry",
    "armed_forces_veterans",
    "ashe",
    "baby_names",
    "births",
    "business_register",
    "census_tenure",
    "claimant_count",
    "composite_index",
    "construction_output",
    "deaths",
    "deprivation",
    "drug_related_deaths",
    "economic_trade_statistics",
    "gender_based_violence",
    "highest_qualification",
    "homelessness",
    "household_income",
    "housing_indicators",
    "housing_bulletin",
    "housing_statistics",
    "housing_stock",
    "index_of_production",
    "index_of_services",
    "labour_market",
    "mortgage_cases",
    "life_expectancy",
    "marriages",
    "material_footprint",
    "migration",
    "neet",
    "new_dwellings",
    "nics_pay",
    "planning_statistics",
    "population",
    "population_projections",
    "property_sales",
    "property_vacancy",
    "public_confidence",
    "public_expenditure",
    "quarterly_employment_survey",
    "racial_equality_indicators",
    "registrar_general",
    "research_development",
    "respect_index",
    "school_enrolments",
    "school_leavers",
    "school_level_enrolments",
    "stillbirths",
    "suicide_statistics",
    "teacher_vacancies_absence",
    "teacher_workforce",
    "tourism",
    "wellbeing",
    "work_quality",
    "workless_households",
]
