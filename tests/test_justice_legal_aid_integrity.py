"""Tests for the legal aid statistics module.

Parsing, discovery and validation are tested offline against small ODS workbooks built in
code in the layout of the real bulletins. A single smoke test reads the live latest edition.
"""

import math
from pathlib import Path

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from odf.opendocument import OpenDocumentSpreadsheet
from odf.table import Table, TableCell, TableRow
from odf.text import P

from bolster.data_sources.justice import legal_aid as la
from bolster.data_sources.justice.legal_aid import (
    LegalAidDataError,
    LegalAidDataNotFoundError,
    LegalAidValidationError,
)

YEARS = ["2024/25", "2025/26"]
LGD_NAMES = [d.name for d in la.LGDS]


def _write_ods(path: Path, sheets: dict[str, list[list[str]]]) -> Path:
    doc = OpenDocumentSpreadsheet()
    for name, rows in sheets.items():
        table = Table(name=name)
        for row in rows:
            tr = TableRow()
            for text in row:
                cell = TableCell(valuetype="string")
                cell.addElement(P(text=text))
                tr.addElement(cell)
            table.addElement(tr)
        doc.spreadsheet.addElement(table)
    doc.save(str(path))
    return path


def _sheet(title: str, header: list[str], body: list[list[str]]) -> list[list[str]]:
    return [
        ["Annex Table"],
        [title],
        ["This worksheet contains one table. Notes can be found on the notes worksheet."],
        header,
        *body,
    ]


def _year_rows(values: dict[tuple[str, ...], list[str]]) -> list[list[str]]:
    return [[*labels, *vals] for labels, vals in values.items()]


def _annual_sheets() -> dict[str, list[list[str]]]:
    hdr = ["Category of Service", "Case Type", *YEARS]
    apps = {
        ("Criminal Total", "All"): ["40", "43"],
        ("Criminal Courts", "Crown Court"): ["30", "-"],
        ("Civil Total", "All"): ["20", "19"],
        ("Advice and Assistance Civil", "of which Matrimonial"): ["1", "2"],
        ("Grand Total", "All"): ["60", "62"],
    }
    spend = {
        ("Criminal Total", "All"): ["£1,000", "£2,000"],
        ("Civil Total", "All"): ["£500", "£1,000"],
        ("Grand Total", "All"): ["£1,500", "£3,003"],
    }
    return {
        "Index_of_Tables": [["Index of Tables"], ["Table A1", "Applications granted, 2024/25 to 2025/26"]],
        "A1": _sheet("Table A1: Applications granted, 2024/25 to 2025/26 [note1]", hdr, _year_rows(apps)),
        "A2": _sheet("Table A2: Authorised expenditure, 2024/25 to 2025/26", hdr, _year_rows(spend)),
        "A3": _sheet(
            "Table A3: Authorised expenditure by Provider Type, 2024/25 to 2025/26",
            ["Provider Type", "Category of Service", *YEARS],
            [["Solicitor", "All", "£5", "£6"]],
        ),
        "A4": _sheet(
            "Table A4: Civil applications granted, by Primary Nature, 2024/25 to 2025/26",
            ["Category of Service", "Primary Nature", *YEARS],
            [["Advice and Assistance", "Family", "3", "4"]],
        ),
        "A5": _sheet(
            "Table A5: Civil authorised expenditure, by Primary Nature, 2024/25 to 2025/26",
            ["Category of Service", "Primary Nature", *YEARS],
            [["Advice and Assistance", "Family", "£3", "£4"]],
        ),
        "A6": _sheet(
            "Table A6: Annual Children Order applications granted, 2024/25 to 2025/26",
            ["Public/Private", "Category of Service", "Primary Nature", *YEARS],
            [["Public Children Order", "Representation Higher", "All", "7", "8"]],
        ),
        "A7": _sheet(
            "Table A7: Annual Children Order authorised expenditure, 2024/25 to 2025/26",
            ["Public/Private", "Category of Service", "Primary Nature", *YEARS],
            [["Public Children Order", "Representation Higher", "All", "£7", "£8"]],
        ),
        "A8": _sheet(
            "Table A8: Taxed Expenditure, 2025/26 (Revised)",
            hdr,
            [["Criminal Total", "All", "£9", "£10"]],
        ),
        "A9": _sheet(
            "Table A9: Civil Taxed expenditure, by Primary Nature, 2025/26",
            ["Category of Service", "Primary Nature", *YEARS],
            [["Representation Higher", "TOTAL", "£9", "£10"]],
        ),
    }


def _lgd_rows(extra: list[str]) -> list[list[str]]:
    return [[name, *extra] for name in LGD_NAMES]


def _utilisation_sheets() -> dict[str, list[list[str]]]:
    apps_cols = ["Applications granted - Criminal", "Applications granted - Civil", "Applications granted - TOTAL"]
    return {
        "A1": _sheet(
            "Table A1: Registered Legal Aid Service Providers by Type, 2024/25 to 2025/26",
            ["Provider", *YEARS],
            [["Solicitor Firms", "431", "422"], ["of which Junior (Barrister at Law)", "509", "514"]],
        ),
        "A2": _sheet(
            "Table A2: Registered Solicitor Firms by Local Government District (LGD), 2025/26 [note1] [note 2]",
            [
                "Local Government District ",
                "Solicitor Firms",
                "NI Population",
                "Firms per 100k Population",
                "Average Distance to Nearest Firm in Miles",
            ],
            [*_lgd_rows(["10", "100,000", "10.0", "1.5"]), ["Total", "110", "1,100,000", "10.0", "2.2"]],
        ),
        "A3": _sheet(
            "Table A3: Authorised Expenditure by Provider Type, 2024/25 to 2025/26",
            ["Provider Type", *YEARS],
            [["Solicitor Firm", "£1,000", "£2,000"]],
        ),
        "A16": _sheet(
            "Table A16: Applications granted, by Local Government District, 2025/26 [note6] [note 7]",
            [
                "Local Government District (LGD)",
                *apps_cols,
                "NI Population",
                "Applications granted per 1,000 population - Criminal",
                "Applications granted per 1,000 population - Civil",
                "Applications granted per 1,000 population - TOTAL",
            ],
            [
                *_lgd_rows(["5", "3", "8", "100,000", "0.1", "0.0", "0.1"]),
                ["Outside NI", "1", "1", "2", "", "", "", ""],
                ["Northern Ireland (Total)", "100", "50", "150", "1,100,000", "0.1", "0.0", "0.1"],
            ],
        ),
        "A17": _sheet(
            "Table A17: Applications granted, by area of deprivation (MDM), 2025/26",
            ["MDM Quintile", *apps_cols],
            [
                ["Quintile 1 (most deprived)", "5", "3", "8"],
                ["Quintile 5 (least deprived)", "1", "1", "2"],
                ["Northern Ireland (Total)", "100", "50", "150"],
            ],
        ),
    }


@pytest.fixture
def annual_path(tmp_path):
    return _write_ods(tmp_path / "annual.ods", _annual_sheets())


@pytest.fixture
def utilisation_path(tmp_path):
    return _write_ods(tmp_path / "utilisation.ods", _utilisation_sheets())


class TestParsing:
    def test_applications_found_by_title_with_flags(self, annual_path):
        df = la.parse_legal_aid_file(annual_path, "applications_granted")
        assert list(df.columns) == [
            "category_of_service",
            "case_type",
            "financial_year",
            "year_start",
            "applications_granted",
            "is_total",
            "is_of_which",
        ]
        crown = df[(df.case_type == "Crown Court") & (df.financial_year == "2025/26")].iloc[0]
        assert math.isnan(crown.applications_granted)
        assert not crown.is_total
        assert df[df.case_type == "of which Matrimonial"].is_of_which.all()
        assert df[df.category_of_service == "Grand Total"].is_total.all()
        assert set(df.year_start) == {2024, 2025}

    def test_expenditure_strips_pound_sign(self, annual_path):
        df = la.parse_legal_aid_file(annual_path, "authorised_expenditure")
        grand = df[df.category_of_service == "Grand Total"].set_index("financial_year")
        assert grand.loc["2025/26", "authorised_expenditure_gbp"] == 3003.0

    @pytest.mark.parametrize(
        ("measure", "column"),
        [
            ("expenditure_by_provider_and_service", "authorised_expenditure_gbp"),
            ("civil_applications_by_nature", "applications_granted"),
            ("civil_expenditure_by_nature", "authorised_expenditure_gbp"),
            ("children_order_applications", "applications_granted"),
            ("children_order_expenditure", "authorised_expenditure_gbp"),
            ("taxed_expenditure", "taxed_expenditure_gbp"),
            ("civil_taxed_expenditure_by_nature", "taxed_expenditure_gbp"),
        ],
    )
    def test_other_annual_measures(self, annual_path, measure, column):
        df = la.parse_legal_aid_file(annual_path, measure)
        assert column in df.columns
        assert len(df) == 2

    def test_registered_providers_and_provider_expenditure(self, utilisation_path):
        providers = la.parse_legal_aid_file(utilisation_path, "registered_providers")
        assert providers[providers.provider.str.startswith("of which")].is_of_which.all()
        spend = la.parse_legal_aid_file(utilisation_path, "expenditure_by_provider_type")
        assert spend.authorised_expenditure_gbp.tolist() == [1000.0, 2000.0]

    def test_title_match_respects_label_layout(self, utilisation_path):
        # The utilisation A3 has one label column, so the two-label measure must not match it.
        with pytest.raises(LegalAidDataNotFoundError):
            la.parse_legal_aid_file(utilisation_path, "expenditure_by_provider_and_service")

    def test_firms_by_lgd(self, utilisation_path):
        df = la.parse_legal_aid_file(utilisation_path, "firms_by_lgd")
        assert set(df.lgd) == set(LGD_NAMES) | {"Northern Ireland"}
        assert df[df.lgd == "Belfast"].lgd_code.iloc[0] == "N09000003"
        assert pd.isna(df[df.lgd == "Northern Ireland"].lgd_code.iloc[0])
        assert df.average_distance_to_nearest_firm.iloc[0] == 1.5

    def test_applications_by_lgd_keeps_outside_ni_and_blanks_as_nan(self, utilisation_path):
        df = la.parse_legal_aid_file(utilisation_path, "applications_by_lgd")
        outside = df[df.lgd == "Outside Northern Ireland"].iloc[0]
        assert outside.applications_total == 2.0
        assert math.isnan(outside.population)
        assert la.validate_data(df)

    def test_applications_by_deprivation(self, utilisation_path):
        df = la.parse_legal_aid_file(utilisation_path, "applications_by_deprivation")
        assert df.mdm_quintile.tolist()[:2] == [1, 5]
        assert pd.isna(df.mdm_quintile.iloc[-1])
        assert df.mdm_label.iloc[-1] == "Northern Ireland"

    def test_unknown_measure(self, annual_path):
        with pytest.raises(ValueError, match="Unknown measure"):
            la.parse_legal_aid_file(annual_path, "nope")
        with pytest.raises(ValueError, match="Unknown measure"):
            la.get_latest_data("nope")

    def test_missing_table_names_the_title(self, annual_path):
        with pytest.raises(LegalAidDataNotFoundError, match="Registered Solicitor Firms"):
            la.parse_legal_aid_file(annual_path, "firms_by_lgd")

    def test_unreadable_workbook(self, tmp_path):
        bad = tmp_path / "bad.ods"
        bad.write_text("not a workbook")
        with pytest.raises(LegalAidDataError, match="Failed to read workbook"):
            la.parse_legal_aid_file(bad, "applications_granted")

    def test_sheets_without_a_table_title_or_header_are_ignored(self, tmp_path):
        path = _write_ods(
            tmp_path / "odd.ods",
            {
                "Notes": [["Notes"], ["[note1]", "text"]],
                "A1": [["Table A1: Applications granted, 2024/25 to 2025/26"], ["only one cell"]],
            },
        )
        with pytest.raises(LegalAidDataNotFoundError):
            la.parse_legal_aid_file(path, "applications_granted")

    def test_year_columns_must_be_contiguous(self, tmp_path):
        path = _write_ods(
            tmp_path / "gap.ods",
            {
                "A1": _sheet(
                    "Table A1: Applications granted, 2024/25 to 2025/26",
                    ["Category of Service", "Case Type", "2024/25", "Note", "2025/26"],
                    [["Grand Total", "All", "1", "x", "2"]],
                )
            },
        )
        with pytest.raises(LegalAidValidationError, match="label columns then financial years"):
            la.parse_legal_aid_file(path, "applications_granted")

    def test_missing_published_column(self, tmp_path):
        sheets = _utilisation_sheets()
        sheets["A17"][3] = ["MDM Quintile", "Applications granted - Criminal"]
        path = _write_ods(tmp_path / "u.ods", sheets)
        with pytest.raises(LegalAidValidationError, match="not found exactly once"):
            la.parse_legal_aid_file(path, "applications_by_deprivation")

    def test_unrecognised_area_labels(self, tmp_path):
        sheets = _utilisation_sheets()
        sheets["A17"].append(["Quintile X", "1", "1", "2"])
        with pytest.raises(LegalAidValidationError, match="deprivation quintile"):
            la.parse_legal_aid_file(_write_ods(tmp_path / "q.ods", sheets), "applications_by_deprivation")
        sheets = _utilisation_sheets()
        sheets["A2"].append(["Narnia", "1", "1", "1", "1"])
        with pytest.raises(LegalAidValidationError, match="Unrecognised district"):
            la.parse_legal_aid_file(_write_ods(tmp_path / "d.ods", sheets), "firms_by_lgd")

    def test_helpers(self):
        assert la._clean("Title [note1] [note 6] [notes 3 and 4]") == "Title"
        assert la._year_start("2025/26 [note 1]") == 2025
        assert la._year_start("Total") is None
        assert la._amount("£1,234") == 1234.0
        assert math.isnan(la._amount("[z]"))


class TestValidation:
    def test_totals_reconcile(self, annual_path):
        assert la.validate_totals(la.parse_legal_aid_file(annual_path, "applications_granted"))
        assert la.validate_totals(la.parse_legal_aid_file(annual_path, "authorised_expenditure"))

    def test_totals_mismatch(self, annual_path):
        df = la.parse_legal_aid_file(annual_path, "applications_granted")
        df.loc[(df.category_of_service == "Grand Total") & (df.year_start == 2025), "applications_granted"] = 99.0
        with pytest.raises(LegalAidValidationError, match="2025/26"):
            la.validate_totals(df)

    def test_totals_rows_missing_and_wrong_frame(self, annual_path):
        df = la.parse_legal_aid_file(annual_path, "applications_granted")
        with pytest.raises(LegalAidValidationError, match="Totals rows not found"):
            la.validate_totals(df[df.category_of_service != "Civil Total"])
        with pytest.raises(LegalAidValidationError, match="needs an applications or expenditure frame"):
            la.validate_totals(pd.DataFrame({"a": [1]}))

    def test_validate_data(self, annual_path, utilisation_path):
        assert la.validate_data(la.parse_legal_aid_file(annual_path, "applications_granted"))
        with pytest.raises(LegalAidValidationError, match="empty"):
            la.validate_data(pd.DataFrame())
        df = la.parse_legal_aid_file(annual_path, "applications_granted")
        df.loc[0, "applications_granted"] = -1.0
        with pytest.raises(LegalAidValidationError, match="Negative"):
            la.validate_data(df)
        firms = la.parse_legal_aid_file(utilisation_path, "firms_by_lgd")
        with pytest.raises(LegalAidValidationError, match="Districts differ"):
            la.validate_data(firms[firms.lgd != "Belfast"])


TOPIC_HTML = """
<a href="/publications/legal-aid-northern-ireland-annual-statistics-march-2026">annual</a>
<a href="/publications/legal-aid-northern-ireland-annual-statistics-march-2026">dup</a>
<a href="/publications/utilisation-legal-aid-northern-ireland-annual-statistics-march-2026">util</a>
<a href="/publications/something-else">other</a>
"""


class TestDiscovery:
    def test_list_editions(self, monkeypatch):
        monkeypatch.setattr(la, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(TOPIC_HTML, "html.parser"))
        df = la.list_editions()
        assert sorted(df.bulletin) == ["annual", "utilisation"]
        assert set(df.financial_year) == {"2025/26"}
        assert df.url.str.startswith(la.BASE_URL).all()

    def test_list_editions_failures(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(la, "fetch_soup", boom)
        with pytest.raises(LegalAidDataNotFoundError, match="Failed to fetch topic page"):
            la.list_editions()
        monkeypatch.setattr(la, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup("<p/>", "html.parser"))
        with pytest.raises(LegalAidDataNotFoundError, match="No legal aid statistics publication"):
            la.list_editions()

    def test_find_publication(self, monkeypatch):
        monkeypatch.setattr(la, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(TOPIC_HTML, "html.parser"))
        assert la.find_publication("annual")["year_start"] == 2025
        assert la.find_publication("utilisation")["url"].endswith(
            "utilisation-legal-aid-northern-ireland-annual-statistics-march-2026"
        )
        explicit = la.find_publication("annual", 2022)
        assert explicit["financial_year"] == "2022/23"
        assert explicit["url"].endswith("annual-statistics-march-2023")
        with pytest.raises(ValueError, match="Unknown bulletin"):
            la.find_publication("weekly")

    def test_find_publication_when_bulletin_not_linked(self, monkeypatch):
        html = '<a href="/publications/legal-aid-northern-ireland-annual-statistics-march-2026">a</a>'
        monkeypatch.setattr(la, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(html, "html.parser"))
        with pytest.raises(LegalAidDataNotFoundError, match="No utilisation legal aid bulletin"):
            la.find_publication("utilisation")

    @pytest.mark.parametrize(
        ("links", "expected"),
        [
            (["a/x-tables.ods"], "a/x-tables.ods"),
            (["a/old.ods", "a/new-tables.ods"], "a/new-tables.ods"),
        ],
    )
    def test_data_file_url(self, monkeypatch, links, expected):
        monkeypatch.setattr(la, "scrape_file_links", lambda *a, **k: [{"url": u, "text": ""} for u in links])
        assert la.get_data_file_url("page") == expected

    @pytest.mark.parametrize("links", [[], ["a/one-tables.ods", "a/two-tables.ods"], ["a/one.ods", "a/two.ods"]])
    def test_data_file_url_not_exactly_one(self, monkeypatch, links):
        monkeypatch.setattr(la, "scrape_file_links", lambda *a, **k: [{"url": u, "text": ""} for u in links])
        with pytest.raises(LegalAidDataNotFoundError, match="Expected one ODS workbook"):
            la.get_data_file_url("page")

    def test_data_file_url_page_missing(self, monkeypatch):
        def boom(*a, **k):
            raise OSError("404")

        monkeypatch.setattr(la, "scrape_file_links", boom)
        with pytest.raises(LegalAidDataNotFoundError, match="Failed to fetch publication page"):
            la.get_data_file_url("page")


@pytest.fixture
def offline(monkeypatch, annual_path, utilisation_path):
    """Serve the two built workbooks; the year-2025 annual page carries every table, other years 404."""
    calls: list[str] = []
    topic = BeautifulSoup(TOPIC_HTML, "html.parser")
    monkeypatch.setattr(la, "fetch_soup", lambda url, force_refresh=False: topic)

    def file_url(page, force_refresh=False):
        calls.append(page)
        if page.endswith("annual-statistics-march-2026") and "utilisation" not in page:
            return "https://files/annual.ods"
        if page.endswith("utilisation-legal-aid-northern-ireland-annual-statistics-march-2026"):
            return "https://files/utilisation.ods"
        raise LegalAidDataNotFoundError(f"Failed to fetch publication page {page}: 404")

    paths = {"https://files/annual.ods": annual_path, "https://files/utilisation.ods": utilisation_path}
    monkeypatch.setattr(la, "get_data_file_url", file_url)
    monkeypatch.setattr(la, "download_file", lambda url, force_refresh=False: paths[url])
    return calls


class TestGetLatestData:
    def test_latest_annual_and_utilisation(self, offline):
        df = la.get_applications_granted()
        assert df.attrs["source_url"] == "https://files/annual.ods"
        assert df.attrs["publication_url"].endswith("annual-statistics-march-2026")
        assert not la.get_authorised_expenditure().empty
        assert len(la.get_applications_by_lgd()) == 13
        assert len(la.get_firms_by_lgd()) == 12
        assert len(la.get_applications_by_deprivation()) == 3

    def test_named_year_searches_the_other_bulletin(self, offline):
        df = la.get_applications_by_lgd(year=2025)
        assert df.attrs["source_url"] == "https://files/utilisation.ods"
        assert offline[0].endswith("utilisation-legal-aid-northern-ireland-annual-statistics-march-2026")

    def test_unpublished_year_raises_naming_pages_checked(self, offline):
        with pytest.raises(LegalAidDataNotFoundError, match="not published for 2019") as exc:
            la.get_applications_granted(year=2019)
        assert "annual:" in str(exc.value)
        assert "utilisation:" in str(exc.value)
        assert "2020" in str(exc.value)

    def test_latest_edition_without_the_table_does_not_fall_back(self, offline, monkeypatch, utilisation_path):
        monkeypatch.setattr(la, "download_file", lambda url, force_refresh=False: utilisation_path)
        with pytest.raises(LegalAidDataNotFoundError, match="not published for the latest edition"):
            la.get_applications_granted()

    def test_list_tables(self, offline):
        titles = la.list_tables("annual")
        assert titles[0].startswith("Applications granted")
        assert "[note" not in titles[0]


@pytest.mark.network
def test_live_latest_edition_smoke():
    df = la.get_applications_by_lgd(force_refresh=True)
    assert la.validate_data(df)
    assert len(df) == 12
    assert la.validate_totals(la.get_applications_granted())
