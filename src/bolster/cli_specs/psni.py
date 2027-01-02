"""Dataset specs for `bolster psni`."""

from bolster.cli_spec import Choice, Dataset, Time
from bolster.data_sources.psni import motoring_offences as psni_motoring_offences
from bolster.data_sources.psni.breath_tests import (
    get_annual_by_reason,
    get_annual_by_result,
    get_annual_totals,
    get_by_day_of_week,
    get_by_month,
    get_by_time_of_day,
)
from bolster.data_sources.psni.crime_statistics import get_historical_crime_statistics
from bolster.data_sources.psni.road_safety_partnership import (
    get_annual_summary,
    get_detections,
    get_detections_by_camera_type,
    get_detections_by_district,
    get_hourly_profile,
    get_offender_demographics,
    get_speed_distribution,
)
from bolster.data_sources.psni.security_situation import (
    get_deaths,
    get_district_breakdown,
    get_firearms_and_explosives_finds,
    get_paramilitary_style_attacks,
    get_security_related_incidents,
    get_terrorism_act_arrests,
)

SPECS = (
    Dataset(
        "breath-tests",
        choices=(
            Choice(
                "table",
                {
                    "totals": get_annual_totals,
                    "result": get_annual_by_result,
                    "reason": get_annual_by_reason,
                    "month": get_by_month,
                    "day-of-week": get_by_day_of_week,
                    "time-of-day": get_by_time_of_day,
                },
                default="totals",
            ),
        ),
        help="PSNI Preliminary Breath Tests Statistics.",
        source="https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/motoring-offence-statistics",
    ),
    Dataset("crime", get_historical_crime_statistics, help="PSNI historical crime statistics (Apr 2001–Dec 2021)."),
    Dataset(
        "road-safety",
        choices=(
            Choice(
                "by",
                {
                    "annual": get_annual_summary,
                    "district": get_detections_by_district,
                    "camera-type": get_detections_by_camera_type,
                    "speed": get_speed_distribution,
                    "demographics": get_offender_demographics,
                    "hourly": get_hourly_profile,
                    "detections": get_detections,
                },
                default="annual",
            ),
        ),
        time=Time(param="year"),
        help="NI Road Safety Partnership safety camera detections.",
    ),
    Dataset(
        "security-situation",
        choices=(
            Choice(
                "table",
                {
                    "deaths": get_deaths,
                    "incidents": get_security_related_incidents,
                    "paramilitary": get_paramilitary_style_attacks,
                    "finds": get_firearms_and_explosives_finds,
                    "terrorism-act": get_terrorism_act_arrests,
                    "district": get_district_breakdown,
                },
                default="deaths",
            ),
        ),
        help="PSNI Security Situation Statistics.",
        source="https://www.psni.police.uk/official-statistics/security-situation-statistics",
    ),
    Dataset(
        "motoring-offences",
        psni_motoring_offences.get_latest_data,
        time=Time(),
        lists={"tables": psni_motoring_offences.list_tables},
        help="PSNI Motoring Offences Statistics.",
    ),
)
