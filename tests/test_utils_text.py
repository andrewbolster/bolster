"""Unit tests for bolster.utils.text — no network required."""

import pandas as pd
import pytest

from bolster.utils.text import (
    clean_column_name,
    clean_label,
    collapse_whitespace,
    financial_year_label,
    parse_financial_year,
)


class TestCleanColumnName:
    def test_simple_combination(self):
        assert clean_column_name("First degree NI") == "first_degree_ni"

    def test_parens_and_digits(self):
        assert clean_column_name("OU(1)") == "ou_1"

    def test_collapses_internal_whitespace_runs(self):
        assert clean_column_name("Postgraduate  Total") == "postgraduate_total"

    def test_strips_leading_and_trailing_punctuation(self):
        assert clean_column_name("  %Total%  ") == "total"

    def test_non_string_input(self):
        assert clean_column_name(2024) == "2024"

    def test_already_clean_input_is_idempotent(self):
        assert clean_column_name("already_clean") == "already_clean"


class TestFinancialYearLabel:
    @pytest.mark.parametrize(
        ("start", "expected"),
        [
            (2025, "2025/26"),
            (2024, "2024/25"),
            (2023, "2023/24"),
            (2018, "2018/19"),
            (1999, "1999/00"),
            (2099, "2099/00"),
        ],
    )
    def test_label(self, start, expected):
        assert financial_year_label(start) == expected


class TestParseFinancialYear:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("2025-26", ("2025/26", 2025)),
            ("2025/26", ("2025/26", 2025)),
            (" 2025/26\n", ("2025/26", 2025)),
            ("1999-00", ("1999/00", 1999)),
            ("2099/00", ("2099/00", 2099)),
        ],
    )
    def test_accepts(self, value, expected):
        assert parse_financial_year(value) == expected

    @pytest.mark.parametrize("value", ["2025", "FY25", "2025/2026", "25/26", "", None, 2025, "2025 / 26", "x2025/26"])
    def test_rejects_unrecognised(self, value):
        with pytest.raises(ValueError, match="Unrecognised financial year label"):
            parse_financial_year(value)

    @pytest.mark.parametrize("value", ["2025-27", "2025/25", "2025/24"])
    def test_rejects_non_consecutive(self, value):
        with pytest.raises(ValueError, match="does not span consecutive years"):
            parse_financial_year(value)

    @pytest.mark.parametrize("start", [1999, 2018, 2024, 2099])
    def test_round_trips_with_label(self, start):
        assert parse_financial_year(financial_year_label(start)) == (financial_year_label(start), start)


class TestCollapseWhitespace:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("Total", "Total"),
            ("  Total  ", "Total"),
            ("Perm   Sec", "Perm Sec"),
            ("NICS\nOverall", "NICS Overall"),
            ("a\t\tb", "a b"),
            ("Disposal group\xa0", "Disposal group"),
            ("a\xa0\xa0b", "a b"),
            ("", ""),
            ("   ", ""),
            (42, "42"),
            (1.5, "1.5"),
            (None, "None"),
        ],
    )
    def test_collapse(self, value, expected):
        assert collapse_whitespace(value) == expected


class TestCleanLabel:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("Contact\xa0 early", "Contact early"),
            (" 6 - 8  Week Review ", "6 - 8 Week Review"),
            ("a\nb", "a b"),
            ("", ""),
            (0, "0"),
            (2024, "2024"),
            (None, ""),
            (float("nan"), ""),
            (pd.NA, ""),
            (pd.NaT, ""),
        ],
    )
    def test_clean(self, value, expected):
        assert clean_label(value) == expected
