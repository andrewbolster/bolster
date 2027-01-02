"""The shared period grammar: parsing, containment and row selection."""

import datetime as dt

import pandas as pd
import pytest

from bolster.utils.periods import (
    Period,
    PeriodError,
    PeriodNotPublished,
    available_periods,
    parse_period,
    select_rows,
)

D = dt.date


@pytest.mark.parametrize(
    ("text", "kind", "start", "end", "label"),
    [
        ("2025", "year", D(2025, 1, 1), D(2025, 12, 31), "2025"),
        ("2025Q3", "quarter", D(2025, 7, 1), D(2025, 9, 30), "2025Q3"),
        ("2025-q1", "quarter", D(2025, 1, 1), D(2025, 3, 31), "2025Q1"),
        ("2026-10", "month", D(2026, 10, 1), D(2026, 10, 31), "2026-10"),
        ("2024-02", "month", D(2024, 2, 1), D(2024, 2, 29), "2024-02"),
        ("2025-03-07", "date", D(2025, 3, 7), D(2025, 3, 7), "2025-03-07"),
        ("2023/24", "span", D(2023, 4, 1), D(2024, 3, 31), "2023/24"),
        ("2023/2024", "span", D(2023, 4, 1), D(2024, 3, 31), "2023/24"),
        (" 2025 ", "year", D(2025, 1, 1), D(2025, 12, 31), "2025"),
    ],
)
def test_parse(text, kind, start, end, label):
    assert parse_period(text) == Period(start, end, kind, label)


def test_a_span_can_be_an_academic_year():
    p = parse_period("2023/24", span_start_month=9)
    assert (p.start, p.end) == (D(2023, 9, 1), D(2024, 8, 31))


def test_century_boundary_span():
    assert parse_period("1999/00").end == D(2000, 3, 31)


@pytest.mark.parametrize("bad", ["", "abc", "2025Q5", "2025-13", "2023-24", "2023/25", "2025-02-30", "25", "2025/"])
def test_malformed_periods_raise(bad):
    with pytest.raises(PeriodError):
        parse_period(bad)


def test_a_dataset_can_restrict_the_kinds_it_takes():
    assert parse_period("2025", kinds=("year",)).kind == "year"
    with pytest.raises(PeriodError, match="takes year"):
        parse_period("2025Q3", kinds=("year",))


def test_contains_is_interval_containment():
    assert parse_period("2025").contains(parse_period("2025Q3"))
    assert parse_period("2025Q3").contains(parse_period("2025-08"))
    assert not parse_period("2025Q3").contains(parse_period("2025"))
    assert not parse_period("2025-03").contains(parse_period("2025-04"))


@pytest.fixture
def weekly():
    ends = pd.to_datetime(["2025-02-28", "2025-03-07", "2025-03-14", "2025-03-28", "2025-04-04"])
    return pd.DataFrame({"week_ending": ends, "deaths": [1, 2, 3, 4, 5]})


def test_a_coarser_period_selects_the_finer_rows_inside_it(weekly):
    assert list(select_rows(weekly, "week_ending", "2025-03")["deaths"]) == [2, 3, 4]
    assert len(select_rows(weekly, "week_ending", "2025")) == 5
    assert list(select_rows(weekly, "week_ending", "2025-03-07")["deaths"]) == [2]


def test_all_and_latest_and_defaults(weekly):
    assert select_rows(weekly, "week_ending", "all") is weekly
    assert list(select_rows(weekly, "week_ending", "latest")["deaths"]) == [5]
    assert list(select_rows(weekly, "week_ending", None, default="latest")["deaths"]) == [5]
    assert select_rows(weekly, "week_ending") is weekly


def test_from_and_to_give_an_inclusive_range(weekly):
    got = select_rows(weekly, "week_ending", from_="2025-03", to="2025-03-14")
    assert list(got["deaths"]) == [2, 3]
    assert list(select_rows(weekly, "week_ending", from_="2025-03-28")["deaths"]) == [4, 5]


def test_period_and_range_conflict_and_backwards_range(weekly):
    with pytest.raises(PeriodError, match="not both"):
        select_rows(weekly, "week_ending", "2025", from_="2025-01")
    with pytest.raises(PeriodError, match="after"):
        select_rows(weekly, "week_ending", from_="2025-04", to="2025-03")


def test_an_unpublished_period_is_an_error_that_lists_what_exists(weekly):
    with pytest.raises(PeriodNotPublished, match=r"2030 is not published; available: 2025-02-28, .*2025-04-04"):
        select_rows(weekly, "week_ending", "2030")


def test_long_availability_lists_are_abbreviated():
    df = pd.DataFrame({"year": range(2000, 2020)})
    with pytest.raises(PeriodNotPublished, match=r"2000, 2001, 2002, \.\.\., 2017, 2018, 2019"):
        select_rows(df, "year", "2030")


def test_integer_year_columns_and_quarter_labels_and_spans():
    years = pd.DataFrame({"year": [2022, 2023, 2024], "v": [1, 2, 3]})
    assert list(select_rows(years, "year", "2023")["v"]) == [2]
    assert list(select_rows(years, "year", from_="2023")["v"]) == [2, 3]
    quarters = pd.DataFrame({"q": ["2024Q1", "2024Q2", "2025Q1"], "v": [1, 2, 3]})
    assert list(select_rows(quarters, "q", "2024")["v"]) == [1, 2]
    spans = pd.DataFrame({"fy": ["2022/23", "2023/24"], "v": [1, 2]})
    assert list(select_rows(spans, "fy", "2023/24")["v"]) == [2]
    assert list(select_rows(spans, "fy", "latest")["v"]) == [2]


def test_a_year_row_is_not_selected_by_a_finer_period():
    years = pd.DataFrame({"year": [2024, 2025]})
    with pytest.raises(PeriodNotPublished):
        select_rows(years, "year", "2025Q3")


def test_available_periods_are_canonical_and_ordered(weekly):
    assert available_periods(weekly, "week_ending")[0] == "2025-02-28"
    mixed = pd.DataFrame({"q": ["2024-Q2", "2024Q1", "2024Q2"]})
    assert available_periods(mixed, "q") == ["2024Q1", "2024Q2"]


def test_a_non_period_column_is_reported():
    with pytest.raises(PeriodError, match="not a recognisable period"):
        select_rows(pd.DataFrame({"name": ["Belfast"]}), "name", "2025")


def test_empty_frame_is_returned_unchanged_not_an_error():
    empty = pd.DataFrame({"year": pd.Series([], dtype=int)})
    assert select_rows(empty, "year", "2025").empty
