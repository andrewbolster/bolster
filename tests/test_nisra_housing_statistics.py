"""Tests for the annual NI Housing Statistics dwelling stock by tenure (Table 1.2a).

The workbooks are built in code (ODS and XLSX) from a trimmed copy of the real sheet
layout, so everything except the single smoke test is offline.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import housing_statistics as hs
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from tests.frames import ragged_frame

if TYPE_CHECKING:
    from pathlib import Path

TITLE = "1.2a  Estimated stock of dwellings by Tenure and Local Government District 20251,2,3,4,5,6"
HEADER = [
    "Local government district",
    "Total Housing Stock3",
    "Total occupied Housing Stock4",
    "Owner Occupied",
    "Rented Privately or with job/business",
    "Social Rented5",
    "Lives Rent Free",
]
DISTRICTS = [
    "Antrim & Newtownabbey",
    "Ards & North Down",
    "Armagh City, Banbridge & Craigavon",
    "Belfast",
    "Causeway Coast & Glens",
    "Derry City & Strabane",
    "Fermanagh & Omagh",
    "Lisburn & Castlereagh",
    "Mid & East Antrim",
    "Mid Ulster",
    "Newry, Mourne & Down",
]


def _rows(title: str = TITLE, header: list[str] | None = None, belfast: list[object] | None = None) -> list[list]:
    body = [[name, "1000", "900", "600", "200", "100", "100"] for name in DISTRICTS]
    body[3] = ["Belfast", *(belfast or ["162400", "151200", "74900", "30200", "42800", "3200"])]
    return [
        [title],
        [None],
        header or HEADER,
        *body,
        ["Northern Ireland", "841800", "787900", "508100", "134200", "127900", "17600"],
        [None] * 6 + ["SOURCE: DoF LPS, NISRA Census 2021, NIHE, NIFHA"],
        ["1. Figures rounded to the nearest hundred"],
    ]


def _write(path: Path, sheets: dict[str, list[list]]) -> Path:
    engine = "odf" if path.suffix == ".ods" else "openpyxl"
    with pd.ExcelWriter(path, engine=engine) as writer:
        for name, rows in sheets.items():
            width = max((len(r) for r in rows), default=1)
            frame = pd.DataFrame([r + [None] * (width - len(r)) for r in rows])
            frame.to_excel(writer, sheet_name=name, header=False, index=False)
    return path


def _workbook(tmp_path: Path, name: str = "w.ods", **kwargs: object) -> Path:
    return _write(
        tmp_path / name, {"Contents": [["Contents"]], "Other": [["1.3 Household tenure"]], "T9": _rows(**kwargs)}
    )


class TestParse:
    @pytest.mark.parametrize("name", ["w.ods", "w.xlsx"])
    def test_both_engines_give_the_same_tidy_table(self, tmp_path, name):
        found = hs._find_table(hs._open_workbook(_workbook(tmp_path, name)))
        assert found is not None
        df = hs._parse_table(*found)
        assert list(df.columns) == [
            "lgd",
            "total_stock",
            "occupied_stock",
            "owner_occupied",
            "private_rented",
            "social_rented",
            "rent_free",
            "reference_year",
            "lgd_code",
        ]
        assert len(df) == 12
        assert set(df["lgd"]) == hs._KNOWN_LGDS
        belfast = df[df["lgd"] == "Belfast"].iloc[0]
        assert (belfast.total_stock, belfast.owner_occupied, belfast.social_rented) == (162400, 74900, 42800)
        assert (df["reference_year"] == 2025).all()
        assert hs.validate_data(df)

    def test_table_found_by_title_not_sheet_name_and_empty_sheets_skipped(self, tmp_path):
        path = _write(tmp_path / "w.ods", {"Blank": [[None]], "Renamed": _rows()})
        found = hs._find_table(hs._open_workbook(path))
        assert found is not None
        assert found[0].shape[0] > 12

    def test_no_titled_sheet(self, tmp_path):
        path = _write(tmp_path / "w.ods", {"T1_2a": [["1.2 Total housing stock 2008-2026"]]})
        assert hs._find_table(hs._open_workbook(path)) is None

    def test_suppressed_cells_are_nan_never_zero(self, tmp_path):
        found = hs._find_table(hs._open_workbook(_workbook(tmp_path, belfast=["162,400", "..", "-", "*", "", "n/a"])))
        assert found is not None
        belfast = hs._parse_table(*found).set_index("lgd").loc["Belfast"]
        assert belfast.total_stock == 162400
        assert belfast.drop(["total_stock", "reference_year", "lgd_code"]).isna().all()

    def test_title_year_without_footnotes(self):
        df = hs._parse_table(ragged_frame(_rows()), "1.2a Estimated stock of dwellings 2026")
        assert (df["reference_year"] == 2026).all()

    def test_title_without_year(self):
        with pytest.raises(NISRAValidationError, match="reference year"):
            hs._parse_table(ragged_frame(_rows()), "1.2a Estimated stock")

    def test_missing_header_row(self):
        raw = ragged_frame(_rows())
        raw.iat[2, 0] = "District"
        with pytest.raises(NISRAValidationError, match="header row"):
            hs._parse_table(raw, TITLE)

    def test_missing_column_named(self):
        header = [h for h in HEADER if not h.startswith("Social")] + ["Something else"]
        with pytest.raises(NISRAValidationError, match="social_rented"):
            hs._parse_table(ragged_frame(_rows(header=header)), TITLE)

    def test_columns_located_by_label_not_position(self):
        header = [HEADER[0], *reversed(HEADER[1:])]
        body = [[r[0], *reversed(r[1:])] for r in _rows()[3:15]]
        raw = ragged_frame([[TITLE] + [None] * 6, [None] * 7, header, *body])
        df = hs._parse_table(raw, TITLE).set_index("lgd")
        assert df.loc["Northern Ireland", "total_stock"] == 841800
        assert df.loc["Northern Ireland", "rent_free"] == 17600


class TestValidate:
    def _good(self) -> pd.DataFrame:
        return hs._parse_table(ragged_frame(_rows()), TITLE)

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            hs.validate_data(self._good().iloc[0:0])

    def test_districts(self):
        with pytest.raises(NISRAValidationError, match="Districts"):
            hs.validate_data(self._good().iloc[1:])

    def test_negative(self):
        df = self._good()
        df.loc[0, "total_stock"] = -1.0
        with pytest.raises(NISRAValidationError, match="Negative"):
            hs.validate_data(df)


HUB_HTML = """
<a href="/topics/housing-statistics">Housing statistics</a>
<a href="/publications/northern-ireland-housing-statistics-2024-25">2024-25</a>
<a href="/publications/northern-ireland-housing-statistics-2025-26">2025-26</a>
<a href="/publications/northern-ireland-housing-statistics-2025-26">dup</a>
<a href="/publications/northern-ireland-housing-statistics-2023-24">2023-24</a>
"""


class TestDiscovery:
    def test_publications_newest_first_deduplicated(self, monkeypatch):
        monkeypatch.setattr(hs, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(HUB_HTML, "html.parser"))
        pubs = hs._publications(False)
        assert [e for e, _ in pubs] == ["2025-26", "2024-25", "2023-24"]
        assert (
            pubs[0][1] == "https://www.communities-ni.gov.uk/publications/northern-ireland-housing-statistics-2025-26"
        )

    def test_no_publications(self, monkeypatch):
        monkeypatch.setattr(
            hs, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup("<a href='/x'>x</a>", "html.parser")
        )
        with pytest.raises(NISRADataNotFoundError, match="No Northern Ireland Housing Statistics"):
            hs._publications(False)

    def test_section1_link_chosen_from_page(self, monkeypatch):
        links = [{"url": "https://x/tables2.ods", "text": ""}, {"url": "https://x/files/TABLES1.ods", "text": ""}]
        monkeypatch.setattr(hs, "scrape_file_links", lambda *a, **k: links)
        assert hs._section1_url("2025-26", "https://x/p", False) == "https://x/files/TABLES1.ods"

    def test_section1_link_missing(self, monkeypatch):
        monkeypatch.setattr(hs, "scrape_file_links", lambda *a, **k: [{"url": "https://x/tables2.ods", "text": ""}])
        with pytest.raises(NISRADataNotFoundError, match="2025-26"):
            hs._section1_url("2025-26", "https://x/p", False)


@pytest.fixture
def editions(tmp_path, monkeypatch):
    """Three editions: 2025-26 (ref 2025), 2024-25 (no table), 2023-24 (ref 2023)."""
    files = {
        "2025-26": _workbook(tmp_path, "a.ods"),
        "2024-25": _write(tmp_path / "b.ods", {"T1_2": [["1.2 Total housing stock"]]}),
        "2023-24": _workbook(tmp_path, "c.ods", title=TITLE.replace("2025", "2023")),
    }
    monkeypatch.setattr(hs, "_publications", lambda force_refresh: [(e, f"page/{e}") for e in files])
    monkeypatch.setattr(hs, "_section1_url", lambda edition, page, force_refresh: f"file/{edition}")
    monkeypatch.setattr(hs, "download_file", lambda url, **k: files[url.removeprefix("file/")])
    return files


class TestGetDwellingStock:
    def test_default_is_newest_edition(self, editions):
        df = hs.get_dwelling_stock_by_tenure()
        assert (df["reference_year"] == 2025).all()

    def test_requested_year_in_newest(self, editions):
        assert (hs.get_dwelling_stock_by_tenure(year=2025)["reference_year"] == 2025).all()

    def test_older_year_skips_editions_without_the_table(self, editions):
        assert (hs.get_dwelling_stock_by_tenure(year=2023)["reference_year"] == 2023).all()

    def test_unpublished_year_between_editions_raises_no_fallback(self, editions):
        with pytest.raises(NISRADataNotFoundError, match="for 2024"):
            hs.get_dwelling_stock_by_tenure(year=2024)

    def test_year_older_than_everything_raises(self, editions):
        with pytest.raises(NISRADataNotFoundError, match="for 2020"):
            hs.get_dwelling_stock_by_tenure(year=2020)

    def test_future_year_raises(self, editions):
        with pytest.raises(NISRADataNotFoundError, match="for 2030"):
            hs.get_dwelling_stock_by_tenure(year=2030)

    def test_newest_edition_without_table_raises_not_older_data(self, editions, monkeypatch):
        monkeypatch.setattr(hs, "_publications", lambda force_refresh: [("2024-25", "p"), ("2023-24", "q")])
        with pytest.raises(NISRADataNotFoundError, match="No table titled"):
            hs.get_dwelling_stock_by_tenure()


class TestCli:
    def _patch(self, monkeypatch, tmp_path):
        df = hs._parse_table(ragged_frame(_rows()), TITLE)
        seen = {}

        def fake(year=None, force_refresh=False):
            seen["year"] = year
            return df

        monkeypatch.setattr(hs, "get_dwelling_stock_by_tenure", fake)
        return seen

    def test_csv_json_and_year(self, monkeypatch, tmp_path):
        seen = self._patch(monkeypatch, tmp_path)
        runner = CliRunner()
        out = runner.invoke(cli, ["nisra", "housing-statistics", "--format", "csv", "--period", "2025"])
        assert out.exit_code == 0 and "Belfast" in out.output and seen["year"] == 2025
        out = runner.invoke(cli, ["nisra", "housing-statistics", "--format", "csv", "--format", "json"])
        assert out.exit_code == 0 and '"lgd"' in out.output

    @pytest.mark.parametrize("name", ["o.csv", "o.json"])
    def test_save(self, monkeypatch, tmp_path, name):
        self._patch(monkeypatch, tmp_path)
        target = tmp_path / name
        out = CliRunner().invoke(cli, ["nisra", "housing-statistics", "--format", "csv", "--export", str(target)])
        assert out.exit_code == 0 and target.exists()

    def test_error_aborts(self, monkeypatch):
        def boom(year=None, force_refresh=False):
            raise NISRADataNotFoundError("no 1999")

        monkeypatch.setattr(hs, "get_dwelling_stock_by_tenure", boom)
        out = CliRunner().invoke(cli, ["nisra", "housing-statistics", "--format", "csv", "--period", "1999"])
        assert out.exit_code != 0


@pytest.mark.network
def test_live_smoke():
    df = hs.get_dwelling_stock_by_tenure(force_refresh=True)
    assert hs.validate_data(df)
    assert df.loc[df["lgd"] == "Northern Ireland", "total_stock"].iloc[0] > 800_000
