"""Tests for DfC Personal Independence Payment statistics.

Offline tests build small workbooks that mirror the layout of the published ones (an ODS in the
current layout, and an XLSX in the 2023 layout where the district table is numbered differently), so
parsing, title-based table lookup, suppression handling and the ``history`` walk run without a
network. One light live smoke test follows the repo's integration-test style.
"""

import math

import openpyxl
import pandas as pd
import pytest

from bolster.data_sources.dfc import personal_independence_payment as pip
from tests.frames import ragged_frame

_LGD_ROWS = [
    ["Antrim and Newtownabbey", "8,790", "7%", "16,340", "7%"],
    ["Ards and North Down", "9,210", "8%", "16,680", "7%"],
    ["Armagh City, Banbridge and Craigavon", "12,290", "10%", "23,660", "10%"],
    ["Belfast", "26,520", "22%", "52,080", "23%"],
    ["Causeway Coast and Glens", "9,400", "8%", "17,020", "7%"],
    ["Derry City and Strabane", "13,850", "12%", "25,900", "11%"],
    ["Fermanagh and Omagh", "6,090", "5%", "13,790", "6%"],
    ["Lisburn and Castlereagh", "7,210", "6%", "13,270", "6%"],
    ["Mid Ulster", "7,470", "6%", "15,570", "7%"],
    ["Mid and East Antrim", "8,610", "7%", "15,350", "7%"],
    ["Newry, Mourne and Down", "10,420", "9%", "21,110", "9%"],
    ["Not Listed", "380", "0%", "630", "0%"],
    ["Total", "120,230", "100%", "231,390", "100%"],
]
_LGD_HEADER = ["Local Government District", "New Claims", "% of New Claims", "Total Claims", "% of Total Claims"]
_AGE_HEADER = ["Age Band (years)", "Female", "Male", "Total"]
_AGE_ROWS = [
    ["(a) 16-24", "7,760", "11,440", "19,200"],
    ["(b) 25-34", "11,750", "12,240", "23,990"],
    ["(c) 35-44", "18,080", "14,940", "33,020"],
    ["(d) 45-54", "22,790", "17,420", "40,200"],
    ["(e) 55-65", "39,580", "30,830", "70,410"],
    ["(f) 66+", "24,370", "20,210", "44,570"],
    ["Total", "124,330", "107,060", "231,390"],
]


def _front_matter(title, subtitle):
    return [[title], [subtitle], ["This worksheet contains one table."], ["Link to Contents Page"]]


def _snapshot_sheet(number, title, subtitle, header, rows):
    return (f"Table_{number}", _front_matter(f"Table {number}: {title}", subtitle) + [header] + rows)


def _write_ods(path, sheets):
    """Write ``[(name, rows)]`` as an ODS workbook (cells are plain text, as in the published files)."""
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets:
            ragged_frame(rows).to_excel(writer, sheet_name=name, header=False, index=False)


def _write_xlsx(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)


def _current_sheets(lgd_number=9):
    series_head = ["Date"]
    return [
        ("Contents", [["Personal Independence Payment (PIP) NI Statistics - August 2026"]]),
        _snapshot_sheet(
            1,
            "PIP Registrations by Rules Employed (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules Registrations", "SREL Registrations", "Total Registrations"],
            [["Jul 2026", "2,900", "20", "2,920"], ["Aug 2026", "2,770", "40", "2,800"]],
        ),
        _snapshot_sheet(
            2,
            "PIP Clearances by Rules Employed (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules Clearances", "SREL Clearances", "Total Clearances"],
            [["Aug 2026", "1", "1", "2"]],
        ),
        _snapshot_sheet(
            3,
            "PIP Clearances Summary: Award Outcomes and Clearance Times (weeks registration to clearance)",
            "(5-year Time Series), September 2021 to August 2026",
            series_head
            + [
                "Claims Awarded",
                "Claims Disallowed",
                "Claims Withdrawn",
                "Clearances Total",
                "Average Weeks to Clear (registration to clearance)",
            ],
            [["Jul 2026", "890", "1,560", "110", "2,560", "20"], ["Aug 2026", "830", "1,680", "-", "2,550", "21"]],
        ),
        _snapshot_sheet(
            5,
            "PIP Award Rates (5-year Time Series)",
            "September 2021 to August 2026",
            series_head + ["Normal Rules, New Claims (Including Withdrawn)", "ALL Claims (Excluding Withdrawn)"],
            [["Jul 2026", "30%", "36%"], ["Aug 2026", "29%", "33%"]],
        ),
        _snapshot_sheet(
            6,
            "PIP Claims in Payment by Level of Award - All Claims (5-year Time Series)",
            "September 2021 to August 2026 [note 2]",
            series_head + ["Enhanced DL & Enhanced Mob", "Standard DL Only", "Total"],
            [["Jul 2026", "97,380", "26,190", "230,880"], ["Aug 2026", "97,500", "26,320", "231,390"]],
        ),
        _snapshot_sheet(
            7, "PIP Claims in Payment by Age and Gender", "at 31 August 2026 [note 11]", _AGE_HEADER, _AGE_ROWS
        ),
        _snapshot_sheet(
            lgd_number,
            "PIP Claims in Payment by Local Government District",
            "at 31 August 2026 [note 12]",
            _LGD_HEADER,
            _LGD_ROWS,
        ),
    ]


@pytest.fixture
def current_ods(tmp_path):
    path = tmp_path / "current.ods"
    _write_ods(path, _current_sheets())
    return path


class TestTitleLookup:
    def test_district_table_found_by_title_whatever_its_number(self, tmp_path):
        """The 2023 workbooks number the district table 25 and put it behind a differently named sheet."""
        path = tmp_path / "feb2023.xlsx"
        header = [
            "Local Government District",
            "New Claims",
            "% of New Claims",
            "Reassessment Claims",
            "% of Reassessment Claims",
            "Total Claims",
            "% of Total Claims",
        ]
        rows = [[r[0], r[1], 0.07, 100, 0.1, r[3].replace(",", ""), 0.07] for r in _LGD_ROWS[:-2]]
        rows.append(["Not Listed", 190, 0, 190, 0, 190, 0])
        rows.append(["Total", 1, 1, 1, 1, "231390", 1])
        _write_xlsx(
            path,
            [
                (
                    "Table 24",
                    _front_matter("Table 24: PIP Claims in Payment by Age and Gender,", "as at 28 February 2023"),
                ),
                (
                    "Table 25",
                    _front_matter(
                        "Table 25: PIP Claims in Payment by Local Government District and DLA Reassessment Indicator",
                        "as at 28 February 2023 [note 18]",
                    )
                    + [header]
                    + rows,
                ),
            ],
        )
        sheets = pip.read_sheets(path)
        table = pip.find_table(sheets, pip._TITLE_LGD, "2023-02", "district")
        df = pip.parse_lgd_table(table, "2023-02")
        assert df["as_at"].iloc[0] == pd.Timestamp("2023-02-28")
        assert df.loc[df["lgd_name"] == "Belfast", "total_claims"].iloc[0] == 52080
        assert df.loc[df["lgd_name"] == "Belfast", "reassessment_claims"].iloc[0] == 100
        assert df.attrs["published_total"] == 231390

    def test_same_title_different_table_number_in_ods(self, tmp_path):
        a, b = tmp_path / "a.ods", tmp_path / "b.ods"
        _write_ods(a, _current_sheets(lgd_number=9))
        _write_ods(b, _current_sheets(lgd_number=25))
        frames = []
        for path in (a, b):
            sheets = pip.read_sheets(path)
            frames.append(pip.parse_lgd_table(pip.find_table(sheets, pip._TITLE_LGD, "x", "district"), "x"))
        pd.testing.assert_frame_equal(frames[0], frames[1])

    def test_missing_table_names_release(self, current_ods):
        sheets = [s for s in pip.read_sheets(current_ods) if s[0] != "Table_9"]
        with pytest.raises(pip.PIPTableNotFoundError, match="2022-11"):
            pip.find_table(sheets, pip._TITLE_LGD, "2022-11", "claims by district")

    def test_ambiguous_title_raises(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        sheets.append(("Dup", [["Table 99: PIP Claims in Payment by Local Government District"]]))
        with pytest.raises(pip.PIPTableNotFoundError, match="several"):
            pip.find_table(sheets, pip._TITLE_LGD, "x", "district")

    def test_development_prefix_is_ignored(self):
        rows = [["Official statistics in development - Table 15: PIP claims award review outcome rates"]]
        assert pip._title_of(rows) == "pip claims award review outcome rates"


class TestParsing:
    def test_read_sheets_handles_ods_and_xlsx(self, current_ods, tmp_path):
        xlsx = tmp_path / "x.xlsx"
        _write_xlsx(xlsx, [("S", [["a", 1], ["b", 2.0]])])
        assert pip.read_sheets(xlsx)[0][1] == [["a", "1"], ["b", "2"]]
        assert {name for name, _ in pip.read_sheets(current_ods)} >= {"Table_9", "Table_7"}

    def test_lgd_frame(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        df = pip.parse_lgd_table(pip.find_table(sheets, pip._TITLE_LGD, "2026-08", "district"), "2026-08")
        assert list(df.columns) == [
            "release",
            "as_at",
            "district",
            "lgd_name",
            "new_claims",
            "reassessment_claims",
            "total_claims",
            "is_unallocated",
        ]
        assert set(df["lgd_name"].dropna()) == set(pip.LGD_NAMES)
        assert len(df) == 12 and df["lgd_name"].isna().sum() == 1
        assert df["reassessment_claims"].isna().all()
        assert pip.validate_data(df)

    def test_age_frame(self, current_ods):
        sheets = pip.read_sheets(current_ods)
        df = pip.parse_age_sex_table(pip.find_table(sheets, pip._TITLE_AGE_SEX, "2026-08", "age"), "2026-08")
        assert list(df["age_band"]) == ["16-24", "25-34", "35-44", "45-54", "55-65", "66+"]
        assert df["total"].sum() == 231390
        assert pip.validate_data(df)

    def test_unknown_district_raises(self):
        rows = _front_matter("Table 9: PIP Claims in Payment by Local Government District", "at 31 August 2026") + [
            _LGD_HEADER,
            ["Atlantis", "1", "0%", "1", "0%"],
        ]
        with pytest.raises(pip.PIPDataError, match="Atlantis"):
            pip.parse_lgd_table(rows, "x")

    def test_missing_district_raises(self):
        rows = _front_matter("Table 9: PIP Claims in Payment by Local Government District", "at 31 August 2026") + [
            _LGD_HEADER,
            ["Belfast", "1", "0%", "1", "0%"],
            ["Total", "1", "0%", "1", "0%"],
        ]
        with pytest.raises(pip.PIPDataError, match="missing districts"):
            pip.parse_lgd_table(rows, "x")

    def test_suppression_symbols_become_nan(self):
        for symbol in ("-", "*", "[x]", "[c]", "", "..", "N/A"):
            assert math.isnan(pip.parse_count(symbol))
        assert pip.parse_count("1,230 [note 3]") == 1230
        assert pip.parse_count("33%") == 33.0

    def test_unrecognised_cell_raises(self):
        with pytest.raises(pip.PIPDataError):
            pip.parse_count("about 10")

    def test_normalise_lgd(self):
        assert pip.normalise_lgd("Newry, Mourne & Down") == "Newry, Mourne and Down"
        assert pip.normalise_lgd("BELFAST") == "Belfast"

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("Armagh City, Banbridge & Craigavon", "Armagh City, Banbridge and Craigavon"),
            ("Derry City & Strabane", "Derry City and Strabane"),
            ("Mid & East Antrim", "Mid and East Antrim"),
            ("Ards and North Down", "Ards and North Down"),
        ],
    )
    def test_normalise_lgd_spellings(self, raw, expected):
        assert pip.normalise_lgd(raw) == expected

    def test_normalise_lgd_unknown_raises_pip_error(self):
        with pytest.raises(pip.PIPDataError, match="Atlantis"):
            pip.normalise_lgd("Atlantis")

    def test_lgd_names_are_the_shared_districts(self):
        assert len(pip.LGD_NAMES) == 11
        assert list(pip.LGD_NAMES) == sorted(pip.LGD_NAMES)

    def test_as_at_missing_raises(self):
        with pytest.raises(pip.PIPDataError):
            pip.parse_as_at([["Table 9"], ["no date"]], "x")

    def test_as_at_two_digit_year(self):
        assert pip.parse_as_at([["t"], ["as at 28 February 23"]], "x") == pd.Timestamp("2023-02-28")


class TestPublicApi:
    @pytest.fixture
    def offline(self, current_ods, monkeypatch):
        monkeypatch.setattr(
            pip, "_open_release", lambda release, force_refresh: ("2026-08", pip.read_sheets(current_ods))
        )

    def test_monthly_flows(self, offline):
        df = pip.get_monthly_flows()
        assert list(df["month"]) == [pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-01")]
        assert (df["total_registrations"] == [2920, 2800]).all()
        assert math.isnan(df["claims_withdrawn"].iloc[1])
        assert df["award_rate_all_claims_excluding_withdrawn_pct"].tolist() == [36.0, 33.0]
        assert set(df["release"]) == {"2026-08"}

    def test_award_levels_selects_all_claims_series(self, offline):
        df = pip.get_award_levels()
        assert {"enhanced_dl_enhanced_mob", "standard_dl_only", "total"} <= set(df.columns)
        assert df["total"].iloc[-1] == 231390

    def test_get_claims(self, offline):
        assert (
            pip.get_claims_by_lgd()["total_claims"].sum() == 231400
        )  # rounded rows sum to 10 above the published total
        assert pip.get_claims_by_age_sex()["total"].sum() == 231390

    def test_history_walks_releases_and_names_missing_release(self, tmp_path, monkeypatch):
        good = tmp_path / "good.ods"
        _write_ods(good, _current_sheets())
        bad = tmp_path / "bad.ods"
        _write_ods(bad, [s for s in _current_sheets() if s[0] != "Table_9"])
        files = {"2026-05": good, "2026-08": good, "2026-02": bad}
        publications = [{"release": r, "year": int(r[:4]), "month": int(r[5:]), "url": r} for r in files]
        monkeypatch.setattr(pip, "list_publications", lambda force_refresh=False: publications)
        monkeypatch.setattr(
            pip, "_publication_file_url", lambda publication, force_refresh=False: publication["release"]
        )
        monkeypatch.setattr(pip, "download_file", lambda url, force_refresh=False: files[url])

        df = pip.history("lgd", since="2026-05")
        assert list(df["release"].unique()) == ["2026-05", "2026-08"]
        with pytest.raises(pip.PIPTableNotFoundError, match="2026-02"):
            pip.history("lgd", since="2026-02")
        assert pip.history("age_sex", since="2026-05", until="2026-05")["release"].nunique() == 1
        with pytest.raises(pip.PIPDataError, match="Unknown table"):
            pip.history("constituency")  # type: ignore[arg-type]
        with pytest.raises(pip.PIPDataNotFoundError):
            pip.history("lgd", since="2030-01")


class TestValidation:
    def _frame(self, **overrides):
        df = pd.DataFrame({"release": ["x", "x"], "total_claims": [100.0, 100.0]})
        df.attrs["published_total"] = 200.0
        for key, value in overrides.items():
            df.attrs[key] = value
        return df

    def test_ok(self):
        assert pip.validate_data(self._frame())

    def test_empty(self):
        with pytest.raises(pip.PIPValidationError):
            pip.validate_data(pd.DataFrame(columns=["release", "total_claims"]))

    def test_mismatch(self):
        with pytest.raises(pip.PIPValidationError, match="published total"):
            pip.validate_data(self._frame(published_total=300.0))

    def test_missing_total(self):
        with pytest.raises(pip.PIPValidationError, match="no published total"):
            pip.validate_data(self._frame(published_total=None))

    def test_multiple_releases(self):
        df = pd.concat([self._frame(), self._frame().assign(release="y")])
        with pytest.raises(pip.PIPValidationError, match="single release"):
            pip.validate_data(df)


def _soup(html):
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def _topic_page(monkeypatch, releases):
    anchors = "".join(f'<a href="/publications/personal-independence-payment-statistics-{r}">x</a>' for r in releases)
    monkeypatch.setattr(pip, "fetch_soup", lambda url, force_refresh=False: _soup(anchors + '<a href="/other">y</a>'))


class TestDiscovery:
    def test_publications_sorted_newest_first_and_deduplicated(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026", "november-2025", "august-2026"])
        pubs = pip.list_publications()
        assert [p["release"] for p in pubs] == ["2026-08", "2026-02", "2025-11"]
        assert pubs[0]["url"] == (
            "https://www.communities-ni.gov.uk/publications/personal-independence-payment-statistics-august-2026"
        )

    def test_fetch_failure_is_wrapped(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise ConnectionError("down")

        monkeypatch.setattr(pip, "fetch_soup", boom)
        with pytest.raises(pip.PIPDataNotFoundError, match="Could not fetch .*down"):
            pip.list_publications()

    def test_page_without_releases(self, monkeypatch):
        _topic_page(monkeypatch, [])
        with pytest.raises(pip.PIPDataNotFoundError, match="No PIP statistics releases found"):
            pip.list_publications()

    def test_resolve_publication_latest_named_and_unknown(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        assert pip._resolve_publication(None)["release"] == "2026-08"
        assert pip._resolve_publication("2026-02")["release"] == "2026-02"
        with pytest.raises(pip.PIPDataNotFoundError, match=r"release '2020-01'.*Available releases: 2026-08, 2026-02"):
            pip._resolve_publication("2020-01")

    def test_file_url_prefers_ods_then_xlsx(self, monkeypatch):
        by_extension = {".ods": [], ".xlsx": [{"url": "https://x/t.xlsx"}]}
        monkeypatch.setattr(
            pip, "scrape_file_links", lambda url, file_extension, force_refresh: by_extension[file_extension]
        )
        assert pip._publication_file_url({"url": "p"}) == "https://x/t.xlsx"
        by_extension[".ods"] = [{"url": "https://x/t.ods"}, {"url": "https://x/other.ods"}]
        assert pip._publication_file_url({"url": "p"}) == "https://x/t.ods"

    def test_file_url_failures(self, monkeypatch):
        monkeypatch.setattr(pip, "scrape_file_links", lambda url, file_extension, force_refresh: [])
        with pytest.raises(pip.PIPDataNotFoundError, match="No .ods or .xlsx tables file linked on p"):
            pip._publication_file_url({"url": "p"})

        def boom(url, file_extension, force_refresh):
            raise TimeoutError("slow")

        monkeypatch.setattr(pip, "scrape_file_links", boom)
        with pytest.raises(pip.PIPDataNotFoundError, match="Could not fetch p: slow"):
            pip._publication_file_url({"url": "p"})

    def test_find_latest_and_open_release(self, current_ods, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        monkeypatch.setattr(pip, "_publication_file_url", lambda publication, force_refresh=False: "https://x/t.ods")
        monkeypatch.setattr(pip, "download_file", lambda url, force_refresh=False: current_ods)
        latest = pip.find_latest_publication()
        assert latest["release"] == "2026-08"
        assert latest["file_url"] == "https://x/t.ods"
        release, sheets = pip._open_release("2026-02", False)
        assert release == "2026-02"
        assert "Table_9" in [name for name, _ in sheets]


class TestRawReadingEdgeCases:
    def test_xlsx_blank_rows_are_dropped(self, tmp_path):
        path = tmp_path / "b.xlsx"
        _write_xlsx(path, [("S", [["Title"], [None, None], ["a", None, "b"]])])
        assert pip.read_sheets(path) == [("S", [["Title"], ["a", "", "b"]])]

    def test_title_of_empty_sheet_is_empty(self):
        assert pip._title_of([]) == ""
        assert pip._title_of([[]]) == ""

    def test_header_row_missing(self):
        with pytest.raises(pip.PIPTableNotFoundError, match="2026-08 'what' table has no header row starting 'Date'"):
            pip._header_index([["x"], []], "Date", "2026-08", "what")


class TestParsingEdgeCases:
    def test_parse_count_percent_and_note_marker(self):
        assert pip.parse_count("52% [note 3]") == 52.0
        assert pip.parse_count(" 1,234 ") == 1234.0

    @pytest.mark.parametrize("subtitle", ["at 31 Smarch 2026", "at 31 February 2026"])
    def test_impossible_snapshot_date_is_rejected(self, subtitle):
        with pytest.raises(pip.PIPDataError, match="Could not find an 'at <date>' snapshot date in the 2026-08 table"):
            pip.parse_as_at([["t"], [subtitle]], "2026-08")

    def test_bad_date_then_good_date_uses_the_good_one(self):
        rows = [["t"], ["at 31 February 2026"], ["at 28 February 2026"]]
        assert pip.parse_as_at(rows, "x") == pd.Timestamp("2026-02-28")

    def _lgd_rows(self, header=None, rows=None):
        return [
            ["Table 9: x"],
            ["at 31 August 2026"],
            header or _LGD_HEADER,
            *(rows if rows is not None else _LGD_ROWS),
        ]

    def test_lgd_header_without_total_claims(self):
        header = ["Local Government District", "New Claims", "% of New Claims"]
        with pytest.raises(pip.PIPDataError, match="2026-08 district table has no 'Total Claims' column"):
            pip.parse_lgd_table(self._lgd_rows(header=header), "2026-08")

    def test_lgd_blank_labels_skipped_short_rows_nan_and_no_total_row(self):
        rows = [r for r in _LGD_ROWS if r[0] != "Total"]
        rows.insert(2, ["", "1", "", "2", ""])
        rows[4] = ["Belfast", "26,520"]
        df = pip.parse_lgd_table(self._lgd_rows(rows=rows), "2026-08")
        belfast = df[df["lgd_name"] == "Belfast"].iloc[0]
        assert math.isnan(belfast["total_claims"])
        assert belfast["new_claims"] == 26520
        assert len(df) == 12
        assert df.attrs["published_total"] is None

    def test_lgd_without_new_claims_columns_gives_nan(self):
        header = ["Local Government District", "Total Claims"]
        rows = [[r[0], r[3]] for r in _LGD_ROWS]
        df = pip.parse_lgd_table(self._lgd_rows(header=header, rows=rows), "2026-08")
        assert df["new_claims"].isna().all()
        assert df["reassessment_claims"].isna().all()
        assert df.attrs["published_total"] == 231390

    def test_lgd_with_no_district_rows(self):
        with pytest.raises(pip.PIPDataError, match="2026-08 district table is missing districts"):
            pip.parse_lgd_table(self._lgd_rows(rows=[["Total", "1", "", "2", ""]]), "2026-08")

    def _age_rows(self, header=None, rows=None):
        return [
            ["Table 7: x"],
            ["at 31 August 2026"],
            header or _AGE_HEADER,
            *(rows if rows is not None else _AGE_ROWS),
        ]

    @pytest.mark.parametrize("missing", ["Female", "Male", "Total"])
    def test_age_header_missing_a_column(self, missing):
        header = [h for h in _AGE_HEADER if h != missing]
        with pytest.raises(pip.PIPDataError, match=f"2026-08 age table has no '{missing.lower()}' column"):
            pip.parse_age_sex_table(self._age_rows(header=header), "2026-08")

    def test_age_total_row_missing_blank_rows_and_short_rows(self):
        rows = [r for r in _AGE_ROWS if r[0] != "Total"]
        rows.insert(1, [""])
        rows[0] = ["(a) 16-24", "7,760"]
        df = pip.parse_age_sex_table(self._age_rows(rows=rows), "2026-08")
        assert list(df["age_band"]) == ["16-24", "25-34", "35-44", "45-54", "55-65", "66+"]
        assert df["female"].iloc[0] == 7760
        assert df[["male", "total"]].iloc[0].isna().all()
        assert df.attrs["published_total"] is None

    def test_age_table_without_rows(self):
        with pytest.raises(pip.PIPDataError, match="2026-08 age table has no age-band rows"):
            pip.parse_age_sex_table(self._age_rows(rows=[]), "2026-08")
        with pytest.raises(pip.PIPDataError, match="no age-band rows"):
            pip.parse_age_sex_table(self._age_rows(rows=[["Total", "1", "2", "3"]]), "2026-08")


class TestTimeSeriesEdgeCases:
    def test_header_missing(self):
        with pytest.raises(pip.PIPTableNotFoundError, match="2026-08 'flows' table has no header row starting 'Date'"):
            pip.parse_time_series([["t"], ["Month", "A"]], "2026-08", "flows")

    def test_no_monthly_rows(self):
        with pytest.raises(pip.PIPDataError, match="2026-08 'flows' table has no monthly rows"):
            pip.parse_time_series([["Date", "A"], ["Source: DfC"]], "2026-08", "flows")

    def test_stops_at_first_non_month_and_pads_short_rows(self):
        rows = [
            ["Date", "A [note 1]", "B"],
            ["Jul 2026", "1,000"],
            ["Aug 2026", "2", "3"],
            ["Notes"],
            ["Sep 2026", "9", "9"],
        ]
        df = pip.parse_time_series(rows, "2026-08", "flows", prefix="p_", suffix="_s")
        assert list(df.columns) == ["month", "p_a_s", "p_b_s"]
        assert list(df["month"]) == [pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-01")]
        assert df["p_a_s"].tolist() == [1000.0, 2.0]
        assert math.isnan(df["p_b_s"].iloc[0])
        assert df["p_b_s"].iloc[1] == 3.0

    def test_flows_missing_one_of_the_tables_names_it(self, monkeypatch):
        sheets = [s for s in _current_sheets() if s[0] != "Table_5"]
        monkeypatch.setattr(pip, "_open_release", lambda release, force_refresh: ("2026-08", sheets))
        with pytest.raises(
            pip.PIPTableNotFoundError, match="2026-08 workbook has no table titled like 'PIP award rates'"
        ):
            pip.get_monthly_flows()

    def test_award_levels_missing_table(self, monkeypatch):
        sheets = [s for s in _current_sheets() if s[0] != "Table_6"]
        monkeypatch.setattr(pip, "_open_release", lambda release, force_refresh: ("2026-08", sheets))
        with pytest.raises(
            pip.PIPTableNotFoundError, match="no table titled like 'claims in payment by level of award"
        ):
            pip.get_award_levels()


class TestHistoryEdgeCases:
    @pytest.fixture
    def releases(self, monkeypatch, tmp_path):
        good = tmp_path / "good.ods"
        _write_ods(good, _current_sheets())
        files = {"2025-11": good, "2026-02": good, "2026-05": good}
        pubs = [{"release": r, "year": int(r[:4]), "month": int(r[5:]), "url": r} for r in files]
        monkeypatch.setattr(pip, "list_publications", lambda force_refresh=False: pubs)
        monkeypatch.setattr(
            pip, "_publication_file_url", lambda publication, force_refresh=False: publication["release"]
        )
        monkeypatch.setattr(pip, "download_file", lambda url, force_refresh=False: files[url])

    def test_since_and_until_bound_the_walk_oldest_first(self, releases):
        df = pip.history("age_sex", since="2025-11", until="2026-02")
        assert list(df["release"].unique()) == ["2025-11", "2026-02"]
        assert len(df) == 12

    def test_default_start_is_feb_2023_so_all_releases_included(self, releases):
        assert list(pip.history("lgd")["release"].unique()) == ["2025-11", "2026-02", "2026-05"]

    def test_empty_window_message_names_both_bounds(self, releases):
        with pytest.raises(pip.PIPDataNotFoundError, match="between 2026-03 and 2026-04"):
            pip.history("lgd", since="2026-03", until="2026-04")
        with pytest.raises(pip.PIPDataNotFoundError, match="between 2027-01 and latest"):
            pip.history("age_sex", since="2027-01")

    def test_unknown_table_lists_options(self):
        with pytest.raises(pip.PIPDataError, match=r"Unknown table 'flows'; expected one of \['age_sex', 'lgd'\]"):
            pip.history("flows")  # type: ignore[arg-type]


class TestValidationEdgeCases:
    def _frame(self, column="total_claims", values=(100.0, 100.0), total=200.0):
        df = pd.DataFrame({"release": ["x"] * len(values), column: list(values)})
        df.attrs["published_total"] = total
        return df

    def test_age_frame_uses_total_column(self):
        assert pip.validate_data(self._frame(column="total"))
        with pytest.raises(pip.PIPValidationError, match="total sums to 200 but the published total is 400"):
            pip.validate_data(self._frame(column="total", total=400.0))

    def test_nan_published_total(self):
        with pytest.raises(pip.PIPValidationError, match="no published total"):
            pip.validate_data(self._frame(total=float("nan")))

    def test_tolerance_is_relative(self):
        assert pip.validate_data(self._frame(total=201.0))
        with pytest.raises(pip.PIPValidationError, match="published total"):
            pip.validate_data(self._frame(total=201.0), tolerance=0.001)

    def test_negative_counts_rejected(self):
        with pytest.raises(pip.PIPValidationError, match="Negative counts in total_claims"):
            pip.validate_data(self._frame(values=(-10.0, 210.0)))

    def test_nan_cells_are_ignored_in_negative_check(self):
        assert pip.validate_data(self._frame(values=(200.0, float("nan"))))


@pytest.mark.integration
class TestLiveSmoke:
    """One light live check: the latest release's district and age tables reconcile."""

    @pytest.fixture(scope="class")
    def latest(self):
        try:
            return pip.find_latest_publication()
        except pip.PIPDataNotFoundError as e:
            pytest.skip(f"communities-ni.gov.uk unavailable: {e}")

    def test_latest_district_and_age_tables(self, latest):
        lgd = pip.get_claims_by_lgd(latest["release"])
        age = pip.get_claims_by_age_sex(latest["release"])
        assert pip.validate_data(lgd) and pip.validate_data(age)
        assert set(lgd["lgd_name"].dropna()) == set(pip.LGD_NAMES)
        assert lgd.attrs["published_total"] == age.attrs["published_total"]


class TestCli:
    def test_history_rejects_flow_tables(self):
        from click.testing import CliRunner

        from bolster.cli import cli

        result = CliRunner().invoke(cli, ["dfc", "pip", "--table", "flows", "--history"])
        assert result.exit_code != 0
        assert "lgd and age-sex" in result.output

    def test_csv_output(self, monkeypatch, current_ods):
        from click.testing import CliRunner

        from bolster.cli import cli

        monkeypatch.setattr(
            pip, "_open_release", lambda release, force_refresh: ("2026-08", pip.read_sheets(current_ods))
        )
        result = CliRunner().invoke(cli, ["dfc", "pip", "--table", "age-sex"])
        assert result.exit_code == 0, result.output
        assert "16-24" in result.output and "66+" in result.output
