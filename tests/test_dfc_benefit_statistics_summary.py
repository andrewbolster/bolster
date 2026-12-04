"""Tests for DfC Benefit Statistics Summary duration-of-claim and extract-date readers.

The offline tests build small workbooks in code, so they need no network. A single light
live smoke test is marked ``integration``.
"""

import datetime as dt
import math

import openpyxl
import pandas as pd
import pytest

from bolster.data_sources.dfc import benefit_statistics_summary as bss

QUARTERS = [dt.datetime(2025, 8, 31), dt.datetime(2025, 11, 30), dt.datetime(2026, 2, 28), dt.datetime(2026, 5, 31)]
HEADER = [
    "Date",
    "Under 3 months",
    "3 to under 6 months",
    "6 to under 12 months",
    "1 to under 2 years",
    "2 to under 5 years",
    "5 years or over",
    "Total",
]
DURATION_TITLE = (
    "Table 9: Carer's Allowance Claimants Time Series by Duration of Claim, August 2025 to May 2026 [note 1]"
)


def _workbook(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, title, rows in sheets:
        ws = wb.create_sheet(name)
        ws.append([title])
        ws.append(["This worksheet contains one table."])
        ws.append(["Return to table of contents"])
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


def _series_rows():
    rows = [HEADER]
    for i, q in enumerate(QUARTERS):
        vals = [100, 200, 300, 400, 500, 1000 + i * 10]
        rows.append([q, *vals, sum(vals)])
    return rows


def _series_path(tmp_path, rows):
    return _workbook(tmp_path / "w.xlsx", [("T", DURATION_TITLE, rows)])


class TestTitleLookup:
    @pytest.mark.parametrize("number", [9, 4])
    def test_table_found_by_title_whatever_its_number(self, tmp_path, number):
        title = DURATION_TITLE.replace("Table 9", f"Table {number}")
        path = _workbook(
            tmp_path / "w.xlsx",
            [
                ("Table 1", "Table 1: Carer's Allowance Claimants and Recipients Time Series", [["x"]]),
                (f"Table {number}", title, _series_rows()),
            ],
        )
        df = bss.parse_duration_of_claim(path, "carers-allowance", "2026-05")
        assert len(df) == 24
        assert list(df.columns) == [
            "release",
            "benefit",
            "date",
            "duration_band",
            "band_order",
            "lower_bound_months",
            "claimants",
        ]
        assert df["claimants"].sum() == sum(2500 + i * 10 for i in range(4))

    def test_recipients_table_is_not_mistaken_for_claimants(self, tmp_path):
        title = "Table 12: Disability Living Allowance Recipients Time Series by Duration of Claim, August 2021"
        path = _workbook(tmp_path / "w.xlsx", [("Table 12", title, _series_rows())])
        with pytest.raises(bss.BenefitTableNotFoundError, match="2026-05 dla workbook"):
            bss.parse_duration_of_claim(path, "dla", "2026-05")

    def test_missing_table_error_names_release_and_benefit(self, tmp_path):
        title = "Table 1: Pension Credit Claimants Time Series by Type of Claim"
        path = _workbook(tmp_path / "w.xlsx", [("Table 1", title, [["x"]])])
        with pytest.raises(bss.BenefitTableNotFoundError, match=r"2024-02 pension-credit workbook has no table"):
            bss.parse_duration_of_claim(path, "pension-credit", "2024-02")


class TestBandsAndSuppression:
    @pytest.mark.parametrize(
        ("label", "band"),
        [
            ("Duration of Claim:\nUnder 3 months", "Under 3 months"),
            ("Up to 3 months", "Under 3 months"),
            ("3 months up to 6 months", "3-6 months"),
            ("Claim Duration:\n6 to under 12 months", "6-12 months"),
            ("6 months up to 1 year", "6-12 months"),
            ("1 year up to 2 years", "1-2 years"),
            ("Duration of Claim:\n2 to 5 years", "2-5 years"),
            ("Duration of Claim:\nOver 5 years", "5+ years"),
            ("5 years and over", "5+ years"),
            ("Claim Duration:\n2 years and over", "2+ years"),
            ("Claim Duration:\n2 years or over", "2+ years"),
            ("Unknown", "Unknown"),
        ],
    )
    def test_normalise_band(self, label, band):
        assert bss.normalise_band(label) == band

    def test_unrecognised_band_raises(self):
        with pytest.raises(bss.BenefitDataError, match="Unrecognised duration band"):
            bss.normalise_band("7 to 9 fortnights")

    def test_band_order_and_lower_bound(self, tmp_path):
        df = bss.parse_duration_of_claim(_series_path(tmp_path, _series_rows()), "carers-allowance", "2026-05")
        first = df[df["date"] == df["date"].min()]
        assert list(first["band_order"]) == [0, 1, 2, 3, 4, 5]
        assert list(first["lower_bound_months"]) == [0, 3, 6, 12, 24, 60]

    def test_suppression_symbols_become_nan(self, tmp_path):
        rows = _series_rows()
        rows[1][2] = "[x]"
        rows[2][3] = "-"
        rows[3][4] = "*"
        df = bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")
        assert df["claimants"].isna().sum() == 3

    def test_unrecognised_cell_raises_instead_of_dropping(self):
        with pytest.raises(bss.BenefitDataError, match="Unrecognised cell value"):
            bss.parse_count("n.k.")
        assert math.isnan(bss.parse_count("[c]"))
        assert bss.parse_count("1,230 [note 3]") == 1230

    def test_total_mismatch_raises(self, tmp_path):
        rows = _series_rows()
        rows[1][-1] = 9999
        with pytest.raises(bss.BenefitDataError, match="bands sum to"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")

    def test_non_contiguous_quarters_raise(self, tmp_path):
        rows = _series_rows()
        rows[2][0] = dt.datetime(2026, 1, 31)
        with pytest.raises(bss.BenefitDataError, match="not contiguous quarters"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")


class TestEsaSnapshot:
    def _path(self, tmp_path):
        age = [
            [
                "Age Band",
                "Up to 3 months",
                "3 months up to 6 months",
                "6 months up to 1 year",
                "1 year up to 2 years",
                "2 years up to 5 years",
                "5 years and over",
                "Total",
            ],
            ["(a) Under 18", 0, 0, 0, 0, 0, 0, 10],
            ["(c) 25-34", 160, 280, 320, 230, 480, 630, 2100],
            ["Total", 160, 280, 320, 230, 480, 630, 2100],
        ]
        phase = [
            ["Duration of Claim", "Unknown/Credits Only", "Assessment Phase", "Support Group", "Total"],
            ["Up to 3 months", 100, 520, 3610, 4230],
            ["5 years and over", 1280, 50, 22980, 24310],
            ["Total", 1380, 570, 26590, 28540],
        ]
        prefix = "Employment and Support Allowance Claimants by"
        return _workbook(
            tmp_path / "esa.xlsx",
            [
                ("Table 3", f"Table 3: {prefix} Age and Duration of Claim, August 2026 [note 1]", age),
                ("Table 4", f"Table 4: {prefix} Phase and Duration of Claim, August 2026 [note 1]", phase),
            ],
        )

    def test_age_snapshot(self, tmp_path):
        df = bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="age")
        assert set(df["category"]) == {"Under 18", "25-34"}
        assert set(df["as_at"]) == {pd.Timestamp("2026-08-31")}
        row = df[(df["category"] == "25-34") & (df["duration_band"] == "5+ years")]
        assert row["claimants"].item() == 630

    def test_phase_snapshot_transposes(self, tmp_path):
        df = bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="phase")
        assert set(df["category"]) == {"Unknown/Credits Only", "Assessment Phase", "Support Group"}
        row = df[(df["category"] == "Support Group") & (df["duration_band"] == "5+ years")]
        assert row["claimants"].item() == 22980

    def test_bad_by_and_missing_table(self, tmp_path):
        with pytest.raises(ValueError, match="by must be"):
            bss.parse_esa_duration_snapshot(self._path(tmp_path), "2026-08", by="sex")
        title = "Table 2: Employment and Support Allowance Claimants by Age and Gender, August 2026"
        other = _workbook(tmp_path / "o.xlsx", [("Table 2", title, [["x"]])])
        with pytest.raises(bss.BenefitTableNotFoundError, match="2026-08 esa workbook"):
            bss.parse_esa_duration_snapshot(other, "2026-08", by="age")


class TestRetainedShare:
    def _series(self, band_values):
        records = []
        for i, date in enumerate(pd.date_range("2024-02-29", periods=10, freq="3ME")):
            for band, value in band_values.items():
                records.append({"date": date, "duration_band": band, "claimants": value + 0 * i})
        return pd.DataFrame(records)

    def test_cohort_window(self):
        assert bss._cohort_steps("3-6 months", "1-2 years") == (3, 6)
        assert bss._cohort_steps("3-6 months", "6-12 months") == (1, 2)

    def test_ratio(self):
        df = self._series({"3-6 months": 100.0, "1-2 years": 360.0})
        out = bss._retained_from_series(df, "carers-allowance", "3-6 months", "1-2 years", (3, 6))
        assert len(out) == 4
        assert out["cohort_claimants"].eq(400).all()
        assert out["retained_share"].eq(0.9).all()

    @pytest.mark.parametrize(
        "benefit", ["pension-credit", "dla", "jobseekers-allowance", "income-support", "esa", "pip"]
    )
    def test_refuses_where_not_meaningful(self, benefit):
        with pytest.raises(bss.BenefitCohortError, match="not meaningful"):
            bss.retained_share(benefit)

    def test_refuses_undercounted_entry_band_and_open_bands(self):
        with pytest.raises(bss.BenefitCohortError):
            bss._cohort_steps("Under 3 months", "1-2 years")
        with pytest.raises(bss.BenefitCohortError):
            bss._cohort_steps("3-6 months", "5+ years")


class TestExtractDates:
    def _path(self, tmp_path):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        sheets = [
            (
                "Carer's Allowance",
                "Carer's Allowance Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2026, 1, 1), 75200), (dt.datetime(2026, 2, 1), "-")],
            ),
            (
                "Pension Credit",
                "Pension Credit Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2026, 1, 1), 59600)],
            ),
            (
                "State Pension",
                "State Pension Claimants by Extract Date",
                "Claimants",
                [(dt.datetime(2020, 6, 1), 298100)],
            ),
            (
                "Personal Independence Payments",
                "Personal Independence Payment Claims in Payment by Extract Date",
                "Claims in Payment",
                [(dt.datetime(2026, 1, 31), 233200)],
            ),
        ]
        for name, title, header, rows in sheets:
            ws = wb.create_sheet(name)
            ws.append([None, title])
            ws.append([])
            ws.append([None, "Extract Date", header])
            for date, value in rows:
                ws.append([None, date, value])
            ws.append([None, "Figures are rounded."])
        path = tmp_path / "extract.xlsx"
        wb.save(path)
        return path

    def test_single_benefit_with_suppression(self, tmp_path):
        df = bss.parse_claimants_by_extract_date(self._path(tmp_path), "carers-allowance")
        assert list(df["claimants"].fillna(-1)) == [75200, -1]
        assert set(df["measure"]) == {"claimants"}

    def test_pip_is_claims_in_payment(self, tmp_path):
        df = bss.parse_claimants_by_extract_date(self._path(tmp_path), "pip")
        assert df["measure"].iloc[0] == "claims_in_payment"

    def test_missing_sheet_raises_when_all_requested(self, tmp_path):
        with pytest.raises(bss.BenefitTableNotFoundError, match="extract-date workbook has 0 sheets"):
            bss.parse_claimants_by_extract_date(self._path(tmp_path))

    def test_unknown_benefit(self, tmp_path):
        with pytest.raises(ValueError, match="Unknown benefit"):
            bss.parse_claimants_by_extract_date(self._path(tmp_path), "child-benefit")


class TestApi:
    def test_list_benefits(self):
        df = bss.list_benefits()
        assert set(df.loc[df["duration"] == "snapshot", "benefit"]) == {"esa"}
        assert "pip" in set(df["benefit"])

    @pytest.mark.parametrize("benefit", ["esa", "state-pension", "pip"])
    def test_no_series_for_benefit(self, benefit):
        with pytest.raises(ValueError, match="no quarterly duration"):
            bss.get_duration_of_claim(benefit)

    def test_unknown_benefit(self):
        with pytest.raises(ValueError, match="Unknown benefit"):
            bss.get_duration_of_claim("child-benefit")


def _soup(html):
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def _topic_page(monkeypatch, releases):
    anchors = "".join(
        f'<a href="/publications/benefits-statistics-summary-publication-for-{r}">x</a>' for r in releases
    )
    monkeypatch.setattr(bss, "fetch_soup", lambda url, force_refresh=False: _soup(anchors + '<a href="/other">y</a>'))


class TestDiscovery:
    def test_publications_sorted_newest_first_and_deduplicated(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026", "november-2025", "august-2026"])
        pubs = bss.list_publications()
        assert [p["release"] for p in pubs] == ["2026-08", "2026-02", "2025-11"]
        assert pubs[0]["month"] == 8
        assert pubs[0]["year"] == 2026
        assert pubs[0]["url"] == (
            "https://www.communities-ni.gov.uk/publications/benefits-statistics-summary-publication-for-august-2026"
        )

    def test_fetch_failure_is_wrapped(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise ConnectionError("down")

        monkeypatch.setattr(bss, "fetch_soup", boom)
        with pytest.raises(bss.BenefitDataNotFoundError, match="Could not fetch .*down"):
            bss.list_publications()

    def test_page_without_releases(self, monkeypatch):
        _topic_page(monkeypatch, [])
        with pytest.raises(bss.BenefitDataNotFoundError, match="No Benefit Statistics Summary releases found"):
            bss.list_publications()

    def test_resolve_publication_latest_named_and_unknown(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        assert bss._resolve_publication(None, False)["release"] == "2026-08"
        assert bss._resolve_publication("2026-02", False)["release"] == "2026-02"
        with pytest.raises(
            bss.BenefitDataNotFoundError, match=r"release '2020-01'.*Available releases: 2026-08, 2026-02"
        ):
            bss._resolve_publication("2020-01", False)

    def test_summary_workbook_url_branches(self, monkeypatch):
        publication = {"url": "https://x/pub"}
        with pytest.raises(bss.BenefitDataNotFoundError, match="'pip' has no Benefit Statistics Summary workbook"):
            bss._summary_workbook_url("pip", publication, False)

        def boom(url, file_extension, force_refresh):
            raise TimeoutError("slow")

        monkeypatch.setattr(bss, "scrape_file_links", boom)
        with pytest.raises(bss.BenefitDataNotFoundError, match="Could not fetch https://x/pub: slow"):
            bss._summary_workbook_url("carers-allowance", publication, False)

        links = [{"url": "https://x/bss-pension-credit-2026.xlsx"}, {"url": "https://x/bss-carers-allowance-2026.xlsx"}]
        monkeypatch.setattr(bss, "scrape_file_links", lambda url, file_extension, force_refresh: links)
        found = bss._summary_workbook_url("carers-allowance", publication, False)
        assert found == "https://x/bss-carers-allowance-2026.xlsx"
        with pytest.raises(bss.BenefitDataNotFoundError, match="No dla workbook linked on https://x/pub"):
            bss._summary_workbook_url("dla", publication, False)

    def test_get_duration_of_claim_end_to_end_offline(self, tmp_path, monkeypatch):
        path = _series_path(tmp_path, _series_rows())
        monkeypatch.setattr(
            bss, "_resolve_publication", lambda release, force_refresh: {"release": "2026-05", "url": "u"}
        )
        monkeypatch.setattr(
            bss, "_summary_workbook_url", lambda benefit, publication, force_refresh: "https://x/f.xlsx"
        )
        monkeypatch.setattr(bss, "download_file", lambda url, force_refresh=False: path)
        df = bss.get_duration_of_claim("carers-allowance")
        assert set(df["release"]) == {"2026-05"}
        assert len(df) == 24


class TestSeriesEdgeCases:
    def test_parse_count_types(self):
        assert math.isnan(bss.parse_count(None))
        assert bss.parse_count(7) == 7.0
        assert bss.parse_count(2.5) == 2.5
        with pytest.raises(bss.BenefitDataError, match="Unrecognised cell value True"):
            bss.parse_count(True)

    def test_title_of_blank_sheet_is_empty(self):
        assert bss._title_of([]) == ""
        assert bss._title_of([[None]]) == ""
        assert bss._title_of([["Table 4: Foo [note 1]"]]) == "foo"

    def test_two_matching_tables_raise(self, tmp_path):
        path = _workbook(
            tmp_path / "w.xlsx", [("A", DURATION_TITLE, _series_rows()), ("B", DURATION_TITLE, _series_rows())]
        )
        with pytest.raises(bss.BenefitTableNotFoundError, match=r"several tables titled like .*\(A, B\)"):
            bss.parse_duration_of_claim(path, "carers-allowance", "2026-05")

    def test_sheet_with_blank_title_cell_is_not_a_match(self, tmp_path):
        path = _workbook(tmp_path / "w.xlsx", [("A", None, [["x"]])])
        with pytest.raises(bss.BenefitTableNotFoundError, match="has no table titled like"):
            bss.parse_duration_of_claim(path, "carers-allowance", "2026-05")

    def test_missing_header_row(self, tmp_path):
        rows = [["Quarter", *HEADER[1:]], *_series_rows()[1:]]
        with pytest.raises(bss.BenefitTableNotFoundError, match="no header row starting 'date'"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")

    def test_duplicate_band_headers(self, tmp_path):
        rows = _series_rows()
        rows[0] = [*HEADER[:6], HEADER[5], "Total"]
        with pytest.raises(bss.BenefitDataError, match="duplicate or no duration bands"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")

    def test_header_with_only_a_total_column(self, tmp_path):
        rows = [["Date", "Total"], [QUARTERS[0], 5]]
        with pytest.raises(bss.BenefitDataError, match=r"duplicate or no duration bands: \[\]"):
            bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")

    def test_no_dated_rows(self, tmp_path):
        with pytest.raises(bss.BenefitDataError, match="the duration table has no dated rows"):
            bss.parse_duration_of_claim(_series_path(tmp_path, [HEADER]), "carers-allowance", "2026-05")

    def test_rows_after_first_non_date_row_are_ignored(self, tmp_path):
        rows = [*_series_rows(), ["Source: DfC"], [dt.datetime(2030, 1, 1), 1, 1, 1, 1, 1, 1, 6]]
        df = bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")
        assert df["date"].nunique() == 4

    def test_without_total_column_no_reconciliation(self, tmp_path):
        rows = [r[:-1] for r in _series_rows()]
        rows[1][1] = 123456
        df = bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")
        assert df[(df["date"] == df["date"].min()) & (df["band_order"] == 0)]["claimants"].item() == 123456

    def test_short_row_gives_nan_for_missing_cells(self, tmp_path):
        rows = _series_rows()
        rows[1] = rows[1][:4]
        df = bss.parse_duration_of_claim(_series_path(tmp_path, rows), "carers-allowance", "2026-05")
        first = df[df["date"] == df["date"].min()].sort_values("band_order")
        assert first["claimants"].isna().tolist() == [False, False, False, True, True, True]

    def test_total_check_tolerates_rounding_but_not_more(self):
        bss._check_total("r", [100.0, 100.0], 205.0, "ctx")
        with pytest.raises(bss.BenefitDataError, match=r"ctx: r bands sum to 200 but the total is 300"):
            bss._check_total("r", [100.0, 100.0], 300.0, "ctx")
        bss._check_total("r", [100.0, float("nan")], 5.0, "ctx")


class TestEsaEdgeCases:
    PREFIX = "Employment and Support Allowance Claimants by"
    AGE_HEADER = ["Age Band", "Up to 3 months", "5 years and over", "Total"]
    PHASE_HEADER = ["Duration of Claim", "Assessment Phase", "Total"]
    PHASE_TITLE = f"Table 4: {PREFIX} Phase and Duration of Claim, August 2026"

    def _age(self, tmp_path, title=None, rows=None):
        title = title or f"Table 3: {self.PREFIX} Age and Duration of Claim, August 2026"
        rows = rows if rows is not None else [self.AGE_HEADER, ["(a) Under 18", 1, 2, 3]]
        return _workbook(tmp_path / "e.xlsx", [("T", title, rows)])

    def _phase(self, tmp_path, rows):
        return _workbook(tmp_path / "p.xlsx", [("T", self.PHASE_TITLE, rows)])

    def test_title_without_snapshot_date(self, tmp_path):
        path = self._age(tmp_path, title=f"Table 3: {self.PREFIX} Age and Duration of Claim")
        with pytest.raises(bss.BenefitDataError, match="no 'Month YYYY' snapshot date"):
            bss.parse_esa_duration_snapshot(path, "2026-08", by="age")

    def test_last_date_in_title_wins(self, tmp_path):
        path = self._age(tmp_path, title=f"Table 3: {self.PREFIX} Age and Duration of Claim, May 2026 to August 2026")
        df = bss.parse_esa_duration_snapshot(path, "2026-08", by="age")
        assert set(df["as_at"]) == {pd.Timestamp("2026-08-31")}

    def test_missing_header_row(self, tmp_path):
        path = self._age(tmp_path, rows=[["Band", "Total"], ["x", 1]])
        with pytest.raises(bss.BenefitTableNotFoundError, match="no header row starting 'age band'"):
            bss.parse_esa_duration_snapshot(path, "2026-08", by="age")

    def test_header_only_table_has_no_data_rows(self, tmp_path):
        path = self._age(tmp_path, rows=[self.AGE_HEADER])
        with pytest.raises(
            bss.BenefitDataError, match="'claimants by age and duration of claim' table has no data rows"
        ):
            bss.parse_esa_duration_snapshot(path, "2026-08", by="age")

    def test_blank_row_ends_table(self, tmp_path):
        rows = [self.AGE_HEADER, ["(a) Under 18", 1, 2, 3], [""], ["(b) 18-24", 5, 6, 11]]
        df = bss.parse_esa_duration_snapshot(self._age(tmp_path, rows=rows), "2026-08", by="age")
        assert set(df["category"]) == {"Under 18"}

    def test_age_without_total_column_skips_reconciliation(self, tmp_path):
        rows = [self.AGE_HEADER[:-1], ["(a) Under 18", 1, 2], ["(b) 18-24", 5]]
        df = bss.parse_esa_duration_snapshot(self._age(tmp_path, rows=rows), "2026-08", by="age")
        short = df[(df["category"] == "18-24") & (df["duration_band"] == "5+ years")]
        assert len(short) == 1
        assert short["claimants"].isna().all()

    def test_age_row_disagreeing_with_total(self, tmp_path):
        rows = [self.AGE_HEADER, ["(a) Under 18", 100, 200, 900]]
        with pytest.raises(bss.BenefitDataError, match="Under 18 bands sum to 300 but the total is 900"):
            bss.parse_esa_duration_snapshot(self._age(tmp_path, rows=rows), "2026-08", by="age")

    def test_phase_without_total_column(self, tmp_path):
        rows = [["Duration of Claim", "Assessment Phase"], ["Up to 3 months", 7], ["Total", 7]]
        df = bss.parse_esa_duration_snapshot(self._phase(tmp_path, rows), "2026-08", by="phase")
        assert df["claimants"].tolist() == [7.0]
        assert df["category"].tolist() == ["Assessment Phase"]

    def test_phase_row_disagreeing_with_total(self, tmp_path):
        rows = [self.PHASE_HEADER, ["Up to 3 months", 100, 500]]
        with pytest.raises(bss.BenefitDataError, match="Up to 3 months bands sum to 100 but the total is 500"):
            bss.parse_esa_duration_snapshot(self._phase(tmp_path, rows), "2026-08", by="phase")

    def test_phase_header_only_has_no_data_rows(self, tmp_path):
        with pytest.raises(
            bss.BenefitDataError, match="'claimants by phase and duration of claim' table has no data rows"
        ):
            bss.parse_esa_duration_snapshot(self._phase(tmp_path, [self.PHASE_HEADER]), "2026-08", by="phase")

    def test_get_snapshot_rejects_bad_by_before_any_network(self):
        with pytest.raises(ValueError, match="by must be 'age' or 'phase', not 'sex'"):
            bss.get_esa_duration_snapshot(by="sex")

    def test_get_snapshot_offline(self, tmp_path, monkeypatch):
        path = self._age(tmp_path)
        monkeypatch.setattr(
            bss, "_resolve_publication", lambda release, force_refresh: {"release": "2026-08", "url": "u"}
        )
        monkeypatch.setattr(
            bss, "_summary_workbook_url", lambda benefit, publication, force_refresh: "https://x/e.xlsx"
        )
        monkeypatch.setattr(bss, "download_file", lambda url, force_refresh=False: path)
        df = bss.get_esa_duration_snapshot(by="age")
        assert set(df["release"]) == {"2026-08"}
        assert set(df["by"]) == {"age"}


class TestRetainedShareEdgeCases:
    def test_unknown_benefit(self):
        with pytest.raises(ValueError, match="Unknown benefit 'child-benefit'"):
            bss.retained_share("child-benefit")

    def test_benefit_without_any_series_gets_generic_reason(self):
        with pytest.raises(
            bss.BenefitCohortError, match="attendance-allowance.*publishes no duration-of-claim time series"
        ):
            bss.retained_share("attendance-allowance")

    def test_unknown_band_rejected(self):
        with pytest.raises(bss.BenefitCohortError, match="Unknown duration band 'Unknown'"):
            bss._cohort_steps("Unknown", "1-2 years")
        with pytest.raises(bss.BenefitCohortError, match="Unknown duration band 'nonsense'"):
            bss._cohort_steps("3-6 months", "nonsense")

    def test_backwards_pair_cannot_be_followed(self):
        with pytest.raises(bss.BenefitCohortError, match="cannot be followed into"):
            bss._cohort_steps("1-2 years", "6-12 months")

    def test_cohort_steps_for_wider_pairs(self):
        assert bss._cohort_steps("6-12 months", "1-2 years") == (2, 4)

    def test_carers_allowance_end_to_end(self, monkeypatch):
        records = []
        for date in pd.date_range("2024-02-29", periods=10, freq="3ME"):
            records.append({"date": date, "duration_band": "3-6 months", "claimants": 100.0})
            records.append({"date": date, "duration_band": "1-2 years", "claimants": 360.0})
        seen = {}

        def fake(benefit, release=None, force_refresh=False):
            seen.update(benefit=benefit, release=release)
            return pd.DataFrame(records)

        monkeypatch.setattr(bss, "get_duration_of_claim", fake)
        out = bss.retained_share("carers-allowance", release="2026-05")
        assert seen == {"benefit": "carers-allowance", "release": "2026-05"}
        assert len(out) == 4
        assert out["retained_share"].eq(0.9).all()

    def test_missing_band_in_series(self):
        df = pd.DataFrame({"date": pd.to_datetime(["2025-01-31"]), "duration_band": ["3-6 months"], "claimants": [1.0]})
        with pytest.raises(bss.BenefitTableNotFoundError, match="no '1-2 years' band"):
            bss._retained_from_series(df, "carers-allowance", "3-6 months", "1-2 years", (3, 6))


class TestExtractEdgeCases:
    TITLE = "Carer's Allowance Claimants by Extract Date"

    def _path(self, tmp_path, body, header=(None, "Extract Date", "Claimants")):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([None, self.TITLE])
        ws.append([])
        ws.append(list(header))
        for row in body:
            ws.append(row)
        path = tmp_path / "x.xlsx"
        wb.save(path)
        return path

    def test_workbook_url_failure_empty_and_first_link(self, monkeypatch):
        def boom(url, file_extension, force_refresh):
            raise OSError("nope")

        monkeypatch.setattr(bss, "scrape_file_links", boom)
        with pytest.raises(bss.BenefitDataNotFoundError, match="Could not fetch .*nope"):
            bss._extract_workbook_url(False)
        monkeypatch.setattr(bss, "scrape_file_links", lambda url, file_extension, force_refresh: [])
        with pytest.raises(bss.BenefitDataNotFoundError, match="No .xlsx workbook linked on"):
            bss._extract_workbook_url(False)
        monkeypatch.setattr(
            bss, "scrape_file_links", lambda url, file_extension, force_refresh: [{"url": "a.xlsx"}, {"url": "b.xlsx"}]
        )
        assert bss._extract_workbook_url(False) == "a.xlsx"

    def test_sheet_title_ignores_non_strings_and_missing_titles(self):
        assert bss._sheet_title([[None, 5, "  Pension Credit Claimants by Extract Date  "]]) == (
            "Pension Credit Claimants by Extract Date"
        )
        assert bss._sheet_title([["Nothing here"], []]) == ""

    def test_missing_extract_date_header(self, tmp_path):
        path = self._path(tmp_path, [[None, dt.datetime(2026, 1, 1), 5]], header=(None, "Date", "Claimants"))
        with pytest.raises(
            bss.BenefitTableNotFoundError, match="sheet for carers-allowance has no 'Extract Date' header"
        ):
            bss.parse_claimants_by_extract_date(path, "carers-allowance")

    def test_header_without_dated_rows(self, tmp_path):
        path = self._path(tmp_path, [[None, "Figures are rounded."]])
        with pytest.raises(bss.BenefitDataError, match="sheet for carers-allowance has no dated rows"):
            bss.parse_claimants_by_extract_date(path, "carers-allowance")

    def test_repeated_extract_date(self, tmp_path):
        d = dt.datetime(2026, 1, 1)
        path = self._path(tmp_path, [[None, d, 5], [None, d, 6]])
        with pytest.raises(bss.BenefitDataError, match="sheet for carers-allowance repeats an extract date"):
            bss.parse_claimants_by_extract_date(path, "carers-allowance")

    def test_rows_sorted_and_stop_at_footnote(self, tmp_path):
        body = [
            [None, dt.datetime(2026, 2, 1), 20],
            [None, dt.datetime(2026, 1, 1), 10],
            [None, "Figures are rounded.", 99],
            [None, dt.datetime(2026, 3, 1), 30],
        ]
        df = bss.parse_claimants_by_extract_date(self._path(tmp_path, body), "carers-allowance")
        assert df["claimants"].tolist() == [10.0, 20.0]

    def test_two_sheets_for_one_benefit_raise(self, tmp_path):
        wb = openpyxl.Workbook()
        for name in ("A", "B"):
            ws = wb.create_sheet(name)
            ws.append([None, self.TITLE])
            ws.append([None, "Extract Date", "Claimants"])
            ws.append([None, dt.datetime(2026, 1, 1), 1])
        path = tmp_path / "two.xlsx"
        wb.save(path)
        with pytest.raises(bss.BenefitTableNotFoundError, match="has 2 sheets titled like"):
            bss.parse_claimants_by_extract_date(path, "carers-allowance")

    def test_get_claimants_offline_and_unknown_benefit(self, tmp_path, monkeypatch):
        path = self._path(tmp_path, [[None, dt.datetime(2026, 1, 1), 10]])
        calls = {}
        monkeypatch.setattr(bss, "_extract_workbook_url", lambda force_refresh: "https://x/e.xlsx")

        def fake_download(url, cache_ttl_hours, force_refresh):
            calls.update(url=url, ttl=cache_ttl_hours)
            return path

        monkeypatch.setattr(bss, "download_file", fake_download)
        df = bss.get_claimants_by_extract_date("carers-allowance")
        assert df["claimants"].tolist() == [10.0]
        assert calls == {"url": "https://x/e.xlsx", "ttl": 72}
        with pytest.raises(ValueError, match="Unknown benefit 'child-benefit'"):
            bss.get_claimants_by_extract_date("child-benefit")


@pytest.mark.integration
def test_live_pension_credit_duration_smoke():
    try:
        df = bss.get_duration_of_claim("pension-credit")
    except bss.BenefitDataNotFoundError as e:
        pytest.skip(f"communities-ni.gov.uk unavailable: {e}")
    assert df["date"].nunique() >= 20
    assert {"Under 3 months", "5+ years"} <= set(df["duration_band"])
    assert (df["claimants"].dropna() >= 0).all()


def test_cli_list_needs_no_network():
    from click.testing import CliRunner

    from bolster.cli import cli

    result = CliRunner().invoke(cli, ["dfc", "benefit-durations", "--list"])
    assert result.exit_code == 0
    assert "pension-credit" in result.output


def test_cli_duration_requires_benefit():
    from click.testing import CliRunner

    from bolster.cli import cli

    result = CliRunner().invoke(cli, ["dfc", "benefit-durations"])
    assert result.exit_code != 0
    assert "--benefit is required" in result.output
