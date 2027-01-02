"""Dataset specs for `bolster nisra`."""

import pandas as pd

from bolster.cli_spec import Choice, Dataset, Filter, Param, Time, accessors
from bolster.data_sources.health_ni.diagnostic_waiting_times import get_latest_diagnostic_waiting_times
from bolster.data_sources.health_ni.direct_payments import get_by_client_group, get_by_trust
from bolster.data_sources.health_ni.health_visiting_reviews import (
    get_health_review_outcomes,
    get_health_review_outcomes_series,
    get_quarterly_on_time,
    get_quarterly_on_time_series,
)
from bolster.data_sources.health_ni.hospital_activity import (
    get_bed_activity_by_specialty,
    get_bed_activity_by_treatment_function,
    get_independent_sector_activity,
    get_theatre_usage,
)
from bolster.data_sources.nisra import annual_business_inquiry as nisra_annual_business_inquiry
from bolster.data_sources.nisra import armed_forces_veterans as nisra_armed_forces_veterans
from bolster.data_sources.nisra import housing_bulletin as nisra_housing_bulletin
from bolster.data_sources.nisra import housing_stock as nisra_housing_stock
from bolster.data_sources.nisra import property_sales as nisra_property_sales
from bolster.data_sources.nisra import racial_equality_indicators as nisra_racial_equality_indicators
from bolster.data_sources.nisra import respect_index as nisra_respect_index
from bolster.data_sources.nisra import school_enrolments as nisra_school_enrolments
from bolster.data_sources.nisra import suicide_statistics
from bolster.data_sources.nisra import work_quality as nisra_work_quality
from bolster.data_sources.nisra import workless_households as nisra_workless_households
from bolster.data_sources.nisra.births import get_latest_births
from bolster.data_sources.nisra.business_register import get_latest_data
from bolster.data_sources.nisra.census_tenure import get_household_tenure_by_lgd, get_household_tenure_history
from bolster.data_sources.nisra.claimant_count import get_latest_claimant_count
from bolster.data_sources.nisra.deaths import get_latest_deaths
from bolster.data_sources.nisra.drug_related_deaths import get_latest_drug_related_deaths
from bolster.data_sources.nisra.gender_based_violence import (
    get_case_processing_times,
    get_domestic_abuse_recorded,
    get_domestic_abuse_survey,
    get_police_recorded_victims,
    get_survey_experience,
)
from bolster.data_sources.nisra.highest_qualification import (
    get_participation,
    get_qualification_levels,
    get_qualified_level_2_3,
)
from bolster.data_sources.nisra.household_income import get_gdhi_per_head
from bolster.data_sources.nisra.housing_indicators import (
    get_housing_cost_burden,
    get_housing_cost_burden_ni,
    get_housing_stress,
    get_suitable_housing,
)
from bolster.data_sources.nisra.housing_statistics import get_dwelling_stock_by_tenure
from bolster.data_sources.nisra.labour_market import (
    get_latest_economic_inactivity,
    get_latest_employment,
    get_latest_employment_by_lgd,
    get_latest_labour_market_overview,
)
from bolster.data_sources.nisra.mortgage_cases import get_mortgage_cases_by_lgd, get_mortgage_final_orders_by_lgd
from bolster.data_sources.nisra.nics_pay import (
    get_community_background_pay_gap_by_grade,
    get_gender_pay_gap_by_grade,
    get_pay_by_grade,
    get_pay_history_by_grade,
    get_pay_trend,
    get_uk_pay_comparison,
)
from bolster.data_sources.nisra.population import get_latest_population
from bolster.data_sources.nisra.population_projections import get_latest_projections
from bolster.data_sources.nisra.property_vacancy import (
    get_vacancy_rates,
    get_vacancy_rates_opendatani,
    get_vacancy_rates_pxstat,
)
from bolster.data_sources.nisra.public_expenditure import get_department_totals
from bolster.data_sources.nisra.public_expenditure import get_latest_data as nisra_public_expenditure_get_latest_data
from bolster.data_sources.nisra.pxstat import describe
from bolster.data_sources.nisra.quarterly_employment_survey import get_latest_qes
from bolster.data_sources.nisra.research_development import (
    get_berd_by_lgd,
    get_berd_by_sector,
    get_berd_employment,
    get_gerd,
    get_gerd_indicator,
)
from bolster.data_sources.nisra.school_leavers import get_latest_data as nisra_school_leavers_get_latest_data
from bolster.data_sources.nisra.teacher_vacancies_absence import (
    get_retired_teacher_cover_proportion,
    get_sickness_absence_by_duration,
    get_sickness_absence_by_school_type,
    get_sickness_absence_trend,
    get_substitution_costs,
    get_substitution_days_proportion,
    get_vacancies_by_grade,
    get_vacancies_by_school_type,
    get_vacancies_history_by_grade,
)
from bolster.data_sources.nisra.wellbeing import (
    get_latest_loneliness,
    get_latest_personal_wellbeing,
    get_latest_self_efficacy,
    get_wellbeing_summary,
)


def _describe_tables(description, _options):
    """A matrix description as two tables: its headline facts, and one row per category."""
    facts = {k: v for k, v in vars(description).items() if k != "dimensions"}
    return {"matrix": pd.DataFrame([facts]), "dimensions": description.dimensions}


SPECS = (
    Dataset(
        "births",
        get_latest_births,
        choices=(Choice("event_type", ["registration", "occurrence", "both"], default="both"),),
        help="NISRA Monthly Birth Registrations Statistics.",
        source="https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/births",
    ),
    Dataset(
        "business-register",
        get_latest_data,
        choices=(Choice("by", ["industry", "legal_status", "lgd"], param="level", default="industry"),),
        help="NI Business Register (IDBR) - annual VAT/PAYE registered business counts.",
    ),
    Dataset(
        "census-tenure",
        choices=(
            Choice(
                "table",
                {"history": get_household_tenure_history, "by-lgd": get_household_tenure_by_lgd},
                default="by-lgd",
            ),
        ),
        time=Time(param="year"),
        help="Census household tenure, including private renting, by district.",
        source="https://www.nisra.gov.uk/statistics/census",
    ),
    Dataset(
        "claimant-count",
        get_latest_claimant_count,
        choices=(Choice("by", ["headline", "age", "lgd", "pca", "ttwa"], param="breakdown", default="headline"),),
        help="NISRA Claimant Count statistics (UC + JSA).",
        source="https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/claimant-count",
    ),
    Dataset(
        "deaths",
        get_latest_deaths,
        choices=(
            Choice("by", ["totals", "demographics", "geography", "place", "all"], param="dimension", default="all"),
        ),
        help="NISRA Weekly Deaths Statistics.",
        source="https://www.nisra.gov.uk/statistics/death-statistics/weekly-death-registrations-northern-ireland",
    ),
    Dataset(
        "diagnostic-waiting-times",
        get_latest_diagnostic_waiting_times,
        time=Time(param="year"),
        help="NISRA Diagnostic Waiting Times Statistics.",
    ),
    Dataset(
        "direct-payments",
        choices=(Choice("table", {"trust": get_by_trust, "client-group": get_by_client_group}, default="trust"),),
        help="Quarterly Direct Payment statistics from the Department of Health.",
        source="https://www.health-ni.gov.uk/articles/direct-payments",
    ),
    Dataset(
        "drug-related-deaths",
        get_latest_drug_related_deaths,
        choices=(Choice("by", ["hsct", "lgd", "all"], param="dimension", default="all"),),
        help="NISRA Drug-Related and Drug Misuse Deaths Statistics.",
        source="https://www.nisra.gov.uk/statistics/cause-death/drug-related-deaths",
    ),
    Dataset(
        "gender-based-violence",
        choices=(
            Choice(
                "theme",
                {
                    "police_recorded_victims": get_police_recorded_victims,
                    "domestic_abuse_recorded": get_domestic_abuse_recorded,
                    "survey_experience": get_survey_experience,
                    "domestic_abuse_survey": get_domestic_abuse_survey,
                    "case_processing_times": get_case_processing_times,
                },
            ),
        ),
        time=Time(),
        help="Gender-based violence statistics for Northern Ireland.",
    ),
    Dataset(
        "health-visiting-reviews",
        choices=(
            Choice(
                "table",
                {
                    "outcomes": get_health_review_outcomes,
                    "quarterly": get_quarterly_on_time,
                    "outcomes-series": get_health_review_outcomes_series,
                    "quarterly-series": get_quarterly_on_time_series,
                },
                default="outcomes",
            ),
        ),
        time=Time(param="year"),
        help="Pre-school health visitor reviews in Northern Ireland.",
        source="https://www.health-ni.gov.uk/articles/health-review-statistics-pre-school-children",
    ),
    Dataset(
        "highest-qualification",
        choices=(
            Choice(
                "table",
                {
                    "levels": get_qualification_levels,
                    "participation": get_participation,
                    "level-2-3": get_qualified_level_2_3,
                },
                default="levels",
            ),
        ),
        help="Highest qualification level held and participation in education/training (LFS).",
        source="https://www.nisra.gov.uk/statistics/work-pay-and-benefits/labour-force-survey",
    ),
    Dataset(
        "hospital-activity",
        choices=(
            Choice(
                "table",
                {
                    "specialty": get_bed_activity_by_specialty,
                    "treatment-function": get_bed_activity_by_treatment_function,
                    "independent": get_independent_sector_activity,
                    "theatres": get_theatre_usage,
                },
                default="specialty",
            ),
        ),
        help="Inpatient and Day Case Activity in Northern Ireland.",
        source="https://www.health-ni.gov.uk/articles/inpatient-and-day-case-activity",
    ),
    Dataset(
        "household-income",
        get_gdhi_per_head,
        time=Time(param="year"),
        help="Gross disposable household income per head (GBP, current prices) for NI and the UK nations.",
    ),
    Dataset(
        "housing-indicators",
        choices=(
            Choice(
                "table",
                {
                    "cost-burden": get_housing_cost_burden,
                    "cost-burden-ni": get_housing_cost_burden_ni,
                    "stress": get_housing_stress,
                    "suitable": get_suitable_housing,
                },
                default="stress",
            ),
        ),
        time=Time(),
        help="District housing affordability and pressure indicators (PfG, via PxStat).",
    ),
    Dataset(
        "housing-statistics",
        get_dwelling_stock_by_tenure,
        time=Time(param="year"),
        help="NI Housing Statistics (DfC, annual): dwelling stock by tenure and district.",
        source="https://www.communities-ni.gov.uk/articles/northern-ireland-housing-statistics",
    ),
    Dataset(
        "labour-market",
        choices=(
            Choice(
                "by",
                {
                    "overview": get_latest_labour_market_overview,
                    "employment": get_latest_employment,
                    "economic_inactivity": get_latest_economic_inactivity,
                    "lgd": get_latest_employment_by_lgd,
                },
                default="all",
                all=True,
            ),
        ),
        help="NISRA Labour Force Survey Statistics.",
        source="https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare",
    ),
    Dataset(
        "mortgage-cases",
        choices=(
            Choice(
                "table",
                {"cases": get_mortgage_cases_by_lgd, "orders": get_mortgage_final_orders_by_lgd},
                default="cases",
            ),
        ),
        time=Time(param="year"),
        help="Annual High Court mortgage cases and final orders by district (NICTS).",
    ),
    Dataset(
        "nics-pay",
        choices=(
            Choice(
                "table",
                {
                    "pay-by-grade": get_pay_by_grade,
                    "trend": get_pay_trend,
                    "history": get_pay_history_by_grade,
                    "gender-gap": get_gender_pay_gap_by_grade,
                    "community-gap": get_community_background_pay_gap_by_grade,
                    "uk-comparison": get_uk_pay_comparison,
                },
                default="pay-by-grade",
            ),
        ),
        help="NI Civil Service pay statistics.",
        source="https://www.nisra.gov.uk/statistics/ni-civil-service-human-resources/pay-statistics",
    ),
    Dataset(
        "population",
        get_latest_population,
        choices=(
            Choice("area", ["all", "Northern Ireland", "Local Government Districts"], default="Northern Ireland"),
        ),
        time=Time(),
        help="NISRA Mid-Year Population Estimates.",
        source="https://www.nisra.gov.uk/statistics/people-and-communities/population",
    ),
    Dataset(
        "population-projections",
        get_latest_projections,
        time=Time(),
        help="NISRA Population Projections for Northern Ireland.",
    ),
    Dataset(
        "property-vacancy",
        choices=(
            Choice(
                "source",
                {
                    "combined": get_vacancy_rates,
                    "pxstat": get_vacancy_rates_pxstat,
                    "opendatani": get_vacancy_rates_opendatani,
                },
                default="combined",
            ),
        ),
        time=Time(),
        help="Quarterly property vacancy rates by district and sector (LPS).",
        source="https://www.opendatani.gov.uk/@land-property/quarterly-property-vacancy-rates-by-district-council-and-sector",
    ),
    Dataset(
        "public-expenditure",
        choices=(
            Choice(
                "table",
                {"departments": get_department_totals, "detail": nisra_public_expenditure_get_latest_data},
                default="detail",
            ),
        ),
        time=Time(),
        help="NISRA public expenditure — NI Executive spending by department and spending area.",
        source="https://www.nisra.gov.uk/statistics/business-economy-and-trade/ni-executive-spending",
    ),
    Dataset(
        "pxstat-describe",
        describe,
        arguments=("matrix",),
        post=_describe_tables,
        help="Describe one NISRA PxStat matrix.",
    ),
    Dataset(
        "quarterly-employment-survey",
        get_latest_qes,
        time=Time(),
        help="NISRA Quarterly Employment Survey (QES).",
        source="https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/quarterly-employment-survey",
    ),
    Dataset(
        "research-development",
        choices=(
            Choice(
                "table",
                {
                    "gerd": get_gerd,
                    "sector": get_berd_by_sector,
                    "lgd": get_berd_by_lgd,
                    "employment": get_berd_employment,
                    "indicator": get_gerd_indicator,
                },
                default="gerd",
            ),
        ),
        time=Time(param="year", default="latest"),
        help="NISRA Northern Ireland Research and Development (R&D) Survey.",
        source="https://www.nisra.gov.uk/statistics/business-statistics/research-and-development",
    ),
    Dataset(
        "school-leavers",
        nisra_school_leavers_get_latest_data,
        choices=(
            Choice("by", ["attainment", "destination", "equality", "all"], param="dimension", default="attainment"),
            Choice("geography", ["settlement", "lgd", "hsct", "aa", "dea"], default="settlement"),
        ),
        help="NISRA School Leavers Survey — attainment and destinations.",
        source="https://data.nisra.gov.uk/",
    ),
    Dataset(
        "teacher-vacancies-absence",
        choices=(
            Choice(
                "table",
                {
                    "vacancies": get_vacancies_by_school_type,
                    "vacancies-by-grade": get_vacancies_by_grade,
                    "vacancies-history": get_vacancies_history_by_grade,
                    "sickness-by-school-type": get_sickness_absence_by_school_type,
                    "sickness-trend": get_sickness_absence_trend,
                    "sickness-by-duration": get_sickness_absence_by_duration,
                    "substitution-costs": get_substitution_costs,
                    "substitution-days": get_substitution_days_proportion,
                    "retired-cover": get_retired_teacher_cover_proportion,
                },
                default="vacancies",
            ),
        ),
        help="Teacher vacancies, sickness absence and substitution costs.",
        source="https://www.education-ni.gov.uk/publications/teacher-workforce-statistics-202526",
    ),
    Dataset(
        "wellbeing",
        choices=(
            Choice(
                "by",
                {
                    "personal": get_latest_personal_wellbeing,
                    "loneliness": get_latest_loneliness,
                    "self-efficacy": get_latest_self_efficacy,
                    "summary": get_wellbeing_summary,
                },
                default="personal",
            ),
        ),
        time=Time(param="year"),
        help="NISRA Individual Wellbeing Statistics.",
    ),
    Dataset(
        "suicide-statistics",
        choices=(
            Choice(
                "table",
                accessors(
                    suicide_statistics,
                    {
                        "by-sex": "get_suicides_by_sex",
                        "by-sex-and-age": "get_suicides_by_sex_and_age",
                        "by-marital-status": "get_suicides_by_marital_status",
                        "rates": "get_suicide_rates",
                        "by-occurrence-year": "get_suicides_by_occurrence_year",
                        "median-days-to-register": "get_median_days_to_register",
                        "by-lgd": "get_suicides_by_lgd",
                        "by-hsc-trust": "get_suicides_by_hsc_trust",
                        "hsc-trust-rates": "get_hsc_trust_rates",
                        "by-constituency": "get_suicides_by_constituency",
                        "by-urban-rural": "get_suicides_by_urban_rural",
                        "by-deprivation": "get_suicides_by_deprivation",
                        "rates-by-deprivation": "get_suicide_rates_by_deprivation",
                        "by-method-and-sex": "get_suicides_by_method_and_sex",
                        "by-method-and-age": "get_suicides_by_method_and_age",
                        "by-method-and-hsc-trust": "get_suicides_by_method_and_hsc_trust",
                        "occurring": "get_suicides_by_occurrence",
                        "rates-registration-and-occurrence": "get_rates_by_registration_and_occurrence",
                        "notes": "get_publisher_notes",
                    },
                ),
                default="by-sex",
            ),
        ),
        time=Time(param="year"),
        notice=suicide_statistics.GUIDANCE_POINTER,
        help="NISRA suicide statistics for Northern Ireland.",
    ),
    Dataset(
        "annual-business-inquiry",
        choices=(
            Choice(
                "by",
                {
                    "sector": nisra_annual_business_inquiry.get_by_sector,
                    "sic2": nisra_annual_business_inquiry.get_by_sic2,
                },
                default="sector",
            ),
        ),
        time=Time(default="latest"),
        filters=(Filter("measure", "measure"),),
        help="NI Annual Business Inquiry (ABI) - turnover, purchases and approximate GVA by industry.",
        source="https://www.nisra.gov.uk/statistics/business-statistics/annual-business-inquiry",
    ),
    Dataset(
        "housing-stock",
        nisra_housing_stock.get_latest_housing_stock,
        choices=(Choice("geo", ["lgd", "ward", "soa"], default="lgd"),),
        time=Time(),
        help="NI Housing Stock Statistics (Department of Finance / Land and Property Services).",
        source="https://www.finance-ni.gov.uk/topics/housing-stock-statistics",
    ),
    Dataset(
        "respect-index",
        nisra_respect_index.get_latest_data,
        choices=(Choice("table", ["index", "questions"], default="index"),),
        time=Time(),
        filters=(Filter("group_type", "group_type"),),
        help="A Respect Index for Northern Ireland (Everyday Discrimination Scale).",
    ),
    Dataset(
        "work-quality",
        nisra_work_quality.get_latest_work_quality,
        time=Time(),
        filters=(Filter("indicator", "indicator"),),
        help="NISRA Work Quality Statistics for Northern Ireland.",
        source="https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/work-quality",
    ),
    Dataset(
        "housing-bulletin",
        nisra_housing_bulletin.get_latest_data,
        lists={"tables": nisra_housing_bulletin.list_tables},
        help="NI Housing Bulletin (DfC, quarterly).",
        source="https://www.communities-ni.gov.uk/articles/northern-ireland-housing-bulletin",
    ),
    Dataset(
        "racial-equality",
        nisra_racial_equality_indicators.get_latest_racial_equality_indicators,
        time=Time(),
        lists={"indicators": nisra_racial_equality_indicators.list_indicators},
        help="Racial Equality Indicators for Northern Ireland.",
    ),
    Dataset(
        "workless-households",
        nisra_workless_households.get_latest_data,
        time=Time(),
        lists={"tables": nisra_workless_households.list_tables},
        help="Working and workless households in Northern Ireland (LFS).",
    ),
    Dataset(
        "armed-forces-veterans",
        nisra_armed_forces_veterans.get_table,
        choices=(Choice("geography", ["NI", "LGD", "HSCT"]),),
        params=(Param("table", "table_number", default="AFV001"),),
        lists={"tables": nisra_armed_forces_veterans.list_tables},
        help="Census 2021: UK Armed Forces Veterans for Northern Ireland.",
        source="https://www.nisra.gov.uk/publications/census-2021-uk-armed-forces-veterans-for-northern-ireland",
    ),
    Dataset(
        "property-sales",
        choices=(
            Choice(
                "table",
                {
                    "sales-lgd": nisra_property_sales.get_verified_sales_by_lgd,
                    "sales-urban-rural": nisra_property_sales.get_verified_sales_by_urban_rural,
                    "prices-accommodation": nisra_property_sales.get_price_statistics_by_accommodation_type,
                    "prices-ward": nisra_property_sales.get_price_statistics_by_ward,
                    "prices-sale-type": nisra_property_sales.get_price_statistics_by_sale_type,
                },
                default="sales-lgd",
            ),
        ),
        help="NI property sales and price statistics.",
    ),
    Dataset(
        "school-enrolments",
        choices=(
            Choice(
                "table",
                {
                    "enrolments": nisra_school_enrolments.get_enrolments,
                    "equality": nisra_school_enrolments.get_equality_profile,
                    "provisional": nisra_school_enrolments.get_provisional_headlines,
                },
                default="enrolments",
            ),
        ),
        help="NI school enrolments.",
    ),
)
