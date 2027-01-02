"""Tests for justice.safe_community_survey.

Offline tests build a small workbook shaped like the DoJ data tables (a contents
sheet, then one worksheet per table with title, commentary, header, data and base
rows) and patch the download; one light live smoke test reads the real workbook.
"""

import math
from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.justice import safe_community_survey as scs
from bolster.data_sources.justice.safe_community_survey import (
    SafeCommunitySurveyNotFoundError,
    SafeCommunitySurveyValidationError,
)

_SOURCE = (
    "Source: Findings from the 2020/21 to 2023/24 Northern Ireland Safe Community Telephone Surveys; "
    "Findings from the 2024/25 Northern Ireland Safe Community Survey"
)
_YEARS = ["2020/21", "2021/22", "2022/23", "2023/24", "2024/25"]
_SIG = "Statistically significant change between 2023/24 and 2024/25"


def _preamble(title, source=_SOURCE):
    rows = [[title], ["This worksheet contains one table."], ["Return to table of contents"], ["Some shorthand"]]
    if source:
        rows.append([source])
    return rows


def series_rows(
    title="Table 2: Households/adults victims of crime once or more by crime type (%) NI, 2020/21 to 2024/25 interviews",
    source=_SOURCE,
):
    return [
        *_preamble(title, source),
        ["Percentage of households or adults, victims once or more of:", *_YEARS, _SIG],
        ["Burglary (including attempts)", 0.9, 0.7, 0.8, 0.4, 0.8, "s"],
        ["Vehicle-related theft (including attempts) - vehicle owners only", "x", 0.3, 0.7, 0.6, 0.5, "ns"],
        ["Bicycle theft - bicycle owners only", "x", 0.9, 1.2, 1.2, 0.8, "ns"],
        ["Any NISCTS/NISCS crime [Note 3]", 3.9, 3.8, 5.8, 4.5, 4.4, "x"],
        ["Unweighted base - household/personal crime", 1125, 2838, 3413, 3394, 3407, "x"],
        ["Unweighted base - vehicle owners", "x", 2370, 2853, 2862, 2799, "x"],
        ["Unweighted base - bicycle owners", "x", 1044, 1209, 1232, 1167, "x"],
    ]


def ci_rows(
    title="Table 1: Households/adults victims of crime once or more by crime type and confidence interval (%) NI, 2024/25 interviews",
    lower=0.5,
    upper=1.2,
    with_base=True,
):
    rows = [
        *_preamble(title, "Source: Findings from the 2024/25 NISCS"),
        ["Percentage of households or adults, victims once or more of:", "BE \n[Note 4]", "LE [Note 4]", "HE [Note 4]"],
        ["Burglary (including attempts)", 0.8, lower, upper],
        ["Bicycle theft: bicycle owners only", 0.77, 0.27, 1.27],
        ["Any NISCS crime [Note 3]", 4.4, 3.6, 5.1],
    ]
    if with_base:
        rows += [
            ["Unweighted base - household/personal crime", 3407, "x", "x"],
            ["Unweighted base - bicycle owners", 1167, "x", "x"],
        ]
    return rows


def reporting_rows():
    return [
        *_preamble(
            "Table 8: Proportion of crimes reported to the police by crime type (%) NI, 2021/22 to 2024/25 interviews [Note 15]"
        ),
        ["Percentage reported", *_YEARS[1:]],
        ["Vandalism", 50.8, 43.4, 31.1, 64.0],
        ["Unweighted base - household/personal crime", 2838, 3413, 3394, 3407],
    ]


def worry_rows():
    return [
        *_preamble("Table 13: Worry about crime and personal safety (%) NI, 2020/21 to 2024/25 [Note 22]"),
        ["Percentage with high levels of worry", *_YEARS, _SIG],
        ["Burglary", 9.8, 8.4, 6.8, 7.9, 6.8, "ns"],
        ["Car crime [Note 28]", 5.2, 6.1, 5.4, 6.7, 5.5, "ns"],
        ["Unweighted base [Note 29]", 1125, 2836, 3412, 3393, 3406, "x"],
    ]


def confidence_rows():
    return [
        *_preamble(
            "Table 15: Confidence in the police and police accountability arrangements (%) NI, 2020/21 to 2024/25 [Note 22]"
        ),
        ["Percentage saying", *_YEARS, _SIG],
        ["Overall confidence rating [Note 30]", 85.8, 81.9, 81.0, 79.9, 79.2, "ns"],
        ["Unweighted base [Note 31]", 1123, 2813, 3377, 3372, 3375, "x"],
    ]


def perception_rows(title, label, items, base_label="Unweighted base", base=(1095, 2735, 3285, 3273, 3276)):
    """A perception table: header, indicator rows ``(label, five values, flag)`` and one base row."""
    return [
        *_preamble(title),
        [label, *_YEARS, _SIG],
        *[[name, *values, flag] for name, values, flag in items],
        [base_label, *base, "x"],
    ]


# (key, accessor, worksheet, contents title, rows, expected indicator codes)
PERCEPTION_TABLES = [
    (
        "crime-change",
        "get_perceived_change_in_crime",
        "10",
        "Perceptions of change in overall crime levels (%) in Northern Ireland, 2020/21 to 2024/25",
        perception_rows(
            "Table 10: Perceptions of change in overall crime levels (%) in Northern Ireland, 2020/21 to 2024/25",
            "Percentage saying there is",
            [
                ("More crime [Note 23]", (54.8, 57.3, 59.7, 67.9, 68.3), "ns"),
                ("A lot more crime", (20.8, 22.1, 23.4, 30.1, 34.3), "s"),
                ("Same", (35.4, 32.8, 30.9, 26.6, 26.6), "ns"),
            ],
        ),
        {"more_crime", "a_lot_more_crime", "same"},
    ),
    (
        "local-crime-change",
        "get_perceived_change_in_local_crime",
        "11",
        "Perceptions of change in local crime levels (%) in Northern Ireland, 2020/21 to 2024/25",
        perception_rows(
            "Table 11: Perceptions of change in local crime levels (%) in Northern Ireland, 2020/21 to 2024/25",
            "Percentage saying there is",
            [
                ("More crime [Note 23]", (24.7, 24.8, 22.0, 24.0, 23.1), "ns"),
                ("Less crime", (11.6, 13.3, 13.5, 11.5, 10.7), "ns"),
            ],
        ),
        {"more_crime", "less_crime"},
    ),
    (
        "asb",
        "get_antisocial_behaviour_perceptions",
        "12",
        "Perceptions of different types of anti-social behaviour as very or fairly big problems (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 12: Perceptions of different types of anti-social behaviour as very or fairly big problems (%)",
            "Percentage saying very or fairly big problem",
            [("Perceived high level of ASB [Note 25]", (6.4, 7.0, 5.8, 6.8, 7.0), "ns")],
            base_label="Unweighted base [Note 26]",
        ),
        {"perceived_high_level_of_asb"},
    ),
    (
        "fear-effect",
        "get_fear_of_crime_impact",
        "14",
        "Perceptions of the effect of 'fear of crime' on quality of life (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 14: Perceptions of the effect of 'fear of crime' on quality of life (%) NI, 2020/21 to 2024/25",
            "Percentage saying",
            [("Minimal", (73.1, 73.0, 75.6, 76.4, 79.2), "s"), ("Great", (4.0, 4.0, 3.2, 2.9, 2.7), "ns")],
        ),
        {"minimal", "great"},
    ),
    (
        "police-job",
        "get_police_performance_rating",
        "16",
        "Perceptions of how good a job the local police are doing (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 16: Perceptions of how good a job the local police are doing (%) NI, 2020/21 to 2024/25",
            "Percentage saying local police are doing",
            [("An excellent or good job", (61.5, 55.4, 54.0, 52.4, 52.2), "ns")],
        ),
        {"an_excellent_or_good_job"},
    ),
    (
        "local-police",
        "get_confidence_in_local_police",
        "17",
        "Confidence in the local police (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 17: Confidence in the local police (%) NI, 2020/21 to 2024/25",
            "Percentage saying strongly agree or tend to agree local police",
            [("Overall confidence in the local police [Note 34]", (75.5, 72.0, 70.0, 68.4, 65.8), "s")],
            base_label="Unweighted base [Note 35]",
        ),
        {"overall_confidence_in_the_local_police"},
    ),
    (
        "partnerships",
        "get_confidence_in_police_partnerships",
        "18",
        "Confidence in the local police and other agencies working in partnership on anti-social behaviour and crime issues (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 18: Confidence in the local police and other agencies working in partnership",
            "Percentage saying strongly agree or tend to agree",
            [("Overall confidence in engagement [Note 37]", (46.1, 42.2, 37.1, 32.7, 30.0), "s")],
        ),
        {"overall_confidence_in_engagement"},
    ),
    (
        "justice-system",
        "get_confidence_in_justice_system",
        "19",
        "Confidence in the fairness and effectiveness of the criminal justice system (%) NI, 2020/21 to 2024/25",
        perception_rows(
            "Table 19: Confidence in the fairness and effectiveness of the criminal justice system (%)",
            "Percentage saying very or fairly confident",
            [("Fair", (72.5, 65.5, 66.0, 63.3, 61.9), "ns"), ("Effective", (67.2, 63.8, 62.3, 60.0, 57.5), "ns")],
        ),
        {"fair", "effective"},
    ),
]
PERCEPTION_IDS = [t[0] for t in PERCEPTION_TABLES]
PERCEPTION_PARAMS = ("key", "accessor", "sheet", "title", "rows", "codes")


def build_workbook(path, tables, toc_extra=(), skip_toc=False):
    """Write a workbook: ``tables`` maps sheet name -> (contents title, rows)."""
    wb = openpyxl.Workbook()
    wb.active.title = "Cover_sheet"
    if not skip_toc:
        toc = wb.create_sheet("Table_of_contents")
        toc.append(["Table of contents"])
        toc.append(["Table number", "Worksheet title", "Date this data was published"])
        for number, (title, _) in tables.items():
            toc.append([int(number) if number.isdigit() else number, title, "9 October 2026"])
        for row in toc_extra:
            toc.append(list(row))
    for name, (_, rows) in tables.items():
        sheet = wb.create_sheet(name)
        for row in rows:
            sheet.append(row)
    wb.save(path)
    return path


def full_tables():
    return {
        "1": (
            "Households/adults victims of crime once or more by crime type and confidence interval (%) NI, 2024/25 interviews",
            ci_rows(),
        ),
        "2": (
            "Households/adults victims of crime once or more by crime type (%) NI, 2020/21 to 2024/25 interviews",
            series_rows(),
        ),
        "2a": (
            "Households/adults victims of crime once or more by crime type (%) NI, 1998 to 2019/20 interviews",
            [["x"]],
        ),
        "8": (
            "Proportion of crimes reported to the police by crime type (%) NI, 2021/22 to 2024/25 interviews",
            reporting_rows(),
        ),
        "13": ("Worry about crime and personal safety (%) NI, 2020/21 to 2024/25", worry_rows()),
        "15": (
            "Confidence in the police and police accountability arrangements (%) NI, 2020/21 to 2024/25",
            confidence_rows(),
        ),
        **{sheet: (title, rows) for _, _, sheet, title, rows, _ in PERCEPTION_TABLES},
    }


@pytest.fixture
def workbook(tmp_path):
    path = build_workbook(tmp_path / "scs.xlsx", full_tables())
    with (
        patch.object(scs, "get_data_file_url", return_value="https://example.org/x.xlsx"),
        patch.object(scs, "download_file", return_value=path),
    ):
        yield path


def patched(tmp_path, tables, **kwargs):
    path = build_workbook(tmp_path / "scs.xlsx", tables, **kwargs)
    return (
        patch.object(scs, "get_data_file_url", return_value="https://example.org/x.xlsx"),
        patch.object(scs, "download_file", return_value=path),
    )


class TestAccessors:
    def test_victimisation_series(self, workbook):
        df = scs.get_victimisation_series()
        assert set(df["financial_year"]) == set(_YEARS)
        assert (df["geography_code"] == scs.NI_CODE).all()
        burglary = df[df["indicator_code"] == "burglary_including_attempts"].set_index("financial_year")
        assert burglary.loc["2024/25", "pct"] == 0.8
        assert burglary.loc["2024/25", "unweighted_base"] == 3407
        assert burglary.loc["2024/25", "latest_change_significant"]
        assert pd.isna(burglary.loc["2023/24", "latest_change_significant"])
        assert list(burglary["survey"]) == ["NISCTS"] * 4 + ["NISCS"]

    def test_not_available_is_nan_not_zero_and_uses_owner_base(self, workbook):
        df = scs.get_victimisation_series()
        vehicle = df[df["indicator_code"].str.contains("vehicle")].set_index("financial_year")
        assert math.isnan(vehicle.loc["2020/21", "pct"])
        assert math.isnan(vehicle.loc["2020/21", "unweighted_base"])
        assert vehicle.loc["2024/25", "unweighted_base"] == 2799
        assert vehicle.loc["2024/25", "base_population"] == "Unweighted base - vehicle owners"
        bicycle = df[df["indicator_code"].str.contains("bicycle")].set_index("financial_year")
        assert bicycle.loc["2024/25", "unweighted_base"] == 1167
        assert not vehicle.loc["2024/25", "latest_change_significant"]

    def test_survey_name_normalised_and_unknown_flag_is_na(self, workbook):
        df = scs.get_victimisation_series()
        any_crime = df[df["indicator_code"] == "any_niscs_crime"]
        assert set(any_crime["indicator"]) == {"Any NISCS crime"}
        assert any_crime["latest_change_significant"].isna().all()

    def test_reporting_rate_has_no_significance_column(self, workbook):
        df = scs.get_reporting_rate()
        assert set(df["financial_year"]) == set(_YEARS[1:])
        assert df["latest_change_significant"].isna().all()
        assert (df["unweighted_base"] > 1000).all()

    def test_worry_and_confidence(self, workbook):
        worry = scs.get_worry_about_crime()
        assert set(worry["indicator_code"]) == {"burglary", "car_crime"}
        assert worry["base_population"].eq("Unweighted base").all()
        conf = scs.get_confidence_in_police()
        assert conf["indicator_code"].tolist() == ["overall_confidence_rating"] * 5
        assert conf["pct"].iloc[0] == 85.8

    def test_ci_table(self, workbook):
        df = scs.get_victimisation_with_ci()
        assert (df["financial_year"] == "2024/25").all()
        assert (df["year_start"] == 2024).all()
        row = df.set_index("indicator_code")
        assert row.loc["burglary_including_attempts", ["pct", "ci_lower", "ci_upper"]].tolist() == [0.8, 0.5, 1.2]
        assert row.loc["bicycle_theft_bicycle_owners_only", "unweighted_base"] == 1167
        assert row.loc["any_niscs_crime", "unweighted_base"] == 3407

    def test_no_telephone_range_means_all_niscs(self, tmp_path):
        tables = full_tables()
        tables["13"] = (
            tables["13"][0],
            [*worry_rows()[:4], ["Source: Findings from the Safe Community Survey"], *worry_rows()[5:]],
        )
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1]:
            assert set(scs.get_worry_about_crime()["survey"]) == {"NISCS"}

    def test_title_and_variant_order_does_not_matter(self, tmp_path):
        tables = dict(reversed(list(full_tables().items())))
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1]:
            assert len(scs.get_victimisation_series()) == 20

    def test_forwards_publication_url_and_force_refresh(self, workbook):
        with patch.object(scs, "get_data_file_url", return_value="u") as url:
            scs.get_confidence_in_police(publication_url="https://example.org/p", force_refresh=True)
        url.assert_called_once_with("https://example.org/p", force_refresh=True)


class TestPerceptionAccessors:
    @pytest.mark.parametrize(PERCEPTION_PARAMS, PERCEPTION_TABLES, ids=PERCEPTION_IDS)
    def test_shape_bases_and_survey(self, workbook, key, accessor, sheet, title, rows, codes):
        df = getattr(scs, accessor)()
        assert set(df["indicator_code"]) == codes
        assert set(df["financial_year"]) == set(_YEARS)
        assert (df["geography_code"] == scs.NI_CODE).all()
        assert (df["unweighted_base"] > 1000).all()
        assert df["base_population"].str.startswith("Unweighted base").all()
        first = df[df["indicator_code"] == sorted(codes)[0]]
        assert list(first["survey"]) == ["NISCTS"] * 4 + ["NISCS"]
        assert first["latest_change_significant"].iloc[:4].isna().all()
        assert first["latest_change_significant"].iloc[4] in (True, False)

    def test_values_and_published_significance(self, workbook):
        df = scs.get_perceived_change_in_crime()
        more = df[df["indicator_code"] == "more_crime"].set_index("financial_year")
        assert more.loc["2024/25", "pct"] == 68.3
        assert more.loc["2024/25", "unweighted_base"] == 3276
        assert not more.loc["2024/25", "latest_change_significant"]
        lot = df[df["indicator_code"] == "a_lot_more_crime"].set_index("financial_year")
        assert lot.loc["2024/25", "latest_change_significant"]

    def test_suppressed_cell_is_nan_and_base_is_kept(self, tmp_path):
        tables = full_tables()
        rows = [list(r) for r in tables["16"][1]]
        rows[6][1] = "n<100"
        tables["16"] = (tables["16"][0], rows)
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1]:
            df = scs.get_police_performance_rating().set_index("financial_year")
        assert math.isnan(df.loc["2020/21", "pct"])
        assert df.loc["2020/21", "unweighted_base"] == 1095
        assert df.loc["2021/22", "pct"] == 55.4

    @pytest.mark.parametrize(PERCEPTION_PARAMS, PERCEPTION_TABLES, ids=PERCEPTION_IDS)
    def test_missing_table_raises_not_substituted(self, tmp_path, key, accessor, sheet, title, rows, codes):
        tables = {k: v for k, v in full_tables().items() if k != sheet}
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyNotFoundError, match="No table titled"):
            getattr(scs, accessor)()

    @pytest.mark.parametrize(PERCEPTION_PARAMS, PERCEPTION_TABLES, ids=PERCEPTION_IDS)
    def test_history_variant_is_ignored(self, tmp_path, key, accessor, sheet, title, rows, codes):
        tables = full_tables()
        tables[f"{sheet}a"] = (title.replace("2020/21 to 2024/25", "1998 to 2019/20"), [["x"]])
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1]:
            assert set(getattr(scs, accessor)()["indicator_code"]) == codes

    @pytest.mark.parametrize(PERCEPTION_PARAMS, PERCEPTION_TABLES, ids=PERCEPTION_IDS)
    def test_malformed_table_raises(self, tmp_path, key, accessor, sheet, title, rows, codes):
        tables = full_tables()
        tables[sheet] = (title, [["Table: x"], ["Row", 1, 2]])
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no header row"):
            getattr(scs, accessor)()

    def test_similar_titles_do_not_collide(self, workbook):
        assert set(scs.get_confidence_in_local_police()["indicator_code"]) == {"overall_confidence_in_the_local_police"}
        assert set(scs.get_confidence_in_police_partnerships()["indicator_code"]) == {
            "overall_confidence_in_engagement"
        }
        assert set(scs.get_confidence_in_police()["indicator_code"]) == {"overall_confidence_rating"}


class TestLocatingTables:
    def test_missing_contents_sheet(self, tmp_path):
        ctx = patched(tmp_path, full_tables(), skip_toc=True)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyNotFoundError, match="Table_of_contents"):
            scs.get_reporting_rate()

    def test_no_matching_title(self, tmp_path):
        tables = {k: v for k, v in full_tables().items() if k != "8"}
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyNotFoundError, match="No table titled"):
            scs.get_reporting_rate()

    def test_ambiguous_title(self, tmp_path):
        tables = full_tables()
        tables["9"] = (tables["8"][0], reporting_rows())
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyNotFoundError, match="Several tables"):
            scs.get_reporting_rate()

    def test_contents_entry_without_worksheet(self, tmp_path):
        tables = {k: v for k, v in full_tables().items() if k != "8"}
        extra = [(8, "Proportion of crimes reported to the police by crime type (%)")]
        ctx = patched(tmp_path, tables, toc_extra=extra)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyNotFoundError, match="no such worksheet"):
            scs.get_reporting_rate()


class TestMalformedTables:
    def test_table_ends_at_first_unlabelled_row(self, tmp_path):
        tables = full_tables()
        tables["8"] = (tables["8"][0], [*reporting_rows(), [None], ["Vandalism", 99, 99, 99, 99]])
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1]:
            assert scs.get_reporting_rate()["pct"].max() < 99

    def test_no_header_row(self, tmp_path):
        tables = full_tables()
        tables["8"] = (tables["8"][0], [["Table 8: x"], ["Vandalism", 1, 2]])
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no header row"):
            scs.get_reporting_rate()

    def test_no_data_rows(self, tmp_path):
        tables = full_tables()
        tables["8"] = (tables["8"][0], [*_preamble("Table 8: x"), ["Percentage reported", *_YEARS[1:]]])
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no data rows"):
            scs.get_reporting_rate()

    def test_missing_source_line(self, tmp_path):
        tables = full_tables()
        tables["2"] = (tables["2"][0], series_rows(source=None))
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no source line"):
            scs.get_victimisation_series()

    def test_period_table_with_interval_header_has_no_year_columns(self, tmp_path):
        tables = full_tables()
        tables["8"] = (tables["8"][0], ci_rows())
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no financial year columns"):
            scs.get_reporting_rate()

    def test_unrecognised_cell(self, tmp_path):
        tables = full_tables()
        rows = reporting_rows()
        rows[6][1] = "lots"
        tables["8"] = (tables["8"][0], rows)
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="Unrecognised cell"):
            scs.get_reporting_rate()

    def test_duplicate_indicator_rows(self, tmp_path):
        tables = full_tables()
        rows = reporting_rows()
        rows.insert(6, list(rows[6]))
        tables["8"] = (tables["8"][0], rows)
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="Duplicate rows"):
            scs.get_reporting_rate()

    def test_ci_missing_columns(self, tmp_path):
        tables = full_tables()
        rows = ci_rows()
        rows[5] = ["Percentage of households", "BE", "LE"]
        tables["1"] = (tables["1"][0], rows)
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="columns"):
            scs.get_victimisation_with_ci()

    def test_ci_title_without_year(self, tmp_path):
        tables = full_tables()
        tables["1"] = (
            tables["1"][0],
            ci_rows(
                title="Table 1: Households/adults victims of crime once or more by crime type and confidence interval"
            ),
        )
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="interview year"):
            scs.get_victimisation_with_ci()

    def test_ci_without_bases(self, tmp_path):
        tables = full_tables()
        tables["1"] = (tables["1"][0], ci_rows(with_base=False))
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="no unweighted base"):
            scs.get_victimisation_with_ci()

    def test_ci_that_does_not_bracket_estimate(self, tmp_path):
        tables = full_tables()
        tables["1"] = (tables["1"][0], ci_rows(lower=0.9, upper=1.2))
        ctx = patched(tmp_path, tables)
        with ctx[0], ctx[1], pytest.raises(SafeCommunitySurveyValidationError, match="does not bracket"):
            scs.get_victimisation_with_ci()


class TestWorkbookDiscovery:
    def test_single_data_tables_link(self):
        links = [
            {"url": "https://x/Findings%20NISCS%20Data%20Tables.xlsx", "text": "Data tables"},
            {"url": "https://x/other.pdf", "text": "pdf"},
        ]
        with patch.object(scs, "scrape_file_links", return_value=links):
            assert scs.get_data_file_url("https://x/p").endswith("Data%20Tables.xlsx")

    def test_single_xlsx_without_data_tables_wording(self):
        with patch.object(scs, "scrape_file_links", return_value=[{"url": "https://x/a.xlsx", "text": "t"}]):
            assert scs.get_data_file_url("https://x/p") == "https://x/a.xlsx"

    @pytest.mark.parametrize(
        "links",
        [
            [],
            [{"url": "https://x/a.xlsx", "text": ""}, {"url": "https://x/b.xlsx", "text": ""}],
            [
                {"url": "https://x/a%20data%20tables.xlsx", "text": ""},
                {"url": "https://x/b%20data%20tables.xlsx", "text": ""},
            ],
        ],
    )
    def test_zero_or_ambiguous_links_raise(self, links):
        with (
            patch.object(scs, "scrape_file_links", return_value=links),
            pytest.raises(SafeCommunitySurveyNotFoundError),
        ):
            scs.get_data_file_url("https://x/p")

    def test_page_failure_raises_not_found(self):
        with (
            patch.object(scs, "scrape_file_links", side_effect=RuntimeError("down")),
            pytest.raises(SafeCommunitySurveyNotFoundError, match="Failed to fetch"),
        ):
            scs.get_data_file_url("https://x/p")

    def test_unreadable_workbook_raises_not_found(self, tmp_path):
        bad = tmp_path / "bad.xlsx"
        bad.write_text("not a workbook")
        with (
            patch.object(scs, "get_data_file_url", return_value="u"),
            patch.object(scs, "download_file", return_value=bad),
            pytest.raises(SafeCommunitySurveyNotFoundError, match="Could not open"),
        ):
            scs.get_reporting_rate()

    def test_download_failure_is_passed_through(self):
        with (
            patch.object(scs, "get_data_file_url", return_value="u"),
            patch.object(scs, "download_file", side_effect=SafeCommunitySurveyNotFoundError("gone")),
            pytest.raises(SafeCommunitySurveyNotFoundError, match="gone"),
        ):
            scs.get_reporting_rate()


class TestHelpers:
    def test_indicator_code(self):
        assert scs.indicator_code("Any NISCTS/NISCS crime [Note 3]") == "any_niscs_crime"
        assert scs.indicator_code("Bicycle theft: bicycle owners only") == scs.indicator_code(
            "Bicycle theft - bicycle owners only"
        )

    @pytest.mark.parametrize(("value", "expected"), [(3, 3.0), ("1,234", 1234.0), (2.5, 2.5)])
    def test_number(self, value, expected):
        assert scs._number(value) == expected

    @pytest.mark.parametrize("value", [None, float("nan"), "x", "[x]", "N/A", " ", "n<100"])
    def test_number_not_available(self, value):
        assert math.isnan(scs._number(value))

    def test_number_rejects_boolean_and_text(self):
        with pytest.raises(SafeCommunitySurveyValidationError):
            scs._number(True)
        with pytest.raises(SafeCommunitySurveyValidationError):
            scs._number("abc")

    def test_base_for_without_bases(self):
        label, value = scs._base_for("Burglary", {})
        assert label == "" and math.isnan(value)
        label, value = scs._base_for("Bicycle theft - bicycle owners only", {"unweighted base - x": ("b", 5.0)})
        assert label == "" and math.isnan(value)


class TestValidateData:
    def test_valid(self):
        assert scs.validate_data(
            pd.DataFrame({"pct": [4.4], "ci_lower": [3.6], "ci_upper": [5.1], "unweighted_base": [3407.0]})
        )

    def test_empty(self):
        with pytest.raises(SafeCommunitySurveyValidationError, match="empty"):
            scs.validate_data(pd.DataFrame())

    def test_percentage_out_of_range(self):
        with pytest.raises(SafeCommunitySurveyValidationError, match="outside 0-100"):
            scs.validate_data(pd.DataFrame({"pct": [101.0]}))

    def test_non_positive_base(self):
        with pytest.raises(SafeCommunitySurveyValidationError, match="base"):
            scs.validate_data(pd.DataFrame({"pct": [1.0], "unweighted_base": [0.0]}))


class TestCli:
    @pytest.mark.parametrize(
        "dataset", ["victimisation", "victimisation-ci", "reporting", "worry", "confidence", *PERCEPTION_IDS]
    )
    def test_datasets_csv(self, workbook, dataset):
        result = CliRunner().invoke(cli, ["justice", "safe-community-survey", "--format", "csv", "--dataset", dataset])
        assert result.exit_code == 0, result.output
        assert "indicator_code" in result.output

    def test_json_and_save(self, workbook, tmp_path):
        result = CliRunner().invoke(cli, ["justice", "safe-community-survey", "--format", "csv", "--format", "json"])
        assert result.exit_code == 0 and '"pct"' in result.output
        for name in ("out.json", "out.csv"):
            target = tmp_path / name
            result = CliRunner().invoke(
                cli, ["justice", "safe-community-survey", "--format", "csv", "--save", str(target)]
            )
            assert result.exit_code == 0 and target.exists()

    def test_error_aborts(self):
        with patch.object(scs, "get_victimisation_series", side_effect=SafeCommunitySurveyNotFoundError("down")):
            result = CliRunner().invoke(cli, ["justice", "safe-community-survey", "--format", "csv"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_latest_release():
    ci = scs.get_victimisation_with_ci(force_refresh=True)
    assert (ci["ci_lower"] <= ci["pct"]).all() and (ci["pct"] <= ci["ci_upper"]).all()
    assert ci["unweighted_base"].min() > 500
    series = scs.get_victimisation_series()
    assert series["year_start"].max() >= 2024
    assert series["pct"].dropna().between(0, 100).all()
    job = scs.get_police_performance_rating()
    assert set(job["survey"]) == {"NISCTS", "NISCS"}
    assert job["unweighted_base"].min() > 1000
