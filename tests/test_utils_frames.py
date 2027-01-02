"""Offline tests for the shared DataFrame helpers."""

import pandas as pd
import pytest

from bolster.utils.frames import require_value


class _Missing(Exception):
    pass


@pytest.fixture
def frame():
    return pd.DataFrame({"period": ["2025Q1", "2025Q2", "2025Q2"], "n": [1, 2, 3]})


def test_none_returns_the_same_frame(frame):
    assert require_value(frame, "period", None, what="Demo", error_cls=_Missing) is frame


def test_keeps_the_matching_rows_with_a_fresh_index(frame):
    out = require_value(frame, "period", "2025Q2", what="Demo", error_cls=_Missing)
    assert out["n"].tolist() == [2, 3]
    assert out.index.tolist() == [0, 1]


def test_missing_value_lists_the_sorted_published_values(frame):
    with pytest.raises(_Missing) as exc:
        require_value(frame, "period", "2024Q4", what="Demo", error_cls=_Missing)
    assert str(exc.value) == "Demo has no data for '2024Q4'; published: ['2025Q1', '2025Q2']"


def test_wording_can_be_matched_to_the_caller(frame):
    with pytest.raises(_Missing, match=r"Demo has no period for 'x'; published years: \['2025Q1', '2025Q2'\]"):
        require_value(
            frame, "period", "x", what="Demo", error_cls=_Missing, noun="period", available_label="published years"
        )


def test_numeric_values(frame):
    nums = pd.DataFrame({"year": [2023, 2024]})
    assert require_value(nums, "year", 2024, what="Demo", error_cls=_Missing)["year"].tolist() == [2024]
    with pytest.raises(_Missing, match=r"published: \[2023, 2024\]"):
        require_value(nums, "year", 2022, what="Demo", error_cls=_Missing)
