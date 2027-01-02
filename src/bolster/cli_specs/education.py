"""Dataset specs for `bolster education`."""

from bolster.cli_spec import Dataset, Time
from bolster.data_sources.education_suspensions import get_latest_suspensions

SPECS = (
    Dataset(
        "suspensions",
        get_latest_suspensions,
        time=Time(),
        help="NI Pupil Suspensions and Expulsions (Department of Education).",
        source="https://www.education-ni.gov.uk/articles/pupil-suspensions-and-expulsions",
    ),
)
