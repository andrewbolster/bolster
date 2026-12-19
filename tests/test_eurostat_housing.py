"""Tests for the Eurostat housing module (offline cubes built in code, one live smoke test)."""

import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import eurostat_housing as es
from bolster.utils.cache import DownloadError
from tests.jsonstat_fixtures import build_cube, serve_json

HPI_UNIT_LABELS = {code: label for code, (_, label) in es.HPI_UNITS.items()}
GEOS = {"EU27_2020": "European Union", "IE": "Ireland", "UK": "United Kingdom"}


def _hpi(unit_labels=None, geos=None):
    dims = {
        "freq": ("Time frequency", {"Q": "Quarterly"}),
        "purchase": ("Purchases", dict(es.PURCHASES)),
        "unit": ("Unit of measure", unit_labels or HPI_UNIT_LABELS),
        "geo": ("Geopolitical entity (reporting)", geos or GEOS),
        "time": ("Time", {"2026-Q1": "2026-Q1", "2026-Q2": "2026-Q2"}),
    }
    values = {}
    for unit, level in (("I15_Q", 205.0), ("I25_Q", 104.0), ("RCH_Q", 0.5), ("RCH_A", 6.0)):
        values[("Q", "TOTAL", unit, "IE", "2026-Q2")] = level
        values[("Q", "TOTAL", unit, "EU27_2020", "2026-Q2")] = level - 1
        values[("Q", "TOTAL", unit, "IE", "2026-Q1")] = level - 2
    status = {("Q", "TOTAL", "RCH_A", "IE", "2026-Q2"): "p", ("Q", "DW_NEW", "RCH_A", "UK", "2026-Q2"): "|N"}
    status = {key: flag for key, flag in status.items() if key[3] in (geos or GEOS)}
    return build_cube(dims, values, status=status, sparse=True)


def _rent(unit_labels=None, item_label="Actual rental payments made for housing"):
    unit_labels = unit_labels or {code: label for code, (_, label) in es.RENT_UNITS.items()}
    dims = {
        "freq": ("Time frequency", {"M": "Monthly"}),
        "unit": ("Unit of measure", unit_labels),
        "coicop18": ("COICOP 2018", {"CP041": item_label}),
        "geo": ("Geopolitical entity (reporting)", {"IE": "Ireland", "EA": "Euro area"}),
        "time": ("Time", {"2026-10": "2026-10", "2026-11": "2026-11"}),
    }
    values = {("M", "RCH_A", "CP041", "IE", "2026-11"): 6.7, ("M", "I15", "CP041", "IE", "2026-11"): 187.45}
    return build_cube(dims, values, status={("M", "RCH_A", "CP041", "IE", "2026-11"): "e"}, sparse=True)


def _overburden():
    dims = {
        "freq": ("Time frequency", {"A": "Annual"}),
        "unit": ("Unit of measure", {"PC": "Percentage"}),
        "rskpovth": ("Risk of poverty threshold", {"TOTAL": "Total"}),
        "age": ("Age class", {"TOTAL": "Total"}),
        "sex": ("Sex", {"T": "Total"}),
        "geo": ("Geopolitical entity (reporting)", {"IE": "Ireland", "EU27_2020": "European Union", "DE": "Germany"}),
        "time": ("Time", {"2024": "2024", "2025": "2025"}),
    }
    values = {
        ("A", "PC", "TOTAL", "TOTAL", "T", "IE", "2025"): 5.3,
        ("A", "PC", "TOTAL", "TOTAL", "T", "EU27_2020", "2025"): 7.6,
    }
    status = {("A", "PC", "TOTAL", "TOTAL", "T", "EU27_2020", "2025"): "e"}
    return build_cube(dims, values, status=status, sparse=True)


@pytest.fixture
def served(tmp_path):
    def _served(**payloads):
        return serve_json(es, tmp_path, {f"/{dataset}?": payload for dataset, payload in payloads.items()})

    return _served


class TestHousePriceIndex:
    def test_long_frame_with_flags(self, served):
        with served(prc_hpi_q=_hpi()):
            frame = es.get_house_price_index(["IE", "EU27_2020", "UK"])
        assert list(frame.columns) == es.HPI_COLUMNS
        assert set(frame["measure"]) == {"index_2015_100", "index_2025_100", "change_q_pct", "change_a_pct"}
        ie = frame[(frame["area_code"] == "IE") & (frame["purchase_code"] == "TOTAL") & (frame["period"] == "2026Q2")]
        annual = ie[ie["measure"] == "change_a_pct"].iloc[0]
        assert (annual["value"], annual["flag"], annual["area"], annual["unit"]) == (
            6.0,
            "p",
            "Ireland",
            "Annual rate of change",
        )
        assert annual["date"] == pd.Timestamp("2026-04-01")
        assert ie[ie["measure"] == "index_2015_100"]["flag"].isna().all()
        flagged = frame[frame["flag"] == "|N"]
        assert len(flagged) == 1 and flagged["value"].isna().all()  # not for publication: no value, flag kept
        assert frame.loc[(frame["area_code"] == "UK") & (frame["period"] == "2026Q2"), "value"].isna().all()

    def test_selection_period_and_url(self, served):
        with served(prc_hpi_q=_hpi()) as mocked:
            frame = es.get_house_price_index(["IE"], ["TOTAL"], period="2026Q2", force_refresh=True)
        assert set(frame["area_code"]) == {"IE"} and set(frame["period"]) == {"2026Q2"}
        url = mocked.call_args.args[0]
        assert (
            url.startswith(f"{es.API_URL}/prc_hpi_q?format=JSON&lang=EN&")
            and "geo=IE" in url
            and "purchase=TOTAL" in url
        )
        assert mocked.call_args.kwargs["force_refresh"] is True

    def test_errors(self, served):
        with pytest.raises(es.EurostatNotFoundError, match="Unsupported area.*'XX'"):
            es.get_house_price_index(["XX"])
        with pytest.raises(es.EurostatNotFoundError, match="Unsupported purchase"):
            es.get_house_price_index(purchases=["BOGUS"])
        with (
            served(prc_hpi_q=_hpi()),
            pytest.raises(es.EurostatNotFoundError, match="no period '2030Q1'.*2026Q1.*2026Q2"),
        ):
            es.get_house_price_index(["IE"], period="2030Q1")
        with (
            served(prc_hpi_q=_hpi(geos={"IE": "Ireland"})),
            pytest.raises(es.EurostatNotFoundError, match="no area.*'DE'"),
        ):
            es.get_house_price_index(["IE", "DE"])
        wrong = {**HPI_UNIT_LABELS, "RCH_A": "Annual change"}
        with (
            served(prc_hpi_q=_hpi(unit_labels=wrong)),
            pytest.raises(es.EurostatError, match="unit RCH_A is 'Annual change'"),
        ):
            es.get_house_price_index(["IE"])


class TestRentalHicp:
    def test_values_and_flags(self, served):
        with served(prc_hicp_minr=_rent()):
            frame = es.get_rental_hicp(["IE", "EA"])
            one = es.get_rental_hicp(["IE"], period="2026-11")
        assert list(frame.columns) == es.RENT_COLUMNS
        annual = one[one["measure"] == "change_a_pct"].iloc[0]
        assert (annual["value"], annual["flag"], annual["period"]) == (6.7, "e", "2026-11")
        assert frame.loc[frame["area_code"] == "EA", "value"].isna().all()

    def test_item_and_unit_checks(self, served):
        with (
            served(prc_hicp_minr=_rent(item_label="Rents")),
            pytest.raises(es.EurostatError, match="item CP041 is 'Rents'"),
        ):
            es.get_rental_hicp(["IE"])
        with (
            served(
                prc_hicp_minr=_rent(
                    unit_labels={"I15": "Index, 2015=100", "I25": "x", "RCH_A": "Annual rate of change"}
                )
            ),
            pytest.raises(es.EurostatError, match="unit I25"),
        ):
            es.get_rental_hicp(["IE"])
        with served(prc_hicp_minr=_rent()), pytest.raises(es.EurostatNotFoundError, match="no period"):
            es.get_rental_hicp(["IE"], period="1990-01")


class TestOverburden:
    def test_values(self, served):
        with served(ilc_lvho07a=_overburden()):
            frame = es.get_housing_cost_overburden(["IE", "EU27_2020", "DE"])
            one = es.get_housing_cost_overburden(["IE"], period="2025")
        assert list(frame.columns) == es.OVERBURDEN_COLUMNS
        assert one["overburden_rate_pct"].tolist() == [5.3]
        eu = frame[(frame["area_code"] == "EU27_2020") & (frame["period"] == "2025")].iloc[0]
        assert (eu["overburden_rate_pct"], eu["flag"]) == (7.6, "e")
        assert frame.loc[frame["area_code"] == "DE", "overburden_rate_pct"].isna().all()
        assert one["date"].iloc[0] == pd.Timestamp("2025-01-01")


class TestFetch:
    def test_api_error_payload(self, tmp_path):
        path = Path(tmp_path) / "e.json"
        path.write_text(json.dumps({"error": [{"status": 404, "label": "ERR_NOT_FOUND"}]}), encoding="utf-8")
        with (
            patch.object(es, "download_file", return_value=path),
            pytest.raises(es.EurostatError, match="ERR_NOT_FOUND"),
        ):
            es.get_house_price_index(["IE"])

    def test_not_json_and_not_a_cube(self, tmp_path):
        path = Path(tmp_path) / "e.json"
        path.write_text("<html>", encoding="utf-8")
        with patch.object(es, "download_file", return_value=path), pytest.raises(es.EurostatError, match="not JSON"):
            es.get_house_price_index(["IE"])
        path.write_text(json.dumps({"hello": 1}), encoding="utf-8")
        with (
            patch.object(es, "download_file", return_value=path),
            pytest.raises(es.EurostatError, match="Not a JSON-stat"),
        ):
            es.get_house_price_index(["IE"])

    def test_download(self, tmp_path):
        with patch.object(es._downloader, "download", return_value=tmp_path / "x") as mocked:
            assert es.download_file("https://example/x", force_refresh=True) == tmp_path / "x"
        assert mocked.call_args.kwargs["force_refresh"] is True
        with (
            patch.object(es._downloader, "download", side_effect=DownloadError("503")),
            pytest.raises(es.EurostatError, match="503"),
        ):
            es.download_file("https://example/x")


@pytest.mark.integration
class TestLiveSmoke:
    """Real Eurostat tables: labels as documented, rates consistent with indices, UK absent after its last release."""

    def test_series(self):
        hpi = es.get_house_price_index(["IE", "EU27_2020", "UK"], ["TOTAL"])
        ie = hpi[(hpi["area_code"] == "IE")]
        index = ie[ie["measure"] == "index_2015_100"].set_index("period")["value"]
        annual = ie[ie["measure"] == "change_a_pct"].set_index("period")["value"]
        latest = index.dropna().index[-1]
        prior = f"{int(latest[:4]) - 1}{latest[4:]}"
        assert abs((index[latest] / index[prior] - 1) * 100 - annual[latest]) < 0.15
        uk = hpi[(hpi["area_code"] == "UK") & (hpi["measure"] == "index_2015_100")]
        assert uk["value"].notna().any() and uk["value"].isna().any()
        rent = es.get_rental_hicp(["IE", "EA"])
        assert rent.loc[rent["measure"] == "index_2015_100", "value"].dropna().between(40, 400).all()
        overburden = es.get_housing_cost_overburden(["IE", "EU27_2020"])
        assert overburden["overburden_rate_pct"].dropna().between(0, 40).all()
