Data Sources
=====

Bolster provides standardised access to a range of Northern Ireland and UK
government data sources.  Each module follows the same conventions:

- A top-level ``get_latest_*()`` function that downloads and returns a
  :class:`pandas.DataFrame` ready for analysis.
- Caching to ``~/.cache/bolster/<source>/`` to avoid repeated downloads.
- A matching CLI command (``bolster <command> --help``).

.. note::

   Several series need caveats before they can be read correctly, and the caveats are in the
   module and function docstrings, not repeated here: the Health Survey interviewing-mode change
   behind disability-free life expectancy (:mod:`bolster.data_sources.nisra.life_expectancy`);
   free school meal entitlement and the missing 2023/24 geography matrices
   (:mod:`bolster.data_sources.nisra.school_leavers`, :mod:`bolster.data_sources.nisra.school_enrolments`);
   PIP age bands against population bands (:mod:`bolster.data_sources.dfc.personal_independence_payment`);
   what the LHA median shortfall covers (:mod:`bolster.data_sources.dfc.universal_credit`); the ownership
   base and ``survey_year`` of the EV survey (:mod:`bolster.data_sources.dfi.ev_attitudes`); counting units
   (:mod:`bolster.data_sources.nisra.housing_bulletin`, :mod:`bolster.data_sources.nisra.homelessness`);
   the whole-number renewable share (:mod:`bolster.data_sources.electricity_renewables`); and the harmless
   openpyxl header/footer warning (:mod:`bolster.data_sources.dva`).

.. contents:: Available Sources
   :local:
   :depth: 1

----

NISRA
-----

The `NI Statistics and Research Agency <https://www.nisra.gov.uk/>`_ publishes
a wide range of official statistics for Northern Ireland.  All NISRA modules
live under :mod:`bolster.data_sources.nisra`.

Births
~~~~~~

Monthly birth registrations from 2006 to present, broken down by sex and by
registration vs. occurrence date.

.. note::

   ``get_latest_births()`` returns a single DataFrame of registrations by
   default (``event_type="registration"``). Pass ``event_type="occurrence"`` for
   births by date of birth, or ``event_type="both"`` for a ``dict`` of the two
   DataFrames (keys ``"registration"`` and ``"occurrence"``);
   ``get_latest_births_frame()`` stacks both into one DataFrame. ``sex``
   includes ``"Persons"``, the total of the other two, so filter it out before
   summing.

.. code-block:: python

    from bolster.data_sources.nisra import births

    df = births.get_latest_births(event_type="registration")

.. code-block:: console

    $ bolster nisra births

Deaths
~~~~~~

Weekly death registrations with demographics, geography (Local Government
Districts), and place-of-death breakdowns.

.. code-block:: python

    from bolster.data_sources.nisra import deaths

    df = deaths.get_latest_deaths(dimension="demographics")

.. code-block:: console

    $ bolster nisra deaths

Marriages
~~~~~~~~~

Monthly marriage registrations.

.. code-block:: python

    from bolster.data_sources.nisra import marriages

    df = marriages.get_latest_marriages()

.. code-block:: console

    $ bolster nisra marriages

Stillbirths
~~~~~~~~~~~

Monthly stillbirth registrations.

.. code-block:: python

    from bolster.data_sources.nisra import stillbirths

    df = stillbirths.get_latest_stillbirths()

.. code-block:: console

    $ bolster nisra stillbirths

Racial Equality Indicators
~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual indicators for the Racial Equality Strategy 2015-2025, from the NISRA PxStat
``*REI`` cubes: attitudes to minority ethnic communities, belonging, school outcomes by
ethnic group, public appointments and police-recorded racist incidents and crimes.
Every indicator comes back in one tidy long format. Survey percentages and recorded
crime counts measure different things and should not be combined into one series.
Hate-motivated crime in general is held in the separate ``HATE*`` PxStat cubes.

.. code-block:: python

    from bolster.data_sources.nisra import racial_equality_indicators as rei

    df = rei.get_latest_racial_equality_indicators("prejudice")

.. code-block:: console

    $ bolster nisra racial-equality --list
    $ bolster nisra racial-equality --indicator prejudice --year 2025

Gender-Based Violence Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Fourteen NISRA PxStat cubes behind the Executive Office gender-based violence dashboard,
grouped into five themes that each return one tidy long format: police recorded victims
(``PRCVCTM``, ``PRCHOM``), police recorded domestic abuse (``DOMACVG``, ``DOMACVAC``,
``DAHVAG``, ``DAHVGR``), survey experiences of gender-based violence (``EXPGBVAG``,
``EXPVLADEQ``, ``EXPVLYTHEQ``), the 2018/19 Safe Community Survey domestic abuse module
(``EXPDA``, ``DARPV``, ``LDARPG``) and court case processing times (``CPTALCRM``,
``CPTDAC``). The cubes cover Northern Ireland only (no area breakdown) and use different
time bases: financial years for recorded and court figures, calendar years for the Life
and Times surveys, one survey year for the Safe Community Survey. Recorded counts and
survey percentages measure different things and should not be combined into one series.
Suppressed or unpublished cells are ``NaN``.

.. code-block:: python

    from bolster.data_sources.nisra import gender_based_violence as gbv

    df = gbv.get_domestic_abuse_recorded("crimes_all_ages")
    gbv.validate_data(df)

.. code-block:: console

    $ bolster nisra gender-based-violence --list
    $ bolster nisra gender-based-violence --theme case_processing_times --year 2025

PxStat Matrix Discovery
~~~~~~~~~~~~~~~~~~~~~~~

Find a matrix code in the NISRA PxStat catalogue (about 1,300 matrices) and inspect it
before reading it with :func:`~bolster.data_sources.nisra.pxstat.read_dataset`.
:func:`~bolster.data_sources.nisra.pxstat.search_matrices` matches a regex against
matrix labels and codes and tags each match with its geography suffix (``LGD``, ``DEA``,
``SOA``, ``HSCT``, ``NI`` or ``other``); the catalogue is cached for 24 hours.
:func:`~bolster.data_sources.nisra.pxstat.describe` returns the dimensions with their
category codes and labels, the period range, row count and last-updated date from the
metadata endpoint, without downloading the table. Category labels change letter case
between re-publications, so key analyses on the code columns.

``search_matrices(..., details=True)`` adds the catalogue's own fields (no extra requests):
``last_updated``, ``first_period``, ``last_period``, ``dimensions`` (dimension names) and
``stale`` (catalogue update more than ``STALE_AFTER_YEARS`` = 2 years ago; it is not a
"discontinued" claim, so read ``last_period`` for where the data ends).
``search_dimensions=True`` also matches the dimension names, and ``fuzzy=True`` ranks near
matches (with a ``score`` column) when nothing matches. The catalogue has no subject or
keyword field, so a small curated map (``SYNONYMS`` in ``nisra/pxstat_synonyms.py``) turns
everyday words into terms that occur in labels and dimension names: ``energy`` falls back to
``electricity``, ``renewable``, ``gas``..., ``dwelling`` to ``house``, ``housing``, ``tenure``....
It is a fallback only: a search that already finds rows is unchanged; when it finds none
and the word is in the map, the rows come back with a trailing ``matched_via`` column such
as ``synonym:electricity``. ``synonyms=False`` turns it off. The order is direct search,
then synonyms, then ``fuzzy``. To extend the map, add the word and its terms to ``SYNONYMS``
and a row to ``tests/test_nisra_pxstat_synonyms.py``; the ``network`` test there checks that
every term matches the live catalogue.

.. code-block:: python

    from bolster.data_sources.nisra import pxstat

    pxstat.search_matrices("business inquiry", geography="LGD")
    pxstat.search_matrices("dwelings", details=True, fuzzy=True)
    info = pxstat.describe("WDTHS")
    info.rows, info.period_first, info.period_last, info.dimensions

.. code-block:: console

    $ bolster nisra pxstat-search "business inquiry" --geography LGD
    $ bolster nisra pxstat-search "dwelings" --fuzzy
    $ bolster nisra pxstat-describe WDTHS

Respect Index
~~~~~~~~~~~~~

The share of adults who feel respected, from the Northern Ireland Life and Times survey
and published annually by The Executive Office (2016 to the latest release). A person
counts as respected only if they answered "Never" to all nine Everyday Discrimination
Scale questions, so the index is a stringent measure. Each year is broken down by sex,
age, religion and disability. Samples are about 1,150 to 1,350 adults a year, and the
survey moved from in-person to web and telephone interviewing in 2020, so comparisons
spanning 2020 mix modes. The workbook is found by scraping the hub page; PxStat's
``RESPECTNI`` and ``RESPECTEQ`` cubes hold the same figures for 2016 to 2023 and are
used only to cross-check it.

.. code-block:: python

    from bolster.data_sources.nisra import respect_index

    df = respect_index.get_latest_respect_index()
    everyone = df[df["group_type"] == "all"]
    questions = respect_index.get_question_responses()

.. code-block:: console

    $ bolster nisra respect-index --group-type all
    $ bolster nisra respect-index --group-type age --year 2025
    $ bolster nisra respect-index --table questions

Population
~~~~~~~~~~

Annual mid-year population estimates by age, sex, and Local Government District.

.. code-block:: python

    from bolster.data_sources.nisra import population

    df = population.get_latest_population(area="Northern Ireland")
    districts = population.get_latest_population(area="Local Government Districts")

``area`` accepts the groupings the published file contains: ``"Northern Ireland"`` (1971
onwards), ``"Local Government Districts"`` (2001 onwards) and ``"all"``. The file holds no Health
and Social Care Trust or constituency estimates, and any other value raises
``NISRAValidationError`` naming the groupings it does contain.

.. code-block:: console

    $ bolster nisra population
    $ bolster nisra population --area "Local Government Districts"

Population Projections
~~~~~~~~~~~~~~~~~~~~~~

NI-level and LGD sub-area population projections (2024-based, 2024–2072).

.. code-block:: python

    from bolster.data_sources.nisra import population_projections

    df = population_projections.get_latest_population_projections()

.. code-block:: console

    $ bolster nisra population-projections

Baby Names
~~~~~~~~~~

Annual baby name registrations (1997–present) by sex and rank.

.. code-block:: python

    from bolster.data_sources.nisra import baby_names

    df = baby_names.get_latest_baby_names(sex="female")

.. code-block:: console

    $ bolster nisra baby-names

Migration
~~~~~~~~~

Official and derived migration estimates — demographic components of population
change including natural change, net migration, and cross-border flows.

.. code-block:: python

    from bolster.data_sources.nisra import migration

    df = migration.get_latest_migration()

.. code-block:: console

    $ bolster nisra migration

Labour Market
~~~~~~~~~~~~~

Labour Force Survey statistics for Northern Ireland, drawn from two separate
NISRA publications:

* The **quarterly LFS Tables** workbook supplies employment by age and sex
  (Table 2.15) and economic inactivity by sex (Table 2.21). An annual LGD
  tables publication carries the same measures for all 11 Local Government
  Districts.
* The **monthly Labour Market Report** supplies the rolling three-month
  headline structure — population 16+, economically active, in employment,
  unemployed, economically inactive — and is typically two to three months
  more current than the quarterly tables.

Both publication URLs are discovered by scraping the NISRA publication index,
so no release date needs to be hardcoded.

.. code-block:: python

    from bolster.data_sources.nisra import labour_market

    # Rolling 3-month headline structure (monthly LMR — most current)
    overview = labour_market.get_latest_labour_market_overview()

    # Quarterly LFS tables
    employment = labour_market.get_latest_employment()
    inactivity = labour_market.get_latest_economic_inactivity()

    # A specific quarter
    tables = labour_market.get_quarterly_data(2025, "Jul-Sep")

    # Annual employment by Local Government District
    by_lgd = labour_market.get_latest_employment_by_lgd()

.. code-block:: console

    $ bolster nisra labour-market
    $ bolster nisra labour-market --dimension overview
    $ bolster nisra labour-market --dimension employment
    $ bolster nisra labour-market --dimension lgd --format json

Young People NEET
~~~~~~~~~~~~~~~~~

Quarterly estimates of 16-24 year olds not in education, employment or training
(NEET), from the Labour Force Survey.  Counts and rates by sex back to Jan-Mar
2013, with confidence intervals, plus latest-quarter labour market status, NEET
composition, and a UK comparison.

.. code-block:: python

    from bolster.data_sources.nisra import neet

    df = neet.get_quarterly_series()
    gap = neet.get_gender_gap()

.. code-block:: console

    $ bolster nisra neet --table quarterly
    $ bolster nisra neet --table gender-gap --year 2026

Working and Workless Households
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Household-level economic activity from the LFS.  A household is *work rich* if
every working-age adult is in work, *mixed* if some are, and *workless* if none
are.  Combines the ONS Table C regional series (1996–present) with NISRA's
quarterly LFS Households workbook for NI-only breakdowns.

.. code-block:: python

    from bolster.data_sources.nisra import workless_households

    ni = workless_households.get_northern_ireland_series()
    status = workless_households.get_economic_status_summary()

.. code-block:: console

    $ bolster nisra workless-households
    $ bolster nisra workless-households --table status

Claimant Count
~~~~~~~~~~~~~~

Monthly UC+JSA claimant count statistics from DfC/ONS.  NI headline back to
April 1997, with LGD and SOA breakdowns.

.. code-block:: python

    from bolster.data_sources.nisra import claimant_count

    df = claimant_count.get_latest_claimant_count("headline")

.. code-block:: console

    $ bolster nisra claimant-count

Annual Survey of Hours and Earnings (ASHE)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Employee earnings statistics for Northern Ireland, covering median and mean weekly,
hourly and annual earnings, real earnings growth, occupation/industry breakdowns, and
gender pay distribution.

NISRA publishes each release as several files, and the module finds each by scraping
the publication pages, never by building a URL from the year:

- the headline timeseries (1997 to the release year);
- the headline results workbook (2021 onwards): mean, median, percentiles and
  coefficients of variation by sex and work pattern (``get_ashe_headline_results``);
- the ODS tables archive (2022 onwards): earnings by Local Government District for every
  sex and work pattern (``get_ashe_lgd_earnings``) and by public/private sector
  (``get_ashe_sector_earnings``);
- the figure workbook (``ASHE-<year>-linked.xlsx``, the chart data behind the bulletin),
  which every other accessor reads.

NISRA did not publish the figure workbook for 2026. Its accessors raise
``NISRADataNotFoundError`` naming the year; pass ``year=2025`` for the last release that
has one. No accessor returns a different year's data from the one asked for. The newest
year is provisional and is revised the following October, so a year's figures differ
between releases.

.. code-block:: python

    from bolster.data_sources.nisra import ashe

    df = ashe.get_latest_ashe_timeseries("weekly")
    headline = ashe.get_ashe_headline_results(year=2026, measure="weekly_pay_gross")
    lgds = ashe.get_ashe_lgd_earnings(year=2026, basis="workplace")
    sectors = ashe.get_ashe_sector_earnings(year=2026)
    gpg = ashe.get_gender_pay_gap(year=2025)  # figure workbook: no 2026 file

.. code-block:: console

    $ bolster nisra ashe
    $ bolster nisra ashe --dimension headline
    $ bolster nisra ashe --dimension lgd --basis residence
    $ bolster nisra ashe --dimension geography --release-year 2025

NI Civil Service Pay Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual pay statistics for the Northern Ireland Civil Service at 31 March:
median and quartile pay by analogous grade, the ten-year median pay trend,
gender and community background pay gaps by grade, and NI pay against England,
Scotland and Wales. NISRA publishes this as an interactive report rather than a
spreadsheet, but every figure embeds its data as a real ``.xlsx`` file, which
the module reads (via ``bolster.utils.embedded_downloads``); the report URL changes each
year and is discovered from the publication page.

.. code-block:: python

    from bolster.data_sources.nisra import nics_pay

    by_grade = nics_pay.get_pay_by_grade()
    trend = nics_pay.get_pay_trend()
    gaps = nics_pay.get_gender_pay_gap_by_grade()

.. code-block:: console

    $ bolster nisra nics-pay
    $ bolster nisra nics-pay --dataset gender-gap

Quarterly Employment Survey
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Employee jobs by sector from Q1 1998 to present, seasonally adjusted and
unadjusted.

.. code-block:: python

    from bolster.data_sources.nisra import quarterly_employment_survey

    df = quarterly_employment_survey.get_latest_qes()

.. code-block:: console

    $ bolster nisra quarterly-employment-survey

Composite Economic Index (NICEI)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The headline experimental quarterly economic indicator for Northern Ireland.

.. code-block:: python

    from bolster.data_sources.nisra import composite_index

    df = composite_index.get_latest_nicei()

.. code-block:: console

    $ bolster nisra composite-index

Index of Production / Services
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Quarterly Index of Production (IOP) and Index of Services (IOS) for NI.

.. code-block:: python

    from bolster.data_sources.nisra import index_of_production, index_of_services

    df_prod = index_of_production.get_latest_iop()
    df_serv = index_of_services.get_latest_ios()

.. code-block:: console

    $ bolster nisra index-of-production
    $ bolster nisra index-of-services

Construction Output
~~~~~~~~~~~~~~~~~~~

Quarterly construction output statistics — all work, new work, and repair &
maintenance.

.. code-block:: python

    from bolster.data_sources.nisra import construction_output

    df = construction_output.get_latest_construction_output()

.. code-block:: console

    $ bolster nisra construction-output

Business Register (IDBR)
~~~~~~~~~~~~~~~~~~~~~~~~

NI Business Register (IDBR) — annual VAT/PAYE business counts by industry,
legal status, and Local Government District.

.. code-block:: python

    from bolster.data_sources.nisra import business_register

    df = business_register.get_latest_data()

.. code-block:: console

    $ bolster nisra business-register

Annual Business Inquiry (ABI)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

NI Annual Business Inquiry — a sample survey giving turnover, purchases and approximate GVA by
industry section and by two-digit SIC division, each with a 95% confidence interval and
coefficient of variation. Suppressed estimates are ``NaN``. Join on the code columns
(``sector_code``, ``sic2_code``), not the labels. This is a different statistic from the
Business Register above, which counts registered businesses.

.. code-block:: python

    from bolster.data_sources.nisra import annual_business_inquiry

    df = annual_business_inquiry.get_latest_data()  # latest year, all measures, by section
    gva = annual_business_inquiry.get_by_sic2(measure="gva")  # every year, by SIC division

.. code-block:: console

    $ bolster nisra annual-business-inquiry --level sic2 --measure gva

Local Government District Boundaries
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Shared lookup of the 11 NI local government districts (code, canonical name, short
name) and their boundaries as GeoJSON from the ONS Open Geography
``Local_Authority_Districts_December_2024_Boundaries_UK_BUC`` service.

.. code-block:: python

    from bolster.utils.geography import get_lgd_boundaries, lgd_code, lgd_name

    lgd_code("Newry, Mourne & Down")  # 'N09000010'
    lgd_name("N09000003")  # 'Belfast'
    geojson = get_lgd_boundaries()  # FeatureCollection, properties: code, name

.. code-block:: console

    $ bolster nisra lgd-boundaries --output lgd.geojson

Planning Statistics
~~~~~~~~~~~~~~~~~~~

NI Planning Activity Statistics — quarterly applications, approvals, and
refusals by council.

.. code-block:: python

    from bolster.data_sources.nisra import planning_statistics

    df = planning_statistics.get_latest_planning_statistics()

.. code-block:: console

    $ bolster nisra planning-statistics

Deprivation (NIMDM 2017)
~~~~~~~~~~~~~~~~~~~~~~~~

NI Multiple Deprivation Measure 2017 — SOA-level overall and domain deprivation
ranks for 890 Super Output Areas.

.. code-block:: python

    from bolster.data_sources.nisra import deprivation

    df = deprivation.get_latest_data()
    # Columns: soa_code, soa_name, mdm_rank, income_rank, employment_rank, ...

.. code-block:: console

    $ bolster nisra deprivation

``deprivation.summarise_by_lgd()`` returns one row per Local Government
District: SOA count, number and share of SOAs in the most-deprived 10% and 20%,
mean and median MDM rank and mean domain ranks. The health and employment
domains are built partly from benefit and health data, so they are coupled with
benefit uptake; treat deprivation as a correlate of need, not an independent
explanation. NIMDM is the 2017 edition.

.. code-block:: console

    $ bolster nisra deprivation-lgd

Housing Stock
~~~~~~~~~~~~~

NI Housing Stock Statistics (DoF/LPS) — annual counts of residential properties
by type (detached, semi-detached, terraced, flat) and Local Government District.

.. code-block:: python

    from bolster.data_sources.nisra import housing_stock

    df = housing_stock.get_latest_data()

.. code-block:: console

    $ bolster nisra housing-stock

Property Sales and Prices (sub-regional)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Land and Property Services verified residential sales (quarterly, by Local
Government District and urban/rural, from 2005Q1) and annual descriptive
sale-price statistics (count, minimum, lower quartile, median, mean, upper
quartile, maximum, in GBP; by district and accommodation type, by electoral
ward, and by district and sale type; 2005 onward). Prices are withheld (NaN)
where fewer than 30 sales qualify, and are unstandardised: use the House Price
Index for price change.

.. code-block:: python

    from bolster.data_sources.nisra import property_sales

    sales = property_sales.get_verified_sales_by_lgd()
    prices = property_sales.get_price_statistics_by_accommodation_type(year=2024)

.. code-block:: console

    $ bolster nisra property-sales
    $ bolster nisra property-sales --dataset prices-ward --year 2024

New Dwellings
~~~~~~~~~~~~~

New dwelling starts and completions (Land & Property Services via OpenDataNI,
from NI Building Control records), quarterly from 2005Q1: by Local Government
District from 2015Q2 (all development, private/speculative, social housing), by
the 26 pre-2015 district councils to 2015Q1, and Northern Ireland totals by
development type and property type. CSV resources are located through the CKAN
API by name. The latest quarter lags (2025Q3 at the last check); the Housing
Bulletin carries newer social-housing figures on a different basis.

.. code-block:: python

    from bolster.data_sources.nisra import new_dwellings

    completions = new_dwellings.get_completions_by_lgd()
    social_starts = new_dwellings.get_starts_by_lgd(development_type="social")

.. code-block:: console

    $ bolster nisra new-dwellings
    $ bolster nisra new-dwellings --measure starts --by development-type

Property Vacancy
~~~~~~~~~~~~~~~~

Quarterly property vacancy rates by Local Government District and sector
(domestic, non-domestic, all) from Land & Property Services: PxStat
``PRPTYVRLGD`` (2023Q1 to 2025Q2) and OpenDataNI (2021Q1 onward). The combined
loader uses PxStat for the quarters it holds and OpenDataNI for the rest, with a
``source`` column on every row. The rate is vacant properties as a percentage of
all properties on the LPS valuation list, as published.

.. code-block:: python

    from bolster.data_sources.nisra import property_vacancy

    vacancy = property_vacancy.get_vacancy_rates()

.. code-block:: console

    $ bolster nisra property-vacancy --period 2026Q3

District Housing Indicators
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Programme for Government housing indicators by district (PxStat ``INDHOUSCTLGD``,
``INDHOUSTRSLGD``, ``INDSUITHOUSLGD``): the share of households spending 30% or
more of income on housing (Family Resources Survey, three-year pooled windows,
whole per cent, no interval; small-sample cells NaN); the number of waiting-list
applicants in housing stress (30+ Common Selection Scheme points; an
administrative count, not a survey); and the share satisfied with their home
(Continuous Household Survey, with 95% confidence intervals). Northern Ireland
rows come from the equality-group cubes. Survey figures are estimates, not counts.

.. code-block:: python

    from bolster.data_sources.nisra import housing_indicators

    stress = housing_indicators.get_housing_stress(period="2025/26")
    suitable = housing_indicators.get_suitable_housing()

.. code-block:: console

    $ bolster nisra housing-indicators --dataset suitable --period 2025/26

Household Income (GDHI)
~~~~~~~~~~~~~~~~~~~~~~~

Gross disposable household income per head (``GDHIPH``, ONS regional accounts),
1997 to 2022, for the UK and its four nations only (no sub-regions), in current
prices on a residence basis.

.. code-block:: python

    from bolster.data_sources.nisra import household_income

    gdhi = household_income.get_gdhi_per_head(year=2022)

.. code-block:: console

    $ bolster nisra household-income --year 2022

Mortgage Cases by District
~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual High Court mortgage cases received and disposed, and final orders by
type, by Local Government District, 2012 onward (``MORTCASELGD``,
``MORTDISORDLGD``). District counts cover only cases with a usable postcode
(about 94 to 98 per cent of the Northern Ireland row); small counts are
suppressed (NA). The quarterly Northern Ireland series is in the justice mortgages module.

.. code-block:: python

    from bolster.data_sources.nisra import mortgage_cases

    cases = mortgage_cases.get_mortgage_cases_by_lgd(year=2025)
    orders = mortgage_cases.get_mortgage_final_orders_by_lgd(year=2025)

.. code-block:: console

    $ bolster nisra mortgage-cases --dataset orders --year 2025

Census Tenure
~~~~~~~~~~~~~

Households by tenure from the Census: by Local Government District for 2011 and
2021 (PxStat ``TS031``, eight categories including "Rented from: Private landlord
or letting agency") and for Northern Ireland from 1981 to 2021 (``TS001``, five
categories). These are counts of households, the only official sub-regional
measure of the size of the private rented sector found; for rents see
`Private Rents (PIPR)`_. The two cubes use different category boundaries.

.. code-block:: python

    from bolster.data_sources.nisra import census_tenure

    tenure = census_tenure.get_household_tenure_by_lgd(year=2021)
    history = census_tenure.get_household_tenure_history()

.. code-block:: console

    $ bolster nisra census-tenure --year 2021

Housing Bulletin
~~~~~~~~~~~~~~~~

NI Housing Bulletin (DfC) — quarterly housing statistics compiled from NIHE,
LPS and NHBC administrative sources. Fifteen tables: social housing starts and
completions by tenure, dwelling stock by tenure and district, the social
housing waiting list and allocations (in households, and from the Jul-Sep 2026
edition in individuals), new dwelling sales and average prices, the Affordable
Warmth Scheme, and the quarterly homelessness tables (households presenting and
accepted as homeless, by reason and by household type).

The homelessness tables are Northern Ireland-wide and quarterly, by financial
year, with a ``status`` column read from ``(P)``/``(R)`` period markers. The
six-monthly, district-level presentations and acceptances are in
:mod:`bolster.data_sources.nisra.homelessness`; for a shared period the
Northern Ireland totals of the two publications are the same measure. Each new
table is located by its title and a bulletin that lacks one raises
:class:`~bolster.data_sources.nisra._base.NISRADataNotFoundError` naming the
edition.

.. code-block:: python

    from bolster.data_sources.nisra import housing_bulletin

    # Table 1.3 is no longer in the latest bulletin; allow_fallback=True serves the pinned Jan-Mar 2026 edition
    stock = housing_bulletin.get_dwelling_stock_by_tenure(allow_fallback=True)
    starts = housing_bulletin.get_social_housing_starts()
    sales = housing_bulletin.get_new_dwelling_sales()

    # Or fetch any table by name
    housing_bulletin.list_tables()
    df = housing_bulletin.get_latest_data('waiting-list')

    # Homelessness tables (Jul-Sep 2026 bulletin onwards)
    reasons = housing_bulletin.get_presentations_by_reason()
    types = housing_bulletin.get_acceptances_by_household_type()
    individuals = housing_bulletin.get_waiting_list_individuals()

.. code-block:: console

    $ bolster nisra housing-bulletin --list-tables
    $ bolster nisra housing-bulletin --table starts
    $ bolster nisra housing-bulletin --table sales --summary
    $ bolster nisra housing-bulletin --table presentations-reason

Housing Statistics (annual)
~~~~~~~~~~~~~~~~~~~~~~~~~~~

NI Housing Statistics (DfC), annual publication. Table 1.2a is the estimated
stock of dwellings by tenure and Local Government District for a single
reference year (2025 in the 2025-26 edition), with the same six value columns
as the quarterly bulletin's former Table 1.3 plus ``reference_year``. Counts
are dwellings rounded to the nearest hundred; the occupied stock and the tenure
split are estimated from Census 2021, so treat them as estimates. The file URL
changes every year, so it is discovered from the publication page and the table
is found by title. A ``year`` that no edition published raises
:class:`~bolster.data_sources.nisra._base.NISRADataNotFoundError`; there is no
fallback to another year. Not in PxStat. It is a one-year snapshot, so do not
join it to the series in :mod:`bolster.data_sources.nisra.housing_bulletin`
as if it were a time series, and it counts dwellings, not households.

.. code-block:: python

    from bolster.data_sources.nisra import housing_statistics

    stock = housing_statistics.get_dwelling_stock_by_tenure()          # newest edition
    stock_2025 = housing_statistics.get_dwelling_stock_by_tenure(year=2025)

.. code-block:: console

    $ bolster nisra housing-statistics --year 2025

Homelessness
~~~~~~~~~~~~

NI Homelessness Bulletin (DfC/NIHE) — biannual homeless presentations and
acceptances by Local Government District, sourced from Northern Ireland
Housing Executive casework records. Each six-month period (Apr–Sep, Oct–Mar)
is published roughly three months after it ends, covering 2018/19 to present.

Counts are households, for the 11 LGDs plus a ``'Northern Ireland'`` total.
Presentation rows also carry ``rate_per_1000`` (households presenting per 1,000
population, as published by DfC). The acceptances sheet publishes counts only, so
acceptances rows have no rate column. This data is not available via the NISRA
PxStat API — DfC publish it directly as Excel workbooks.

From the Apr–Sep 2026 bulletin DfC publishes only an *individuals* tables
workbook. The households functions above are therefore served from the newest
publication that still has a households workbook (found by walking the hub's
publication pages newest first), currently Oct–Mar 2025/26. The release served
is in ``df.attrs["release"]``, and a
:class:`~bolster.utils.fallback.FallbackWarning` is emitted while it is not the
hub's newest publication; no column is added. The individuals tables are read
by title with ``get_individuals_table`` (or the named ``get_individuals_*`` and
``get_temporary_accommodation_*`` functions): reasons for presenting and
acceptance, presentations by district with a per-1,000 rate, temporary
accommodation placements by type and district, and a length-of-stay snapshot.
Counts there are individuals (placements for temporary accommodation), suppressed
cells are ``<NA>`` never zero, and the two acceptances tables carry unit labels
that disagree with their numbers (see the function docstring). They cover
Apr–Sep 2026/27 only so far; join to other sources by district with
:mod:`bolster.utils.geography`, and do not add individuals to the households
counts of :mod:`bolster.data_sources.nisra.housing_bulletin`.

.. code-block:: python

    from bolster.data_sources.nisra import homelessness

    presentations = homelessness.get_latest_data(section="presentations")
    acceptances = homelessness.get_latest_data(section="acceptances")

    # Both sections stacked, with a 'section' discriminator column
    combined = homelessness.get_latest_data(section="all")

    latest = presentations[presentations["lgd"] == "Belfast"]
    presentations.attrs["release"]["title"]  # the bulletin the households tables came from

    # Individuals tables (Apr-Sep 2026 bulletin onwards)
    by_district = homelessness.get_individuals_presentations_by_district()
    stay = homelessness.get_temporary_accommodation_by_length_of_stay()

.. code-block:: console

    $ bolster nisra homelessness
    $ bolster nisra homelessness --section acceptances
    $ bolster nisra homelessness --section all --format json --save homelessness.json
    $ bolster nisra homelessness --section individuals:presentations_by_district

Drug-Related Deaths
~~~~~~~~~~~~~~~~~~~

Annual drug-related and drug misuse deaths by year, age, gender, and substance.

.. code-block:: python

    from bolster.data_sources.nisra import drug_related_deaths

    df = drug_related_deaths.get_latest_drug_related_deaths()

.. code-block:: console

    $ bolster nisra drug-related-deaths

Census 2021: UK Armed Forces Veterans
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A one-off Census 2021 topic report estimating NI's veteran population, produced
by linking the Ministry of Defence's Service Leavers Database against Census
records. Published as 138 separate cross-tabulation tables (age, sex, health,
housing, employment and more) at NI, LGD and/or HSCT level — use
``list_tables()`` to browse the catalogue and ``get_table()`` to read any one
of them, mirroring the PxStat matrix-code pattern.

This is a static snapshot: the underlying data will never change, so downloads
are cached indefinitely.

.. code-block:: python

    from bolster.data_sources.nisra import armed_forces_veterans

    tables = armed_forces_veterans.list_tables()
    df = armed_forces_veterans.get_population()  # AFV001, all geography levels

.. code-block:: console

    $ bolster nisra armed-forces-veterans
    $ bolster nisra armed-forces-veterans --list-tables
    $ bolster nisra armed-forces-veterans --table AFV009 --geography LGD

School Enrolments
~~~~~~~~~~~~~~~~~

Annual school census statistics from the Department of Education: pupils at
grant-aided primary, post-primary and special schools by sex, year group, free
school meal entitlement and special educational needs, by Local Government
District, Assembly Area, District Electoral Area or Health and Social Care
Trust (school location, not pupil residence); a Northern Ireland equality-group
profile (age, sex, religion, ethnic group); and the provisional headline for the
newest school year from the bulletin. The PxStat series has no 2023/24 geography
period and a missing year raises rather than falling back. The bulletin figures
come back as a separate, labelled frame and are never joined onto the PxStat series.

.. code-block:: python

    from bolster.data_sources.nisra import school_enrolments

    primary = school_enrolments.get_enrolments("primary", "lgd", academic_year="2024/25")
    profile = school_enrolments.get_equality_profile("percent")
    latest = school_enrolments.get_provisional_headlines()

.. code-block:: console

    $ bolster nisra school-enrolments --sector post_primary --geography assembly_area
    $ bolster nisra school-enrolments --dataset equality --measure percent
    $ bolster nisra school-enrolments --dataset provisional

School-Level Enrolments
~~~~~~~~~~~~~~~~~~~~~~~

Primary schools one row per school, keyed on the seven-digit Department of Education reference, from the DE
"School enrolments - school level data" publications (2009/10 onward): pupils by year group, free school meal
entitlement, special educational needs, unfilled places (2010/11 to 2015/16) and available places (2016/17
onward), and a long-format per-school history. Only the primary sector is read; the other sectors and the
legacy ``.XLS`` files are not. Withheld figures (``*``, ``#``, ``!``, ``N/A``, ``-``) are ``NaN``, never zero;
the school total is never suppressed. The Available places workbook's actual enrolment covers reception to year 7
only and is not the school total. ``lgd`` is the district of the school's location (2014 boundaries, from
2014/15), not of the pupils' residence as in :mod:`bolster.data_sources.nisra.school_enrolments`. Workbook links
are scraped from each edition page; a year the publisher does not issue raises and lists the years it does.

.. code-block:: python

    from bolster.data_sources.nisra import school_level_enrolments as sl

    df = sl.get_enrolments("2023/24")
    places = sl.get_available_places("2023/24")
    history = sl.get_enrolment_history([3016447, 3013325], years=None)

.. code-block:: console

    $ bolster nisra school-level-enrolments --year 2023/24
    $ bolster nisra school-level-enrolments --dataset history --school-ref 3016447
    $ bolster nisra school-level-enrolments --dataset available-places --year 2023/24

Teacher Workforce
~~~~~~~~~~~~~~~~~

Teachers in grant-aided schools — headcount by age, sex and working pattern,
full-time equivalents by school type, and pupil:teacher ratios, all broken
down by Local Government District.

.. code-block:: python

    from bolster.data_sources.nisra import teacher_workforce

    df = teacher_workforce.get_headcount()

.. code-block:: console

    $ bolster nisra teacher-workforce
    $ bolster nisra teacher-workforce --dimension ptr
    $ bolster nisra teacher-workforce --summary

Teacher Vacancies, Sickness Absence and Substitution
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual Department of Education statistics on filled and unfilled teacher
vacancies (by school type and grade), days lost to sickness per teacher
(by school type, over time and by spell length), and substitute cover costs
in grant-aided schools. Published as an interactive report whose figures and
tables each embed a real ``.xlsx`` file; the module reads those via
``bolster.utils.embedded_downloads``. The report URL changes every year and is discovered
from the school-year publication page. The full set of 13 statistical tables
(substitution costs by management and school type, cover rates, and so on) is
available as published from ``get_tables()``.

.. code-block:: python

    from bolster.data_sources.nisra import teacher_vacancies_absence as tva

    vacancies = tva.get_vacancies_by_school_type()
    absence = tva.get_sickness_absence_trend()
    costs = tva.get_substitution_costs()

.. code-block:: console

    $ bolster nisra teacher-vacancies-absence
    $ bolster nisra teacher-vacancies-absence --dataset sickness-trend

Wellbeing
~~~~~~~~~

Individual wellbeing statistics from the NI Wellbeing Dashboard — life
satisfaction, happiness, anxiety, and loneliness.

.. code-block:: python

    from bolster.data_sources.nisra import wellbeing

    df = wellbeing.get_latest_personal_wellbeing()

.. code-block:: console

    $ bolster nisra wellbeing

Public Confidence in Official Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Public Awareness of and Trust in Official Statistics (PCOS) — awareness and
trust indicators back to 2009.

.. code-block:: python

    from bolster.data_sources.nisra import public_confidence

    df = public_confidence.get_latest_data()

.. code-block:: console

    $ bolster nisra public-confidence

Public Expenditure
~~~~~~~~~~~~~~~~~~

NI Executive spending by department, spending area and expenditure category, in
financial years (April to March) and pounds sterling (thousands, cash terms).
The final-outturn series comes from PxStat (``PUBEXP``); the newest year, published
as provisional outturn on the NI Executive spending dashboard before PxStat holds
it, is added only with ``include_provisional=True`` and is flagged ``provisional``.
The table excludes ringfenced resource DEL and some AME items, so it is not total
managed expenditure.

.. code-block:: python

    from bolster.data_sources.nisra import public_expenditure

    final = public_expenditure.get_latest_data()
    with_2025_26 = public_expenditure.get_latest_data(include_provisional=True)
    totals = public_expenditure.get_department_totals(include_provisional=True)

.. code-block:: console

    $ bolster nisra public-expenditure --view departments --include-provisional

Economic Trade Statistics (NIETS)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual estimates of sales by, and purchases of, Northern Ireland businesses by trade
partner (Northern Ireland, Great Britain, Ireland, the rest of the EU, the rest of the
world, and the external and export/import totals), from 2011, in pounds sterling
(millions) with 95% confidence intervals and coefficients of variation. Published as the
Broad Economy Sales and Exports Statistics (BESES) before December 2022. Five PxStat
matrices (``NIETS01`` to ``NIETS05``) give cuts by country, industry section, SIC 2007
division, business size band and Local Government District. Cells are keyed by code columns
(join on those, not the labels, whose letter case differs between matrices), suppressed
cells are ``NaN`` and never imputed, and a year that is not published raises an error
instead of serving another year. The 11 districts do not add up to the NI total.

.. code-block:: python

    from bolster.data_sources.nisra import economic_trade_statistics as niets

    by_industry = niets.get_by_industry(year="latest", flow="sales", destination="ALL")
    by_district = niets.get_by_lgd(flow="sales", destination="EXPORT")

.. code-block:: console

    $ bolster nisra economic-trade-statistics --table lgd --flow sales --destination ALL

Research and Development
~~~~~~~~~~~~~~~~~~~~~~~~

Annual expenditure on research and development performed in Northern Ireland, in pounds
sterling (millions) at current prices: GERD (total) split into business (BERD), higher
education (HERD) and government (GovERD) from 2011, business R&D by industry subsection
from 2011, by Local Government District from 2022, and the number of staff doing business
R&D (full-time equivalents and headcount) from 2022. Six PxStat matrices are read.
Suppressed cells are ``NaN`` and never imputed, and a year that is not published raises an
error instead of serving another year. The Programme for Government indicator matrix
(``INDRESDEVNI``) matches the revised GERD series only in its latest year; use
``get_gerd`` for any longer series. Spend, FTE and headcount are different measures and
BERD is enterprise-level, so none of them joins directly to local-unit business counts.

.. code-block:: python

    from bolster.data_sources.nisra import research_development as rd

    gerd = rd.get_gerd()
    by_district = rd.get_berd_by_lgd(year="latest")

.. code-block:: console

    $ bolster nisra research-development --table lgd --year all

Material Footprint
~~~~~~~~~~~~~~~~~~

Northern Ireland's material footprint: a consumption-based measure of the primary raw
materials (domestic and imported) needed to meet the demand of NI residents, annually
from 2001, as a total and as biomass, metal ores, fossil fuels and non-metallic minerals
(million tonnes), plus tonnes per person. It is not comparable with territorial measures
such as greenhouse gas emissions or waste arisings. The report is found through the
GOV.UK release for the latest edition only: if that edition has no data page, an error
is raised and an older edition is not substituted. Each edition re-estimates earlier years.

.. code-block:: python

    from bolster.data_sources.nisra import material_footprint

    data = material_footprint.get_latest_data()  # year, material, measure, value
    totals = material_footprint.get_material_footprint()
    per_capita = material_footprint.get_per_capita()

.. code-block:: console

    $ bolster nisra material-footprint --measure per-capita --year 2023

Suicide Statistics
~~~~~~~~~~~~~~~~~~

Suicides registered in Northern Ireland (NISRA Vital Statistics Unit, Accredited Official Statistics), read from
every table of the annual tables workbook as published: by sex, age band, marital status, Local Government
District, Health and Social Care Trust, parliamentary constituency, urban/rural class, deprivation quintile and
method, with the publisher's crude rates, age-standardised mortality rates and three-year rolling averages, and
the year-of-registration by year-of-occurrence matrix. Not in PxStat. The workbook link is scraped from the
publication page (file names carry a varying suffix), tables are found by title, and a year that was not
published, or a table that is missing or laid out differently, raises an error rather than returning another
year. Withheld or unavailable cells are ``NaN``, never zero.

Figures are by registration year, and the publisher cautions against drawing inferences from one-year changes. The
module docstring reproduces the publisher's guidance on reporting and use (Samaritans media guidelines, WHO/IASP
safe-reporting guidance, support services), its definitions and its notes, including the note on the break in the
series between 2014 and 2015; :func:`~bolster.data_sources.nisra.suicide_statistics.get_publisher_notes` returns
the workbook's own Guidance, Notes and Correction Notice sheets. The CLI prints a pointer to that guidance with
every table.

.. code-block:: python

    from bolster.data_sources.nisra import suicide_statistics

    by_sex = suicide_statistics.get_suicides_by_sex()                  # newest release
    by_lgd = suicide_statistics.get_suicides_by_lgd(year=2024)         # a specific release
    notes = suicide_statistics.get_publisher_notes()                   # the publisher's guidance and notes

.. code-block:: console

    $ bolster nisra suicide-statistics --table by-lgd
    $ bolster nisra suicide-statistics --table notes

Registrar General Quarterly Tables
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Quarterly births, deaths, marriages, and LGD breakdowns.

.. code-block:: python

    from bolster.data_sources.nisra import registrar_general

    data = registrar_general.get_quarterly_vital_statistics()
    # data is a dict with keys: 'births', 'deaths', 'lgd'

.. code-block:: console

    $ bolster nisra registrar-general

School Leavers Survey
~~~~~~~~~~~~~~~~~~~~~

Qualifications achieved and destinations of school leavers, by geography,
free school meal entitlement, and equality group.

.. code-block:: python

    from bolster.data_sources.nisra import school_leavers

    attainment = school_leavers.get_latest_school_leavers("attainment", "lgd")
    equality = school_leavers.get_attainment_by_equality_group()

.. code-block:: console

    $ bolster nisra school-leavers --dimension destination --geography lgd

Highest Qualification and Participation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual Labour Force Survey release: highest qualification level held (No
qualifications through Level 6+) for working-age adults (16-64), the
lifelong learning participation indicator (25-64), and a Level 2+/Level 3+
attainment breakdown by Local Government District, sex, age band,
disability and deprivation quintile.

.. code-block:: python

    from bolster.data_sources.nisra import highest_qualification

    levels = highest_qualification.get_qualification_levels()
    participation = highest_qualification.get_participation()
    by_lgd = highest_qualification.get_qualified_level_2_3("NI")

.. code-block:: console

    $ bolster nisra highest-qualification
    $ bolster nisra highest-qualification --topic participation
    $ bolster nisra highest-qualification --topic level-2-3 --breakdown Deprivation

Census 2021 Health and Disability
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Census 2021 (census day 21 March 2021) long-term health problem or disability and general
health, from the NISRA PxStat cubes ``C21008``, ``C21007``, ``C21010`` and ``C21009``. The
measures are self-reported and cover all ages unless the by-age tables are used. Levels:
``ni``, ``hsct``, ``lgd`` and ``dea`` (no DEA cube exists for the by-age-and-sex tables, and
none of these tables is published at SOA). Joins use the published code columns, so
district ``area_code`` values (``N09...``) match the other NISRA district modules.

.. code-block:: python

    from bolster.data_sources.nisra import census_health

    disability = census_health.get_disability(level="lgd")
    by_age_sex = census_health.get_disability(level="lgd", by_age_sex=True)
    health = census_health.get_general_health(level="dea")
    adults = census_health.share_limited(level="lgd", age_min=16)

.. code-block:: console

    $ bolster nisra census-health --level lgd
    $ bolster nisra census-health --level lgd --by-age-sex

Life Expectancy
~~~~~~~~~~~~~~~

Period life expectancy for rolling three-year windows (for example ``2022-24``) by sex and
geography, from the NISRA PxStat cubes ``LEAA``, ``LELGD``, ``LEHSCT``, ``LEDEA`` (at birth),
``LE65AA``, ``LE65LGD``, ``LE65HSCT``, ``LE65DEA`` (at 65) and ``DFLEDEPQUIN`` (disability-free,
by deprivation quintile). The cubes lag the Department of Health release workbook, which alone
holds the newest window and the most/least deprived inequality gap. The two sources are returned
in separate frames with a ``source`` column and are never merged; adjacent windows overlap by two
years, so they are not independent observations. Asking for a window a cube lacks raises an error.
No confidence intervals are published.

.. code-block:: python

    from bolster.data_sources.nisra import life_expectancy

    history = life_expectancy.get_life_expectancy("birth", "lgd")
    newest = life_expectancy.get_latest_workbook_by_geography("hsct")
    gap = life_expectancy.get_latest_workbook_summary()

.. code-block:: console

    $ bolster nisra life-expectancy --source pxstat --level lgd
    $ bolster nisra life-expectancy --source workbook-summary

Tourism — Occupancy
~~~~~~~~~~~~~~~~~~~

Monthly hotel and guest accommodation occupancy rates.

.. code-block:: python

    from bolster.data_sources.nisra.tourism import occupancy

    df = occupancy.get_latest_hotel_occupancy()

.. code-block:: console

    $ bolster nisra occupancy

Tourism — Visitor Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Quarterly visitor numbers and spend.

.. code-block:: python

    from bolster.data_sources.nisra.tourism import visitor_statistics

    df = visitor_statistics.get_latest_visitor_statistics()

.. code-block:: console

    $ bolster nisra visitors

----

Department of Health NI (health_ni)
-----------------------------------

The `Department of Health <https://www.health-ni.gov.uk/>`_ publishes health
and social care statistics for Northern Ireland.  All health_ni modules live
under :mod:`bolster.data_sources.health_ni`.

Cancer Waiting Times
~~~~~~~~~~~~~~~~~~~~

14-day, 31-day, and 62-day cancer referral-to-treatment waiting times by tumour
type and HSC Trust.  Data from the Department of Health quarterly workbook.

.. code-block:: python

    from bolster.data_sources.health_ni import cancer_waiting_times

    df = cancer_waiting_times.get_latest_62_day_by_tumour()

.. code-block:: console

    $ bolster nisra cancer-waiting-times

Diagnostic Waiting Times
~~~~~~~~~~~~~~~~~~~~~~~~

Diagnostic waiting times by test type and HSC Trust.  Data via PxStat DWT matrix.

.. code-block:: python

    from bolster.data_sources.health_ni import diagnostic_waiting_times

    df = diagnostic_waiting_times.get_latest_diagnostic_waiting_times()

.. code-block:: console

    $ bolster nisra diagnostic-waiting-times

Elective Waiting Times
~~~~~~~~~~~~~~~~~~~~~~

Inpatient/day-case and outpatient referrals waiting by weeks-waited band,
specialty, and HSC Trust.  Covers pre-encompass (legacy PAS) and encompass
(new EPR system from December 2023) data series.

.. code-block:: python

    from bolster.data_sources.health_ni import elective_waiting_times

    df = elective_waiting_times.get_latest_elective_waiting_times()

.. code-block:: console

    $ bolster nisra elective-waiting-times

Inpatient and Day Case Activity
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Hospital bed activity (available/occupied beds, admissions), independent-sector
activity, and operating theatre usage — distinct from Elective Waiting Times
above, which covers patients queued *for* treatment rather than activity once
admitted. Published as separate workbooks per breakdown: a long-run series by
legacy specialty (2016/17–present), an encompass-era series by Treatment
Function Code (2023/24–present), independent-sector activity, and theatre
usage (both 2016/17–present).

.. code-block:: python

    from bolster.data_sources.health_ni import hospital_activity

    beds = hospital_activity.get_bed_activity_by_specialty()
    theatres = hospital_activity.get_theatre_usage()

.. code-block:: console

    $ bolster nisra hospital-activity
    $ bolster nisra hospital-activity --dataset theatres

Emergency Care Waiting Times
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Monthly A&E attendance and 4-hour target performance by HSC Trust and hospital
department.

.. code-block:: python

    from bolster.data_sources.health_ni import emergency_care_waiting_times

    df = emergency_care_waiting_times.get_latest_data()

.. code-block:: console

    $ bolster nisra emergency-care

Disease Prevalence
~~~~~~~~~~~~~~~~~~

NI disease register statistics at NI, LGD, HSCT, and GP-practice level.
Covers 17 disease categories including hypertension, diabetes, and COPD.

.. code-block:: python

    from bolster.data_sources.health_ni import disease_prevalence

    # NI-level summary
    df = disease_prevalence.get_latest_disease_prevalence(level="ni")

    # GP-practice level (~360 practices, ~17 financial years)
    gp_df = disease_prevalence.get_latest_gp_prevalence()

.. code-block:: console

    $ bolster nisra disease-prevalence
    $ bolster nisra disease-prevalence --level gp

Child Protection
~~~~~~~~~~~~~~~~

NI child protection registrations, de-registrations, and case conference
statistics from the Department of Health.

.. code-block:: python

    from bolster.data_sources.health_ni import child_protection

    df = child_protection.get_latest_child_protection()

.. code-block:: console

    $ bolster nisra child-protection

Health Visiting Reviews
~~~~~~~~~~~~~~~~~~~~~~~

Pre-school health visitor reviews (new baby, 6-8 weeks, 14-16 weeks, 6-9 months,
1 year, 2-2.5 years) by outcome (early, on time, late, no contact) for Northern
Ireland and each HSC Trust, from the Department of Health's *Healthy Child,
Healthy Future* release, 2018/19 to the latest release. Each release has its own
publication page and workbook; a year with no release raises
``NISRADataNotFoundError`` and no other year is returned in its place.

.. code-block:: python

    from bolster.data_sources.health_ni import health_visiting_reviews as hvr

    df = hvr.get_health_review_outcomes()  # newest release
    df = hvr.get_health_review_outcomes(year=2022)  # the 2022/23 release
    quarterly = hvr.get_quarterly_on_time_series()  # NI on-time % by quarter, 2017/18 Q1 onwards

.. code-block:: console

    $ bolster nisra health-visiting-reviews
    $ bolster nisra health-visiting-reviews --year 2022
    $ bolster nisra health-visiting-reviews --dataset quarterly-series

Direct Payments
~~~~~~~~~~~~~~~

Quarterly social care Direct Payment statistics from the Department of Health
(SPPG Direct Payment Return): the number of direct payments paid in the quarter
(including one-off payments and payments that ceased) and the amount paid, by HSC
Trust and by client group, from the quarter ending 31 December 2016. The latest
publication is discovered from the series page and its two CSVs carry the full
history. Payments are a flow over the quarter, not a count of people. Geography is
HSC Trust (codes added from the published names), with no crosswalk to Local
Government Districts. The publisher's notes (a new regional minimum rate, and the
Western Trust recoding between Family and Child Care and Children with a
Disability) are in ``DataFrame.attrs["notes"]``. A missing publication, file or
empty file raises ``NISRADataNotFoundError``; no other release is substituted.

.. code-block:: python

    from bolster.data_sources.health_ni import direct_payments

    trusts = direct_payments.get_by_trust()
    groups = direct_payments.get_by_client_group()

.. code-block:: console

    $ bolster nisra direct-payments
    $ bolster nisra direct-payments --dataset client-group

Smoking Cessation Services
~~~~~~~~~~~~~~~~~~~~~~~~~~

People setting a quit date with an HSC stop smoking service and their
self-reported 4 week outcome, from thirteen NISRA PxStat matrices: ``SMKCES03``
(Northern Ireland, 2011/12-2024/25), ``SMKCES23B`` and ``SMKCES23C`` (4 and 52
week outcomes by HSC Trust and by deprivation quintile, 2023/24 only),
``SMKCES10`` (provider type), ``SMKCES13`` (deprivation quintile, adults),
``SMKCES0104`` (sex and age band), ``SMKCES05A`` and ``SMKCES05B`` (HSC Trust by
sex and by age band), ``SMKCES06`` (month, 2017/18-2024/25), ``SMKCES14`` and
``SMKCES15`` (pregnant women by Trust and by quintile) and ``SMKCES17`` and
``SMKCES18`` (average cigarettes per weekday and per weekend day). The sources
do not all agree: the 52 week matrices count 9,395 quit dates for 2023/24
against 9,196 in the national series, and each accessor returns its own matrix
as published. PxStat lags the
Department's Excel bulletin, which already carries 2025/26; the PxStat accessors
return whatever year PxStat holds, shown in ``financial_year``. A missing or
empty matrix raises ``NISRADataNotFoundError``; no other year or matrix is
substituted. The bulletin workbook (``data-smoking-cessation-database-25-26.xlsx``,
discovered from the publication page) is read separately by four ``get_bulletin_*``
accessors, with tables found by title: the national series 2011/12-2025/26
(Table 3), the 2025/26 outcomes by Trust (Table 8) and the 2024/25 52 week
outcomes by Trust and by deprivation quintile (Tables 22b and 22c). Their frames
carry a ``source`` column and are never merged with the PxStat series;
``compare_national_series()`` lists where the two agree (every overlapping year
does). The workbook does not label 2025/26 as provisional, but its 52 week tables
come from the live database (9,946 quit dates for 2024/25 against 9,587 in the
official counts). Withheld cells (``-``, ``<0.1``) are NaN, never zero. The other
bulletin tables are not read. Geography is HSC Trust, with no crosswalk to Local
Government Districts.

.. code-block:: python

    from bolster.data_sources.health_ni import smoking_cessation

    series = smoking_cessation.get_national_series()
    trusts = smoking_cessation.get_by_trust()
    providers = smoking_cessation.get_by_provider_type()
    latest = smoking_cessation.get_bulletin_by_trust()  # 2025/26, from the bulletin

.. code-block:: console

    $ bolster nisra smoking-cessation
    $ bolster nisra smoking-cessation --dataset trust
    $ bolster nisra smoking-cessation --dataset month
    $ bolster nisra smoking-cessation --dataset bulletin-trust

Young Persons' Behaviour and Attitudes Survey 2025 (Health)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The Department of Health's 2025 YPBAS tables for pupils in school years 8-12 (aged 11-16), in two workbooks that
share one parser: ``ypbas_gambling`` (11 tables plus four 2022 vs 2025 comparison sheets, one per sheet) and
``ypbas_substance_use`` (smoking, e-cigarettes, alcohol and drugs, Tables 1-50 with several stacked sub-tables per
sheet). The workbook links are scraped from the publication pages (the gov.uk survey pages link PDFs only). Every row is
a survey estimate of the percent of pupils (self-reported) with the publisher's weighted base, unweighted base where
published, and 95% confidence interval; the intervals are Excel formulas and their cached values are read (a formula
without a cached value raises), never recomputed. Cells masked for disclosure control are NaN with ``suppressed`` set,
never zero; ``low_base_caution`` repeats the publisher's low-base caution for a sheet and
``probable_respondent_error`` flags the very young ages the notes say may be errors. Pupils answering "don't know" or
refusing are outside the publisher's bases, as its notes say (counts in ``notes``). The four trend tables (smoking and
e-cigarettes, alcohol, drugs) are percentages only, with no intervals or bases. Table 29 of the substance use workbook
is not read (its first answer category has no label); a year other than 2025 raises. Neither workbook nor page carries
helpline or safeguarding guidance, and none is added. Survey prevalence does not join to licensing, treatment or service
data, and school-year cohorts are not calendar years.

.. code-block:: python

    from bolster.data_sources.health_ni import ypbas_gambling, ypbas_substance_use

    by_sex = ypbas_gambling.get_table("2")
    trends = ypbas_substance_use.get_trends()
    alcohol = ypbas_substance_use.get_theme("alcohol")

.. code-block:: console

    $ bolster nisra ypbas-gambling
    $ bolster nisra ypbas-gambling --table "1 comparison"
    $ bolster nisra ypbas-substance-use --theme alcohol

HSC Workforce
~~~~~~~~~~~~~

Size, composition and turnover of the Health and Social Care workforce,
from March 2021 to the latest census point.  Figures are whole-time
equivalents (WTE) unless stated otherwise.

.. code-block:: python

    from bolster.data_sources.health_ni import hsc_workforce

    # Headline WTE, headcount and active posts by census point
    df = hsc_workforce.get_workforce_summary()

    # WTE by staff group, or the profession-level cut
    groups = hsc_workforce.get_workforce_by_staff_group()
    professions = hsc_workforce.get_workforce_by_staff_group(sub=True)

    # Joiners, leavers and stability by financial year
    turnover = hsc_workforce.get_turnover(measure="leavers")

.. code-block:: console

    $ bolster nisra hsc-workforce
    $ bolster nisra hsc-workforce --view staff-group --sub
    $ bolster nisra hsc-workforce --view turnover --measure joiners

HSC Active Recruitment
~~~~~~~~~~~~~~~~~~~~~~

Vacancy counts and vacancy rates across the HSC workforce, from March 2017
to the latest census point.  Consultant and SAS doctor vacancies begin in
March 2020.

.. code-block:: python

    from bolster.data_sources.health_ni import hsc_recruitment

    # Vacancies by staff group and census point
    df = hsc_recruitment.get_vacancies_by_staff_group()

    # Vacancy rates as a proportion of funded posts
    rates = hsc_recruitment.get_vacancy_rates()

    # Consultant vacancies by clinical specialty
    doctors = hsc_recruitment.get_doctor_vacancies(grade="consultant")

.. code-block:: console

    $ bolster nisra hsc-recruitment
    $ bolster nisra hsc-recruitment --view rates
    $ bolster nisra hsc-recruitment --view doctors --grade consultant

NI General Medical Services (GMS) Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

GP practices, GPs, registered patients, funding and access equity across
Northern Ireland, published by the Business Services Organisation / Family
Practitioner Services (BSO/FPS).  Annual figures run 2014 to present (GP
headcount back to 1985, funding from 2017/18); quarterly figures run from
2017/18.  Geography is available by Health and Social Care Trust, Local
Government District, or GP Federation.

.. code-block:: python

    from bolster.data_sources.health_ni import gms

    # Average GP list size (registered patients per GP) by trust
    list_size = gms.get_list_size(level="trust")

    # Registered patients, GP headcount and practice counts by geography
    patients = gms.get_registered_patients(level="lgd")
    gps = gms.get_gp_count(level="federation")
    practices = gms.get_practice_count(level="trust")

    # BSO funding per registered patient, and patient-to-practice proximity
    # (including by deprivation quintile)
    funding = gms.get_funding_per_patient(level="trust")
    proximity = gms.get_patient_proximity(level="deprivation_quintile")

    # Every other topic (GP contractor type, UK-region comparison, non-UK
    # registrations, ...) is reachable via the generic dispatchers
    gms.list_annual_topics()
    trend = gms.get_annual_data("gps_by_gender_trend", level=None)

    # Per-practice detail: registered patients by gender/age (annual) or
    # patient counts by financial quarter (quarterly)
    by_practice = gms.get_latest_registered_patients_by_practice()
    quarterly_by_practice = gms.get_latest_quarterly_patients_by_practice()

.. code-block:: console

    $ bolster nisra gms
    $ bolster nisra gms --view registered-patients --level federation
    $ bolster nisra gms --view proximity --level deprivation_quintile
    $ bolster nisra gms --view list-topics
    $ bolster nisra gms --view by-practice --cadence quarterly

NI General Ophthalmic and Dental Services Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

NHS sight tests, vouchers, repairs and replacements, dental registrations and
treatments, and the practices, practitioners and dentists behind them,
published by the Business Services Organisation / Family Practitioner Services
(BSO/FPS).  Quarterly series (from 2017/18, marked provisional) come from the
GOV.UK workbooks; annual series (ophthalmic from 2017/18, dental from 2013/14)
come from PxStat.  The two reconcile exactly: four quarters of activity equal
the annual figure, and areas plus ``Unknown`` equal Northern Ireland.  Dental
registrations are a snapshot, not additive across quarters.

.. code-block:: python

    from bolster.data_sources.health_ni import dental_services, ophthalmic_services

    sight_tests = ophthalmic_services.get_quarterly_activity("sight_tests", "trust")
    by_age = ophthalmic_services.get_quarterly_activity("sight_tests", "age_sex")
    gap = ophthalmic_services.get_annual_unallocated("trust")

    registrations = dental_services.get_quarterly_registrations("lgd")
    fillings = dental_services.get_quarterly_treatments("fillings", "trust")
    dentists = dental_services.get_annual_dentists_and_surgeries("trust")

.. code-block:: console

    $ bolster nisra ophthalmic --measure vouchers --level lgd
    $ bolster nisra ophthalmic --view unallocated
    $ bolster nisra dental --view treatments --measure fillings
    $ bolster nisra dental --view annual-registrations

----

PSNI
----

The `Police Service of Northern Ireland <https://www.psni.police.uk/>`_
publishes open-data releases covering crime, road safety, and police activity.
All PSNI modules live under :mod:`bolster.data_sources.psni`.

Crime Statistics
~~~~~~~~~~~~~~~~

Historical monthly crime statistics broken down by offence type, district
command unit, and outcome.  Note: the most recent 12-month period is not
published in the open-data release; use ``get_historical_crime_statistics()``
for reliable data.

.. code-block:: python

    from bolster.data_sources.psni import crime_statistics

    df = crime_statistics.get_historical_crime_statistics()

.. code-block:: console

    $ bolster psni crime

Road Traffic Collisions
~~~~~~~~~~~~~~~~~~~~~~~

Annual road traffic collision data with casualty severity and road type.

.. code-block:: python

    from bolster.data_sources.psni import road_traffic_collisions

    df = road_traffic_collisions.get_latest_collisions()

.. code-block:: console

    $ bolster psni rtc

Stop and Search
~~~~~~~~~~~~~~~

PSNI stop & search records from OpenDataNI; 199,661 records covering
2017/18–2024/25 with PACE reason flags, legislation, and demographic breakdowns.

.. code-block:: python

    from bolster.data_sources.psni import stop_and_search

    df = stop_and_search.get_latest_stop_and_search()

.. code-block:: console

    $ bolster psni stop-and-search

PACE Statistics
~~~~~~~~~~~~~~~

Annual PSNI PACE statistics — monthly stop & search by reason and quarterly
arrests by gender and category, back to 2013/14.

.. code-block:: python

    from bolster.data_sources.psni import pace

    df_searches = pace.get_latest_pace_stop_and_search()
    df_arrests  = pace.get_latest_pace_arrests()

.. code-block:: console

    $ bolster psni pace

Motoring Offences
~~~~~~~~~~~~~~~~~

Annual motoring offence enforcement outcomes — fixed penalty notices,
referrals for prosecution and driver retraining courses. Disposal-type
totals run from 1998; offence-group breakdowns by month, age, gender,
district and disposal cover the latest year, with per-offence series for
speeding, mobile phone, careless driving and drink/drug driving from 2011.

Complements :mod:`~bolster.data_sources.psni.road_traffic_collisions`, which
covers injury events rather than enforcement actions.

.. code-block:: python

    from bolster.data_sources.psni import motoring_offences

    trends = motoring_offences.get_annual_trends()
    districts = motoring_offences.get_offences_by_district()

.. code-block:: console

    $ bolster psni motoring-offences --list-tables
    $ bolster psni motoring-offences --table district

Hate Motivated Incidents and Crimes
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Police recorded sexual orientation, racist and sectarian incidents and crimes
by financial year from 2004/05, read from the six PxStat ``HATE*`` cubes by
Assembly Area, Health and Social Care Trust, urban/rural, Local Government
District, District Electoral Area and ward (2014 boundaries). Only those three
motivations are in the cubes, so totals are not all hate crime. Incidents
start in 2007/08 and the Assembly Area, Health Trust and urban/rural cubes
publish crimes only.

Every cube carries a Northern Ireland total row, so area frames leave it out
and :func:`~bolster.data_sources.psni.hate_crime.get_hate_crime_ni_totals`
returns the totals on their own. The LGD, DEA and ward cubes add up exactly to
Northern Ireland; the other three fall short by up to 9 crimes a year, which
:func:`~bolster.data_sources.psni.hate_crime.get_unallocated` reports. The
racist counts equal the ``RACEREI`` cube of
:mod:`~bolster.data_sources.nisra.racial_equality_indicators`.

.. code-block:: python

    from bolster.data_sources.psni import hate_crime

    districts = hate_crime.get_latest_hate_crime("lgd", motivation="racist", measure="crimes")
    totals = hate_crime.get_hate_crime_ni_totals()
    gap = hate_crime.get_unallocated("assembly_area")

.. code-block:: console

    $ bolster psni hate-crime --motivation racist --measure crimes
    $ bolster psni hate-crime --ni-totals --format csv
    $ bolster psni hate-crime --geography assembly_area --unallocated

Police Use of Force
~~~~~~~~~~~~~~~~~~~

Uses of force recorded by officers, from the workbooks that accompany the PSNI
use of force reports. The newest edition covers a rolling year (1 October 2025 to
30 September 2026); the earlier editions cover April to March financial years.
Every row carries ``period_start``, ``period_end`` and ``period_type``, each loader reads
one edition (the latest, or the one whose end date is passed as ``period``), and the two
period definitions are never combined.

The counts are uses of force recorded by officers, not people or incidents: one person
can appear in several records, and gender, age and ethnicity are as perceived by the
reporting officer. Types of force are not mutually exclusive, and ``is_total`` rows and
columns are sums of the others. Published ``<1%`` shares and withheld cells are ``NaN``.
The figures are descriptive and the workbook says nothing about reasons or
appropriateness. Tables are found by title; those not read (reason, impact factor,
sub-categories, long-term financial-year figures) are listed in the module docstring.
The district table carries ``lgd_code`` for the 11 policing districts, which match the
Local Government Districts. The PSNI site is behind Cloudflare (#2041), so a block shows
as :class:`~bolster.data_sources.psni.PSNIDataNotFoundError`.

.. code-block:: python

    from bolster.data_sources.psni import use_of_force

    editions = use_of_force.list_editions()
    summary = use_of_force.get_summary()
    districts = use_of_force.get_by_district("2025-03-31")
    profile = use_of_force.get_subject_profile("age_group")

.. code-block:: console

    $ bolster psni use-of-force --table district
    $ bolster psni use-of-force --list-editions

Anti-Social Behaviour Incidents
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Anti-social behaviour (ASB) incidents recorded by the police, from two sources that are never
spliced. The monthly PSNI *ASB Tables* workbook gives the latest 12 months to the end of a month
(``rolling_12_months``, or ``financial_year`` in the March edition), the financial year to date, the
monthly Northern Ireland total and a month by policing district panel for the latest 24 months; each
loader reads one edition (the latest, or the one whose end date is passed as ``period``). The NISRA
PxStat ``ASB*`` matrices give annual financial-year counts from 2008/09 by Local Government District,
District Electoral Area, Assembly Area, Health and Social Care Trust, urban/rural and ward
(``get_annual``). Every row carries ``period_start``, ``period_end``, ``period_type``, ``year_start``
and ``year_ending``; a rolling 12 months ending in November is not a financial year.

The counts are calls for service recorded under the National Standard for Incident Recording, not
victims or levels of victimisation, and are a separate series from police recorded crime. Incidents
reported to other agencies are not included, and the data are extracted from an operational system on
a stated day and subject to change. Policing districts match the Local Government Districts
(``lgd_code``); Belfast's four local policing teams are returned with ``level``
``belfast_local_policing_team``, and incidents with no district are ``No district assigned``. Tables
are found by title, not sheet name; the November 2026 edition has a year-to-date table that the March
2026 edition lacks (asking for it there raises
:class:`~bolster.data_sources.psni.PSNIDataNotFoundError`). Withheld cells are ``NaN``.

.. code-block:: python

    from bolster.data_sources.psni import anti_social_behaviour

    editions = anti_social_behaviour.list_editions()
    rolling = anti_social_behaviour.get_rolling_year()
    monthly = anti_social_behaviour.get_monthly_by_district("2026-03-31")
    annual = anti_social_behaviour.get_annual("dea")

.. code-block:: console

    $ bolster psni anti-social-behaviour --table rolling-year
    $ bolster psni anti-social-behaviour --table annual --geography lgd
    $ bolster psni anti-social-behaviour --list-editions

Police Ombudsman
~~~~~~~~~~~~~~~~

Annual and quarterly Police Ombudsman complaint statistics — complaints by
district, allegation type, and outcome back to 2000/01.

.. code-block:: python

    from bolster.data_sources.psni import police_ombudsman

    df = police_ombudsman.get_latest_complaints()

.. code-block:: console

    $ bolster psni police-ombudsman

Road Safety Partnership
~~~~~~~~~~~~~~~~~~~~~~~

Record-level safety camera detections from the Northern Ireland Road Safety
Partnership — 719,200 detections from 2011 to 2024 covering fixed, mobile,
average-speed and red light running cameras, with outcome, district, speed
band and offender demographics. Published on OpenDataNI in two batches with
differing column headers; the module normalises both onto a common schema and
attaches LGD and NUTS3 codes.

.. code-block:: python

    from bolster.data_sources.psni import road_safety_partnership as rsp

    df      = rsp.get_detections(year=2024)
    annual  = rsp.get_annual_summary()
    by_lgd  = rsp.get_detections_by_district(year=2024)
    speeds  = rsp.get_speed_distribution(year=2024)

.. code-block:: console

    $ bolster psni road-safety
    $ bolster psni road-safety --dimension district --year 2024

.. note::

   Reference numbers restart at 1 in each published batch and are not globally
   unique. Red light running camera detections record no speed. Speed and
   offender age are published as bands rather than exact values.

Security Situation Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Monthly-updated statistics on deaths, security-related incidents,
paramilitary style attacks, firearms/explosives finds, and Terrorism Act
arrests in Northern Ireland, maintained since 1969.  Each series starts as
annual-only figures and later switches to monthly reporting at a point
specific to that series (deaths never switch; Terrorism Act arrests never
had an annual-only era).  A current-financial-year breakdown by the 11
policing districts is also available.

.. code-block:: python

    from bolster.data_sources.psni import security_situation

    deaths       = security_situation.get_deaths()
    incidents    = security_situation.get_security_related_incidents()
    paramilitary = security_situation.get_paramilitary_style_attacks()
    finds        = security_situation.get_firearms_and_explosives_finds()
    arrests      = security_situation.get_terrorism_act_arrests()
    by_district  = security_situation.get_district_breakdown()

    # Every topic in one call
    all_data = security_situation.get_all_data()

.. code-block:: console

    $ bolster psni security-situation
    $ bolster psni security-situation --topic incidents
    $ bolster psni security-situation --topic district --format csv

.. note::

   The source article page sits behind Cloudflare and can occasionally
   return a 403 to requests from a lower-reputation IP even though the site
   is not actually blocking automated access in general -- the workbook's
   own download URL has no such issue once discovered. If
   ``find_latest_workbook_url()`` fails in one environment, check whether the
   same call succeeds in CI before concluding the source is unreachable.

Preliminary Breath Tests
~~~~~~~~~~~~~~~~~~~~~~~~

How many preliminary breath tests (PBTs) PSNI conducted, their results, and
the reason a test was carried out, 2010 to present.  Distinct from
:mod:`bolster.data_sources.psni.motoring_offences`'s ``drink-drug-driving``
series, which covers enforcement outcomes rather than the tests themselves.
Current-year breakdowns by month, day of week and time of day are also
available, though only for the workbook's most recent year -- these are not
published as a historical series.

.. code-block:: python

    from bolster.data_sources.psni import breath_tests

    totals    = breath_tests.get_annual_totals()
    by_result = breath_tests.get_annual_by_result()
    by_reason = breath_tests.get_annual_by_reason()
    by_month  = breath_tests.get_by_month()

.. code-block:: console

    $ bolster psni breath-tests
    $ bolster psni breath-tests --topic result
    $ bolster psni breath-tests --topic day-of-week --format csv

.. note::

   Same Cloudflare caveat as Security Situation Statistics above -- the
   listing page can 403 from a lower-reputation IP even though the workbook
   asset itself is unaffected.

----

DVA — Driver and Vehicle Agency
-------------------------------

Monthly test statistics from the NI Driver and Vehicle Agency.

.. code-block:: python

    from bolster.data_sources import dva

    vehicles = dva.get_vehicle_test_statistics()
    drivers  = dva.get_driver_test_statistics()
    theory   = dva.get_theory_test_statistics()

.. code-block:: console

    $ bolster dva vehicle-tests
    $ bolster dva driver-tests
    $ bolster dva theory-tests

----

NI Water
--------

Drinking water quality data for all NI supply zones.

.. code-block:: python

    from bolster.data_sources.ni_water import get_water_quality, get_water_quality_by_zone

    df = get_water_quality()
    zone = get_water_quality_by_zone("BALM")  # Belfast Malone

.. code-block:: console

    $ bolster water-quality --postcode "BT1 1AA"

----

NI Assembly (AIMS)
------------------

NI Assembly AIMS data — Members of the Legislative Assembly, oral/written
questions, and assembly votes.

.. code-block:: python

    from bolster.data_sources import niassembly

    members = niassembly.get_members()
    questions = niassembly.get_questions(member_id=123)
    votes = niassembly.get_votes()

.. code-block:: console

    $ bolster niassembly members
    $ bolster niassembly questions
    $ bolster niassembly votes

----

EONI — Electoral Office for Northern Ireland
--------------------------------------------

NI Assembly election results (2016 and 2022).

.. code-block:: python

    from bolster.data_sources.eoni import get_results

    df_2022 = get_results(2022)
    df_2016 = get_results(2016)

.. code-block:: console

    $ bolster ni-elections 2022

----

NI House Price Index
--------------------

Standardised house price index for Northern Ireland.

.. code-block:: python

    from bolster.data_sources.ni_house_price_index import build

    df = build()

.. code-block:: console

    $ bolster ni-house-prices

----

Department for the Economy (DfE)
--------------------------------

Statistics from the Department for the Economy, published in partnership with
NISRA.

Electricity Consumption and Renewable Generation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Quarterly progress against Northern Ireland's renewable electricity targets —
80% of consumption from renewable sources by 2030, under the Climate Change
Act (Northern Ireland) 2022.

The source is an interactive NISRA datavis report which embeds each figure as
base64 ``.xlsx`` and ``.csv`` data-URIs rather than offering a downloadable
workbook. The module reads the ``.xlsx`` copies (via ``bolster.utils.embedded_downloads``);
the ``.csv`` copies are malformed and lose every second month. Four headline
series are extracted:

* ``renewable_pct`` — rolling 12-month renewable generation as a proportion of
  gross final electricity consumption, plus the monthly percentage.
* ``consumption`` — total consumption, renewable and non-renewable generation,
  and net imports (rolling 12-month GWh).
* ``generation_by_technology`` — rolling 12-month generation by technology:
  wind, hydro, bioenergy, landfill gas, solar PV.
* ``generation_monthly`` — monthly renewable and non-renewable generation
  (GWh), from January 2018.

Rolling 12-month figures run from December 2018 to present.

.. code-block:: python

    from bolster.data_sources import electricity_renewables

    data = electricity_renewables.get_latest_data()

    pct = data["renewable_pct"]
    latest = pct["renewable_pct_rolling_12m"].iloc[-1]

    by_tech = data["generation_by_technology"]

.. code-block:: console

    $ bolster dfe electricity
    $ bolster dfe electricity --dataset consumption
    $ bolster dfe electricity --dataset renewable-pct --year 2024
    $ bolster dfe electricity --dataset all --format csv --save electricity.csv

Higher Education Enrolments
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual DfE bulletin, sourced from HESA (the Higher Education Statistics
Agency): NI-domiciled students enrolled at any UK HEI (by level of study,
mode of study and location of institution), and all enrolments at NI's own
HEIs regardless of domicile (by level, mode and country of domicile).
Academic years 2015/16 to present.

.. code-block:: python

    from bolster.data_sources.dfe import higher_education_enrolments as enrolments

    ni_domiciled = enrolments.get_ni_domiciled_enrolments()
    ni_heis = enrolments.get_ni_hei_enrolments()

.. code-block:: console

    $ bolster dfe enrolments
    $ bolster dfe enrolments --topic ni-heis

Higher Education Qualifications
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual DfE bulletin, sourced from HESA, and the direct companion to
Higher Education Enrolments above: NI-domiciled students gaining
qualifications at any UK HEI (by level of qualification, mode of study and
location of institution), and all qualifications gained at NI's own HEIs
regardless of domicile (by level, mode and country of domicile). Academic
years 2015/16 to present.

.. code-block:: python

    from bolster.data_sources.dfe import higher_education_qualifications as qualifications

    ni_domiciled = qualifications.get_ni_domiciled_qualifications()
    ni_heis = qualifications.get_ni_hei_qualifications()

.. code-block:: console

    $ bolster dfe qualifications
    $ bolster dfe qualifications --topic ni-heis

Higher Level Apprenticeships
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual DfE bulletin: HLA (Level 6/7 apprenticeship) starts, participants and
qualifiers in Higher Education Institutions since 2018/19, published as 29
tables (starts, participants, qualifiers, plus supplementary demographics
for the latest year) — by provider, sex, age, level, subject, STEM
indicator, deprivation quintile, Local Government District and
Parliamentary Constituency. ``list_tables()`` surfaces the full catalogue
and ``get_table()`` reads any one of them by table id.

.. code-block:: python

    from bolster.data_sources.dfe import higher_level_apprenticeships as hla

    tables = hla.list_tables()
    starts = hla.get_starts()
    by_lgd = hla.get_table("A8")

.. code-block:: console

    $ bolster dfe apprenticeships
    $ bolster dfe apprenticeships --list-tables
    $ bolster dfe apprenticeships --table A8

ApprenticeshipsNI
~~~~~~~~~~~~~~~~~

Department for the Economy ApprenticeshipsNI statistics from four NISRA PxStat
matrices: occupancy by Local Government District (``APPSNILGD``) and by
Assembly Area (``APPSNIAA``) and level for calendar years 2019-2024, plus
ApprenticeshipsNI combined with Higher Level Apprenticeships as starts and
occupancy by district (``ALLAPPLGD``) and by narrow STEM and sex
(``ALLAPPSTEM``) for academic years 2017/18-2024/25. PxStat ends earlier than
the department's Excel bulletin.

The quarterly bulletin workbook carries 2025/26 and April 2026. Five of its
tables are read, located by title: starts by level, starts by level and type of
provider (FE college or other), participants by level and sex for every
quarter (``Aug-Oct 19`` to ``Feb-Apr 26``; the workbook has no monthly series),
and participants by Local Government District and by parliamentary
constituency at the latest quarter. Participants are the workbook's occupancy,
those on provision on the last Friday of the quarter. The starts tables mark
the current academic year ``[p]`` (part year, to the end of the latest
quarter), returned as ``part_year=True``; the workbook labels nothing else
provisional or revised. Its 2024/25 starts equal PxStat ``ALLAPPLGD``; its
2022/23 and 2023/24 starts differ slightly. Constituencies carry no code and
the repository has no constituency crosswalk to districts, so that frame does
not join to the district frames. Other bulletin tables (age and gender, STEM,
framework, equality, deprivation, leavers, qualifications) are not read. A
missing or empty matrix, workbook or table raises ``DfEDataNotFoundError``; no
other matrix, table or year is substituted.

.. code-block:: python

    from bolster.data_sources.dfe import apprenticeships_ni

    by_lgd = apprenticeships_ni.get_occupancy_by_lgd()
    by_area = apprenticeships_ni.get_occupancy_by_assembly_area()
    combined = apprenticeships_ni.get_by_lgd_and_type()
    stem = apprenticeships_ni.get_stem_by_sex()
    starts = apprenticeships_ni.get_bulletin_starts_by_level()
    quarterly = apprenticeships_ni.get_participants_by_quarter()
    districts = apprenticeships_ni.get_participants_by_lgd()
    constituencies = apprenticeships_ni.get_participants_by_constituency()

.. code-block:: console

    $ bolster dfe apprenticeships-ni
    $ bolster dfe apprenticeships-ni --dataset assembly-area
    $ bolster dfe apprenticeships-ni --dataset bulletin-quarterly
    $ bolster dfe apprenticeships-ni --dataset bulletin-constituency

Traineeships (Level 2)
~~~~~~~~~~~~~~~~~~~~~~

Department for the Economy Traineeships (Level 2), the work-based pathway
delivered by the six Further Education colleges. It is not in NISRA PxStat: one
Excel workbook (33 sheets) is published each December for the academic year just
ended, and its link is discovered from the publication hub page. Eleven tables
are read, located by title: starts (2021/22-2025/26) by FE college, sex, age
group, STEM indicator, deprivation quintile, Local Government District and
expected programme length; participants (2022/23-2025/26) by sex and district;
grouped reasons for leaving; and final year retention, achievement and success
rates (latest year only). Counts are students, rounded to the nearest 5, so
rows need not sum to the published total; ``share_pct`` is the publisher's own
percentage. Withheld cells (``-``, ``#``) are ``NaN``, never zero; the 2025/26
edition has none and labels no year provisional. The district table covers
NI-domiciled students only (``N92000002`` is that total, not the whole of
Northern Ireland). Not read: framework (A4, B4), parliamentary constituency
(A8, B8: revised boundaries and no codes), participants by age, STEM and
deprivation (B3, B5, B6), participants by college (B1), vocational and
Essential Skills performance (C2-C4) and the equality tables (S1-S7). The
latest year in each table must match the year the publication page names, and
a year that is not published raises ``DfEDataNotFoundError``; no other year is
substituted. Academic years do not reconcile with financial or calendar years,
and starts here are students, not the enrolments of ``further_education_activity``
or the apprenticeship starts of ``apprenticeships_ni``.

.. code-block:: python

    from bolster.data_sources.dfe import traineeships_ni

    by_sex = traineeships_ni.get_starts_by("sex")
    by_lgd = traineeships_ni.get_starts_by("lgd", academic_year="2025/26")
    participants = traineeships_ni.get_participants_by("sex")
    leavers = traineeships_ni.get_leaving_reasons()
    performance = traineeships_ni.get_performance_rates()

.. code-block:: console

    $ bolster dfe traineeships-ni
    $ bolster dfe traineeships-ni --dataset starts-lgd --year 2025/26
    $ bolster dfe traineeships-ni --dataset tables

Further Education Sector Activity
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Department for the Economy regulated Further Education enrolments
(``FEENROLLGD``, ``FEENROLAA``, ``FEENROLDEA``, ``FEENROLHSCT``) and
achievements (``FEACHMLGD``, ``FEACHMAA``, ``FEACHMDEA``, ``FEACHMHSCT``) by
Local Government District, Assembly Area, District Electoral Area and Health
and Social Care Trust of residence, as eight NISRA PxStat matrices for
academic years 2017/18-2024/25.

The department's Excel bulletin carries 2025/26 and counts by the college
where the student studies. Six of its tables are read, located by title: all
enrolments, all students, students on regulated courses, qualifications
achieved, enrolments and students by regulated status, and the retention,
achievement and success rates of final year regulated enrolments, each by
college for 2021/22-2025/26. Counts are rounded to the nearest 5 by the
publisher; rates the publisher withholds (fewer than 22.5 enrolments) are
``NaN``. The bulletin's regulated enrolment and achievement totals equal the
PxStat Northern Ireland rows for 2021/22-2024/25, and the workbook labels no
year provisional. Other bulletin tables (age, sex, mode, subject, deprivation,
equality) are not read. A missing or empty matrix, workbook or table raises
``DfEDataNotFoundError``; no other matrix, table or year is substituted.

.. code-block:: python

    from bolster.data_sources.dfe import further_education_activity

    enrolments = further_education_activity.get_enrolments_by_lgd()
    by_area = further_education_activity.get_enrolments_by_assembly_area()
    activity = further_education_activity.get_activity_by_lgd()
    by_trust = further_education_activity.get_activity_by_hsct()
    colleges = further_education_activity.get_college_performance()

.. code-block:: console

    $ bolster dfe further-education-activity
    $ bolster dfe further-education-activity --dataset enrolments-assembly-area
    $ bolster dfe further-education-activity --dataset college-performance

Further Education Outcomes
~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual survey of what Further Education college leavers went on to do:
the share in work, further learning, unemployment or other activity, where
in Northern Ireland the workers are, and the quality of that work (permanent
contract, guaranteed hours, Real Living Wage). Published as an interactive
report whose figures embed ``.xlsx`` files; the report URL is discovered from
the latest academic-year publication page.

.. code-block:: python

    from bolster.data_sources.dfe import further_education_outcomes as feo

    outcomes = feo.get_leaver_outcomes()
    by_lgd = feo.get_leavers_working_by_lgd()
    quality = feo.get_work_quality_indicators()

.. code-block:: console

    $ bolster dfe further-education-outcomes
    $ bolster dfe further-education-outcomes --dataset lgd

----

Infrastructure NI (DfI)
-----------------------

Statistics from the Department for Infrastructure.

Travel to and from School (YPBAS)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The Young Persons' Behaviour and Attitudes Survey travel module: how pupils
travel to and from school, how they would like to travel, perceived road
safety, and walking/cycling participation. Detail tables carry 95% confidence
intervals and break down by sex and school year group; the trend tables cover
2016, 2019, 2022 and 2025.

.. code-block:: python

    from bolster.data_sources.dfi import school_travel

    # Latest detail tables (686 estimates across 12 questions)
    df = school_travel.get_latest_data()

    # Year-group breakdown only
    by_year = df[df["breakdown_type"] == "year_group"]

    # Multi-year trend
    trend = school_travel.get_trend_data()

    # What questions are available?
    school_travel.list_questions()

.. code-block:: console

    $ bolster dfi school-travel
    $ bolster dfi school-travel --table trend
    $ bolster dfi school-travel --breakdown year_group --summary
    $ bolster dfi school-travel --list-questions

Attitudes towards Electric Vehicles
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Continuous Household Survey results on electric vehicles: car access, EV ownership, likelihood and timing of
buying one, what would encourage or discourage a purchase, and the furthest respondents would travel to a public
charge point. Sub-tables stacked on each worksheet are found by title and returned in one long format (percent of
respondents with the unweighted base, by age, sex, settlement, district, deprivation quintile, disability and, for
two worksheets, year). The workbook publishes no confidence intervals; suppressed cells are NaN, never zero.

.. code-block:: python

    from bolster.data_sources.dfi import ev_attitudes

    likelihood = ev_attitudes.get_purchase_likelihood()
    by_district = ev_attitudes.get_charge_point_distance()
    by_district = by_district[by_district["breakdown"] == "lgd"]  # has lgd_code

    # Raises EVAttitudesNotFoundError if the year is not in the workbook
    ev_attitudes.get_ev_ownership(survey_year="2024/25")

.. code-block:: console

    $ bolster dfi ev-attitudes
    $ bolster dfi ev-attitudes --dataset charge-point-distance --breakdown lgd

Planning Statistics (DfI)
~~~~~~~~~~~~~~~~~~~~~~~~~

The Department for Infrastructure's application-level planning datasets on OpenDataNI, one CSV per financial
year (2016/17 to 2025/26), found by resource name through the CKAN API because the files sit on different hosts.
A row is one planning application; a year's file also holds applications received earlier that were decided
or are still live, so activity is counted from the quarter fields: received (``ReceivedQ`` set), decided
(``DecidedQ`` set, approved or refused), approved, withdrawn and live at 31 March. The approval rate is
approved as a share of decided, as in the DfI bulletin (94.5 per cent in 2024/25). ``Residential`` is the
housing category and includes extensions and alterations; the files hold no dwelling counts, so the figures
are applications, not homes, and are not comparable with ``nisra.new_dwellings``. The 11 councils are keyed by
``lgd_code``, the Department's own applications are the row ``Strategic Planning Division`` and the sum of all
rows is the ``Northern Ireland`` row (``is_total``). The counts equal the NISRA PxStat series wrapped in
``nisra.planning_statistics`` for every council and year.

.. code-block:: python

    from bolster.data_sources.dfi import planning_statistics

    by_council = planning_statistics.get_activity_by_council()
    housing = planning_statistics.get_activity_by_council("2025/26", by="stats_category")
    applications = planning_statistics.get_applications("2025/26")

.. code-block:: console

    $ bolster dfi planning-statistics --financial-year 2025/26 --by stats-category

Clinically Seriously Injured (MAIS 3+) Road Casualties
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Hospital admissions for road traffic collisions scored on the Abbreviated Injury Scale (AIS); a casualty is
MAIS 3+ when their most severe injury scores 3 or more. A research series from DfI with NISRA, published
annually as a spreadsheet that restates the history from 1999. Northern Ireland only; no district breakdown.

MAIS 3+ is a clinical score. The PSNI serious injuries shown beside it (and in
``psni.road_traffic_collisions``) are a police judgement at the scene, so the two are different measures
that must not be added together. Calendar years; the age and sex tables carry PSNI figures from
2002 only.

.. code-block:: python

    from bolster.data_sources.dfi import mais3_road_casualties

    # Admissions, MAIS 3+ and police serious injuries, 1999 onwards
    df = mais3_road_casualties.get_mais3_vs_police()

    # Hospital admissions by AIS severity
    severity = mais3_road_casualties.get_admissions_by_severity()

    # Long tables by sex, by age band and by road user type
    by_sex = mais3_road_casualties.get_by_sex()
    by_age = mais3_road_casualties.get_by_age()
    by_road_user = mais3_road_casualties.get_by_road_user()

    # MAIS 3+ beside police serious injuries by road user, latest five years
    latest = mais3_road_casualties.get_road_user_comparison()

    # Latest five years: MAIS 3+ and police serious injuries by age band and sex (Table 5a)
    age_sex = mais3_road_casualties.get_by_age_and_sex()

    # Latest five years: admissions by road user type and AIS severity (Table 6b)
    admissions = mais3_road_casualties.get_admissions_by_road_user_and_severity()

    # Three-year rolling averages as published (Tables 1b, 4b and 6d)
    by_severity = mais3_road_casualties.get_rolling_average_by_severity()
    by_age_avg = mais3_road_casualties.get_rolling_average_by_age()
    by_road_user_avg = mais3_road_casualties.get_rolling_average_by_road_user()

Table 5a's PSNI total is 4,133 whereas Tables 5b and 6a publish 4,134 for the same period; the reader returns
5a as published and does not reconcile them. Rolling averages are labelled by the three-year span (the year and
the two before it), not centred.

.. code-block:: console

    $ bolster dfi mais3-road-casualties
    $ bolster dfi mais3-road-casualties --table road-user --format json
    $ bolster dfi mais3-road-casualties --table age-sex
    $ bolster dfi mais3-road-casualties --table rolling-severity

----

Justice
-------

Department of Justice, its sponsored bodies, and the NI Courts and Tribunals
Service (NICTS).

Legal Aid Statistics
~~~~~~~~~~~~~~~~~~~~

Annual legal aid statistics from the Legal Services Agency NI, published by the
Department of Justice in two bulletins (May and September) on a financial year
basis from 2019/20: applications granted and authorised expenditure by category
of service (criminal courts, PACE advice and assistance, civil advice and
assistance, representation, exceptional funding), civil primary nature, Children
Order cases and taxed expenditure, plus registered providers, solicitor firms by
local government district, and applications granted by district and by
deprivation quintile. Counts are applications granted, not people or cases.
Tables are found by title, so editions from March 2023 onward read with the same
measure names; a year that was not published raises an error rather than
serving another edition.

.. code-block:: python

    from bolster.data_sources.justice import legal_aid

    # Applications granted and authorised expenditure by category and case type
    applications = legal_aid.get_applications_granted()
    spend = legal_aid.get_authorised_expenditure()
    legal_aid.validate_totals(applications)

    # District and deprivation views (latest edition)
    by_lgd = legal_aid.get_applications_by_lgd()
    firms = legal_aid.get_firms_by_lgd()
    by_mdm = legal_aid.get_applications_by_deprivation()

    # Any other measure, and an earlier edition
    civil = legal_aid.get_latest_data("civil_applications_by_nature", year=2023)
    print(legal_aid.MEASURES)

.. code-block:: console

    $ bolster justice legal-aid
    $ bolster justice legal-aid --measure authorised_expenditure
    $ bolster justice legal-aid --measure applications_by_lgd
    $ bolster justice legal-aid --list-tables

Mortgage Possession Actions
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Quarterly mortgage possession proceedings in the Chancery Division of the NI
High Court: cases received, cases disposed, and the final orders made.

.. code-block:: python

    from bolster.data_sources.justice import mortgages

    tables = mortgages.get_latest_data()
    received = tables["received"]

.. code-block:: console

    $ bolster justice mortgages
    $ bolster justice mortgages --table disposed

Quarterly Court Business Figures
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Provisional case receipts, disposals, and outstanding workload across all ten
NICTS court datasets — Court of Appeal (criminal and civil), the three High
Court divisions, Crown, County, Magistrates', Children Order proceedings, and
judicial sitting days. Annual totals from 2017 plus quarterly figures for the
most recent years, returned as a single tidy long frame.

.. code-block:: python

    from bolster.data_sources.justice import nicts_quarterly

    # Every court, every period
    df = nicts_quarterly.get_latest_data()

    # A single court
    crown = nicts_quarterly.get_crown_court()

    # What court keys are available?
    nicts_quarterly.list_courts()

.. code-block:: console

    $ bolster justice nicts-quarterly --list-courts
    $ bolster justice nicts-quarterly --court crown_court
    $ bolster justice nicts-quarterly --annual --format json

Prosecutions, Convictions and Out of Court Disposals
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual figures on how criminal cases are resolved: convictions and conviction
rates by court tier, the mix of out of court disposals (cautions, informed
warnings, penalty notices, youth conference plans), and diversionary disposals
by gender and age band. Publications run from 2008 to the present.

.. code-block:: python

    from bolster.data_sources.justice import prosecutions_convictions as pcd

    # Conviction rates by court tier
    df = pcd.get_prosecutions_convictions()

    # Court versus out of court resolution
    cases = pcd.get_cases_dealt_with()

    # Out of court disposals by type
    disposals = pcd.get_out_of_court_disposals()

    # Diversionary disposals by age band
    by_age = pcd.get_diversionary_disposals(by="age")

.. code-block:: console

    $ bolster justice prosecutions-convictions --summary
    $ bolster justice prosecutions-convictions --dataset out-of-court
    $ bolster justice prosecutions-convictions --dataset diversionary --by age

Northern Ireland Safe Community Survey
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Findings from the Department of Justice's Northern Ireland Safe Community
Survey (NISCS) data tables, for Northern Ireland as a whole: the percentage of
households or adults victimised by crime type (2020/21 to 2024/25, plus the
latest year with 95% confidence intervals), the share of crimes reported to the
police, worry about crime and confidence in the police, plus eight perception
tables (perceived change in overall and local crime, anti-social behaviour
problems, the effect of fear of crime on quality of life, how good a job the
local police are doing, agreement with statements about the local police,
confidence in police and partner agencies, and confidence in the criminal
justice system), all 2020/21 to 2024/25. The workbook has no age, sex or area
breakdown, so these are Northern Ireland totals. Every estimate carries
its unweighted base; cells the publisher marks not available are NaN. The
``survey`` column separates the telephone surveys (``NISCTS``, to 2023/24) from
``NISCS`` (2024/25); the workbook's ``Cover_sheet`` calls the 2024/25 findings
"broadly comparable" with the telephone survey years while saying the change
"should still be borne in mind", and this module has not established
comparability. The workbook has no district breakdown (the PxStat
``NISCS*LGD`` matrices end at 2019/20 and are not read). The workbook is found
by scraping the publication page and tables are located by title in its
contents sheet; a missing page, workbook or table raises
``SafeCommunitySurveyNotFoundError``.

.. code-block:: python

    from bolster.data_sources.justice import safe_community_survey

    prevalence = safe_community_survey.get_victimisation_series()
    with_ci = safe_community_survey.get_victimisation_with_ci()
    reporting = safe_community_survey.get_reporting_rate()
    worry = safe_community_survey.get_worry_about_crime()
    confidence = safe_community_survey.get_confidence_in_police()
    police_job = safe_community_survey.get_police_performance_rating()
    local_police = safe_community_survey.get_confidence_in_local_police()
    crime_change = safe_community_survey.get_perceived_change_in_crime()

.. code-block:: console

    $ bolster justice safe-community-survey
    $ bolster justice safe-community-survey --dataset police-job
    $ bolster justice safe-community-survey --dataset victimisation-ci
    $ bolster justice safe-community-survey --dataset confidence

Youth Justice Agency Workload Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual Department of Justice figures on the Youth Justice Agency's work:
referrals of children to the Youth Justice Service (with children involved and
the rate per 1,000 of the 10-17 population), referral type, area of residence,
and the children held in Woodlands Juvenile Justice Centre by age, legal
status and religion, plus the PACE-to-remand/sentence conversion estimate.
Most tables run from the 2008/09 financial year to the latest bulletin; the
referral scheme tables are short (three years or the latest year only).

The workbook URL changes every year, so the module finds it by scraping the
publication page. Typed accessors match tables by title rather than number.

.. code-block:: python

    from bolster.data_sources.justice import yja_workload

    # Referrals, children involved and rate per 1,000 children
    summary = yja_workload.get_referrals_summary()

    # Referrals by type and by local government district
    by_type = yja_workload.get_referrals_by_type()
    by_area = yja_workload.get_referrals_by_area()

    # Children in custody by age band, and average custody population
    by_age = yja_workload.get_children_in_custody_by_age()
    population = yja_workload.get_custody_population()

    # Every table in long format, and what is available
    everything = yja_workload.get_latest_data()
    yja_workload.list_tables()

.. code-block:: console

    $ bolster justice yja-workload --summary
    $ bolster justice yja-workload --dataset referral-types
    $ bolster justice yja-workload --dataset custody-age
    $ bolster justice yja-workload --dataset all --year 2025 --format json


Youth Engagement Statistics
~~~~~~~~~~~~~~~~~~~~~~~~~~~

The Department of Justice's annual bulletin on cases relating to young people aged 10 to 17 who came into formal
contact with the criminal justice system and were prosecuted by the PPS, and on the Youth Engagement process that
some of those cases are referred into: the referral decision (``Referred for Youth Engagement``, ``Other Outcomes``
or ``Awaiting PPS decision``), clinic outcomes by year, gender and age, the reasons for removal after a clinic, the
days each stage takes, legal representation and victim involvement at clinics, and the YJA clinic satisfaction
survey. Tables are found by their published worksheet titles; the workbook link is scraped from the publication page
listed on the DoJ series page. Each call reads one listed edition (the latest by default; 2024/25 and 2025/26 are
verified) and an edition that is not listed raises an error rather than returning another year.

Counts are **cases, not people** (one young person can have several), exclude informal out of court disposals such as
Community Resolution Notices, and are based on the date of charge. Cases awaiting a PPS decision have no outcome
yet, so the latest year's outcome counts are incomplete and not like for like with earlier years. Tables 10 to 13 are
based on clinics held in the year and are supplied by the PSNI or a survey; they do not reconcile to the case tables
and are never combined with them. The figures are descriptive only; the publisher cautions against comparisons with
previous years. Withheld cells are ``NaN``, never zero. The data relate to Northern Ireland only, so there is no
district join. They do not join to ``justice.first_time_entrants`` (people, first offences and a different
disposal scheme) or ``justice.yja_workload`` (referrals to the Youth Justice Service) as a rate or a share: the
counting units differ, and ``first_time_entrants`` lags by a year. ``get_consistency_checks`` compares totals that
should agree across the workbook's own tables.

.. code-block:: python

    from bolster.data_sources.justice import youth_engagement

    referrals = youth_engagement.get_referral_outcomes()
    clinic = youth_engagement.get_clinic_outcomes_by_age()
    checks = youth_engagement.get_consistency_checks()

.. code-block:: console

    $ bolster justice youth-engagement
    $ bolster justice youth-engagement --dataset clinic-outcomes-age
    $ bolster justice youth-engagement --dataset checks

Adult and Youth Reoffending
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual Department of Justice figures on one-year proven reoffending: of everyone
given a non-custodial or diversionary disposal, or released from custody, in a
financial year (the cohort), the share who committed a further offence within a
year that was proven by a court outcome. The rate series runs from the 2010/11
cohort for all offenders, adults and youths. The latest cohort is also split by
age and gender, disposal, and baseline offence category. The bulletin is
published about two and a half years after its cohort begins (the 2023/24
cohort appeared in November 2026).

The workbook URL changes every year, so the module finds it by scraping the
publication page, and a cohort that is not published raises an error rather than
returning another cohort. Rates are withheld (``NaN``) wherever the cohort is
smaller than 50. Individual disposals do not sum to their group's total, because
a person is counted once per group.

.. code-block:: python

    from bolster.data_sources.justice import reoffending

    # Rate, cohort size and reoffenders per cohort: all, adult and youth
    rates = reoffending.get_reoffending_rates()

    # The latest cohort by age and gender, disposal, and baseline offence
    by_age = reoffending.get_reoffending_by_age_gender()
    by_disposal = reoffending.get_reoffending_by_disposal()
    by_offence = reoffending.get_reoffending_by_offence_category()

    # An earlier cohort's workbook (the 2022/23 cohort)
    earlier = reoffending.get_reoffending_rates(cohort=2022)

.. code-block:: console

    $ bolster justice reoffending --summary
    $ bolster justice reoffending --dataset disposal
    $ bolster justice reoffending --dataset offence --cohort 2022 --format json

First Time Entrants
~~~~~~~~~~~~~~~~~~~

People receiving their first conviction or diversionary disposal in Northern
Ireland, broken down by age band, gender, offence classification and disposal
type, alongside the headline percentage of all offenders who are first time
entrants. Financial years from 2011-12, with thirteen editions available.

Tables are keyed by their title text rather than sheet name or worksheet
number, since both drift between editions.

.. code-block:: python

    from bolster.data_sources.justice import first_time_entrants as fte

    # Every table, every breakdown
    df = fte.get_latest_data()

    # A single breakdown
    by_age = fte.get_by_age()
    by_offence = fte.get_by_offence()

    # Headline first time offender percentage over time
    headline = fte.get_headline_series()

    # Older editions
    older = fte.parse_data(fte.download_file(fte.find_data_file(fte.list_publications()[5]["url"])))

.. code-block:: console

    $ bolster justice first-time-entrants --headline
    $ bolster justice first-time-entrants --breakdown age_band
    $ bolster justice first-time-entrants --table 3e --format json

PBNI Caseload
~~~~~~~~~~~~~

Probation Board for Northern Ireland caseload statistics — annual (31 March
snapshot, five years of history) and quarterly bulletins covering the people
under probation supervision, their orders, demographics, risk assessments, and
registered victims.

.. code-block:: python

    from bolster.data_sources.justice import pbni_caseload

    df = pbni_caseload.get_annual_caseload()

    # Any published breakdown
    orders = pbni_caseload.get_latest_data("order_type", frequency="quarterly")
    pbni_caseload.list_dimensions("quarterly")

.. code-block:: console

    $ bolster justice pbni-caseload --summary
    $ bolster justice pbni-caseload --frequency quarterly --dimension order_type

----

Communities — Child Maintenance Service
---------------------------------------

Quarterly Child Maintenance Service statistics for Northern Ireland, published
by the Department for Communities: applications and their clearance, the
composition of arrangements, children covered, paying parent numbers and
demographics, maintenance due and paid, and enforcement collections. All eight
workbook tables are flattened into one tidy long frame with a ``table``
discriminator column.

A single release does not carry the full back series — most tables show only the
last few years, and paying parent characteristics only a single quarter — so
``get_historical_data()`` stitches successive releases together.

.. code-block:: python

    from bolster.data_sources.dfc import child_maintenance

    # Every table from the most recent release
    df = child_maintenance.get_latest_data()

    # Stitch releases together for the full published run
    history = child_maintenance.get_historical_data(max_publications=8)

    # A single table
    enforcement = child_maintenance.get_enforcement()

    # What tables are available?
    child_maintenance.list_tables()

.. code-block:: console

    $ bolster dfc child-maintenance --list-tables
    $ bolster dfc child-maintenance --table enforcement
    $ bolster dfc child-maintenance --historical --summary

----

Communities — Employment Vacancies
----------------------------------

Vacancies notified to the Department for Communities through JobApplyNI. These
are notified vacancies, a subset of all vacancies in the economy, not a vacancy
rate. The quarterly factsheet gives the NI total by financial-year quarter from
Q1 2022/23, and for the current financial year the split by vacancy type,
occupation (SOC 2020), industry (SIC 2007), Jobs & Benefits Office and
deprivation quintile, plus a monthly view. NISRA PxStat gives annual totals by
Local Government District, Assembly Area, Health and Social Care Trust (from
2014/15) and District Electoral Area (from 2018/19).

Area figures do not always sum to the NI total, because vacancies that cannot be
placed in an area are counted only in the total (the areas cover between 95.9% and
100% of it, depending on the year and geography). The factsheet file name is not
predictable, so the module scrapes the DfC topic page for it, and a release
whose layout is not recognised raises an error rather than returning a partial
table.

.. code-block:: python

    from bolster.data_sources.dfc import employment_vacancies

    # NI vacancies by quarter, from the latest factsheet
    quarterly = employment_vacancies.get_latest_data()

    # The current financial year split by occupation
    soc = employment_vacancies.get_vacancy_breakdown("soc")

    # Annual figures by district from PxStat, and the NI total to compare
    districts = employment_vacancies.get_vacancies_by_geography("lgd")
    totals = employment_vacancies.get_annual_vacancies()

    # An earlier release
    older = employment_vacancies.get_vacancy_breakdown("vacancy_type", release="2024-02")

.. code-block:: console

    $ bolster dfc vacancies
    $ bolster dfc vacancies --dimension soc
    $ bolster dfc vacancies --dimension lgd --save vacancies_lgd.csv
    $ bolster dfc vacancies --list-releases

----

Communities — Gambling Licensing and Industry Data
--------------------------------------------------

Annual gambling statistics from the Department for Communities: amusement permits and the
gaming machines they cover, certificates, licences and registrations for gaming machines,
lotteries, society lotteries, bingo clubs, bookmaking offices and bookmakers, and the
industry series for registered gambling businesses, people employed, land-based turnover and
betting and gaming duty.

Each release is one tables workbook, found by scraping that year's publication page (the
file address contains an upload month that differs between releases). The licence tables
carry a five-year window and licence counts are identical in every release that has a year.
The industry series are revised: land-based turnover for 2022 is 228.1 pounds million in the
2023 and 2024 releases and 185.8 in 2025. Amusement permits are named after the maximum
prize, and the higher tier's maximum rose from 25 to 500 pounds on 29 January 2025, so the
``permit_tier`` is ``"£25"`` to 2024 and ``"£500"`` in 2025. A release whose layout is not
recognised raises an error instead of returning a partial frame.

.. code-block:: python

    from bolster.data_sources.dfc import gambling_licensing

    # Licences and permits, and the industry series, from the latest release
    licences = gambling_licensing.get_licences()
    industry = gambling_licensing.get_industry()

    # A specific release; a year with no publication page raises an error
    licences_2024 = gambling_licensing.get_licences(release_year=2024)

    # Every release stacked, to see revisions
    revisions = gambling_licensing.get_all_releases()["industry"]

    # What categories and series are available?
    gambling_licensing.list_categories()
    gambling_licensing.list_series()

.. code-block:: console

    $ bolster dfc gambling
    $ bolster dfc gambling --category bookmaking_offices
    $ bolster dfc gambling --dataset industry --series land_based_turnover --all-releases
    $ bolster dfc gambling --list-releases

----

Communities — Pension Credit Take-Up
------------------------------------

Annual Department for Communities estimates of how many people entitled to Pension Credit in Northern
Ireland claim it, read from the supplementary tables workbook (``PC1`` to ``PC6``) of the latest edition.
``get_national_take_up`` gives caseload and expenditure take-up for 2019/20 to 2023/24;
``get_take_up_by_family_type``, ``get_take_up_by_age``, ``get_take_up_by_lgd`` and
``get_unclaimed_amount_bands`` give the latest year only. Tables are found by title. A year that is not
published raises an error rather than returning another year.

Take-up is the share of everyone entitled who claims: *caseload* take-up counts recipients, *expenditure*
take-up compares weekly amounts, and potentially entitled non-recipients are those DfC estimates do not
claim but may be entitled. Rates are fractions and amounts are pounds per week. These are Official
Statistics in Development, so earlier years are revised in each edition, and only point estimates are
published (no intervals). Counts under 50 are ``*`` in the source and ``NaN`` here; the district table's
``Unknown`` row has no ``lgd_code``. It does not join to claimant counts in
``benefit_statistics_summary`` as a rate: take-up is an estimate of entitlement, not a count of claims.

.. code-block:: python

    from bolster.data_sources.dfc import pension_credit_takeup as pc

    national = pc.get_national_take_up()
    districts = pc.get_take_up_by_lgd()
    bands = pc.get_unclaimed_amount_bands()

.. code-block:: console

    $ bolster dfc pension-credit-takeup
    $ bolster dfc pension-credit-takeup --dataset lgd

----

Communities — Benefit Duration of Claim
---------------------------------------

How long Northern Ireland benefit claimants have been on the benefit, from the Department for
Communities Benefit Statistics Summary, plus claimants at each extract date from the provisional
extract-date workbook (every benefit, including PIP).

``get_duration_of_claim`` returns a quarterly five-year series for Carer's Allowance, DLA, Pension
Credit, Income Support and Jobseeker's Allowance, with ``band_order`` and ``lower_bound_months``.
``get_esa_duration_snapshot`` returns the ESA single-month tables by age or phase. Tables are
located by title, because their numbers differ between benefits and releases, and a workbook
without the table raises an error naming the release. Counts are rounded to 10 and suppressed
cells are ``NaN``. The ``Under 3 months`` band is only about 34% (Pension Credit) to 48%
(Carer's Allowance) of the ``3-6 months`` band, since claims enter payment after the claim start
date, so ``retained_share`` measures cohort retention from the 3-6 month band and accepts only
Carer's Allowance (DLA and Jobseeker's Allowance are closed to new claims; Pension Credit exceeds
100%).

.. code-block:: python

    from bolster.data_sources.dfc import benefit_statistics_summary as bss

    bss.list_benefits()
    pc = bss.get_duration_of_claim("pension-credit")
    esa = bss.get_esa_duration_snapshot(by="phase")
    carers_retention = bss.retained_share("carers-allowance")
    extract = bss.get_claimants_by_extract_date("pip")

.. code-block:: console

    $ bolster dfc benefit-durations --list
    $ bolster dfc benefit-durations --benefit pension-credit
    $ bolster dfc benefit-durations --dataset esa-age
    $ bolster dfc benefit-durations --benefit carers-allowance --dataset retained
    $ bolster dfc benefit-durations --dataset extract-dates --benefit pip

----

Communities — Young People: Culture, Arts, Heritage and Sport
-------------------------------------------------------------

Findings from the Young Persons' Behaviour and Attitudes Survey (YPBAS) of
pupils in Years 8 to 12, which the Department for Communities publishes every
three years (2016, 2019, 2022 and 2025) as two series: culture, arts and
heritage (ten workbooks in 2025: the arts, museums and science centres, the
public library service, heritage, Irish, Ulster-Scots and sign language), and
sport. Figures are percentages of surveyed pupils by sex, year group, religious
background, disability and free school meals, with a 95% confidence interval and
the number of respondents (``base``) where the table gives them. The 2025
tables also say that the weighting for sex, year group and religion changed, so
those breakdowns need caution against earlier waves.

Two frames are returned. ``get_survey_tables`` gives every estimate of a wave,
and for the culture series a table of 2013 to 2025 engagement figures with one
row per survey wave. ``get_wave_comparisons`` gives the tables that compare
the wave with the previous one, with the publisher's marker of whether the
difference is significant (``lower``, ``higher`` or ``no_significant_difference``).
The marker symbols are not explained in the workbooks, so they are read from
their direction against the figures, and ``marker_consistent`` is ``False`` for a
row whose marker contradicts the figures (the 2022 sport release has one: the
Protestant row of table 13, 69% against 65%, is marked lower).

File names and publication slugs change between waves, so the module finds
them by scraping the hub pages and never builds a URL from the year. The 2025
wave of both series is read in full. Earlier waves are read as far as their
layouts allow: in 2016 the sport comparison tables are not read, because their
marker is a number (``-1``) that the workbook does not explain, and in each
earlier culture wave the museums workbook has one table of counts (the class
that visited a museum) that is not a percentage table. Strict mode (the
default) raises an error naming a table that is not recognised; ``strict=False``
skips it and lists it in ``frame.attrs["skipped_tables"]``.

.. code-block:: python

    from bolster.data_sources.dfc import young_people_culture_sport as yp

    # Every sport estimate of the latest wave (2025)
    sport = yp.get_survey_tables("sport")

    # What changed since 2022, and whether the survey calls it significant
    changes = yp.get_wave_comparisons("sport")

    # One of the ten culture workbooks, by its exact key
    heritage = yp.get_survey_tables("culture", workbook="experience-of-heritage")

    # An earlier wave, and the waves available
    sport_2022 = yp.get_survey_tables("sport", year=2022)
    waves = yp.list_waves("culture")

.. code-block:: console

    $ bolster dfc young-people
    $ bolster dfc young-people --kind comparisons
    $ bolster dfc young-people --topic culture --workbook experience-of-heritage
    $ bolster dfc young-people --year 2022 --save sport_2022.csv
    $ bolster dfc young-people --topic culture --list-waves

----

Communities — Personal Independence Payment
-------------------------------------------

Quarterly statistics on Personal Independence Payment (PIP) in Northern Ireland
from the Department for Communities (releases in February, May, August and
November). The module returns claims in payment by local government district
(``get_claims_by_lgd``) and by age band and sex (``get_claims_by_age_sex``), and
the monthly registrations, clearances, award rates and claims by level of award
(``get_monthly_flows``, ``get_award_levels``). ``history`` joins one snapshot
table across every release into a single time series.

Counts are rounded to the nearest 10, and suppressed cells (``-``, ``*``,
``[x]`` and similar) become ``NaN``; an unrecognised cell raises an error. The
district frame keeps the name as published (``district``) next to the NISRA
spelling (``lgd_name``), and an unknown name raises. The ``Not Listed`` row (claims
with no district) has no ``lgd_name``.

Table numbers change between releases (the district table is Table 25 in the 2023
workbooks and Table 9 from February 2024), so tables are found by title, and a
release that lacks a table raises an error naming that release rather than being
skipped. District and age tables share one layout from the February 2023 release,
which is where ``history`` starts; the November 2021 to November 2022 workbooks
have no district table.

.. code-block:: python

    from bolster.data_sources.dfc import personal_independence_payment as pip

    latest = pip.find_latest_publication()
    by_district = pip.get_claims_by_lgd()
    by_age = pip.get_claims_by_age_sex(release="2025-08")
    flows = pip.get_monthly_flows()
    levels = pip.get_award_levels()

    # District claims at every release since February 2023
    series = pip.history("lgd")

.. code-block:: console

    $ bolster dfc pip
    $ bolster dfc pip --table age-sex --release 2025-08
    $ bolster dfc pip --table lgd --history --save pip_lgd.csv
    $ bolster dfc pip --table flows
    $ bolster dfc pip --list-releases

----

Communities — Universal Credit
------------------------------

Quarterly statistics on Universal Credit (UC) in Northern Ireland from the
Department for Communities (releases in February, May, August and November).
``get_claimants_by_lgd`` and ``get_claimants_by_age`` return monthly claimants
by district and by age band in long form, ``get_claimants_by_age_sex`` the age
band by gender snapshot at the release month, and ``get_series`` the monthly
``claimants``, ``households``, ``family_types``, ``average_payment``
(pounds), ``advances`` and ``sanctions`` series.

``get_move_to_uc_notifications`` and ``get_move_to_uc_claims`` return the Move
to UC (managed migration of legacy-benefit claimants) tables: notifications by
status, and claims by legacy benefit combination and household type. They are
cumulative snapshots at the release month (from October 2023), not monthly
series, and exist from the May 2024 workbook; the claims layout changed in
February 2025 and the counting method was revised in February 2026, so stack
releases with care. ``get_benefit_cap`` returns the monthly benefit cap series
(``households``, ``average_amount``, ``amount_bands``, ``children``,
``family_type`` and ``supplementary_payments``) and ``get_benefit_cap_by_lgd``
capped households by district, from the August 2025 workbook.
``validate_move_to_uc`` checks the Move to UC frames.

``get_conditionality`` returns monthly claimants in each conditionality regime
(``no_work_requirements`` ... ``working_no_requirements``),
``get_additional_elements`` the households in payment receiving each additional
element (``measure="households"``) or its average monthly amount in pounds
(``measure="average_amount"``), and ``get_housing_support`` the households
receiving housing support (``series="support"``) and whether it is paid direct
to the landlord or to the claimant, for all, social (``"social_payment_route"``)
and private (``"private_payment_route"``) renters. ``get_lha_by_brma`` returns
Local Housing Allowance households, households with a shortfall against
contractual rent and the median monthly shortfall by Broad Rental Market Area
(August 2025 workbook onwards; a snapshot at the release month, with the
Northern Ireland total in ``df.attrs["published_total"]``). A Broad Rental
Market Area is not a local government district, so that frame has no
``lgd_code``. ``validate_breakdown`` checks these frames. The workbooks call the
statistics experimental and subject to revision, and the latest months change
between releases; the limited capability for work element is headed ``LCWRA``
from May 2026 (``lcwra`` rather than ``limited_capability_for_work``) and the
method for households with no additional elements was revised in the August
2026 workbook. Constituency and Jobs and Benefits Office tables are not yet
covered (see issue 2417).

UC claimants include people in work on low earnings, so the caseload is not an
unemployment count. The extract-date workbook behind
``benefit_statistics_summary.get_claimants_by_extract_date`` carries the legacy
benefits only, so this module does not duplicate it.

Counts are rounded to the nearest 10, so district and age columns need not add
up exactly to ``total_claimants`` (``validate_data`` allows 5 per column).
Suppressed cells (``-``) become ``NaN``; an unrecognised cell raises an error.
District frames carry ``lgd_code`` (join on it) and ``lgd_name``; the
unallocated ``Unknown`` column has neither.

Table numbers change between releases (the district table is Table 5c to
August 2024 and Table 07 from 2025), so tables are found by title, and a
release that lacks a table raises an error naming that release rather than
being skipped. Each workbook holds one window of monthly data (October 2017 to
the release up to February 2026, then five years); pass ``release`` for an
earlier window.

.. code-block:: python

    from bolster.data_sources.dfc import universal_credit as uc

    latest = uc.find_latest_publication()
    by_district = uc.get_claimants_by_lgd()
    by_age = uc.get_claimants_by_age()
    age_sex = uc.get_claimants_by_age_sex(release="2025-11")
    pay = uc.get_series("average_payment")
    moves = uc.get_move_to_uc_notifications()
    capped = uc.get_benefit_cap("households")
    regimes = uc.get_conditionality()
    routes = uc.get_housing_support("private_payment_route")
    lha = uc.get_lha_by_brma()

.. code-block:: console

    $ bolster dfc universal-credit
    $ bolster dfc universal-credit --table conditionality
    $ bolster dfc universal-credit --table housing-payment-route
    $ bolster dfc universal-credit --table lha-brma
    $ bolster dfc universal-credit --table move-to-uc-notifications
    $ bolster dfc universal-credit --table cap-households
    $ bolster dfc universal-credit --table lgd
    $ bolster dfc universal-credit --table age-sex --release 2025-11
    $ bolster dfc universal-credit --table average-payment
    $ bolster dfc universal-credit --list-releases

----

Justice — PPS Statistical Bulletin
----------------------------------

Public Prosecution Service casework statistics: files and defendants received
from police, prosecution and diversion decisions by offence group, the number
of days taken to issue a decision, and the outcomes of contested Crown and
Magistrates' court cases. Each annual bulletin restates the prior financial
year alongside the current one, so a single download covers two years.

Suppressed cells (small-count disclosure control) come back as ``NaN`` in
``value`` with the original symbol preserved in ``marker``.

.. code-block:: python

    from bolster.data_sources.justice import pps_statistical_bulletin as pps

    # Every table in the latest bulletin
    df = pps.get_latest_data()

    # Typed accessors for the headline tables
    received = pps.get_files_received()
    decisions = pps.get_decisions()
    timeliness = pps.get_timeliness()
    outcomes = pps.get_court_outcomes()

    # Several bulletins stitched into one series
    history = pps.get_historical_data(max_publications=5)

    # What table keys are available?
    pps.list_tables()

.. code-block:: console

    $ bolster justice pps-statistical-bulletin --list-tables
    $ bolster justice pps-statistical-bulletin --table 1a
    $ bolster justice pps-statistical-bulletin --table 3a --year 2024/25
    $ bolster justice pps-statistical-bulletin --historical --format json

----

Justice — PPS Thematic Bulletins
--------------------------------

The Public Prosecution Service's two thematic bulletins: cases involving sexual
offences, and cases involving hate crime. Both publish a ``Tables`` workbook
each year with the prior year restated; sexual offences also publishes an
``Overall Trends`` workbook running from 2015/16.

Every table comes back in one tidy shape, and a table that does not add up to
its own stated totals is refused with ``PPSValidationError``. Pass
``strict=False`` to skip unreadable sheets with a warning instead. Suppressed
cells (``-``, ``#``, ``*``) come back as ``NaN`` in ``value`` with the symbol in
``marker``; ``unit`` is ``count``, ``days`` or ``proportion`` (0-1).

.. code-block:: python

    from bolster.data_sources.justice import pps_thematic_bulletins as pps

    # Every table in the latest hate crime bulletin
    df = pps.get_latest_data("hate_crime")

    # One table: sexual offences decisions, with the leaf rows
    decisions = pps.get_latest_data("sexual_offences", table="4a")

    # Files received, decisions, timeliness and court outcomes from 2015/16
    trends = pps.get_overall_trends()

    # Several bulletins stitched into one series
    history = pps.get_historical_data("sexual_offences", max_publications=5)

.. code-block:: console

    $ bolster justice pps-thematic-bulletins hate-crime --list-tables
    $ bolster justice pps-thematic-bulletins sexual-offences --table 4a --year 2024/25
    $ bolster justice pps-thematic-bulletins sexual-offences --trends

----

Translink
---------

Live and scheduled bus and rail departures, vehicle positions, direct journeys
between stops, local fuzzy stop search, and lateness statistics for the
Translink NI public transport network.

.. code-block:: python

    from bolster.data_sources import translink
    from bolster.data_sources.translink.stops import find_stop_fuzzy

    # Next departures from a stop (by name)
    df = translink.get_departures_by_name("Europa Buscentre")

    # Next departures matched to live vehicles (scheduled/predicted times come
    # from the vehicle's own CIF trip where one is verified)
    board = translink.get_departures_with_vehicles("Cambria Street", n=5)

    # Live vehicle positions
    vehicles = translink.get_live_vehicles()

    # Next direct (no change) journeys between two stops, from the cached CIF timetable
    journeys = translink.get_direct_journeys("Central Library", "Flax Street")

    # Fuzzy stop search, entirely against the local CIF stop table
    matches = find_stop_fuzzy("victoria sq")

    # Lateness: the VMI feed has no history, so poll it first, then summarise
    translink.poll_once()
    snapshots = translink.read_snapshots()
    by_line = translink.lateness_by_line(snapshots)

``poll_once`` appends one snapshot of the VMI feed to a local sqlite store
(``~/.cache/bolster/snapshots/translink_vmi.db``); ``lateness_by_line``,
``lateness_by_stop`` and ``lateness_by_journey`` summarise whatever has been
collected. See :doc:`usage` for a worked lateness-tracking example.

.. code-block:: console

    $ bolster translink departures "Europa Buscentre"
    $ bolster translink board "Cambria Street" --n 10
    $ bolster translink vehicles
    $ bolster translink route "Central Library" "Flax Street"
    $ bolster translink find-stop "victoria sq"
    $ bolster translink poll --watch
    $ bolster translink lateness --group-by stop --enrich-stops

----

ONS — Office for National Statistics
------------------------------------

ONS UK-wide statistical releases relevant to Northern Ireland.

CPI / CPIH / RPI Inflation
~~~~~~~~~~~~~~~~~~~~~~~~~~

Annual rates and price indices for CPI, CPIH, and RPI from ONS.

.. code-block:: python

    from bolster.data_sources import ons_cpi

    df = ons_cpi.get_latest_cpi()

.. code-block:: console

    $ bolster ons-cpi

Private Rents (PIPR)
~~~~~~~~~~~~~~~~~~~~

ONS Price Index of Private Rents: rent index (January 2023 = 100), monthly and
annual change and average monthly rent (GBP) from January 2015 for the UK,
Great Britain, the nations, English regions, local authorities in England and
Wales and Broad Rental Market Areas (BRMAs) in Scotland and Northern Ireland,
with bedroom and dwelling-type breakdowns. The workbook link is scraped from the
ONS dataset page (file URLs are versioned by release date). Northern Ireland
rents are advertised new lets and lag the other nations by two months: those
cells are blank (NaN), and the eight NI BRMAs carry no ONS area code. A
chain-linked historical series (from 2005, nations and regions) was last
published in March 2025; ``get_long_run_rents`` joins it to the monthly
workbook at the January 2015 methodology break.

.. code-block:: python

    from bolster.data_sources import ons_private_rents

    countries = ons_private_rents.get_private_rents(area_type="country")
    ni_areas = ons_private_rents.get_private_rents(area_type="brma", period="2026-09")
    long_run = ons_private_rents.get_long_run_rents()

.. code-block:: console

    $ bolster ons-private-rents --area-type country --period 2026-09

UK House Price Index
~~~~~~~~~~~~~~~~~~~~

ONS UK House Price Index by country and region: index (January 2023 = 100),
average price (GBP), annual change and seasonally adjusted monthly change from
2011, with revised and provisional months flagged, plus the average price and
annual change of the 11 Northern Ireland districts in the latest quarter. The
Northern Ireland series is the quarterly LPS index also wrapped by
``ni_house_price_index``, copied forward across months (the ``quarterly_source``
column), so the two agree to rounding.

.. code-block:: python

    from bolster.data_sources import uk_house_price_index

    hpi = uk_house_price_index.get_house_price_index(area_type="country")
    districts = uk_house_price_index.get_ni_district_prices()

.. code-block:: console

    $ bolster uk-house-price-index --dataset ni-districts

HMRC Property Transactions
~~~~~~~~~~~~~~~~~~~~~~~~~~

HMRC monthly counts of residential and non-residential property transactions completed in the UK with a value
of GBP 40,000 or above, for the UK, England, Scotland, Wales and Northern Ireland from April 2005. England and
Northern Ireland are counted from Stamp Duty Land Tax returns (Scotland from LBTT and Wales from LTT data),
so the Northern Ireland counts differ from the Land and Property Services verified sales in
``nisra.property_sales``: they count completions above GBP 40,000 on tax returns. Counts are rounded to the
nearest 10, seasonally adjusted counts exist for the UK only, and the latest months are provisional
(``status`` column). The tables workbook link is read from the gov.uk content API, never constructed.

.. code-block:: python

    from bolster.data_sources import hmrc_property_transactions

    ni = hmrc_property_transactions.get_property_transactions(
        area_code=hmrc_property_transactions.NI_CODE, property_type="residential"
    )

.. code-block:: console

    $ bolster hmrc-property-transactions --area-code N92000002 --property-type residential

Invest NI Financial Offers
~~~~~~~~~~~~~~~~~~~~~~~~~~

Offers of financial assistance to businesses approved by Invest NI in financial years 2021/22 to 2025/26,
from the OpenDataNI package ``invest-ni-open-data-latest-5year`` (resources found by name). An offer is a
formal Letter of Offer, not a payment: funds are released against evidenced milestones and an offer is
revised down if a project shrinks. Investment promoted includes the Invest NI assistance and jobs are jobs the
business expects to create, not jobs in post. The ODS total tables (``get_offers_by_lgd``,
``get_offers_by_sector``) include offers that are not disclosed and publish money in GBP million (converted to
GBP here); the XLSX detail (``get_published_offers``, ``get_published_offers_by_lgd``) holds only the disclosed
offers, so its sums by district and year are lower than the total tables. Districts are those in which the
business was located when the offer was made; ``Remote / Not Yet Determined`` and ``EDO / UNI`` rows are kept
under their own ``area_type``. A suppressed investment (``****``) is NaN and counted in
``offers_investment_suppressed``.

.. code-block:: python

    from bolster.data_sources import invest_ni

    totals = invest_ni.get_offers_by_lgd("2025/26")
    disclosed = invest_ni.get_published_offers_by_lgd(group_by="sector")

.. code-block:: console

    $ bolster invest-ni --financial-year 2025/26
    $ bolster invest-ni --dataset published-by-lgd --group-by sector

CSO Ireland Property Market
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Republic of Ireland housing context from the Central Statistics Office open data API, which runs on PxStat, the
same platform as NISRA's. All values are in euro (columns carry the unit) and blank cells are ``NaN``. The loaders
read JSON-stat because the CSO answers the CSV route with HTTP 403 for the largest cube (``RIQ02``); the other
cubes were checked cell by cell against their CSV.

- Residential Property Price Index: ``HPM09`` (Base 2015=100) and ``HPM06`` (Base Jan 2005 = 100), monthly from
  2005 for the nation, Dublin, the rest of the country, the Dublin local authorities and eight regions, by houses
  and apartments, with the 1-, 3- and 12-month changes as published; ``HPQ01`` national quarterly by new and
  existing dwellings.
- RTB Average Monthly Rent Report: ``RIA02`` annual, ``RIH02`` half-yearly and ``RIQ02`` quarterly average rent of
  new tenancies in EUR per month for 446 locations (counties, towns, electoral areas), by bedrooms and property
  type. There is no all-Ireland row, and the series ends with the last RTB release (2025 at the time of writing).
- New dwelling completions: ``NDQ01`` national quarterly by house type (with a seasonally adjusted series),
  ``NDQ06`` by local authority and ``NDA01`` annual by Eircode routing key (``All`` is the national total).

.. code-block:: python

    from bolster.data_sources import cso_property_market

    rppi = cso_property_market.get_residential_property_price_index(area="Dublin - houses")
    rents = cso_property_market.get_rtb_average_rents("quarterly", location="Dublin")
    built = cso_property_market.get_new_dwelling_completions_annual()

.. code-block:: console

    $ bolster cso-property-market --dataset rppi --area "Dublin - houses" --period 2026-10
    $ bolster cso-property-market --dataset rents --frequency quarterly --area Dublin

Eurostat Housing
~~~~~~~~~~~~~~~~

Eurostat dissemination API (JSON-stat) for the EU (``EU27_2020``), euro area (``EA``), Ireland and the large member
states (Germany, France, Spain, Italy, Netherlands, Poland), plus the United Kingdom for its historic series
(house prices to 2020Q3, overburden to 2018; no HICP). Each row carries Eurostat's observation flag (``p``
provisional, ``e`` estimated, ``b`` break in series, ``d`` definition differs, ``|N`` not for publication) and the
unit and item labels are checked against the API's own metadata on every download.

- ``prc_hpi_q``: house price index, quarterly from 2005Q1, total / new / existing dwellings; index (2015=100 and
  2025=100), quarterly and annual rate of change.
- ``prc_hicp_minr`` item ``CP041``: HICP actual rental payments made for housing, monthly from 1996; index and annual
  rate of change. Replaces ``prc_hicp_midx`` / ``prc_hicp_manr``, which Eurostat no longer updates (to 2025-12).
- ``ilc_lvho07a``: housing cost overburden rate (EU-SILC), annual, total population.

Eurostat does not publish a house-price-to-income indicator in this API (``prc_hpi_inc`` and similar are "not
available for dissemination"), so none is wrapped.

.. code-block:: python

    from bolster.data_sources import eurostat_housing

    hpi = eurostat_housing.get_house_price_index(["IE", "EU27_2020"], ["TOTAL"])
    rent = eurostat_housing.get_rental_hicp(["IE", "EA"], period="2026-11")
    burden = eurostat_housing.get_housing_cost_overburden(["IE", "EU27_2020"])

.. code-block:: console

    $ bolster eurostat-housing --area IE --area EU27_2020 --period 2026Q2
    $ bolster eurostat-housing --dataset overburden --area IE

----

Bank of England
---------------

Bank of England official Bank Rate (base rate) from 1694 to present.

.. code-block:: python

    from bolster.data_sources import boe_base_rate

    df = boe_base_rate.get_latest_data()

.. code-block:: console

    $ bolster boe-base-rate

Mortgage Rates and Approvals
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Bank of England quoted household fixed-rate mortgage rates (2 year at 60%, 75% and 90% loan-to-value, 5 year
at 75%) and mortgage approvals to individuals for house purchase and for remortgaging (seasonally adjusted),
monthly, from the Interactive Statistical Database. Every row carries the Bank's series code and
description. These are UK aggregates: Northern Ireland has no separate mortgage-rate or approvals series.
Quoted rates are advertised product rates, not the effective rate on new or outstanding lending.

.. code-block:: python

    from bolster.data_sources import boe_mortgage_market

    rates = boe_mortgage_market.get_quoted_mortgage_rates(start_year=2021)
    approvals = boe_mortgage_market.get_mortgage_approvals(period="2026-10")

.. code-block:: console

    $ bolster boe-mortgage-market --dataset approvals --start-year 2021

----

European Central Bank
----------------------

The ECB's three official Eurozone policy rates -- Main Refinancing
Operations rate (``mrr_fr``), Deposit Facility Rate (``dfr``), and Marginal
Lending Facility Rate (``mlfr``) -- from 1999 to present. Shares the same
fixed schema as ``ons_cpi`` and ``boe_base_rate`` for UK/NI vs Eurozone
policy-rate comparison. ``geography="Eurozone"`` is this library's first
non-UK/NI macro series; Northern Ireland's Windsor Framework arrangements
keep it partially inside the EU single market for goods, giving Eurozone
monetary policy more direct NI relevance than a GB-only dataset would have.

.. code-block:: python

    from bolster.data_sources import ecb_interest_rates

    # All three rates, monthly
    df = ecb_interest_rates.get_latest_data()

    # A single rate at a given resolution
    dfr = ecb_interest_rates.get_series("dfr", resolution="annual")

    # Raw event-based history of rate changes
    changes = ecb_interest_rates.get_rate_changes("mrr_fr")

.. code-block:: console

    $ bolster ecb-interest-rates
    $ bolster ecb-interest-rates --rate dfr --resolution annual
    $ bolster ecb-interest-rates --rate mrr_fr --changes

ECB Mortgage Rates
~~~~~~~~~~~~~~~~~~

ECB MFI interest rate statistics (``MIR``): the annualised agreed rate on new-business loans to households
for house purchase and the new-business volume (millions of euro), monthly from 2003, for Ireland (``IE``) and
the euro area (``U2``). The series keys follow the dataflow dimensions
(``M.<area>.B.A2C.AM.R.A.2250.EUR.N`` for the rate) and each row carries its key and the ECB series
description. Northern Ireland uses sterling and has no euro mortgage statistics; compare with the Bank of
England series for direction and broad level only, as they are different statistics.

.. code-block:: python

    from bolster.data_sources import ecb_mortgage_rates

    rates = ecb_mortgage_rates.get_house_purchase_rates(["IE"])
    volumes = ecb_mortgage_rates.get_house_purchase_volumes(period="2026-10")

.. code-block:: console

    $ bolster ecb-mortgage-rates --area IE --period 2026-10

----

Companies House
---------------

UK Companies House public data — basic company details and registered
companies connected to a given address.

.. code-block:: python

    from bolster.data_sources.companies_house import query_basic_company_data

    details = query_basic_company_data("12345678")

.. code-block:: console

    $ bolster companies-house --query "Farset Labs"

----

Gender Pay Gap
--------------

UK Gender Pay Gap reporting data from 2017 to present (all employers with
250+ employees).

.. code-block:: python

    from bolster.data_sources import gender_pay_gap

    df = gender_pay_gap.get_gender_pay_gap_data()

.. code-block:: console

    $ bolster gender-pay-gap

----

DAERA
-----

Agricultural Census
~~~~~~~~~~~~~~~~~~~

The June Agricultural and Horticultural Census: farms, area farmed, crops and grass, cattle, sheep, pigs,
poultry and the farm labour force on 1 June each year. The core series is the four NISRA PxStat "Farm Census"
matrices (20 statistics each): ``FCLGD`` and ``FCWARD`` to 2026, ``FCDEA`` to 2025 and ``FCAA`` to 2024.
The DAERA data-tables workbook adds NI-level detail PxStat lacks (individual crops, cattle classes, sheep,
horses, goats, pigs, poultry, labour).

Values are NaN where suppressed (never zero), and every PxStat frame includes a Northern Ireland row flagged
``is_total`` (do not sum it with the districts). ``GH`` is grass *plus* rough grazing, ``CH`` crops only;
cattle, sheep, pigs and poultry are head/birds on 1 June, not holdings. District frames carry ``lgd_code``.
A year not published raises ``CensusYearNotPublishedError``; no other year is substituted.

.. code-block:: python

    from bolster.data_sources import daera_agricultural_census as census

    farms = census.get_census("lgd", statistic="F", year=2026)
    profile = census.get_lgd_profile(year=2026)      # one row per district, one column per statistic
    wards = census.get_ward_census(year=2026)
    crops = census.get_detailed_table("crops")       # DAERA workbook, NI level

.. code-block:: console

    $ bolster daera agricultural-census --year 2026 --statistic F --statistic C
    $ bolster daera agricultural-census --detailed crops --year 2026

Greenhouse Gas Inventory
~~~~~~~~~~~~~~~~~~~~~~~~

Northern Ireland greenhouse gas emissions from 1990 onwards, broken down by
sector, by gas, and under the National Communication and Territorial Emissions
Statistics classifications, with UK totals for comparison.

Full time series are reported in ktCO2e; summary and change tables are in
MtCO2e.  LULUCF values can legitimately be negative where removals exceed
emissions.

.. code-block:: python

    from bolster.data_sources.daera_greenhouse_gas import (
        get_annual_totals,
        get_emissions_by_sector,
        get_gas_changes,
    )

    totals = get_annual_totals()
    by_sector = get_emissions_by_sector()
    by_gas = get_gas_changes()

.. code-block:: console

    $ bolster daera greenhouse-gas --summary
    $ bolster daera greenhouse-gas --dataset totals
    $ bolster daera greenhouse-gas --sector Agriculture --year 2024

Air Quality Statistics
~~~~~~~~~~~~~~~~~~~~~~

Annual mean nitrogen dioxide (NO2), PM10 and PM2.5 particulate matter
concentrations from Northern Ireland's air quality monitoring network,
reported by monitoring site type (urban background, urban traffic, rural)
rather than individual station.

.. code-block:: python

    from bolster.data_sources.daera_air_quality import (
        get_all_pollutants,
        get_no2,
        get_pm10,
        get_pm25,
    )

    no2 = get_no2()
    combined = get_all_pollutants()

.. code-block:: console

    $ bolster daera air-quality --summary
    $ bolster daera air-quality --pollutant no2
    $ bolster daera air-quality --year 2024

----

Met Office
----------

UK precipitation maps from the Met Office DataPoint API.

Requires the environment variable ``MET_OFFICE_API_KEY``.

.. code-block:: python

    from bolster.data_sources.metoffice import get_uk_precipitation

    img = get_uk_precipitation(order_name="my-order")

.. code-block:: console

    $ bolster get-precipitation --order-name "my-order"

----

Wikipedia
---------

Structured data from NI-related Wikipedia tables (e.g. the NI Executive
composition table).

.. code-block:: python

    from bolster.data_sources.wikipedia import get_ni_executive_basic_table

    df = get_ni_executive_basic_table()

.. code-block:: console

    $ bolster ni-executive

----

Family Resources Survey (DfC)
-----------------------------

Annual Department for Communities survey of Northern Ireland household
income, state support receipt, housing tenure, caring responsibilities,
disability, and household food security, with UK comparators.  The module
discovers the latest edition at runtime; machine-readable tables are
published from 2024/25 onwards.

.. code-block:: python

    from bolster.data_sources.dfc import family_resources_survey as frs

    edition, url = frs.find_latest_edition()
    food_security = frs.get_food_security_by_region()
    tenure = frs.get_tenure_by_district()

.. code-block:: console

    $ bolster dfc frs --list-datasets
    $ bolster dfc frs --dataset food-security-region
    $ bolster dfc frs --dataset tenure-district --format csv --save tenure.csv

Suppressed values (``".."``) are returned as ``NaN`` and negligible values
(``"-"``) as ``0.0``.

Neighbourhood Renewal Area Profiles (DfC)
-----------------------------------------

Annual statistical profiles of the 36 Neighbourhood Renewal Areas: about 60
charts per area across population, employment, health, education, crime and
census sections, each comparing the area with Northern Ireland. Each profile
is a separate interactive page with **no downloadable files**; every chart's
data is only in the page as Plotly JSON, which the module reads without running
any JavaScript (via ``bolster.utils.htmlwidgets``). Results are in long form
(``nra``, ``section``, ``figure``, ``unit``, ``series``, ``category``, ``value``).
Each page is about 5 MB; fetching all 36 takes a couple of minutes on a cold cache.

.. code-block:: python

    from bolster.data_sources.dfc import neighbourhood_renewal_profiles as nra

    areas = nra.list_areas()
    profile = nra.get_area_profile("Andersonstown")
    everything = nra.get_all_area_profiles()
    some = nra.get_all_area_profiles(["Andersonstown", "Armagh"])

.. code-block:: console

    $ bolster dfc neighbourhood-renewal --list
    $ bolster dfc neighbourhood-renewal --area Andersonstown
    $ bolster dfc neighbourhood-renewal --all --save nra_profiles.csv

----

Discovering New Publications
----------------------------

NISRA publishes new datasets regularly.  Use the RSS feed integration to
discover publications before they are implemented as modules:

.. code-block:: console

    $ bolster nisra feed --limit 20

Or programmatically:

.. code-block:: python

    from bolster.utils.rss import get_nisra_statistics_feed

    feed = get_nisra_statistics_feed(limit=20)
    for entry in feed.entries:
        print(entry.published.date(), entry.title)

----

See Also
--------

- :doc:`data_source_development` — how to add a new data source module
- :doc:`api` — full API reference for all modules
