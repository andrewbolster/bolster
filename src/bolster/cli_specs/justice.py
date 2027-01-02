"""Dataset specs for `bolster justice`."""

from bolster.cli_spec import Choice, Dataset, Time
from bolster.data_sources.justice.reoffending import (
    get_reoffending_by_age_gender,
    get_reoffending_by_disposal,
    get_reoffending_by_offence_category,
    get_reoffending_rates,
)
from bolster.data_sources.justice.yja_workload import (
    get_children_in_custody_by_age,
    get_custody_population,
    get_latest_data,
    get_pace_conversion,
    get_referrals_by_area,
    get_referrals_by_type,
    get_referrals_summary,
)

SPECS = (
    Dataset(
        "reoffending",
        choices=(
            Choice(
                "table",
                {
                    "age-gender": get_reoffending_by_age_gender,
                    "disposal": get_reoffending_by_disposal,
                    "offence": get_reoffending_by_offence_category,
                    "rates": get_reoffending_rates,
                },
                default="rates",
            ),
        ),
        help="Adult and youth one-year proven reoffending rates for NI.",
        source="https://www.justice-ni.gov.uk/publications/adult-and-youth-reoffending-northern-ireland-202324-cohort",
    ),
    Dataset(
        "yja-workload",
        choices=(
            Choice(
                "table",
                {
                    "referral-types": get_referrals_by_type,
                    "areas": get_referrals_by_area,
                    "custody-age": get_children_in_custody_by_age,
                    "custody-population": get_custody_population,
                    "pace": get_pace_conversion,
                    "all": get_latest_data,
                    "referrals": get_referrals_summary,
                },
                default="referrals",
            ),
        ),
        time=Time(param="year"),
        help="Youth Justice Agency annual workload statistics for NI.",
        source="https://www.justice-ni.gov.uk/publications/youth-justice-agency-annual-workload-statistics-2025-26",
    ),
)
