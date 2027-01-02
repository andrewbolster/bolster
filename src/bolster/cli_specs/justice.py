"""Dataset specs for `bolster justice`."""

from functools import partial

from bolster.cli_spec import Choice, Dataset, Time, accessors
from bolster.data_sources.justice import legal_aid as justice_legal_aid
from bolster.data_sources.justice import pbni_caseload as justice_pbni_caseload
from bolster.data_sources.justice import youth_engagement as ye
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
    Dataset(
        "youth-engagement",
        choices=(
            Choice(
                "table",
                {
                    **accessors(
                        ye,
                        {
                            "referrals": "get_referral_outcomes",
                            "referrals-gender": "get_referral_outcomes_by_gender",
                            "referrals-age": "get_referral_outcomes_by_age",
                            "other-outcome-reasons": "get_other_outcome_reasons",
                            "clinic-outcomes": "get_clinic_outcomes",
                            "clinic-outcomes-gender": "get_clinic_outcomes_by_gender",
                            "clinic-outcomes-age": "get_clinic_outcomes_by_age",
                            "removal-reasons": "get_removal_reasons",
                            "stage-durations": "get_stage_durations",
                            "legal-representation": "get_legal_representation",
                            "victim-involvement": "get_victim_involvement",
                            "checks": "get_consistency_checks",
                            "tables": "list_tables",
                        },
                    ),
                    "survey-young-person": partial(ye.get_clinic_survey, respondent="young_person"),
                    "survey-parent-carer": partial(ye.get_clinic_survey, respondent="parent_carer"),
                },
                default="referrals",
            ),
        ),
        time=Time(param="year"),
        help="Youth Justice Agency youth engagement clinics and referrals.",
    ),
    Dataset(
        "legal-aid",
        justice_legal_aid.get_latest_data,
        choices=(
            Choice(
                "measure",
                [
                    "applications_granted",
                    "authorised_expenditure",
                    "expenditure_by_provider_and_service",
                    "civil_applications_by_nature",
                    "civil_expenditure_by_nature",
                    "children_order_applications",
                    "children_order_expenditure",
                    "taxed_expenditure",
                    "civil_taxed_expenditure_by_nature",
                    "registered_providers",
                    "expenditure_by_provider_type",
                    "firms_by_lgd",
                    "applications_by_lgd",
                    "applications_by_deprivation",
                ],
                default="applications_granted",
            ),
        ),
        time=Time(param="year"),
        lists={"tables": justice_legal_aid.list_tables},
        help="Legal aid statistics for Northern Ireland (applications granted and expenditure).",
        source="https://www.justice-ni.gov.uk/topics/legal-aid-statistics",
    ),
    Dataset(
        "pbni-caseload",
        justice_pbni_caseload.get_latest_data,
        choices=(Choice("frequency", ["annual", "quarterly"], default="annual"),),
        lists={"dimensions": justice_pbni_caseload.list_dimensions},
        help="PBNI: Probation Board NI caseload statistics.",
        source="https://www.gov.uk/government/statistics/probation-board-ni-annual-caseload",
    ),
)
