"""Dataset specs for `bolster dfe`."""

from functools import partial

from bolster.cli_spec import Choice, Dataset, Param, Time
from bolster.data_sources.dfe import apprenticeships_ni as ani
from bolster.data_sources.dfe import higher_level_apprenticeships as dfe_higher_level_apprenticeships
from bolster.data_sources.dfe import traineeships_ni as tni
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
    Dataset(
        "apprenticeships-ni",
        choices=(
            Choice(
                "table",
                {
                    "lgd": ani.get_occupancy_by_lgd,
                    "assembly-area": ani.get_occupancy_by_assembly_area,
                    "lgd-by-type": ani.get_by_lgd_and_type,
                    "stem": ani.get_stem_by_sex,
                    "bulletin-starts-level": ani.get_bulletin_starts_by_level,
                    "bulletin-starts-provider": ani.get_bulletin_starts_by_provider,
                    "bulletin-quarterly": ani.get_participants_by_quarter,
                    "bulletin-lgd": ani.get_participants_by_lgd,
                    "bulletin-constituency": ani.get_participants_by_constituency,
                },
                default="lgd",
            ),
        ),
        help="Apprenticeships NI occupancy, STEM and bulletin statistics.",
    ),
    Dataset(
        "traineeships-ni",
        choices=(
            Choice(
                "table",
                {
                    "starts-college": partial(tni.get_starts_by, "college"),
                    "starts-sex": partial(tni.get_starts_by, "sex"),
                    "starts-age-group": partial(tni.get_starts_by, "age_group"),
                    "starts-stem": partial(tni.get_starts_by, "stem"),
                    "starts-deprivation": partial(tni.get_starts_by, "deprivation"),
                    "starts-lgd": partial(tni.get_starts_by, "lgd"),
                    "starts-programme-length": partial(tni.get_starts_by, "programme_length"),
                    "participants-sex": partial(tni.get_participants_by, "sex"),
                    "participants-lgd": partial(tni.get_participants_by, "lgd"),
                    "participants-dependants": partial(tni.get_participants_by, "dependants"),
                    "participants-disability": partial(tni.get_participants_by, "disability"),
                    "participants-ethnicity": partial(tni.get_participants_by, "ethnicity"),
                    "participants-marital-status": partial(tni.get_participants_by, "marital_status"),
                    "participants-religion-brought-up": partial(tni.get_participants_by, "religion_brought_up"),
                    "participants-religious-belief": partial(tni.get_participants_by, "religious_belief"),
                    "participants-sexual-orientation": partial(tni.get_participants_by, "sexual_orientation"),
                    "leaving-reasons": tni.get_leaving_reasons,
                    "performance": tni.get_performance_rates,
                    "performance-vocational": tni.get_vocational_performance_rates,
                    "performance-essential-skills": tni.get_essential_skills_performance,
                    "tables": tni.list_tables,
                },
                default="starts-sex",
            ),
        ),
        time=Time(param="academic_year"),
        help="Traineeships NI starts, participants, leaving reasons and performance.",
    ),
    Dataset(
        "apprenticeships",
        dfe_higher_level_apprenticeships.get_table,
        params=(Param("table", "table_id", default="A2"),),
        lists={"tables": dfe_higher_level_apprenticeships.list_tables},
        help="Higher Level Apprenticeships (HLA) in Higher Education Institutions NI.",
        source="https://www.economy-ni.gov.uk/articles/higher-level-apprenticeships-northern-ireland-heis-statistical-fact-sheets",
    ),
)
