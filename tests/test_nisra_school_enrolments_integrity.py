"""Tests for annual school enrolments (PxStat school census matrices and the provisional bulletin).

The offline tests build PxStat-shaped frames and a bulletin page in code; one live smoke test per source
checks the real matrices and bulletin still have the shape the module expects.
"""

import base64
import io
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import school_enrolments as se
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.web import LinkNotFoundError

LGDS = [("N09000001", "Antrim and Newtownabbey"), ("N09000002", "Belfast"), (se.NI_CODE, "Northern Ireland")]


def _px(matrix_rows, geo_cols=("LGD2014", "Local Government District")):
    """Build a PxStat-shaped frame from (year, code, label, statistic, value) rows."""
    return pd.DataFrame(
        [
            {
                "STATISTIC": stat,
                "Statistic Label": f"label {stat}",
                "TLIST(A1)": year,
                "Academic year": year,
                geo_cols[0]: code,
                geo_cols[1]: label,
                "UNIT": "Number",
                "VALUE": value,
            }
            for year, code, label, stat, value in matrix_rows
        ]
    )


def _lgd_rows(year="2024/25", values=(10.0, 20.0, 35.0), stat="All"):
    return [(year, code, label, stat, v) for (code, label), v in zip(LGDS, values, strict=True)]


def _eq_frame(years=("2022/23", "2023/24"), percent=False):
    groups = [
        ("EQ201", "Sex - Female", 60.0),
        ("EQ202", "Sex - Male", 40.0),
        ("EQ119", "Age - 2-10", 70.0),
        ("EQ120", "Age - 11-15", 30.0),
        (se.NI_CODE, "Northern Ireland", 100.0),
    ]
    rows = []
    for year in years:
        for code, label, total in groups:
            for fsm, value in (("FSME", 5.0), ("TE", total)):
                missing = year == "2023/24" and code != se.NI_CODE
                rows.append(
                    {
                        "STATISTIC": "PercPl" if percent else "NumPl",
                        "TLIST(A1)": year,
                        "EQGRP": code,
                        "Equality group": label,
                        "FSMSEN": fsm,
                        "SEN and free school meals": fsm,
                        "UNIT": "%" if percent else "Number",
                        "VALUE": float("nan") if missing else value,
                    }
                )
    other = [dict(r, STATISTIC="PercPl" if not percent else "NumPl") for r in rows[:2]]
    return pd.DataFrame(rows + other)


class TestGetEnrolments:
    def test_tidy_shape_and_codes(self):
        raw = _px(_lgd_rows() + _lgd_rows("2022/23"))
        with patch.object(se, "read_dataset", return_value=raw) as read:
            df = se.get_enrolments("primary", "lgd")
        read.assert_called_once_with("DESCPLGD", force_refresh=False)
        assert list(df.columns) == [
            "sector",
            "academic_year",
            "year_start",
            "geography_code",
            "geography",
            "statistic",
            "statistic_label",
            "value",
        ]
        assert set(df["sector"]) == {"primary"}
        assert set(df["year_start"]) == {2022, 2024}
        assert se.validate_data(df) is True

    @pytest.mark.parametrize(
        ("sector", "geography", "matrix"),
        [
            ("primary", "assembly_area", "DESCPAA"),
            ("post_primary", "dea", "DESCPPDEA"),
            ("special", "hsct", "DESCSHSCT"),
        ],
    )
    def test_matrix_selection_and_geography_columns(self, sector, geography, matrix):
        code_col, label_col = se._GEOGRAPHY_COLUMNS[geography]
        raw = _px(_lgd_rows(), geo_cols=(code_col, label_col))
        with patch.object(se, "read_dataset", return_value=raw) as read:
            df = se.get_enrolments(sector, geography)
        read.assert_called_once_with(matrix, force_refresh=False)
        assert set(df["geography_code"]) == {code for code, _ in LGDS}

    def test_all_sectors_stack(self):
        with patch.object(se, "read_dataset", side_effect=lambda m, **_: _px(_lgd_rows())):
            df = se.get_enrolments("all", "lgd")
        assert set(df["sector"]) == {"primary", "post_primary", "special"}
        assert se.validate_data(df) is True

    def test_year_filter_and_missing_year_raises(self):
        raw = _px(_lgd_rows() + _lgd_rows("2022/23"))
        with patch.object(se, "read_dataset", return_value=raw):
            assert set(se.get_enrolments(academic_year="2022/23")["academic_year"]) == {"2022/23"}
            with pytest.raises(NISRADataNotFoundError, match="2023/24"):
                se.get_enrolments(academic_year="2023/24")

    def test_unpublished_cells_stay_nan(self):
        raw = _px(_lgd_rows(values=(float("nan"), 20.0, 35.0)))
        with patch.object(se, "read_dataset", return_value=raw):
            df = se.get_enrolments()
        assert df["value"].isna().sum() == 1
        assert (df["value"].dropna() > 0).all()

    @pytest.mark.parametrize(
        ("sector", "geography", "word"), [("tertiary", "lgd", "sector"), ("primary", "ward", "geography")]
    )
    def test_bad_arguments(self, sector, geography, word):
        with pytest.raises(ValueError, match=word):
            se.get_enrolments(sector, geography)


class TestValidateData:
    @pytest.fixture
    def good(self):
        with patch.object(se, "read_dataset", return_value=_px(_lgd_rows())):
            return se.get_enrolments()

    def test_missing_columns(self, good):
        with pytest.raises(NISRAValidationError, match="Missing"):
            se.validate_data(good.drop(columns=["value"]))

    def test_empty(self, good):
        with pytest.raises(NISRAValidationError, match="No enrolment rows"):
            se.validate_data(good.iloc[0:0])

    def test_negative(self, good):
        good.loc[0, "value"] = -1
        with pytest.raises(NISRAValidationError, match="non-negative"):
            se.validate_data(good)

    def test_no_ni_row(self, good):
        with pytest.raises(NISRAValidationError, match="Northern Ireland"):
            se.validate_data(good[good["geography_code"] != se.NI_CODE])

    def test_districts_exceed_total(self, good):
        good.loc[good["geography_code"] == se.NI_CODE, "value"] = 5.0
        with pytest.raises(NISRAValidationError, match="exceed"):
            se.validate_data(good)

    def test_unallocated_remainder_is_allowed(self, good):
        # Districts add up to 30 of a published 35: the remainder is not allocated to any district.
        assert se.validate_data(good) is True


class TestEqualityProfile:
    def test_count_parsing(self):
        with patch.object(se, "read_dataset", return_value=_eq_frame()):
            df = se.get_equality_profile()
        assert set(df["unit"]) == {"Number"}
        assert set(df["group_type"]) == {"Sex", "Age", "Total"}
        assert df.loc[df["group_code"] == "EQ119", "group"].iloc[0] == "2-10"
        assert df.loc[df["group_code"] == se.NI_CODE, "group"].iloc[0] == "Northern Ireland"

    def test_percent_measure(self):
        with patch.object(se, "read_dataset", return_value=_eq_frame(percent=True)):
            df = se.get_equality_profile("percent")
        assert set(df["unit"]) == {"%"}

    def test_year_filter_and_missing_year(self):
        with patch.object(se, "read_dataset", return_value=_eq_frame()):
            assert set(se.get_equality_profile(academic_year="2022/23")["academic_year"]) == {"2022/23"}
            with pytest.raises(NISRADataNotFoundError):
                se.get_equality_profile(academic_year="2018/19")

    def test_bad_measure(self):
        with pytest.raises(ValueError, match="measure"):
            se.get_equality_profile("share")  # ty: ignore[invalid-argument-type]

    def test_validation_passes_and_keeps_suppressed_nan(self):
        with patch.object(se, "read_dataset", return_value=_eq_frame()):
            df = se.get_equality_profile()
        gap = df[(df["academic_year"] == "2023/24") & (df["group_type"] != "Total")]
        assert gap["value"].isna().all()
        assert se.validate_equality_profile(df) is True

    def test_validation_failures(self):
        with patch.object(se, "read_dataset", return_value=_eq_frame(("2022/23",))):
            good = se.get_equality_profile()
        with patch.object(se, "read_dataset", return_value=_eq_frame(("2022/23",), percent=True)):
            pct = se.get_equality_profile("percent")
        with pytest.raises(NISRAValidationError, match="Missing"):
            se.validate_equality_profile(good.drop(columns=["unit"]))
        with pytest.raises(NISRAValidationError, match="count rows"):
            se.validate_equality_profile(pct)
        negative = good.copy()
        negative.loc[0, "value"] = -1
        with pytest.raises(NISRAValidationError, match="non-negative"):
            se.validate_equality_profile(negative)
        no_total = good[good["group_type"] != "Total"]
        with pytest.raises(NISRAValidationError, match="Northern Ireland total"):
            se.validate_equality_profile(no_total)
        broken = good.copy()
        broken.loc[(broken["group_code"] == "EQ201") & (broken["category_code"] == "TE"), "value"] = 1.0
        with pytest.raises(NISRAValidationError, match="do not add up"):
            se.validate_equality_profile(broken)


def _bulletin_html(
    title="Table 2: Number of pupils in schools by type of establishment attended,  2025/26 - 2026/27",
    columns=("School type", "2025_26", "2026_27"),
    rows=(
        ("Primary schools - Years 1-7 [1]", "163,576", "160,569"),
        ("Special schools", "7,729", "7,791"),
        ("Full-time pre-school", "[x]", "[x]"),
    ),
    statement="These figures are provisional and subject to change.",
):
    sheet = pd.DataFrame([[title, None, None], [None] * 3, list(columns), *map(list, rows)])
    buffer = io.BytesIO()
    sheet.to_excel(buffer, header=False, index=False)
    payload = base64.b64encode(buffer.getvalue()).decode()
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return (
        f"<html><body><p>Intro. {statement} More text.</p>"
        f'<a download="Table 2.xlsx" href="data:{mime};base64,{payload}">Table 2</a></body></html>'
    )


class TestProvisionalHeadlines:
    def test_parses_latest_year_only_and_labels_provisional(self):
        df = se.parse_provisional_headlines(_bulletin_html(), url="https://example.org/bulletin")
        assert df["school_type"].tolist() == ["Primary schools - Years 1-7", "Special schools", "Full-time pre-school"]
        assert df["pupils"].iloc[:2].tolist() == [160569.0, 7791.0]
        assert df["pupils"].iloc[2] != df["pupils"].iloc[2]  # NaN, not zero
        assert set(df["academic_year"]) == {"2026/27"}
        assert set(df["year_start"]) == {2026}
        assert set(df["status"]) == {"provisional"}
        assert set(df["publisher_note"]) == {"These figures are provisional and subject to change."}
        assert set(df["source_url"]) == {"https://example.org/bulletin"}

    def test_table_found_by_title_not_label(self):
        with pytest.raises(NISRADataNotFoundError, match="No table"):
            se.parse_provisional_headlines(_bulletin_html(title="Table 2: Something else, 2025/26 - 2026/27"))

    def test_title_without_year(self):
        title = "Table 2: Number of pupils by type of establishment"
        with pytest.raises(NISRAValidationError, match="academic year"):
            se.parse_provisional_headlines(_bulletin_html(title=title))

    def test_latest_year_column_missing(self):
        with pytest.raises(NISRADataNotFoundError, match="2026_27"):
            se.parse_provisional_headlines(_bulletin_html(columns=("School type", "2024_25", "2025_26")))

    def test_no_provisional_statement_is_an_error(self):
        with pytest.raises(NISRADataNotFoundError, match="provisional"):
            se.parse_provisional_headlines(_bulletin_html(statement="Figures are final."))

    def test_get_provisional_headlines_discovers_and_fetches(self):
        class Response:
            text = _bulletin_html()

        with (
            patch.object(se, "find_academic_year_publication_link", return_value="https://datavis.nisra.gov.uk/x"),
            patch.object(se.session, "get", return_value=Response()) as get,
        ):
            df = se.get_provisional_headlines(force_refresh=True)
        assert get.call_args.kwargs["force_refresh"] is True
        assert set(df["source_url"]) == {"https://datavis.nisra.gov.uk/x"}

    def test_url_discovery_predicate_and_error(self):
        with patch.object(se, "find_academic_year_publication_link", return_value="u") as find:
            assert se.get_provisional_headline_url() == "u"
        is_report = find.call_args.args[1]
        assert is_report("Annual enrolments at grant-aided schools in NI", "https://datavis.nisra.gov.uk/a")
        assert not is_report("Annual enrolments at grant-aided schools in NI", "https://example.org/a")
        assert not is_report("Something else", "https://datavis.nisra.gov.uk/a")
        with (
            patch.object(se, "find_academic_year_publication_link", side_effect=LinkNotFoundError("none")),
            pytest.raises(NISRADataNotFoundError),
        ):
            se.get_provisional_headline_url()


class TestLiveSmoke:
    def test_pxstat_cubes_reconcile(self):
        """DESCEQ's Northern Ireland total equals primary + post-primary + special 'All' for the same year."""
        everything = se.get_enrolments("all", "lgd", academic_year="2024/25")
        assert se.validate_data(everything) is True
        ni = everything[(everything["geography_code"] == se.NI_CODE) & (everything["statistic"] == "All")]
        profile = se.get_equality_profile(academic_year="2024/25")
        assert se.validate_equality_profile(profile) is True
        total = profile[(profile["group_code"] == se.NI_CODE) & (profile["category_code"] == "TE")]["value"].iloc[0]
        assert ni["value"].sum() == total
        with pytest.raises(NISRADataNotFoundError):
            se.get_enrolments("primary", "lgd", academic_year="2023/24")

    def test_bulletin_headline_parses(self):
        df = se.get_provisional_headlines()
        assert set(df["status"]) == {"provisional"}
        assert df["pupils"].notna().any()
        assert df["year_start"].iloc[0] >= 2026
