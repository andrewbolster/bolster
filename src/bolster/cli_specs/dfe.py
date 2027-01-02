"""Dataset specs for `bolster dfe`."""

from bolster.cli_spec import Choice, Dataset
from bolster.data_sources.dfe.further_education_outcomes import (
    get_leaver_outcomes,
    get_leavers_working_by_lgd,
    get_work_quality_indicators,
)
from bolster.data_sources.dfe.higher_education_enrolments import get_ni_domiciled_enrolments, get_ni_hei_enrolments
from bolster.data_sources.dfe.higher_education_qualifications import (
    get_ni_domiciled_qualifications,
    get_ni_hei_qualifications,
)

SPECS = (
    Dataset(
        "enrolments",
        choices=(
            Choice(
                "table",
                {"ni-domiciled": get_ni_domiciled_enrolments, "ni-heis": get_ni_hei_enrolments},
                default="ni-domiciled",
            ),
        ),
        help="Enrolments at UK Higher Education Institutions: NI Analysis.",
        source="https://www.economy-ni.gov.uk/articles/higher-education-enrolments",
    ),
    Dataset(
        "further-education-outcomes",
        choices=(
            Choice(
                "table",
                {
                    "outcomes": get_leaver_outcomes,
                    "lgd": get_leavers_working_by_lgd,
                    "work-quality": get_work_quality_indicators,
                },
                default="outcomes",
            ),
        ),
        help="Further Education Outcomes: what college leavers went on to do.",
        source="https://www.economy-ni.gov.uk/publications/further-education-outcomes-202425",
    ),
    Dataset(
        "qualifications",
        choices=(
            Choice(
                "table",
                {"ni-domiciled": get_ni_domiciled_qualifications, "ni-heis": get_ni_hei_qualifications},
                default="ni-domiciled",
            ),
        ),
        help="Qualifications gained at UK Higher Education Institutions: NI Analysis.",
        source="https://www.economy-ni.gov.uk/articles/higher-education-qualifications",
    ),
)
