"""Dataset specs for `bolster dfc`."""

from bolster.cli_spec import Choice, Dataset, Filter, Release, Time, accessors
from bolster.data_sources.dfc import family_resources_survey as frs
from bolster.data_sources.dfc import gambling_licensing as dfc_gambling_licensing
from bolster.data_sources.dfc import pension_credit_takeup as pc

SPECS = (
    Dataset(
        "frs",
        choices=(
            Choice(
                "table",
                accessors(
                    frs,
                    {
                        "food-security-region": "get_food_security_by_region",
                        "food-security-composition": "get_food_security_by_composition",
                        "food-security-disability": "get_food_security_by_disability",
                        "food-security-state-support": "get_food_security_by_state_support",
                        "food-security-tenure": "get_food_security_by_tenure",
                        "income-sources": "get_income_sources",
                        "state-support-country": "get_state_support_by_country",
                        "state-support-trend": "get_state_support_trend",
                        "tenure-trend": "get_tenure_trend",
                        "tenure-district": "get_tenure_by_district",
                        "housing-cost-burden": "get_housing_cost_burden",
                        "carers": "get_carer_prevalence",
                        "disability": "get_disability_prevalence",
                        "disability-district": "get_disability_by_district",
                    },
                ),
                default="food-security-region",
            ),
        ),
        help="Family Resources Survey: food security, income, housing and disability.",
    ),
    Dataset(
        "pension-credit-takeup",
        choices=(
            Choice(
                "table",
                {
                    **accessors(
                        pc,
                        {
                            "national": "get_national_take_up",
                            "family-type": "get_take_up_by_family_type",
                            "age": "get_take_up_by_age",
                            "lgd": "get_take_up_by_lgd",
                            "unclaimed-bands": "get_unclaimed_amount_bands",
                        },
                    ),
                    "tables": pc.list_tables,
                },
                default="national",
            ),
        ),
        time=Time(param="year"),
        help="Pension Credit take-up in Northern Ireland.",
    ),
    Dataset(
        "gambling",
        choices=(
            Choice(
                "table",
                {"licences": dfc_gambling_licensing.get_licences, "industry": dfc_gambling_licensing.get_industry},
                default="licences",
            ),
        ),
        filters=(
            Filter("category", "category", list=dfc_gambling_licensing.list_categories),
            Filter("series", "series", list=dfc_gambling_licensing.list_series),
        ),
        release=Release(
            "release_year",
            list=dfc_gambling_licensing.list_releases,
            everything=dfc_gambling_licensing.get_all_releases,
        ),
        help="Northern Ireland gambling licensing and industry data.",
        source="https://www.communities-ni.gov.uk/topics/betting-gaming-lotteries-and-amusements",
    ),
)
