"""Unit tests for the workbook-by-title and count-parsing helpers in bolster.utils.excel — no network required."""

import io
import re

import pandas as pd
import pytest

from bolster.utils.excel import (
    ExcelFile,
    body_rows,
    header_row,
    normalise_title,
    parse_count,
    read_table_by_title,
    sheet_titles,
)

_PREFIX = re.compile(r"^Table \d+: ")
_NOTES = re.compile(r"\s*\[note\]$")
_PERIOD = re.compile(r"\s*\(\d{4}\)$")


class _Boom(Exception):
    pass


def _tables_workbook(sheets: dict[str, list[list[object]]]) -> pd.ExcelFile:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as writer:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False, header=False)
    buffer.seek(0)
    return ExcelFile(buffer)


class TestNormaliseTitle:
    def test_strips_prefix_and_lowercases(self):
        assert normalise_title("Table 1: Starts By Sex", prefix_re=_PREFIX) == "starts by sex"

    def test_strips_notes_then_period_when_given(self):
        title = "Table 2: Starts (2024) [note]"
        assert normalise_title(title, prefix_re=_PREFIX, notes_re=_NOTES, period_re=_PERIOD) == "starts"

    def test_optional_patterns_are_skipped_when_absent(self):
        assert normalise_title("Table 2: Starts (2024)", prefix_re=_PREFIX) == "starts (2024)"

    def test_blank_title_is_empty(self):
        assert normalise_title(None, prefix_re=_PREFIX) == ""


class TestSheetTitles:
    def test_lists_only_sheets_whose_first_cell_matches(self):
        wb = _tables_workbook(
            {"A": [["Table 1: One"], ["x"]], "Contents": [["About"]], "B": [["Table 2: Two"]], "Empty": [[None]]}
        )
        assert sheet_titles(wb, title_re=_PREFIX) == {"A": "Table 1: One", "B": "Table 2: Two"}


class TestReadTableByTitle:
    def _read(self, wb, wanted):
        return read_table_by_title(
            wb,
            wanted,
            title_re=_PREFIX,
            normalise=lambda t: normalise_title(t, prefix_re=_PREFIX),
            error_cls=_Boom,
            workbook_name="Demo",
        )

    def test_returns_published_title_and_raw_cells(self):
        wb = _tables_workbook({"A": [["Table 1: One"], ["x"]], "B": [["Table 2: Two"], ["y"]]})
        found, cells = self._read(wb, "two")
        assert found == "Table 2: Two"
        assert cells.iloc[1, 0] == "y"

    def test_no_match_raises_error_class(self):
        wb = _tables_workbook({"A": [["Table 1: One"]]})
        with pytest.raises(_Boom, match="No table titled 'zzz' in the Demo workbook"):
            self._read(wb, "zzz")

    def test_several_matches_raise_error_class(self):
        wb = _tables_workbook({"A": [["Table 1: Same"]], "B": [["Table 2: Same"]]})
        with pytest.raises(_Boom, match=r"matches several sheets: \['A', 'B'\]"):
            self._read(wb, "same")


class TestParseCount:
    @pytest.mark.parametrize("marker", ["-", " * ", "[x]"])
    def test_default_markers_are_nan(self, marker):
        assert pd.isna(parse_count(marker, "x"))

    def test_blank_cells_are_nan(self):
        assert pd.isna(parse_count(None, "x"))
        assert pd.isna(parse_count(float("nan"), "x"))

    def test_numbers_pass_through_as_floats(self):
        assert parse_count(0, "x") == 0.0
        assert parse_count(12.5, "x") == 12.5

    def test_custom_markers(self):
        assert pd.isna(parse_count("..", "x", suppressed={".."}))
        with pytest.raises(ValueError, match="Unexpected non-numeric value '-' in x"):
            parse_count("-", "x", suppressed={".."})

    def test_non_numeric_raises_given_error_class(self):
        with pytest.raises(_Boom, match="Unexpected non-numeric value 'n/a' in here"):
            parse_count("n/a", "here", error_cls=_Boom)

    def test_negative_raises_given_error_class(self):
        with pytest.raises(_Boom, match="Negative value -1 in here"):
            parse_count(-1, "here", error_cls=_Boom)


class TestHeaderRowAndBodyRows:
    _SHEET = pd.DataFrame(
        [["Title", None, None], ["Year", "2023", None], ["A", 1, 2], ["B", 3, 4], [None, 5, 6], ["C", 7, 8]]
    )

    def test_header_row_finds_labels_skipping_blank_cells(self):
        assert header_row(self._SHEET, "Year", "t", error_cls=_Boom) == (1, {1: "2023"})

    def test_header_row_missing_raises_error_class(self):
        with pytest.raises(_Boom, match="Could not find the 'Nope' header row in t"):
            header_row(self._SHEET, "Nope", "t", error_cls=_Boom)

    def test_body_rows_stop_at_blank_row(self):
        assert list(body_rows(self._SHEET, 1)) == [(2, "A"), (3, "B")]

    def test_body_rows_run_to_the_end_of_the_sheet(self):
        sheet = pd.DataFrame([["H"], ["A"], ["B"]])
        assert list(body_rows(sheet, 0)) == [(1, "A"), (2, "B")]

    def test_body_rows_stop_at_source_line(self):
        sheet = pd.DataFrame([["H"], ["A"], ["Source: DfE"], ["B"]])
        assert list(body_rows(sheet, 0)) == [(1, "A")]
