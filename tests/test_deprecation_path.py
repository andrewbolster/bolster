"""Offline tests for the replacement forms and FutureWarnings of the planned breaking changes (#2489, #2490)."""

import warnings

import numpy as np
import pandas as pd
import pytest

from bolster.data_sources import ni_house_price_index as hpi
from bolster.data_sources.dfe import higher_education_enrolments as enrolments
from bolster.data_sources.nisra import births
from bolster.utils.geography import UnknownLGDError

# --- births ---------------------------------------------------------------------------------------------------


def _births_frame(offset):
    months = pd.to_datetime(["2024-01-01", "2024-02-01"])
    return pd.DataFrame(
        {
            "month": list(months) * 3,
            "sex": ["Persons", "Persons", "Male", "Male", "Female", "Female"],
            "births": [10 + offset, 20 + offset, 5 + offset, 12 + offset, 5, 8],
        },
        index=[4, 2, 0, 5, 3, 1],  # the parser leaves a non-default index; the original must keep it
    )


@pytest.fixture
def both(monkeypatch):
    data = {"registration": _births_frame(0), "occurrence": _births_frame(1)}
    monkeypatch.setattr(births, "_download_latest", lambda force_refresh: "unused.xlsx")

    def fake_parse(path, event_type="both"):
        return data if event_type == "both" else data[event_type]

    monkeypatch.setattr(births, "parse_births_file", fake_parse)
    return data


class TestBirths:
    def test_default_call_warns_once_and_still_returns_the_dict(self, both):
        with pytest.warns(FutureWarning, match="get_latest_births_frame") as record:
            result = births.get_latest_births()
        assert len(record) == 1
        assert "not before 0.14.0" in str(record[0].message)
        assert record[0].filename == __file__  # attributed to the caller
        assert isinstance(result, dict) and result is both

    @pytest.mark.parametrize("event_type", ["both", "registration", "occurrence"])
    def test_explicit_event_type_never_warns(self, both, event_type):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            result = births.get_latest_births(event_type=event_type)
        assert isinstance(result, dict) if event_type == "both" else result.equals(both[event_type])

    def test_frame_stacks_both_event_types_and_reconciles_to_the_dict(self, both):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            frame = births.get_latest_births_frame()
        assert list(frame.columns) == ["month", "sex", "births", "event_type"]
        assert len(frame) == sum(len(v) for v in both.values())
        for name, original in both.items():
            part = frame[frame["event_type"] == name].drop(columns="event_type").reset_index(drop=True)
            assert part.equals(original.reset_index(drop=True))
        assert frame["event_type"].iloc[0] == "registration"
        assert frame.groupby("event_type")["births"].sum().to_dict() == {
            name: int(v["births"].sum()) for name, v in both.items()
        }

    @pytest.mark.parametrize("event_type", ["registration", "occurrence"])
    def test_frame_for_one_event_type_adds_the_column(self, both, event_type):
        frame = births.get_latest_births_frame(event_type=event_type)
        assert list(frame.columns) == ["month", "sex", "births", "event_type"]
        assert (frame["event_type"] == event_type).all()
        assert frame.drop(columns="event_type").equals(both[event_type])

    def test_sentinel_repr(self):
        assert repr(births._UNSET) == "<default 'both'>"


# --- NI house price index ---------------------------------------------------------------------------------------


LGDS = ["Antrim and Newtownabbey", "Belfast", "Armagh City, Banbridge and Craigavon"]


@pytest.fixture
def wide():
    rng = np.random.default_rng(0)
    frame = pd.DataFrame(
        {
            "Period": pd.PeriodIndex(["2005Q1", "2005Q2", "2005Q3"], freq="Q-DEC"),
            "Year": [2005, 2005, 2005],
            "Quarter": ["Q1", "Q2", "Q3"],
        }
    )
    for lgd in LGDS:
        frame[(lgd, "Index")] = rng.uniform(60, 120, 3)
        frame[(lgd, "Price")] = rng.uniform(90_000, 250_000, 3)
    return frame


@pytest.fixture
def tables(monkeypatch, wide):
    monkeypatch.setattr(hpi, "get_all_tables", lambda force_refresh=False: {"Table 5": wide})
    return wide


class TestHpiByLgd:
    def test_wide_function_warns_once_and_is_unchanged(self, tables):
        before = tables.copy()
        with pytest.warns(FutureWarning, match="get_hpi_by_lgd_long") as record:
            result = hpi.get_hpi_by_lgd()
        assert len(record) == 1 and "not before 0.14.0" in str(record[0].message)
        assert record[0].filename == __file__
        assert result is tables and result.equals(before) and list(result.columns) == list(before.columns)

    def test_long_frame_does_not_warn_and_reconciles_every_wide_cell(self, tables):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            long = hpi.get_hpi_by_lgd_long()
        cells = [c for c in tables.columns if isinstance(c, tuple)]
        assert list(long.columns) == ["period", "lgd", "lgd_code", "measure", "value"]
        assert len(long) == len(tables) * len(cells)
        assert long["value"].notna().sum() == tables[cells].notna().sum().sum()
        assert long["lgd_code"].tolist()[:2] == ["N09000001"] * 2
        assert set(long["measure"]) == {"Index", "Price"}
        for _, row in tables.iterrows():
            for lgd, measure in cells:
                hit = long[(long["period"] == row["Period"]) & (long["lgd"] == lgd) & (long["measure"] == measure)]
                assert len(hit) == 1 and hit["value"].iloc[0] == row[(lgd, measure)]
        assert (long.groupby("lgd")["lgd_code"].nunique() == 1).all()

    def test_long_frame_order_is_quarter_then_district_then_measure(self, tables):
        long = hpi.get_hpi_by_lgd_long()
        assert long["period"].iloc[:6].eq(tables["Period"].iloc[0]).all()
        assert long[["lgd", "measure"]].iloc[:6].apply(tuple, axis=1).tolist() == [
            (lgd, m) for lgd in LGDS for m in ("Index", "Price")
        ]

    def test_an_unknown_district_raises_rather_than_losing_its_code(self, tables):
        tables[("Atlantis", "Index")] = 1.0
        with pytest.raises(UnknownLGDError):
            hpi.get_hpi_by_lgd_long()


# --- HE enrolments: Open University copies -----------------------------------------------------------------------


@pytest.fixture
def he_table(tmp_path):
    rows = [
        ["Table 1: Example", None, None, None],
        [None, None, None, None],
        [None, "First Degree", None, "Total"],
        [None, "NI", "OU(1)", "NI HEIs (incl. NI OU)"],
        ["Mode and Year", "NI", "OU(1)", "NI HEIs (incl. NI OU)"],
        ["Full-time", None, None, None],
        ["2020/21", 10, 20, 30],
        ["Source: Example", None, None, None],
    ]
    path = tmp_path / "t.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame(rows).to_excel(writer, sheet_name="Sheet1", header=False, index=False)
    return enrolments._parse_wide_table(path, "Sheet1")


def test_he_open_university_copies_are_trailing_and_identical(he_table):
    present = [o for o in enrolments._OPEN_UNIVERSITY_COLUMNS if o in he_table.columns]
    assert present  # the fixture really exercises the copy
    for old in present:
        assert he_table[old].equals(he_table[enrolments._OPEN_UNIVERSITY_COLUMNS[old]])
    assert list(he_table.columns[-len(present) :]) == [enrolments._OPEN_UNIVERSITY_COLUMNS[o] for o in present]
    assert he_table.columns.get_loc("year_start") == len(he_table.columns) - len(present) - 1
