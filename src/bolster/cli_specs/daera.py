"""Dataset specs for `bolster daera`."""

from bolster.cli_spec import Choice, Dataset, Release, Time
from bolster.data_sources.daera_air_quality import get_all_pollutants, get_no2, get_pm10, get_pm25

SPECS = (
    Dataset(
        "air-quality",
        choices=(
            Choice(
                "pollutant",
                {"no2": get_no2, "pm10": get_pm10, "pm25": get_pm25, "all": get_all_pollutants},
                default="all",
            ),
        ),
        time=Time(),
        release=Release("year"),
        help="NI Air Quality statistics.",
    ),
)
