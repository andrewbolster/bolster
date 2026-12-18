"""Tests for the shared JSON-stat reader (offline, cubes built in code)."""

import numpy as np
import pandas as pd
import pytest

from bolster.data_sources import _jsonstat as js
from tests.jsonstat_fixtures import build_cube

DIMS = {
    "S": ("Statistic", {"S1": "Index", "S2": "Change"}),
    "T": ("Time", {"2026-Q1": "2026-Q1", "2026-Q2": "2026-Q2"}),
    "G": ("Geo", {"IE": "Ireland", "EA": "Euro area"}),
}
VALUES = {("S1", "2026-Q1", "IE"): 100.0, ("S1", "2026-Q2", "IE"): 101.5, ("S2", "2026-Q2", "EA"): 0.0}


@pytest.mark.parametrize("sparse", [False, True])
def test_flattens_both_value_layouts(sparse):
    cube = build_cube(DIMS, VALUES, status={("S1", "2026-Q2", "IE"): "p"}, sparse=sparse)
    frame = js.parse_jsonstat(cube)
    assert len(frame) == 8
    assert {"S", "S_label", "T", "T_label", "G", "G_label", "value", "flag"} <= set(frame.columns)
    row = frame[(frame["S"] == "S1") & (frame["T"] == "2026-Q2") & (frame["G"] == "IE")].iloc[0]
    assert row["value"] == 101.5 and row["flag"] == "p" and row["G_label"] == "Ireland"
    assert frame["value"].isna().sum() == 5  # blank cells are NaN, and a genuine 0.0 stays 0.0
    assert (frame["value"] == 0).sum() == 1
    assert frame.attrs["dimension_labels"] == {"S": "Statistic", "T": "Time", "G": "Geo"}
    assert frame["flag"].notna().sum() == 1


def test_without_status_has_no_flags():
    assert js.parse_jsonstat(build_cube(DIMS, VALUES))["flag"].isna().all()


def test_select_by_code_label_and_dimension_label():
    cube = build_cube(DIMS, VALUES)
    frame = js.parse_jsonstat(cube, {"Geo": "Ireland", "S": ["S1"], "T": ["2026-Q2"]})
    assert len(frame) == 1 and frame["value"].iloc[0] == 101.5
    both = js.parse_jsonstat(cube, {"G": ["IE", "Euro area"]})
    assert set(both["G"]) == {"IE", "EA"}


def test_units_column_when_dimension_carries_units():
    cube = build_cube(DIMS, VALUES, units={"S": {"S1": "Base 2015=100", "S2": "%"}})
    frame = js.parse_jsonstat(cube)
    assert set(frame.loc[frame["S"] == "S2", "unit"]) == {"%"}


def test_unknown_dimension_and_category_list_what_exists():
    cube = build_cube(DIMS, VALUES)
    with pytest.raises(js.JsonStatError, match="No dimension 'X'.*Geo"):
        js.parse_jsonstat(cube, {"X": "a"})
    with pytest.raises(js.JsonStatError, match="no category 'FR'.*IE \\(Ireland\\)"):
        js.parse_jsonstat(cube, {"G": "FR"})


def test_not_a_cube():
    with pytest.raises(js.JsonStatError, match="Not a JSON-stat dataset"):
        js.parse_jsonstat({"nope": 1})
    with pytest.raises(js.JsonStatError, match="Not a JSON-stat dataset"):
        js.parse_jsonstat(None)


def test_dict_index_and_missing_labels():
    cube = build_cube(DIMS, VALUES)
    cube["dimension"]["G"]["category"]["index"] = {"IE": 1, "EA": 0}
    del cube["dimension"]["G"]["category"]["label"]
    cube["dimension"]["T"]["category"].pop("label")
    frame = js.parse_jsonstat(cube)
    assert list(frame["G"].unique()) == ["EA", "IE"] and list(frame["G_label"].unique()) == ["EA", "IE"]


def test_available_elides_long_lists():
    assert js.available(["a", "b"]) == "['a', 'b']"
    text = js.available([str(i) for i in range(100)])
    assert "(100 in total)" in text and "'99'" in text and "'50'" not in text


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["2026-10"], "2026-10-01"),
        (["2026Q3"], "2026-07-01"),
        (["2025H1", "2025H2"], "2025-01-01"),
        (["2025"], "2025-01-01"),
    ],
)
def test_period_to_date(values, expected):
    dates = js.period_to_date(pd.Series(values))
    assert dates.iloc[0] == pd.Timestamp(expected)
    if values[-1] == "2025H2":
        assert dates.iloc[-1] == pd.Timestamp("2025-07-01")


def test_period_to_date_rejects_mixed_and_unknown():
    with pytest.raises(js.JsonStatError, match="Mixed period formats"):
        js.period_to_date(pd.Series(["2026-10", "2026Q3"]))
    with pytest.raises(js.JsonStatError, match="Unrecognised period"):
        js.period_to_date(pd.Series(["Oct 2026"]))


def test_snake():
    assert js.snake("Type of Residential Property") == "type_of_residential_property"
    assert js.snake("Geopolitical entity (reporting)") == "geopolitical_entity_reporting"


def test_dense_ignores_empty_status():
    assert np.array_equal(js._dense(None, [2], None, object), np.array([None, None], dtype=object))
