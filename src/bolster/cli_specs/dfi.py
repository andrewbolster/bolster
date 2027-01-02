"""Dataset specs for `bolster dfi`."""

from bolster.cli_spec import Choice, Dataset, Filter, Time
from bolster.data_sources.dfi import ev_attitudes as dfi_ev_attitudes
from bolster.data_sources.dfi.mais3_road_casualties import (
    get_admissions_by_road_user_and_severity,
    get_admissions_by_severity,
    get_by_age,
    get_by_age_and_sex,
    get_by_road_user,
    get_by_sex,
    get_mais3_vs_police,
    get_road_user_comparison,
    get_rolling_average_by_age,
    get_rolling_average_by_road_user,
    get_rolling_average_by_severity,
)

SPECS = (
    Dataset(
        "mais3-road-casualties",
        choices=(
            Choice(
                "table",
                {
                    "vs-police": get_mais3_vs_police,
                    "severity": get_admissions_by_severity,
                    "sex": get_by_sex,
                    "age": get_by_age,
                    "road-user": get_by_road_user,
                    "road-user-comparison": get_road_user_comparison,
                    "age-sex": get_by_age_and_sex,
                    "road-user-severity": get_admissions_by_road_user_and_severity,
                    "rolling-severity": get_rolling_average_by_severity,
                    "rolling-age": get_rolling_average_by_age,
                    "rolling-road-user": get_rolling_average_by_road_user,
                },
                default="vs-police",
            ),
        ),
        help="Clinically seriously injured (MAIS 3+) road casualties.",
        source="https://www.infrastructure-ni.gov.uk/articles/clinically-serious-injured-mais-3-road-casualties-northern-ireland",
    ),
    Dataset(
        "ev-attitudes",
        choices=(
            Choice(
                "table",
                {
                    "car-access": dfi_ev_attitudes.get_car_access,
                    "ev-ownership": dfi_ev_attitudes.get_ev_ownership,
                    "purchase-likelihood": dfi_ev_attitudes.get_purchase_likelihood,
                    "purchase-timing": dfi_ev_attitudes.get_purchase_timing,
                    "encouragers": dfi_ev_attitudes.get_encouragers,
                    "discouragers": dfi_ev_attitudes.get_discouragers,
                    "charge-point-distance": dfi_ev_attitudes.get_charge_point_distance,
                },
                default="purchase-likelihood",
            ),
        ),
        time=Time(param="survey_year"),
        filters=(Filter("breakdown", "breakdown"),),
        help="DfI Electric Vehicle Attitudes survey.",
    ),
)
