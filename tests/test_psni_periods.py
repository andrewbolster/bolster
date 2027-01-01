"""Offline tests for the reporting-period helpers the PSNI workbook modules share."""

import datetime as dt

import pytest

from bolster.data_sources.psni import _periods as periods
from bolster.data_sources.psni import anti_social_behaviour as asb
from bolster.data_sources.psni import use_of_force as uof
from bolster.data_sources.psni._base import PSNIValidationError


class TestParsePeriodColumns:
    @pytest.mark.parametrize(
        "label",
        [
            "Mar '25 - Feb '26",
            "Mar 25 - Feb 26",
            "Mar’25 - Feb’26",
            "March 25-February 26",
            "  Mar '25 -Feb '26".strip(),
        ],
    )
    def test_reads_every_spelling_the_workbooks_use(self, label):
        assert periods.parse_period_columns(label) == (dt.date(2025, 3, 1), dt.date(2026, 2, 28))

    def test_the_end_is_the_last_day_of_the_month_including_leap_years(self):
        assert periods.parse_period_columns("Mar '23 - Feb '24")[1] == dt.date(2024, 2, 29)

    @pytest.mark.parametrize(
        "label", ["Policing district", "Total", "2025/26", "Xyz '25 - Feb '26", "Mar '25 - Xyz '26", ""]
    )
    def test_anything_else_is_none(self, label):
        assert periods.parse_period_columns(label) is None


class TestPeriodType:
    @pytest.mark.parametrize(
        ("start", "end", "expected"),
        [
            (dt.date(2025, 4, 1), dt.date(2026, 3, 31), "financial_year"),
            (dt.date(2025, 3, 1), dt.date(2026, 2, 28), "rolling_12_months"),
            (dt.date(2025, 1, 1), dt.date(2025, 12, 31), "rolling_12_months"),
            (dt.date(2025, 4, 1), dt.date(2025, 11, 30), "financial_year_to_date"),
            (dt.date(2025, 4, 1), dt.date(2025, 4, 30), "financial_year_to_date"),
        ],
    )
    def test_labels(self, start, end, expected):
        assert periods.period_type(start, end) == expected
        assert expected in periods.PERIOD_TYPES

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            (dt.date(2026, 1, 1), dt.date(2026, 3, 31)),  # three months not starting in April
            (dt.date(2024, 4, 1), dt.date(2026, 3, 31)),  # twenty-four months
            (dt.date(2025, 4, 1), dt.date(2026, 4, 30)),  # thirteen months
        ],
    )
    def test_anything_else_is_refused_not_labelled(self, start, end):
        with pytest.raises(PSNIValidationError, match="Unrecognised period"):
            periods.period_type(start, end)


def test_month_arithmetic():
    assert periods.month_end(2024, 2) == dt.date(2024, 2, 29)
    assert periods.month_end(2025, 12) == dt.date(2025, 12, 31)
    assert periods.months_between(dt.date(2025, 4, 1), dt.date(2026, 3, 31)) == 12
    assert periods.months_between(dt.date(2025, 4, 15), dt.date(2025, 4, 30)) == 1


def test_both_modules_label_the_same_period_the_same_way():
    """The bug in #2549: a March to February run was ``rolling_12_months`` in one module and ``rolling_mar_feb`` in the other."""
    start, end = dt.date(2025, 3, 1), dt.date(2026, 2, 28)
    assert asb.period_type is uof.period_type is periods.period_type
    assert uof.period_type(start, end) == asb.period_type(start, end) == "rolling_12_months"
