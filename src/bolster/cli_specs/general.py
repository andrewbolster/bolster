"""Dataset specs for `bolster `."""

from bolster.cli_spec import Choice, Dataset, Time
from bolster.data_sources.boe_mortgage_market import get_mortgage_approvals, get_quoted_mortgage_rates
from bolster.data_sources.dva import get_latest_driver_tests, get_latest_theory_tests, get_latest_vehicle_tests
from bolster.data_sources.hmrc_property_transactions import get_property_transactions

SPECS = (
    Dataset(
        "boe-mortgage-market",
        choices=(
            Choice("table", {"approvals": get_mortgage_approvals, "rates": get_quoted_mortgage_rates}, default="rates"),
        ),
        time=Time(),
        help="Bank of England quoted mortgage rates and mortgage approvals (UK).",
        source="https://www.bankofengland.co.uk/boeapps/database/",
    ),
    Dataset(
        "dva",
        choices=(
            Choice(
                "test_type",
                {
                    "vehicle": get_latest_vehicle_tests,
                    "driver": get_latest_driver_tests,
                    "theory": get_latest_theory_tests,
                },
                default="all",
                all=True,
            ),
        ),
        time=Time(param="year"),
        help="DVA (Driver & Vehicle Agency) Monthly Test Statistics.",
        source="https://www.infrastructure-ni.gov.uk/publications/type/statistics",
    ),
    Dataset(
        "hmrc-property-transactions",
        get_property_transactions,
        choices=(Choice("property_type", ["non_residential", "residential"]),),
        time=Time(),
        help="HMRC monthly property transactions of GBP 40,000 or more (UK and nations).",
        source="https://www.gov.uk/government/statistics/monthly-property-transactions-completed-in-the-uk-with-value-40000-or-above",
    ),
)
