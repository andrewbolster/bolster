"""Tests for ``dfc.pension_credit_takeup``.

The offline tests build a small OpenDocument workbook in code that mirrors the published layout of the
supplementary tables (column A blank, labels in column B, ``*`` for suppressed cells), so they need no
network. A single light live smoke test is marked ``integration``.
"""

import math

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.dfc import pension_credit_takeup as pc
from tests.frames import ragged_frame

LGDS_PUBLISHED = [
    ("Antrim And Newtownabbey", 3400, 1400, 0.712, 230000, 60000, 0.802),
    ("Ards And North Down", 4000, 2100, 0.656, 290000, 90000, 0.761),
    ("Armagh City, Banbridge And Craigavon", 6400, 2400, 0.726, 510000, 120000, 0.813),
    ("Belfast", 11800, 2800, 0.806, 920000, 150000, 0.862),
    ("Causeway Coast And Glens", 5000, 1800, 0.737, 390000, 90000, 0.819),
    ("Derry City And Strabane", 6500, 1500, 0.812, 540000, 80000, 0.867),
    ("Fermanagh And Omagh", 4400, 1700, 0.72, 380000, 90000, 0.806),
    ("Lisburn And Castlereagh", 2800, 1500, 0.654, 200000, 70000, 0.747),
    ("Mid And East Antrim", 3700, 1700, 0.686, 270000, 80000, 0.78),
    ("Mid Ulster", 5100, 1700, 0.748, 440000, 90000, 0.833),
    ("Newry, Mourne And Down", 6200, 2400, 0.721, 520000, 130000, 0.803),
]
UNKNOWN_LGD = ("Unknown", "*", "*", 0.685, "*", "*", 0.536)
LGD_HEADER = [
    "Local Government District",
    "Number of claimants",
    "Estimated number of potentially entitled non-recipients",
    "Caseload take-up rate",
    "Total weekly amount claimed",
    "Estimated total weekly amount unclaimed",
    "Expenditure take-up rate",
]


def _row(label, *values):
    return [None, label, *values]


def _title(text):
    return [[None, "Contents"], [], _row(text)]


def _national_caseload(rate=0.738):
    return [
        *_title("Table 1: Pension Credit Take-Up 2019/20 to 2023/24 (Caseload) by Entitlement, NI"),
        [],
        _row(None, "2019/20", "2022/23", "2023/24"),
        _row("Number of claimants", 66300, 60300, 59400),
        _row("Estimated number of potentially entitled non-recipients", 26300, 21500, 21100),
        _row("Take-Up rate", 0.716, 0.737, rate),
        [],
        _row("Notes:"),
        _row("Figures are rounded to the nearest 100 cases."),
    ]


def _national_expenditure():
    return [
        *_title("Table 2: Pension Credit Take-Up 2019/20 to 2023/24 (Expenditure) by Entitlement, NI"),
        _row(None, "Amount per week"),
        _row(None, "2019/20", "2022/23", "2023/24"),
        _row("Mean weekly amount claimed by Pension Credit claimants", 68.0, 72.0, 79.0),
        _row("Median weekly amount claimed by Pension Credit claimants", 59.0, 67.0, 74.0),
        _row("Mean weekly amount unclaimed amongst potentially entitled non-recipients", 41.0, 46.0, 49.0),
        _row("Median weekly amount unclaimed amongst potentially entitled non-recipients", 22.0, 24.0, 26.0),
        _row("Total weekly amount claimed (to the nearest £0.1m)", 4500000.0, 4300000.0, 4700000.0),
        _row("Estimated total weekly amount unclaimed (to the nearest £0.1m)", 1100000.0, 990000.0, 1000000.0),
        _row("Take-Up rate", 0.805, 0.813, 0.819),
        [],
        _row("Notes:"),
    ]


def _breakdown(title, groups, rows):
    labels = [
        "Number of claimants",
        "Estimate number of potentially entitled non-recipients",
        "Caseload take-up rate",
        "Total weekly amount claimed",
        "Estimated total weekly amount unclaimed",
        "Expenditure take-up rate",
    ]
    return [
        *_title(title),
        _row(None, *groups),
        *[_row(label, *values) for label, values in zip(labels, rows, strict=True)],
        [],
        _row("Notes:"),
    ]


def _family(rate=0.738):
    return _breakdown(
        "Table 3: Pension Credit Take-Up 2023/24 (Caseload and Expenditure) by Family Type, NI",
        ["All", "Couple", "Single Female", "Single Male"],
        [
            [59400, 9500, 34000, 15900],
            [21100, 4200, 10800, 6000],
            [rate, 0.693, 0.758, 0.725],
            [4700000.0, 1000000.0, 3000000.0, 1000000.0],
            [1000000.0, 200000.0, 500000.0, 300000.0],
            [0.819, 0.818, 0.839, 0.778],
        ],
    )


def _age():
    return _breakdown(
        "Table 4: Pension Credit Take-Up 2023/24 (Caseload and Expenditure) by Age, NI",
        ["All", "Over 75", "Under 75"],
        [
            [59400, 39000, 20400],
            [21100, 14700, 6400],
            [0.738, 0.726, 0.762],
            [4700000.0, 3100000.0, 1600000.0],
            [1000000.0, 700000.0, 400000.0],
            [0.819, 0.822, 0.814],
        ],
    )


def _lgd(rows=None, title=None, header=LGD_HEADER):
    rows = [*LGDS_PUBLISHED, UNKNOWN_LGD] if rows is None else rows
    title = title or "Table 5: Pension Credit Take-Up 2023/24 by Geographical Area (Local Government District), NI"
    return [
        *_title(title),
        [],
        _row(*header),
        *[_row(*row) for row in rows],
        [],
        [],
        _row("Notes:"),
        _row("* indicates caseload figures under 50."),
    ]


BAND_HEADER = [
    "Estimated Weekly Unclaimed Amount (£ Bands)",
    "Estimated number of potentially entitled non-recipients",
    "Estimated total weekly unclaimed amount",
    "% of Potentially Entitled Non-Recpipients",
    "% of Unclaimed Weekly Expenditure",
]


def _bands(rows=None, header=BAND_HEADER):
    rows = rows or [
        ("0-9.99", 5000, 20000.0, 0.236, 0.023),
        ("210-219.99", "*", 8800.0, 0.002, 0.008),
        ("240+", 200, 60000.0, 0.01, 0.057),
    ]
    return [
        *_title("Table 6: Range of Estimated Weekly Unclaimed Pension Credit Expenditure 2023/24, NI"),
        [],
        _row(*header),
        *[_row(*row) for row in rows],
        [],
        _row("Notes:"),
    ]


def _sheets(**overrides):
    sheets = {
        "User_Feedback": [[None, "Request for Users"]],
        "Contents": [
            _row("Table", "Table Description"),
            _row("Table 1", "Pension Credit Take-Up (Caseload) by Entitlement"),
        ],
        "Notes": [_row("About These Statistics")],
        "PC1": _national_caseload(),
        "PC2": _national_expenditure(),
        "PC3": _family(),
        "PC4": _age(),
        "PC5": _lgd(),
        "PC6": _bands(),
    }
    sheets.update(overrides)
    return sheets


def _write(path, sheets):
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets.items():
            ragged_frame(rows).to_excel(writer, sheet_name=name, header=False, index=False)
    return path


@pytest.fixture
def workbook(tmp_path):
    return _write(tmp_path / "pc.ods", _sheets())


def _offline(monkeypatch, path, calls=None):
    def fake_download(url, **kwargs):
        if calls is not None:
            calls.append((url, kwargs))
        return path

    monkeypatch.setattr(pc, "get_workbook_url", lambda force_refresh=False: "https://x/pc.ods")
    monkeypatch.setattr(pc, "download_file", fake_download)


@pytest.fixture
def offline(monkeypatch, workbook):
    _offline(monkeypatch, workbook)


def _sheets_from(tmp_path, **overrides):
    return pc._read_sheets(_write(tmp_path / "x.ods", _sheets(**overrides)))


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def _soup(hrefs):
    return BeautifulSoup("".join(f'<a href="{h}">link</a>' for h in hrefs), "html.parser")


class TestDiscovery:
    def test_editions_newest_first_skipping_bad_years(self, monkeypatch):
        monkeypatch.setattr(
            pc,
            "fetch_soup",
            lambda url, force_refresh=False: _soup(
                [
                    "/publications/pension-credit-estimates-benefit-take-201920",
                    "/publications/pension-credit-estimates-benefit-take-202324",
                    "/publications/pension-credit-estimates-benefit-take-202324/",
                    "/publications/pension-credit-estimates-benefit-take-201922",
                    "/publications/study-factors-enable-or-constrain-take-pension-credit",
                ]
            ),
        )
        editions = pc.list_editions()
        assert [e["financial_year"] for e in editions] == ["2023/24", "2019/20"]
        assert editions[0]["year_start"] == 2023
        assert editions[0]["url"] == (
            "https://www.communities-ni.gov.uk/publications/pension-credit-estimates-benefit-take-202324"
        )

    def test_no_edition_raises(self, monkeypatch):
        monkeypatch.setattr(pc, "fetch_soup", lambda url, force_refresh=False: _soup(["/topics/x"]))
        with pytest.raises(pc.PensionCreditNotFoundError, match="No Pension Credit take-up edition"):
            pc.list_editions()

    def test_hub_unreachable_raises(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(pc, "fetch_soup", boom)
        with pytest.raises(pc.PensionCreditNotFoundError, match="Could not fetch"):
            pc.list_editions()

    @pytest.mark.parametrize(
        "links, expected",
        [
            ([{"url": "https://x/a.ods", "text": "Other"}, {"url": "https://x/b.ods", "text": "Supplementary"}], "b"),
            ([{"url": "https://x/a.ods", "text": "Tables"}], "a"),
        ],
    )
    def test_workbook_url(self, monkeypatch, links, expected):
        monkeypatch.setattr(pc, "list_editions", lambda force_refresh=False: [{"url": "https://x/page"}])
        monkeypatch.setattr(pc, "scrape_file_links", lambda url, file_extension, force_refresh=False: links)
        assert pc.get_workbook_url() == f"https://x/{expected}.ods"

    def test_workbook_url_missing_or_unreachable(self, monkeypatch):
        monkeypatch.setattr(pc, "list_editions", lambda force_refresh=False: [{"url": "https://x/page"}])
        monkeypatch.setattr(pc, "scrape_file_links", lambda url, file_extension, force_refresh=False: [])
        with pytest.raises(pc.PensionCreditNotFoundError, match="No supplementary tables workbook"):
            pc.get_workbook_url()

        def boom(url, file_extension, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(pc, "scrape_file_links", boom)
        with pytest.raises(pc.PensionCreditNotFoundError, match="Could not fetch https://x/page"):
            pc.get_workbook_url()

    def test_force_refresh_reaches_the_download(self, monkeypatch, workbook):
        calls: list = []
        _offline(monkeypatch, workbook, calls)
        pc.get_take_up_by_age(force_refresh=True)
        assert calls == [("https://x/pc.ods", {"force_refresh": True})]


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


class TestTables:
    def test_list_tables_skips_sheets_without_a_table_title(self, offline):
        tables = pc.list_tables()
        assert tables["sheet"].tolist() == ["PC1", "PC2", "PC3", "PC4", "PC5", "PC6"]
        assert tables.loc[0, "title"].startswith("Pension Credit Take-Up 2019/20 to 2023/24 (Caseload)")

    def test_national(self, offline):
        df = pc.get_national_take_up()
        assert df["financial_year"].tolist() == ["2019/20", "2022/23", "2023/24"]
        assert df["year_start"].tolist() == [2019, 2022, 2023]
        assert (df["year_ending"] == df["year_start"] + 1).all()
        latest = df.iloc[-1]
        assert latest["claimants"] == 59400
        assert latest["potentially_entitled_non_recipients"] == 21100
        assert latest["caseload_take_up_rate"] == 0.738
        assert latest["expenditure_take_up_rate"] == 0.819
        assert latest["mean_weekly_unclaimed_gbp"] == 49
        assert latest["total_weekly_unclaimed_gbp"] == 1000000

    def test_national_year_filter_and_unpublished_year(self, offline):
        one = pc.get_national_take_up(year=2022)
        assert one["financial_year"].tolist() == ["2022/23"]
        with pytest.raises(pc.PensionCreditNotFoundError, match="starting 2018.*2019/20, 2022/23, 2023/24"):
            pc.get_national_take_up(year=2018)

    def test_national_rate_out_of_range(self, tmp_path):
        sheets = _sheets_from(tmp_path, PC1=_national_caseload(rate=73.8))
        with pytest.raises(pc.PensionCreditValidationError, match="caseload_take_up_rate has values outside"):
            pc._national_from_sheets(sheets, None)

    def test_national_missing_row_and_no_year_columns(self, tmp_path):
        short = [row for row in _national_caseload() if not (len(row) > 1 and row[1] == "Take-Up rate")]
        with pytest.raises(pc.PensionCreditValidationError, match="Table 1 has no row for caseload_take_up_rate"):
            pc._national_from_sheets(_sheets_from(tmp_path, PC1=short), None)
        no_years = [
            _row(None, "Early", "Late") if row[1:2] == [None] and len(row) > 2 else row for row in _national_caseload()
        ]
        with pytest.raises(pc.PensionCreditValidationError, match="no financial-year columns"):
            pc._national_from_sheets(_sheets_from(tmp_path, PC1=no_years), None)

    def test_missing_and_ambiguous_tables(self, tmp_path):
        sheets = _sheets_from(tmp_path)
        without = [(name, sheet) for name, sheet in sheets if name != "PC4"]
        with pytest.raises(pc.PensionCreditNotFoundError, match="no table titled like 'take-up by age'"):
            pc._find_table(without, pc._BY_AGE)
        twice = [*sheets, ("PC4b", dict(sheets)["PC4"])]
        with pytest.raises(pc.PensionCreditNotFoundError, match="several tables"):
            pc._find_table(twice, pc._BY_AGE)

    def test_family_type(self, offline):
        df = pc.get_take_up_by_family_type()
        assert df["family_type"].tolist() == ["All", "Couple", "Single Female", "Single Male"]
        assert df["is_total"].tolist() == [True, False, False, False]
        assert df.loc[df["family_type"] == "Couple", "caseload_take_up_rate"].item() == 0.693
        assert (df["financial_year"] == "2023/24").all()
        assert df.columns[:3].tolist() == ["financial_year", "year_start", "year_ending"]

    def test_age(self, offline):
        df = pc.get_take_up_by_age(year=2023)
        assert df["age_band"].tolist() == ["All", "Over 75", "Under 75"]
        assert df.loc[df["age_band"] == "Over 75", "claimants"].item() == 39000

    def test_single_year_table_rejects_another_year(self, offline):
        with pytest.raises(pc.PensionCreditNotFoundError, match="starting 2022.*2023/24"):
            pc.get_take_up_by_family_type(year=2022)

    def test_breakdown_rate_out_of_range_and_no_groups(self, tmp_path):
        with pytest.raises(pc.PensionCreditValidationError, match="Table 3.*caseload_take_up_rate"):
            pc._single_year(_sheets_from(tmp_path, PC3=_family(rate=7.38)), pc._BY_FAMILY_TYPE, "k", "Table 3", None)
        bare = [_row(None) if row[1:2] == [None] and len(row) > 2 else row for row in _family()]
        with pytest.raises(pc.PensionCreditValidationError, match="Table 3 has no group columns"):
            pc._single_year(_sheets_from(tmp_path, PC3=bare), pc._BY_FAMILY_TYPE, "k", "Table 3", None)

    def test_title_without_a_valid_year(self, tmp_path):
        no_year = _family()
        no_year[2] = _row("Table 3: Pension Credit Take-Up (Caseload and Expenditure) by Family Type, NI")
        with pytest.raises(pc.PensionCreditValidationError, match="No financial year"):
            pc._single_year(_sheets_from(tmp_path, PC3=no_year), pc._BY_FAMILY_TYPE, "k", "Table 3", None)
        bad_year = _family()
        bad_year[2] = _row("Table 3: Pension Credit Take-Up 2023/25 (Caseload and Expenditure) by Family Type, NI")
        with pytest.raises(pc.PensionCreditValidationError, match="consecutive"):
            pc._single_year(_sheets_from(tmp_path, PC3=bad_year), pc._BY_FAMILY_TYPE, "k", "Table 3", None)

    def test_non_numeric_and_negative_cells(self, tmp_path):
        text = _family()
        text[4][3] = "abc"
        with pytest.raises(pc.PensionCreditValidationError, match="Unexpected non-numeric"):
            pc._single_year(_sheets_from(tmp_path, PC3=text), pc._BY_FAMILY_TYPE, "k", "Table 3", None)
        negative = _family()
        negative[4][3] = -5
        with pytest.raises(pc.PensionCreditValidationError, match="Negative value"):
            pc._single_year(_sheets_from(tmp_path, PC3=negative), pc._BY_FAMILY_TYPE, "k", "Table 3", None)


class TestLgd:
    def test_districts_codes_and_unknown_row(self, offline):
        df = pc.get_take_up_by_lgd()
        assert len(df) == 12
        assert df["lgd_code"].iloc[:11].tolist() == [f"N090000{n:02d}" for n in (1, 11, 2, 3, 4, 5, 6, 7, 8, 9, 10)]
        assert "Armagh City, Banbridge and Craigavon" in df["lgd"].tolist()
        assert df.columns[-1] == "lgd_code"
        assert not df["is_total"].any()
        unknown = df.iloc[-1]
        assert unknown["lgd"] == "Unknown"
        assert pd.isna(unknown["lgd_code"])
        # suppressed counts and amounts are NaN, never zero, while the published rates are kept
        assert math.isnan(unknown["claimants"]) and math.isnan(unknown["total_weekly_unclaimed_gbp"])
        assert unknown["caseload_take_up_rate"] == 0.685
        belfast = df[df["lgd"] == "Belfast"].iloc[0]
        assert belfast["caseload_take_up_rate"] == 0.806
        assert belfast["total_weekly_unclaimed_gbp"] == 150000

    def test_year_filter(self, offline):
        assert len(pc.get_take_up_by_lgd(year=2023)) == 12
        with pytest.raises(pc.PensionCreditNotFoundError):
            pc.get_take_up_by_lgd(year=2019)

    def test_missing_district_raises(self, tmp_path):
        sheets = _sheets_from(tmp_path, PC5=_lgd(rows=LGDS_PUBLISHED[:-1]))
        with pytest.raises(pc.PensionCreditValidationError, match="no row for Newry, Mourne and Down"):
            pc._lgd_from_sheet(dict(sheets)["PC5"])

    def test_unrecognised_district_raises(self, tmp_path):
        rows = [("Narnia", 1, 1, 0.5, 1, 1, 0.5), *LGDS_PUBLISHED]
        sheets = _sheets_from(tmp_path, PC5=_lgd(rows=rows))
        with pytest.raises(ValueError, match="Narnia"):
            pc._lgd_from_sheet(dict(sheets)["PC5"])

    def test_structure_errors(self, tmp_path):
        with pytest.raises(pc.PensionCreditValidationError, match="no district rows"):
            pc._lgd_from_sheet(dict(_sheets_from(tmp_path, PC5=_lgd(rows=[])))["PC5"])
        with pytest.raises(pc.PensionCreditValidationError, match="no header row"):
            pc._lgd_from_sheet(pd.DataFrame([[None, "Nothing"]]))
        wrong = LGD_HEADER[:-1] + ["Something else"]
        with pytest.raises(pc.PensionCreditValidationError, match="no column for expenditure_take_up_rate"):
            pc._lgd_from_sheet(dict(_sheets_from(tmp_path, PC5=_lgd(header=wrong)))["PC5"])
        bad_rate = [("Antrim And Newtownabbey", 1, 1, 80.6, 1, 1, 0.8)]
        with pytest.raises(pc.PensionCreditValidationError, match="outside 0 to 1"):
            pc._lgd_from_sheet(dict(_sheets_from(tmp_path, PC5=_lgd(rows=[*bad_rate, *LGDS_PUBLISHED[1:]])))["PC5"])


class TestBands:
    def test_bands(self, offline):
        df = pc.get_unclaimed_amount_bands()
        assert df["band_gbp"].tolist() == ["0-9.99", "210-219.99", "240+"]
        assert df["lower_gbp"].tolist() == [0.0, 210.0, 240.0]
        assert df["upper_gbp"].iloc[0] == 9.99 and math.isnan(df["upper_gbp"].iloc[2])
        assert math.isnan(df["potentially_entitled_non_recipients"].iloc[1])
        assert df["share_of_non_recipients"].iloc[0] == 0.236
        assert (df["financial_year"] == "2023/24").all()

    def test_bands_year_filter(self, offline):
        assert len(pc.get_unclaimed_amount_bands(year=2023)) == 3
        with pytest.raises(pc.PensionCreditNotFoundError):
            pc.get_unclaimed_amount_bands(year=2021)

    def test_errors(self, tmp_path):
        def sheet(**kwargs):
            return dict(_sheets_from(tmp_path, PC6=_bands(**kwargs)))["PC6"]

        with pytest.raises(pc.PensionCreditValidationError, match="Unrecognised unclaimed-amount band 'lots'"):
            pc._bands_from_sheet(sheet(rows=[("lots", 1, 1.0, 0.1, 0.1)]))
        with pytest.raises(pc.PensionCreditValidationError, match="no header row"):
            pc._bands_from_sheet(pd.DataFrame([[None, "x"]]))
        with pytest.raises(pc.PensionCreditValidationError, match="no column for share_of_unclaimed"):
            pc._bands_from_sheet(sheet(header=[*BAND_HEADER[:-1], "Other"]))
        with pytest.raises(pc.PensionCreditValidationError, match="outside 0 to 1"):
            pc._bands_from_sheet(sheet(rows=[("0-9.99", 1, 1.0, 5.0, 0.1)]))
        empty = _bands()[:5]
        with pytest.raises(pc.PensionCreditValidationError, match="no band rows"):
            pc._bands_from_sheet(dict(_sheets_from(tmp_path, PC6=empty))["PC6"])


def test_label_of_a_one_column_sheet_is_blank():
    assert pc._label(pd.DataFrame([["only"]]), 0) == ""


# ---------------------------------------------------------------------------
# CLI and live
# ---------------------------------------------------------------------------


class TestCli:
    def test_csv_json_and_tables(self, offline):
        runner = CliRunner()
        csv = runner.invoke(cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--table", "lgd"])
        assert csv.exit_code == 0 and "N09000003" in csv.output
        as_json = runner.invoke(
            cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--format", "json", "--period", "2023"]
        )
        assert as_json.exit_code == 0 and '"caseload_take_up_rate":0.738' in as_json.output
        tables = runner.invoke(cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--table", "tables"])
        assert tables.exit_code == 0 and "PC5" in tables.output

    def test_save(self, offline, tmp_path):
        out = tmp_path / "out.csv"
        runner = CliRunner()
        assert (
            runner.invoke(
                cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--table", "age", "--export", str(out)]
            ).exit_code
            == 0
        )
        assert "Over 75" in out.read_text()
        js = tmp_path / "out.json"
        assert (
            runner.invoke(cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--export", str(js)]).exit_code == 0
        )
        assert "2023\\/24" in js.read_text()

    def test_unpublished_year_aborts(self, offline):
        result = CliRunner().invoke(cli, ["dfc", "pension-credit-takeup", "--format", "csv", "--period", "2010"])
        assert result.exit_code != 0


@pytest.mark.integration
def test_live_pension_credit_takeup_smoke():
    try:
        df = pc.get_national_take_up()
    except pc.PensionCreditNotFoundError as e:
        pytest.skip(f"communities-ni.gov.uk unavailable: {e}")
    assert df["year_start"].is_monotonic_increasing and len(df) >= 5
    assert df["caseload_take_up_rate"].between(0, 1).all()
    assert len(pc.get_take_up_by_lgd()) == 12
