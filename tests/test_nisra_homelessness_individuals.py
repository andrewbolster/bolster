"""Tests for the individuals tables and the release discovery in ``nisra.homelessness``.

The offline tests build workbooks and hub pages in code, laid out like the Apr-Sep 2026 bulletin
(``ni-homelessness-bulletin-apr-sep-2026-tables-individuals.xlsx``); one live smoke test per area checks the real files.
"""

from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from openpyxl import Workbook

from bolster.data_sources.nisra import homelessness as h
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.fallback import FallbackWarning

if TYPE_CHECKING:
    from pathlib import Path

LGDS = [
    "Antrim and Newtownabbey",
    "Ards and North Down",
    "Armagh City, Banbridge and Craigavon",
    "Belfast",
    "Causeway Coast and Glens",
    "Derry City and Strabane",
    "Fermanagh and Omagh",
    "Lisburn and Castlereagh",
    "Mid and East Antrim",
    "Mid Ulster",
    "Newry, Mourne and Down",
]
NOTE = ["1. The statistics are subject to revision.", "Back to Contents"]

REASON_TABLE = [
    ["1.1 Individuals presenting as homeless by reason"],
    ["Reason", "Domestic abuse ", "Other", "Total"],
    [None],
    ["2026-27", None, None, None],
    ["Apr-Sep", 10, "*", 25],
    ["Total", None, None, None],
    [None],
    NOTE,
]
ACCEPTED_TABLE = [
    ["2.1 Individuals accepted as homeless by reason"],
    ["Reason", "Domestic abuse", "Total", "Status of households", None],
    [None, None, None, "Duty discharged", "Live full duty applicants"],
    ["2026-27", None, None, None, None],
    ["Apr-Sep", 7, 9, 2, 7],
    ["Total", None, None, None, None],
    NOTE,
]
PRESENT_LGD = (
    [["1.2 Individuals presenting as homeless by local government district"]]
    + [[None, "2026/27", None], [None, "April-September ", None]]
    + [
        [
            "Local government district (LGD)",
            "Individuals presenting as homeless",
            "Individuals presenting as homeless per 1,000 population",
        ]
    ]
    + [[lgd, 100 + i, 1.5 + i] for i, lgd in enumerate(LGDS)]
    + [[None, None, None], ["Northern Ireland", 1100, 6.5], ["1. Population statistics from NISRA."], NOTE]
)
ACCEPTED_LGD = (
    [["2.2 Households accepted as homeless by local government district"], [None, "2026/27"]]
    + [["Local government district (LGD)", "Apr-Sep"]]
    + [[lgd, 50 + i] for i, lgd in enumerate(LGDS)]
    + [[None, None], ["Northern Ireland", 700], ["Source: NIHE"], NOTE]
)
PLACEMENTS_TYPE = [
    ["3.1 Placements in temporary accommodation by type of accommodation - Individuals"],
    ["Type of accommodation", "HMO ", "Hotel\\B&B", "Total"],
    ["2026-27", None, None, None],
    ["Apr-Sep", 5, 6, 11],
    ["Total", None, None, None],
    NOTE,
]
PLACEMENTS_LGD = (
    [["3.2A Placements in temporary accomodation by local government district - Individuals"], [None, "2026/27"]]
    + [["Local government district (LGD)", "Apr-Sep"]]
    + [[lgd, 5 + i] for i, lgd in enumerate(LGDS)]
    + [["Northern Ireland", 99], NOTE]
)
LENGTH_OF_STAY = [
    ["3.3 Individuals in temporary accommodation by banded length of stay and accommodation type1"],
    [None, None, "< 6 Months", "6 Months to < 12 Month", "Total"],
    [None, "HMO", 3, "*", 4],
    ["Oct", "Hotel\\B&B", 5, 0, 5],
    ["2026", "Total", 8, 1, 9],
    [None, None, None, None, "Source: NIHE"],
    ["1. This refers to a snapshot."],
]


def make_workbook(path: Path, sheets: dict[str, list[list[object]]]) -> Path:
    """Write ``sheets`` (name -> rows) to an .xlsx file."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    workbook.create_sheet("Contents")
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return path


@pytest.fixture
def individuals_workbook(tmp_path: Path) -> Path:
    # Sheet ids are deliberately shuffled / wrong: tables are found by title.
    return make_workbook(
        tmp_path / "individuals.xlsx",
        {
            "A": REASON_TABLE,
            "B": PRESENT_LGD,
            "2.1C": ACCEPTED_TABLE,
            "2.2": ACCEPTED_LGD,
            "3.1": PLACEMENTS_TYPE,
            "3.2": PLACEMENTS_LGD,
            "3.3": LENGTH_OF_STAY,
            "Empty": [],
        },
    )


class TestParseIndividualsTables:
    def test_reason_table_keeps_published_labels_and_suppressed_cells_are_na(self, individuals_workbook):
        df = h.parse_individuals_table(individuals_workbook, "presentations_by_reason")
        assert list(df.columns) == ["year", "period", "reason", "individuals", "is_total"]
        assert df["year"].unique().tolist() == ["2026/27"]
        assert df["period"].unique().tolist() == ["Apr-Sep"]
        assert df["reason"].tolist() == ["Domestic abuse", "Other", "Total"]
        assert str(df["individuals"].dtype) == "Int64"
        assert df["individuals"].tolist()[0] == 10
        assert pd.isna(df["individuals"].iloc[1])  # '*' is never zero
        assert df["individuals"].iloc[2] == 25

    def test_columns_after_total_are_ignored(self, individuals_workbook):
        df = h.parse_individuals_table(individuals_workbook, "acceptances_by_reason")
        assert list(df.columns) == ["year", "period", "reason", "accepted", "is_total"]
        assert df["reason"].tolist() == ["Domestic abuse", "Total"]

    def test_year_total_row_with_values_is_kept(self, tmp_path):
        rows = [row[:] for row in REASON_TABLE]
        rows[5] = ["Total", 1, 2, 3]
        df = h.parse_individuals_table(make_workbook(tmp_path / "t.xlsx", {"1.1": rows}), "presentations_by_reason")
        assert (df["period"] == "Total").sum() == 3

    def test_district_table_pairs_count_with_rate(self, individuals_workbook):
        df = h.parse_individuals_table(individuals_workbook, "presentations_by_district")
        assert list(df.columns) == ["year", "period", "lgd", "individuals", "rate_per_1000", "is_total", "lgd_code"]
        assert len(df) == 12
        assert df["period"].unique().tolist() == ["Apr-Sep"]
        assert df["rate_per_1000"].dtype == "float64"
        assert df.loc[df["lgd"] == "Northern Ireland", "individuals"].iloc[0] == 1100

    def test_district_table_whose_header_row_is_the_period_row(self, individuals_workbook):
        df = h.parse_individuals_table(individuals_workbook, "acceptances_by_district")
        assert list(df.columns) == ["year", "period", "lgd", "accepted", "is_total", "lgd_code"]
        assert df["year"].unique().tolist() == ["2026/27"]
        assert df["accepted"].iloc[-1] == 700

    def test_placements_tables_including_the_misspelt_title(self, individuals_workbook):
        by_type = h.parse_individuals_table(individuals_workbook, "placements_by_type")
        assert by_type["accommodation_type"].tolist() == ["HMO", "Hotel\\B&B", "Total"]
        by_district = h.parse_individuals_table(individuals_workbook, "placements_by_district")
        assert list(by_district.columns) == ["year", "period", "lgd", "placements", "is_total", "lgd_code"]

    def test_length_of_stay_snapshot(self, individuals_workbook):
        df = h.parse_individuals_table(individuals_workbook, "length_of_stay")
        assert list(df.columns) == ["snapshot", "accommodation_type", "length_of_stay", "individuals", "is_total"]
        assert df["snapshot"].unique().tolist() == ["2026-10"]
        assert len(df) == 9
        assert df["individuals"].isna().sum() == 1  # the '*'
        assert (
            df.loc[(df["accommodation_type"] == "Total") & (df["length_of_stay"] == "Total"), "individuals"].iloc[0]
            == 9
        )

    def test_list_and_unknown_table(self, individuals_workbook):
        assert "length_of_stay" in h.list_individuals_tables()
        with pytest.raises(ValueError, match="table must be one of"):
            h.parse_individuals_table(individuals_workbook, "nope")


class TestParseErrors:
    def _one(self, tmp_path: Path, rows: list[list[object]]) -> Path:
        return make_workbook(tmp_path / "bad.xlsx", {"1.1": rows})

    def test_missing_table_is_an_error_naming_sheets(self, tmp_path):
        with pytest.raises(NISRAValidationError, match="found \\[\\]"):
            h.parse_individuals_table(make_workbook(tmp_path / "x.xlsx", {"9.9": REASON_TABLE[:1]}), "length_of_stay")

    def test_duplicate_titles_are_an_error(self, tmp_path):
        path = make_workbook(tmp_path / "x.xlsx", {"a": REASON_TABLE, "b": REASON_TABLE})
        with pytest.raises(NISRAValidationError, match="exactly one sheet"):
            h.parse_individuals_table(path, "presentations_by_reason")

    def test_wide_without_header(self, tmp_path):
        with pytest.raises(NISRAValidationError, match="header row found"):
            h.parse_individuals_table(self._one(tmp_path, [REASON_TABLE[0], ["Other"]]), "presentations_by_reason")

    def test_wide_without_total_column(self, tmp_path):
        rows = [REASON_TABLE[0], ["Reason", "Other", None], ["2026-27"], ["Apr-Sep", 1, 2]]
        with pytest.raises(NISRAValidationError, match="no 'Total' column"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_reason")

    def test_wide_header_with_nothing_after_the_label(self, tmp_path):
        rows = [REASON_TABLE[0], ["Reason", None]]
        with pytest.raises(NISRAValidationError, match="no 'Total' column"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_reason")

    @pytest.mark.parametrize("tail", [[], [["Apr-Sep", 1, 2]], [["2026-27"], ["Back to Contents"]]])
    def test_wide_without_data_rows(self, tmp_path, tail):
        rows = [REASON_TABLE[0], ["Reason", "Other", "Total"], *tail]
        with pytest.raises(NISRAValidationError, match="no data rows"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_reason")

    def test_non_numeric_cell(self, tmp_path):
        rows = [row[:] for row in REASON_TABLE]
        rows[4] = ["Apr-Sep", "abc", 1, 2]
        with pytest.raises(NISRAValidationError, match="non-numeric cell 'abc'"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_reason")

    def test_thousands_separator_is_accepted(self, tmp_path):
        rows = [row[:] for row in REASON_TABLE]
        rows[4] = ["Apr-Sep", "1,234", 1, 2]
        df = h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_reason")
        assert df["individuals"].iloc[0] == 1234

    def test_lgd_without_header(self, tmp_path):
        rows = [PRESENT_LGD[0], ["Belfast", 1, 1.0]]
        with pytest.raises(NISRAValidationError, match="no district header row"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_district")

    def test_lgd_unknown_district(self, tmp_path):
        rows = [*PRESENT_LGD[:4], ["Atlantis", 1, 1.0]]
        with pytest.raises(NISRAValidationError, match="'Atlantis' is not a local government district"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_district")

    def test_lgd_column_without_year_or_period(self, tmp_path):
        rows = [
            PRESENT_LGD[0],
            [None, None, None],
            ["Local government district", "Individuals", "per 1,000"],
            ["Belfast", 1, 1.0],
        ]
        with pytest.raises(NISRAValidationError, match="no year/period header"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_district")

    def test_lgd_table_ending_without_a_footnote(self, tmp_path):
        df = h.parse_individuals_table(self._one(tmp_path, PRESENT_LGD[:-2]), "presentations_by_district")
        assert df["lgd"].iloc[-1] == "Northern Ireland"

    def test_lgd_without_rows(self, tmp_path):
        rows = [*PRESENT_LGD[:4], ["1. Footnote"]]
        with pytest.raises(NISRAValidationError, match="no district rows"):
            h.parse_individuals_table(self._one(tmp_path, rows), "presentations_by_district")

    def test_snapshot_without_band_header(self, tmp_path):
        rows = [LENGTH_OF_STAY[0], [None, None, "Total"]]
        with pytest.raises(NISRAValidationError, match="no length-of-stay header"):
            h.parse_individuals_table(self._one(tmp_path, rows), "length_of_stay")

    def test_snapshot_without_month(self, tmp_path):
        rows = [LENGTH_OF_STAY[0], LENGTH_OF_STAY[1], [None, "HMO", 3, 1, 4]]
        with pytest.raises(NISRAValidationError, match="no snapshot month"):
            h.parse_individuals_table(self._one(tmp_path, rows), "length_of_stay")


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


PUB = "/publications/northern-ireland-homelessness-bulletin-"
HUB_HTML = (
    f'<a href="{PUB}april-september-2026">Apr-Sep 2026</a>'
    f'<a href="{PUB}october-2025-march-2026">Oct-Mar 2026</a>'
    f'<a href="{PUB}october-2025-march-2026">dup</a>'
    f'<a href="{PUB}april-september-2025">Apr-Sep 2025</a><a href="/other">other</a>'
)
PAGES = {
    h._SITE_ROOT + PUB + "april-september-2026": [f"{h._SITE_ROOT}/system/files/2026-12/x-tables-individuals.xlsx"],
    h._SITE_ROOT + PUB + "october-2025-march-2026": [
        f"{h._SITE_ROOT}/system/files/2026-06/other.xlsx",
        f"{h._SITE_ROOT}/system/files/2026-06/ni-homelessness-bulletin-oct-mar-2026-tables.xlsx",
    ],
    h._SITE_ROOT + PUB + "april-september-2025": [f"{h._SITE_ROOT}/system/files/2025-12/x-tables.xlsx"],
}
HOUSEHOLDS_URL = PAGES[h._SITE_ROOT + PUB + "october-2025-march-2026"][1]
INDIVIDUALS_URL = PAGES[h._SITE_ROOT + PUB + "april-september-2026"][0]


@pytest.fixture
def site(monkeypatch):
    """Serve the hub and publication pages offline."""
    monkeypatch.setattr(h, "fetch_soup", lambda url: _soup(HUB_HTML))
    monkeypatch.setattr(
        h, "scrape_file_links", lambda page, ext, base_url=None: [{"url": u, "text": ""} for u in PAGES[page]]
    )


class TestDiscovery:
    def test_hub_lists_publications_newest_first_without_duplicates(self, site):
        pubs = h._hub_publications()
        assert [t for t, _ in pubs] == ["Apr-Sep 2026", "Oct-Mar 2026", "Apr-Sep 2025"]

    def test_hub_without_publications(self, monkeypatch):
        monkeypatch.setattr(h, "fetch_soup", lambda url: _soup("<a href='/x'>x</a>"))
        with pytest.raises(NISRADataNotFoundError, match="links to no"):
            h._hub_publications()

    def test_households_release_is_the_newest_page_with_a_households_workbook(self, site):
        release = h._find_release(individuals=False)
        assert release.workbook_url == HOUSEHOLDS_URL
        assert release.title == "Oct-Mar 2026"
        assert release.newest_title == "Apr-Sep 2026"
        assert release.is_newest is False

    def test_individuals_release(self, site):
        release = h._find_release(individuals=True)
        assert (release.workbook_url, release.is_newest) == (INDIVIDUALS_URL, True)

    def test_urls_are_discovered_not_guessed(self, site):
        assert h.get_latest_publication_url() == HOUSEHOLDS_URL
        assert h.get_latest_individuals_publication_url() == INDIVIDUALS_URL

    @pytest.mark.parametrize("individuals", [False, True])
    def test_no_workbook_anywhere_is_an_error_naming_the_pinned_edition(self, monkeypatch, individuals):
        monkeypatch.setattr(h, "fetch_soup", lambda url: _soup(HUB_HTML))
        monkeypatch.setattr(h, "scrape_file_links", lambda *a, **k: [])
        getter = h.get_latest_individuals_publication_url if individuals else h.get_latest_publication_url
        with pytest.raises(NISRADataNotFoundError, match="allow_fallback=True") as excinfo:
            getter()
        assert "none of the 3 publication pages has a" in str(excinfo.value)
        assert getter(allow_fallback=True) == (h._PINNED_INDIVIDUALS_URL if individuals else h._FALLBACK_URL)


class TestServedRelease:
    @pytest.fixture
    def downloads(self, monkeypatch, individuals_workbook):
        urls: list[str] = []

        def download(url, **kwargs):
            urls.append(url)
            return individuals_workbook

        monkeypatch.setattr(h, "download_file", download)
        monkeypatch.setattr(h, "parse_presentations", lambda path: pd.DataFrame({"presentations": [1]}))
        monkeypatch.setattr(h, "parse_acceptances", lambda path: pd.DataFrame({"acceptances": [2]}))
        return urls

    def test_households_from_older_release_are_loud_and_schema_unchanged(self, site, downloads):
        with pytest.warns(FallbackWarning, match="Oct-Mar 2026.*Apr-Sep 2026"):
            df = h.get_latest_data("presentations")
        assert downloads == [HOUSEHOLDS_URL]
        assert list(df.columns) == ["presentations"]  # no marker columns: output is identical to the old behaviour
        release = df.attrs["release"]
        assert release["title"] == "Oct-Mar 2026"
        assert release["newest_publication"] == "Apr-Sep 2026"
        assert release["is_newest_publication"] is False
        assert release["workbook_url"] == HOUSEHOLDS_URL

    def test_individuals_from_newest_release_are_not_warned_about(self, site, downloads):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            df = h.get_individuals_presentations_by_district()
        assert downloads == [INDIVIDUALS_URL]
        assert df.attrs["release"]["is_newest_publication"] is True
        assert "fallback_used" not in df.columns

    def test_pinned_individuals_fallback_is_marked_and_not_silent(self, monkeypatch, downloads):
        monkeypatch.setattr(h, "_find_release", lambda individuals: (_ for _ in ()).throw(OSError("down")))
        with pytest.raises(NISRADataNotFoundError):
            h.get_individuals_table("length_of_stay")
        with pytest.warns(FallbackWarning):
            df = h.get_individuals_table("length_of_stay", allow_fallback=True)
        assert downloads == [h._PINNED_INDIVIDUALS_URL]
        assert df["fallback_used"].all()
        assert df.attrs["fallback"]["served"] == h._PINNED_INDIVIDUALS_EDITION
        assert "release" not in df.attrs

    def test_unknown_table_is_a_value_error_before_any_network(self, downloads):
        with pytest.raises(ValueError, match="table must be one of"):
            h.get_individuals_table("nope", allow_fallback=True)
        assert downloads == []

    @pytest.mark.parametrize(
        ("getter", "table"),
        [
            (h.get_individuals_presentations_by_reason, "presentations_by_reason"),
            (h.get_individuals_presentations_by_district, "presentations_by_district"),
            (h.get_individuals_acceptances_by_reason, "acceptances_by_reason"),
            (h.get_individuals_acceptances_by_district, "acceptances_by_district"),
            (h.get_temporary_accommodation_placements_by_type, "placements_by_type"),
            (h.get_temporary_accommodation_placements_by_district, "placements_by_district"),
            (h.get_temporary_accommodation_by_length_of_stay, "length_of_stay"),
        ],
    )
    def test_each_getter_serves_its_table(self, site, downloads, individuals_workbook, getter, table):
        expected = h.parse_individuals_table(individuals_workbook, table)
        pd.testing.assert_frame_equal(getter(), expected)


@pytest.mark.network
class TestLiveSmoke:
    def test_households_come_from_a_release_that_has_them(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FallbackWarning)
            df = h.get_latest_data("acceptances", force_refresh=True)
        assert "individuals" not in df.attrs["release"]["workbook_url"]
        assert "Northern Ireland" in set(df["lgd"])

    def test_individuals_tables_parse_and_suppression_is_not_zero(self):
        by_district = h.get_individuals_presentations_by_district(force_refresh=True)
        assert set(by_district["lgd"]) >= {"Belfast", "Northern Ireland"}
        assert by_district["rate_per_1000"].between(0, 50).all()
        stay = h.get_temporary_accommodation_by_length_of_stay()
        assert stay["individuals"].isna().any()
        for table in h.list_individuals_tables():
            assert not h.get_individuals_table(table).empty
