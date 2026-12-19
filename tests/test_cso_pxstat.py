"""Tests for the CSO PxStat JSON-stat client (offline, cubes built in code)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from bolster.data_sources import cso_pxstat as cso
from bolster.utils.cache import DownloadError
from tests.jsonstat_fixtures import build_cube, serve_json

ROLE = {"time": ["TLIST(M1)"], "metric": ["STATISTIC"]}
DIMS = {
    "STATISTIC": ("Statistic", {"HPM09C01": "Index", "HPM09C04": "12m change"}),
    "TLIST(M1)": ("Month", {"202509": "2025 September", "202510": "2025 October"}),
    "C1": ("Type of Residential Property", {"-": "National", "05": "Dublin"}),
}
UNITS = {"STATISTIC": {"HPM09C01": "Base 2015=100", "HPM09C04": "%"}}


def cube(**kwargs):
    values = {("HPM09C01", "202510", "-"): 211.1, ("HPM09C01", "202509", "-"): 210.2, ("HPM09C04", "202510", "-"): 4.4}
    values = {(a, b, c): v for (a, b, c), v in values.items()}
    return build_cube(DIMS, values, units=UNITS, role=ROLE, **kwargs)


@pytest.fixture
def served(tmp_path):
    return lambda payload, matrix="HPM09": serve_json(cso, tmp_path, {f"/{matrix}/": payload})


class TestPeriodCode:
    @pytest.mark.parametrize(
        ("code", "freq", "expected"),
        [("202610", "M", "2026-10"), ("20263", "Q", "2026Q3"), ("20252", "H", "2025H2"), ("2025", "A", "2025")],
    )
    def test_formats(self, code, freq, expected):
        assert cso.period_code(code, freq) == expected

    @pytest.mark.parametrize(("code", "freq"), [("2026", "M"), ("2026Q3", "Q"), ("25", "A")])
    def test_bad_codes(self, code, freq):
        with pytest.raises(cso.CSOError, match="Unexpected"):
            cso.period_code(code, freq)


class TestReadCube:
    def test_tidy_frame(self, served):
        with served(cube()):
            frame = cso.read_cube("HPM09")
        assert len(frame) == 8
        assert {"statistic", "statistic_label", "unit", "period", "value"} <= set(frame.columns)
        assert {"type_of_residential_property", "type_of_residential_property_code"} <= set(frame.columns)
        assert "flag" not in frame.columns
        assert frame.attrs["updated"].startswith("2026-12-16")
        row = frame[
            (frame["statistic"] == "HPM09C01")
            & (frame["period"] == "2025-10")
            & (frame["type_of_residential_property_code"] == "-")
        ]
        assert row["value"].iloc[0] == 211.1 and row["unit"].iloc[0] == "Base 2015=100"
        assert frame["value"].isna().sum() == 5

    def test_select_and_force_refresh_passthrough(self, served):
        with served(cube()) as mocked:
            frame = cso.read_cube("HPM09", {"Type of Residential Property": "National"}, force_refresh=True)
        assert len(frame) == 4
        assert mocked.call_args.kwargs["force_refresh"] is True
        assert mocked.call_args.args[0].endswith("/HPM09/JSON-stat/2.0/en")

    def test_unknown_category_is_not_found(self, served):
        with served(cube()), pytest.raises(cso.CSONotFoundError, match="HPM09.*no category 'Cork'.*Dublin"):
            cso.read_cube("HPM09", {"Type of Residential Property": "Cork"})

    def test_rejection_page_is_a_domain_error(self, tmp_path):
        path = Path(tmp_path) / "x.json"
        path.write_text("<html>Request Rejected</html>", encoding="utf-8")
        with patch.object(cso, "download_file", return_value=path), pytest.raises(cso.CSOError, match="unknown cube"):
            cso.read_cube("NOPE")

    def test_missing_roles(self, served):
        payload = cube()
        del payload["role"]
        with served(payload), pytest.raises(cso.CSOError, match="lacks metric or time roles"):
            cso.read_cube("HPM09")

    def test_unrecognised_time_dimension(self, served):
        payload = cube()
        payload["role"] = {"time": ["C1"], "metric": ["STATISTIC"]}
        with served(payload), pytest.raises(cso.CSOError, match="unrecognised time dimension"):
            cso.read_cube("HPM09")


class TestRequireUnits:
    def test_accepts_and_rejects(self, served):
        with served(cube()):
            frame = cso.read_cube("HPM09")
        cso.require_units(frame, {"HPM09C01": "Base 2015=100", "HPM09C04": "%"}, "HPM09")
        with pytest.raises(cso.CSOError, match="expected 'Base 2005=100'"):
            cso.require_units(frame, {"HPM09C01": "Base 2005=100"}, "HPM09")
        with pytest.raises(cso.CSOError, match="HPM09C99"):
            cso.require_units(frame, {"HPM09C99": "%"}, "HPM09")


class TestDownload:
    def test_returns_cached_path(self, tmp_path):
        with patch.object(cso._downloader, "download", return_value=tmp_path / "x") as mocked:
            assert cso.download_file("https://example/x", force_refresh=True) == tmp_path / "x"
        assert mocked.call_args.kwargs["force_refresh"] is True

    def test_http_403_is_a_domain_error(self):
        with (
            patch.object(cso._downloader, "download", side_effect=DownloadError("403 Forbidden")),
            pytest.raises(cso.CSOError, match="403"),
        ):
            cso.download_file("https://example/RIQ02/CSV/1.0/en")


def test_payload_roundtrip_is_json(tmp_path):
    assert json.loads(json.dumps(cube()))["id"][0] == "STATISTIC"
