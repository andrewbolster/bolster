"""Tests for dfi.mais3_road_casualties.

Offline tests build a small workbook laid out like the published one (tables stacked on a sheet, titles that wrap
over two rows, blank PSNI cells before 2002); one light live smoke test reads the real publication.
"""

import copy
from unittest.mock import patch

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfi import mais3_road_casualties as m
from bolster.data_sources.dfi.mais3_road_casualties import Mais3DataNotFoundError, Mais3ValidationError

_PUB = "/publications/clinically-serious-injured-mais-3-road-casualties-northern-ireland-"


def default_sheets():
    """Sheet name -> raw rows, shaped like the real workbook but with two or three years."""
    return {
        "Cover": [
            ["Cover"],
            ["Table 9: Admissions to hospital and PSNI reported serious injuries, a title with no rows beneath it"],
        ],
        "Table 1": [
            ["Table 1a: Admissions* to hospital in Northern Ireland for road traffic collisions, by severity of"],
            ["injury based on the Abbreviated Injury Scale: 2023-2024"],
            [],
            ["Year_Admission", "Mais 1-2", "Mais 3+", "Mais Unknown", "Total"],
            [2023, 449, 69, 56, 574],
            [2024, 458, 50, 60, 568],
            ["Total", 907, 119, 116, 1142],
            ["* A single patient may have more than one admission"],
            ["Home"],
            [],
            ["Table 1b: Admissions* to hospital in Northern Ireland for road traffic collisions, by severity of"],
            ["injury based on the Abbreviated Injury Scale: 2023-2024"],
            [],
            ["Years", "MAIS 1-2", "MAIS 3+", "MAIS Unknown", "Total"],
            ["2022 - 2024", 466.7, 59.3, 58.0, 584.0],
        ],
        "Table 2": [
            ["Table 2: Admissions to hospital for road traffic collisions and PSNI reported serious injuries in"],
            ["Northern Ireland: 2023-2024"],
            [],
            ["year", "Number of Admissions", "MAIS3+", "MAIS3+/Admissions", "PSNI Serious Injuries"],
            [2023, 574, 69, 0.12, 880],
            [2024, 568, 50, 0.088, 939],
            ["2023 - 2024", 1142, 119, 0.104, 1819],
        ],
        "Table 3": [
            ["Table 3: Hospital admissions, MAIS3+ casualties, and PSNI reported serious injuries for road"],
            ["traffic collisions, by sex: Northern Ireland: 2001-2002"],
            [],
            [None, "Hospital Admissions", None, None, None, "MAIS3+", None, None, None, "PSNI Serious Injuries*"]
            + [None] * 3,
            ["Year"] + ["Male", "Female", "Total", "% Male"] * 3,
            [2001, 10, 5, 15, 0.67, 4, 1, 5, 0.8, None, None, None, None],
            [2002, 12, 6, 18, 0.67, 5, 2, 7, 0.7, 9, 3, 12, 0.75],
            ["Total", 22, 11, 33, 0.67, 9, 3, 12, 0.7, 9, 3, 12, 0.75],
            ["* The Department holds PSNI data from 2002"],
        ],
        "Table 4": [
            ["Table 4: Hospital admissions, MAIS3+ casualties, and PSNI reported serious injuries for road"],
            ["traffic collisions, by age: Northern Ireland: 2001-2002"],
            [],
            ["Casualty", "Age", 2001, "2002", "2001-2002"],
            ["Hospital Admissions", "0-9", 5, 6, 11],
            [None, "70+", 10, 12, 22],
            [None, "Total", 15, 18, 33],
            [None, "% 70+", 0.66, 0.66, 0.66],
            ["MAIS3+", "0-9", 1, 2, 3],
            [None, "70+", 4, 5, 9],
            [None, "Total", 5, 7, 12],
            [None, "% 70+", 0.8, 0.7, 0.7],
            ["PSNI", "0-9", None, 4, 4],
            [None, "70+", None, 7, 7],
            [None, "Total", None, 12, 12],
            [None, "% 70+", None, 0.6, 0.6],
            ["Note: for MAIS3+ casualties and hospital admissions, age refers to age at the start"],
            [],
            ["Table 4b: MAIS3+ casualties from road traffic collisions, by age: Northern Ireland, Rolling Average"],
            [],
            ["Age", "2001 - 2003"],
            ["0-9", 1.5],
        ],
        "Table 6": [
            ["Table 6a: MAIS3+ casualties and PSNI reported serious injuries for road traffic collisions, by "],
            ["road user type: Northern Ireland: 2020-2024"],
            [None, "MAIS3+", "PSNI Sis"],
            [None, "MAIS3+", None, "PSNI"],
            ["Road User", "Number", "%age", "Number", "%age"],
            ["Pedestrian", 58, 0.5, 747, 0.6],
            ["Car", 139, 0.5, 2367, 0.4],
            ["Unpublished", None, None, None, None],
            ["Total", 197, 1, 3114, 1],
            ["Home"],
            [],
            ["Table 6c: Number of MAIS 3+ casualties by road user type, Northern Ireland: 2023-2024"],
            [],
            ["Year", "Pedestrian", "Pedal Cyclist", "Motor cyclist", "Car", "Other", "Unknown", "Total"],
            [2023, 14, 5, 10, 32, 7, 1, 69],
            [2024, 6, 6, 8, 23, 7, 0, 50],
            ["Home"],
            [],
            ["Table 6d: Number of MAIS 3+ casualties by selected road user type, Northern Ireland 2023-2024"],
            [],
            ["Year", "Pedestrian"],
            ["23-24", 12.0],
        ],
    }


def write_workbook(sheets, path):
    with pd.ExcelWriter(path) as writer:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False, header=False)
    return path


@pytest.fixture
def build(tmp_path):
    """Callable ``build(edit=None)`` returning a patch that serves the fixture workbook (optionally edited)."""
    counter = iter(range(1000))

    def _build(edit=None):
        sheets = copy.deepcopy(default_sheets())
        if edit is not None:
            edit(sheets)
        path = write_workbook(sheets, tmp_path / f"w{next(counter)}.xlsx")
        return patch.object(m, "_open", return_value=pd.ExcelFile(path))

    return _build


def set_cell(sheet, row, col, value):
    def edit(sheets):
        sheets[sheet][row][col] = value

    return edit


class TestAccessors:
    def test_admissions_by_severity_ignores_rolling_table(self, build):
        with build():
            df = m.get_admissions_by_severity()
        assert list(df.columns) == ["year", "mais_1_2", "mais_3_plus", "mais_unknown", "total"]
        assert df["year"].tolist() == [2023, 2024]
        assert df["mais_3_plus"].tolist() == [69, 50]

    def test_mais3_vs_police(self, build):
        with build():
            df = m.get_mais3_vs_police()
        assert df["police_serious_injuries"].tolist() == [880, 939]
        assert df.loc[df["year"] == 2024, "mais3_share_of_admissions"].iloc[0] == pytest.approx(50 / 568)

    def test_by_sex_omits_unpublished_police_years(self, build):
        with build():
            df = m.get_by_sex()
        assert set(df["sex"]) == {"male", "female"}
        police = df[df["measure"] == "police_serious_injuries"]
        assert police["year"].unique().tolist() == [2002]
        assert len(df[(df["year"] == 2001)]) == 4  # admissions and MAIS 3+ only
        assert (
            df.loc[(df["year"] == 2002) & (df["measure"] == "mais3_plus") & (df["sex"] == "male"), "count"].iloc[0] == 5
        )

    def test_by_age_drops_total_and_percentage_rows(self, build):
        with build():
            df = m.get_by_age()
        assert set(df["age_band"]) == {"0-9", "70+"}
        assert set(df["year"]) == {2001, 2002}
        police = df[df["measure"] == "police_serious_injuries"]
        assert police["year"].unique().tolist() == [2002]

    def test_by_age_tolerates_unattributed_age(self, build):
        with build(set_cell("Table 4", 6, 2, 16)):  # admissions 2001: bands 15 against total 16
            df = m.get_by_age()
        assert len(df) > 0

    def test_by_road_user(self, build):
        with build():
            df = m.get_by_road_user()
        assert set(df["road_user"]) == {"pedestrian", "pedal_cyclist", "motor_cyclist", "car", "other", "unknown"}
        assert df.groupby("year")["mais3_plus"].sum().tolist() == [69, 50]

    def test_road_user_comparison(self, build):
        with build():
            df = m.get_road_user_comparison()
        assert df["period_start"].unique().tolist() == [2020]
        assert df["period_end"].unique().tolist() == [2024]
        assert df.set_index("road_user")["police_serious_injuries"].to_dict() == {"pedestrian": 747, "car": 2367}


class TestErrors:
    def test_missing_table(self, build):
        with build(lambda s: s.pop("Table 2")), pytest.raises(Mais3DataNotFoundError, match="No table titled"):
            m.get_mais3_vs_police()

    def test_non_numeric_cell(self, build):
        with build(set_cell("Table 2", 4, 2, "n/a")), pytest.raises(Mais3ValidationError, match="Non-numeric"):
            m.get_mais3_vs_police()

    def test_missing_column(self, build):
        with build(set_cell("Table 2", 3, 2, "Other")), pytest.raises(Mais3ValidationError, match="missing columns"):
            m.get_mais3_vs_police()

    def test_year_rows_requires_at_least_one_year(self):
        with pytest.raises(Mais3DataNotFoundError, match="no year rows"):
            m._year_rows(pd.DataFrame([["Total", 1]]), {1: "x"}, "demo")

    def test_duplicate_years(self, build):
        with (
            build(lambda s: s["Table 2"].insert(5, [2023, 1, 1, 0.1, 1])),
            pytest.raises(Mais3ValidationError, match="Duplicate"),
        ):
            m.get_mais3_vs_police()

    def test_negative_counts(self, build):
        with build(set_cell("Table 2", 4, 2, -1)), pytest.raises(Mais3ValidationError, match="Negative"):
            m.get_mais3_vs_police()

    def test_severity_components_must_sum(self, build):
        with build(set_cell("Table 1", 4, 1, 450)), pytest.raises(Mais3ValidationError, match="do not sum"):
            m.get_admissions_by_severity()

    def test_sex_table_needs_three_groups(self, build):
        with build(set_cell("Table 3", 3, 9, None)), pytest.raises(Mais3ValidationError, match="column groups"):
            m.get_by_sex()

    def test_sex_table_unknown_group(self, build):
        with build(set_cell("Table 3", 3, 5, "Something else")), pytest.raises(Mais3ValidationError, match="measure"):
            m.get_by_sex()

    def test_sex_table_one_sex_blank(self, build):
        with build(set_cell("Table 3", 5, 2, None)), pytest.raises(Mais3ValidationError, match="only one sex"):
            m.get_by_sex()

    def test_age_table_without_years(self, build):
        def edit(sheets):
            for col in (2, 3):
                sheets["Table 4"][3][col] = "x"

        with build(edit), pytest.raises(Mais3ValidationError, match="no year columns"):
            m.get_by_age()

    def test_age_table_without_counts(self, build):
        def edit(sheets):
            for row in sheets["Table 4"][4:16]:
                row[2] = row[3] = None

        with build(edit), pytest.raises(Mais3DataNotFoundError, match="no counts"):
            m.get_by_age()

    def test_age_bands_exceeding_total(self, build):
        with build(set_cell("Table 4", 6, 2, 14)), pytest.raises(Mais3ValidationError, match="exceed"):
            m.get_by_age()

    def test_road_user_header_needs_total(self, build):
        with build(set_cell("Table 6", 13, 7, None)), pytest.raises(Mais3ValidationError, match="road user columns"):
            m.get_by_road_user()

    def test_road_user_types_must_sum(self, build):
        with build(set_cell("Table 6", 14, 4, 33)), pytest.raises(Mais3ValidationError, match="do not sum"):
            m.get_by_road_user()

    def test_comparison_needs_period_in_title(self, build):
        with (
            build(set_cell("Table 6", 1, 0, "road user type: Northern Ireland")),
            pytest.raises(Mais3ValidationError, match="no period"),
        ):
            m.get_road_user_comparison()

    def test_comparison_needs_numeric_rows(self, build):
        def edit(sheets):
            for row in sheets["Table 6"][5:9]:
                row[1] = None

        with build(edit), pytest.raises(Mais3DataNotFoundError, match="no numeric rows"):
            m.get_road_user_comparison()

    def test_comparison_needs_group_header(self, build):
        def edit(sheets):
            sheets["Table 6"][3][3] = None
            sheets["Table 6"][2][2] = None

        with build(edit), pytest.raises(Mais3ValidationError, match="no header row"):
            m.get_road_user_comparison()

    def test_comparison_needs_total(self, build):
        with build(set_cell("Table 6", 8, 0, "Sum")), pytest.raises(Mais3ValidationError, match="missing road user"):
            m.get_road_user_comparison()

    def test_comparison_must_sum_to_total(self, build):
        with build(set_cell("Table 6", 8, 1, 200)), pytest.raises(Mais3ValidationError, match="do not sum"):
            m.get_road_user_comparison()


class TestHelpers:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [(2024, True), (2024.0, True), ("2024", True), ("2020-2024", False), (float("nan"), False), (True, False)],
    )
    def test_is_year(self, value, expected):
        assert m._is_year(value) is expected

    def test_number_or_none(self):
        assert m._number_or_none("abc") is None
        assert m._number_or_none(3) == 3.0

    def test_blank_number_is_none(self):
        assert m._number(None, "x") is None

    def test_validate_data(self):
        good = pd.DataFrame({"year": [2023, 2024], "mais3_plus": [1.0, 2.0]})
        assert m.validate_data(good, key=["year"])
        with pytest.raises(Mais3ValidationError, match="empty"):
            m.validate_data(good.iloc[0:0])
        with pytest.raises(Mais3ValidationError, match="two distinct years"):
            m.validate_data(good.iloc[:1])
        assert m.validate_data(good.iloc[:1], year_column=None)
        with pytest.raises(Mais3ValidationError, match="Negative"):
            m.validate_data(good.assign(mais3_plus=[-1.0, 2.0]))
        with pytest.raises(Mais3ValidationError, match="Duplicate"):
            m.validate_data(good.assign(year=2024), key=["year"], year_column=None)


def _soup(html):
    return BeautifulSoup(html, "html.parser")


class TestDiscovery:
    def test_list_publications_newest_first_and_resubmission_suffix(self):
        html = (
            f'<a href="{_PUB}1999-2015">a</a><a href="{_PUB}1999-2018-1">b</a><a href="{_PUB}1999-2024">c</a><a href="{_PUB}latest">d</a>'
            '<a href="/publications/other-1999-2030">x</a><a href="/about">y</a>'
        )
        with patch.object(m, "fetch_soup", return_value=_soup(html)):
            pubs = m.list_publications()
        assert [p["end_year"] for p in pubs] == [2024, 2018, 2015]
        assert pubs[0]["page_url"] == f"{m.BASE_URL}{_PUB}1999-2024"

    def test_list_publications_none_linked(self):
        with (
            patch.object(m, "fetch_soup", return_value=_soup("<a href='/x'>x</a>")),
            pytest.raises(Mais3DataNotFoundError, match="No dated"),
        ):
            m.list_publications()

    def test_list_publications_fetch_failure(self):
        with (
            patch.object(m, "fetch_soup", side_effect=RuntimeError("boom")),
            pytest.raises(Mais3DataNotFoundError, match="Failed to fetch"),
        ):
            m.list_publications()

    def test_find_publication_xlsx(self):
        links = [{"url": "https://x/y.xlsx", "text": "t"}]
        with patch.object(m, "scrape_file_links", return_value=links):
            assert m.find_publication_xlsx("https://x/page") == "https://x/y.xlsx"

    def test_find_publication_xlsx_missing(self):
        with (
            patch.object(m, "scrape_file_links", return_value=[]),
            pytest.raises(Mais3DataNotFoundError, match="No .xlsx"),
        ):
            m.find_publication_xlsx("https://x/page")

    def test_find_publication_xlsx_fetch_failure(self):
        with (
            patch.object(m, "scrape_file_links", side_effect=RuntimeError("boom")),
            pytest.raises(Mais3DataNotFoundError, match="Failed to fetch"),
        ):
            m.find_publication_xlsx("https://x/page")

    def test_latest_publication_does_not_fall_back_to_older_vintage(self):
        pubs = [{"end_year": 2025, "page_url": "p25"}, {"end_year": 2024, "page_url": "p24"}]
        seen = []

        def find(url, force_refresh=False):
            seen.append(url)
            raise Mais3DataNotFoundError("none")

        with (
            patch.object(m, "list_publications", return_value=pubs),
            patch.object(m, "find_publication_xlsx", find),
            pytest.raises(Mais3DataNotFoundError),
        ):
            m.get_latest_publication_url()
        assert seen == ["p25"]

    def test_latest_publication_url(self):
        pubs = [{"end_year": 2025, "page_url": "p25"}]
        with (
            patch.object(m, "list_publications", return_value=pubs),
            patch.object(m, "find_publication_xlsx", return_value="https://x/w.xlsx"),
        ):
            assert m.get_latest_publication_url() == ("https://x/w.xlsx", 2025)

    def test_open_downloads_the_newest_workbook(self, tmp_path):
        path = write_workbook(default_sheets(), tmp_path / "w.xlsx")
        with (
            patch.object(m, "get_latest_publication_url", return_value=("https://x/w.xlsx", 2025)),
            patch.object(m, "download_file", return_value=path),
        ):
            assert "Table 2" in m._open(False).sheet_names


class TestCli:
    def test_command_prints_table(self, build):
        with build():
            result = CliRunner().invoke(cli, ["dfi", "mais3-road-casualties", "--table", "vs-police"])
        assert result.exit_code == 0, result.output
        assert "2024,568.0,50.0,939.0" in result.output

    @pytest.mark.parametrize("table", ["severity", "sex", "age", "road-user", "road-user-comparison"])
    def test_every_table_selectable(self, build, table):
        with build():
            result = CliRunner().invoke(cli, ["dfi", "mais3-road-casualties", "--table", table])
        assert result.exit_code == 0, result.output

    def test_json_output_and_error_exit(self, build):
        with build():
            result = CliRunner().invoke(cli, ["dfi", "mais3-road-casualties", "--format", "json"])
        assert result.exit_code == 0
        assert '"mais3_plus"' in result.output
        with patch.object(m, "get_mais3_vs_police", side_effect=Mais3DataNotFoundError("gone")):
            result = CliRunner().invoke(cli, ["dfi", "mais3-road-casualties"])
        assert result.exit_code != 0


class TestLive:
    def test_latest_publication_reads_headline_series(self):
        """One light smoke test against the published workbook (the page cache is bypassed)."""
        df = m.get_mais3_vs_police(force_refresh=True)
        assert df["year"].min() == 1999
        assert df["year"].is_monotonic_increasing
        assert (df["mais3_plus"] < df["admissions"]).all()
        assert df["police_serious_injuries"].notna().all()
