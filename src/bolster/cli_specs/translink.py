"""Dataset specs for `bolster translink`."""

from bolster.cli_spec import Dataset
from bolster.data_sources.translink.departures import get_direct_journeys
from bolster.data_sources.translink.stops import find_stop_fuzzy
from bolster.data_sources.translink.vehicles import get_live_vehicles

SPECS = (
    Dataset(
        "find-stop",
        find_stop_fuzzy,
        arguments=("query",),
        help="Fuzzy-search for a Translink stop by name, entirely locally.",
    ),
    Dataset(
        "route",
        get_direct_journeys,
        arguments=("origin", "destination"),
        help="Show next N direct journeys between two stops.",
    ),
    Dataset("vehicles", get_live_vehicles, help="Show live Translink vehicle positions from the VMI feed."),
)
