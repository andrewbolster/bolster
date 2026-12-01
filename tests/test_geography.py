"""Tests for bolster.utils.geography (offline, plus one live smoke test)."""

import json
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.utils import geography
from bolster.utils.cache import DownloadError
from bolster.utils.geography import (
    LGDS,
    LGDBoundaryError,
    UnknownLGDError,
    get_lgd_boundaries,
    lgd_code,
    lgd_name,
)


def _feature(code, name):
    return {
        "type": "Feature",
        "properties": {"LAD24CD": code, "LAD24NM": name, "FID": 1},
        "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
    }


def _ons_payload(drop=0, extra=True):
    feats = [_feature(d.code, d.name) for d in LGDS][::-1][: len(LGDS) - drop]
    if extra:
        feats.append(_feature("E06000001", "Hartlepool"))
    return json.dumps({"type": "FeatureCollection", "features": feats}).encode()


@pytest.fixture
def fake_download(tmp_path):
    def make(payload):
        path = tmp_path / "ons.json"
        path.write_bytes(payload)
        return patch.object(geography._downloader, "download", return_value=path)

    return make


def test_table_is_the_eleven_districts():
    assert [d.code for d in LGDS] == [f"N09{i:06d}" for i in range(1, 12)]
    assert len({d.name for d in LGDS}) == 11


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Armagh City, Banbridge and Craigavon", "N09000002"),
        ("armagh city banbridge & craigavon", "N09000002"),
        ("ARMAGH CITY, BANBRIDGE & CRAIGAVON", "N09000002"),
        ("Armagh, Banbridge & Craigavon", "N09000002"),
        ("Newry, Mourne and Down", "N09000010"),
        ("Newry Mourne & Down", "N09000010"),
        ("newry, mourne & down", "N09000010"),
        ("Ards & North Down", "N09000011"),
        ("Ards and North Down", "N09000011"),
        ("  Belfast ", "N09000003"),
        ("Belfast City", "N09000003"),
        ("Lisburn & Castlereagh City", "N09000007"),
        ("Derry & Strabane", "N09000005"),
        ("mid   ulster", "N09000009"),
    ],
)
def test_lgd_code_matching(text, expected):
    assert lgd_code(text) == expected


@pytest.mark.parametrize("bad", ["", "Newry", "Armagh", "Dublin", "Mid", None, 5])
def test_lgd_code_unknown_raises(bad):
    with pytest.raises(UnknownLGDError):
        lgd_code(bad)


def test_every_name_and_short_name_roundtrips():
    for d in LGDS:
        assert lgd_code(d.name) == d.code
        assert lgd_code(d.short_name) == d.code
        assert lgd_name(d.code) == d.name
        assert lgd_name(d.code.lower(), short=True) == d.short_name


@pytest.mark.parametrize("bad", ["N09000012", "E06000001", "", None])
def test_lgd_name_unknown_raises(bad):
    with pytest.raises(UnknownLGDError):
        lgd_name(bad)


def test_psni_map_uses_shared_codes():
    from bolster.data_sources.psni._base import LGD_CODES

    assert sorted(LGD_CODES.values()) == [d.code for d in LGDS]
    assert LGD_CODES["Belfast City"] == "N09000003"
    assert LGD_CODES["Ards & North Down"] == "N09000011"


def test_boundaries_filters_and_renames(fake_download):
    with fake_download(_ons_payload()):
        geo = get_lgd_boundaries()
    assert geo["type"] == "FeatureCollection"
    assert [f["properties"] for f in geo["features"]] == [{"code": d.code, "name": d.name} for d in LGDS]
    assert all(f["geometry"]["type"] == "Polygon" for f in geo["features"])


@pytest.mark.parametrize("payload", [_ons_payload(drop=1), b"<html>down</html>", b'{"error": {"code": 400}}'])
def test_boundaries_bad_response_raises_naming_url(fake_download, payload):
    with fake_download(payload), pytest.raises(LGDBoundaryError, match="FeatureServer/0/query"):
        get_lgd_boundaries()


def test_boundaries_wrong_code_set_raises(fake_download):
    data = json.loads(_ons_payload())
    data["features"][0]["properties"]["LAD24CD"] = "N09000099"
    with fake_download(json.dumps(data).encode()), pytest.raises(LGDBoundaryError, match="differ"):
        get_lgd_boundaries()


def test_boundaries_retries_once_with_refresh_on_stale_cache(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_bytes(b"nope")
    good = tmp_path / "good.json"
    good.write_bytes(_ons_payload())
    with patch.object(geography._downloader, "download", side_effect=[bad, good]) as dl:
        assert len(get_lgd_boundaries()["features"]) == 11
    assert dl.call_args_list[1].kwargs["force_refresh"] is True


def test_boundaries_download_error_names_url():
    with (
        patch.object(geography._downloader, "download", side_effect=DownloadError("boom")),
        pytest.raises(LGDBoundaryError, match="FeatureServer/0/query"),
    ):
        get_lgd_boundaries()


def test_choropleth_maps_keys_to_codes(fake_download):
    with fake_download(_ons_payload()):
        fig = geography.plot_lgd_choropleth({"Belfast": 1.0, "Newry Mourne & Down": 2.0, "N09000001": 3.0})
    assert list(fig.data[0].locations) == ["N09000003", "N09000010", "N09000001"]


def test_cli_writes_geojson(fake_download, tmp_path):
    out = tmp_path / "lgd.geojson"
    with fake_download(_ons_payload()):
        result = CliRunner().invoke(cli, ["nisra", "lgd-boundaries", "--output", str(out)])
    assert result.exit_code == 0, result.output
    assert len(json.loads(out.read_text())["features"]) == 11


def test_cli_reports_boundary_error(fake_download):
    with fake_download(b"nope"):
        result = CliRunner().invoke(cli, ["nisra", "lgd-boundaries"])
    assert result.exit_code != 0
    assert "FeatureServer" in result.output


@pytest.mark.integration
def test_live_ons_matches_nisra_pxstat():
    from bolster.data_sources.nisra.pxstat import read_dataset

    df = read_dataset("C21008LGD")
    nisra = set(map(tuple, df[["LGD2014", "Local Government District"]].drop_duplicates().to_numpy()))
    ons = {
        (f["properties"]["code"], f["properties"]["name"]) for f in get_lgd_boundaries(force_refresh=True)["features"]
    }
    assert ons == nisra == {(d.code, d.name) for d in LGDS}
