"""Tests for the PSNI police use of force module.

Almost everything runs offline against workbooks built in code to the layout of the published
ones (title row, ``Use of Force`` header row, footnote suffixes, ``<1%`` shares). The single
live smoke test at the end hits the real PSNI page; the page is behind Cloudflare (#2041), so
that test skips, naming the cause, if the publisher cannot be reached.
"""

import datetime as dt
from typing import Any

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from openpyxl import Workbook

from bolster.data_sources.psni import use_of_force as uof
from bolster.data_sources.psni._base import PSNIDataNotFoundError, PSNIValidationError
from bolster.utils.geography import LGDS

FORCE = ["AEP pointed", "Baton drawn only", "Handcuffs / limb restraints"]
DISTRICTS = [
    "Belfast City",
    "Lisburn and Castlereagh City",
    "Ards & North Down",
    "Newry, Mourne & Down",
    "Armagh City, Banbridge & Craigavon",
    "Mid Ulster",
    "Fermanagh & Omagh",
    "Derry City & Strabane",
    "Causeway Coast & Glens",
    "Mid & East Antrim",
    "Antrim & Newtownabbey",
]
ROLLING = (dt.date(2025, 10, 1), dt.date(2026, 9, 30))
FINANCIAL = (dt.date(2024, 4, 1), dt.date(2025, 3, 31))
OLDER = (dt.date(2022, 4, 1), dt.date(2023, 3, 31))

# Sheet row indices in the layouts built below
HEADER_ROW = 5
FIRST_BODY_ROW = 6


def _text(d: dt.date) -> str:
    return f"{d.day} {d:%B} {d.year}"


def _sheet(title: str, header: list, body: list[list]) -> list[list]:
    return [[None], ["2. Section"], [None], [title], [None], header, *body, [None], ["(1) Guidance notes."]]


def _counted(columns: list[str], with_rates: bool = False) -> list[list]:
    body: list[list[Any]] = []
    for i, name in enumerate(FORCE):
        counts = [i + c + 1 for c in range(len(columns))]
        body.append([name, *counts, sum(counts)])
    totals = [sum(r[c + 1] for r in body) for c in range(len(columns) + 1)]
    body.append(["Total", *totals])
    if with_rates:
        body.append(["% of Use of Force", *[0.5] * (len(columns) + 1)])
        body.append(["Uses per 1,000 population(2)", *[12] * (len(columns) + 1)])
    return body


def _sheets(period: tuple[dt.date, dt.date]) -> dict[str, list[list]]:
    start, end = period
    span = f"{_text(start)} – {_text(end)}"
    summary_cols = ["Oct24 - Sep25", "Oct25 - Sep26"] if start.month == 10 else ["Apr 23 - Mar 24", "Apr 24 - Mar 25"]
    summary = _sheet(
        f"Table 1: Police use of force between {_text(start)} and {_text(end)} compared to the same period last year",
        ["Use of Force", *summary_cols, "% change(1)"],
        [
            ["AEP pointed", "106(2)", "55(3)", "-0.48"],
            ["AEP discharged", "15(2)", "-", "0.33"],
            ["AEP Total", "121", "55", "-0.55"],
            ["Police dog (4)", 89, 96, 0.08],
            ["Total", "1,210", "151", "-0.1"],
        ],
    )
    return {
        "Contents": [[None], ["Contents"]],
        "Table 1": summary,
        "Table 2": _sheet(
            f"Table 2: Use of force by Policing District, {span} (1)",
            ["Use of Force", *DISTRICTS, "Total"],
            _counted(DISTRICTS, with_rates=True),
        ),
        "Table 5": _sheet(
            f"Table 5: Use of force by location, {span} (1, 2)",
            ["Use of Force", "Roadway", "Dwelling", "Other(3)", "Total"],
            _counted(["a", "b", "c"]),
        ),
        "Table 6": _sheet(
            f"Table 6: Use of force by type of incident, {span} (1)",
            ["Use of Force", "Crime", "Domestic", "Total"],
            _counted(["a", "b"]),
        ),
        "Table 7": _sheet(
            f"Table 7: Use of force by officer duty type, {span} (1)",
            ["Use of Force", "Custody", "Traffic", "Total"],
            _counted(["a", "b"]),
        ),
        "Table 8": _sheet(
            f"Table 8: Gender of those individuals on whom force was used by type of force, {span} (1,2)",
            ["Use of Force", "Male", "Female", "Unknown", "Total", "Total number"],
            [
                ["AEP pointed", 0.93, 0.07, 0, 1, 61],
                ["Handcuffs / limb restraints", 0.83, 0.17, "<1%", 1, 7854],
                ["Total", 0.82, 0.18, "<1%", 1, 19596],
            ],
        ),
        "Table 9": _sheet(
            f"Table 9: Age of those individuals on whom force was used by type of force, {span} (1,2)",
            ["Use of Force", "13-17", "18-24", "Total", "Total number"],
            [["AEP pointed", 0.4, 0.6, 1, 10], ["Total", 0.5, 0.5, 1, 20]],
        ),
        "Table 10": _sheet(
            f"Table 10: Ethnicity of those individuals on whom force was used, {span} (1,2)",
            ["Use of Force", "White", "Asian", "Total", "Total number"],
            [["AEP pointed", 0.95, "<1%", 1, 10], ["Total", 0.93, 0.01, 1, 20]],
        ),
        "Figure 13": [
            [None],
            ["10. Gender"],
            [None],
            [f"Figure 13: Gender and age of those individuals on whom force was used, {span}  (1,2)"],
            [None],
            [None, "12 and under", "13-17", "Total"],
            ["Male", 1, 2, 3],
            ["Female", 4, 5, 9],
            ["Total", 5, 7, 12],
        ],
    }


def _write(path, sheets: dict[str, list[list]]) -> str:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return str(path)


PAGE = """
<a href="/sites/default/files/2026-12/Report 1 October 2025 - 30 September 2026 Accompanying Excel Spreadsheetx2%21.xlsx">x</a>
<a href="/sites/default/files/2026-12/Report 1 October 2025 - 30 September 2026 Accompanying Excel Spreadsheetx2%21.ods">o</a>
<a href="/sites/default/files/2026-12/Report 1 October 2025 - 30 September 2026x2%21.pdf">pdf</a>
<a href="/sites/default/files/2025-12/Report 1 April  2024 - 31 March 2025 Accompanying Excel Spreadsheet_v2.ods">o</a>
<a href="/sites/default/files/2025-06/Report 1 Apr 2022 - 31 Mar 2023 Spreadsheet.xlsx">x</a>
<a href="/sites/default/files/2025-06/Report 1 Foo 2022 - 31 Mar 2023 Spreadsheet.xlsx">bad month</a>
<a href="/sites/default/files/2024-07/User Guide 2024.xlsx">no period</a>
"""

# download-URL fragment that selects each served workbook
ROLLING_KEY = "Spreadsheetx2"
FINANCIAL_KEY = "_v2.ods"
OLDER_KEY = "Report 1 Apr 2022"


@pytest.fixture
def site(monkeypatch, tmp_path):
    """Serve the page and one workbook per edition (the 2024/25 edition is linked as ``.ods`` only)."""
    files = {
        ROLLING_KEY: _write(tmp_path / "rolling.xlsx", _sheets(ROLLING)),
        FINANCIAL_KEY: _write(tmp_path / "fy.xlsx", _sheets(FINANCIAL)),
        OLDER_KEY: _write(tmp_path / "old.xlsx", _sheets(OLDER)),
    }
    monkeypatch.setattr(uof, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(PAGE, "html.parser"))

    def fake_download(url, cache_ttl_hours=24, force_refresh=False, headers=None):
        return next(path for key, path in files.items() if key in url)

    monkeypatch.setattr(uof, "download_file", fake_download)
    return files


def _rewrite(site, key: str, edit) -> None:
    """Rebuild one served workbook after ``edit`` has changed its sheet rows."""
    sheets = _sheets({ROLLING_KEY: ROLLING, FINANCIAL_KEY: FINANCIAL, OLDER_KEY: OLDER}[key])
    edit(sheets)
    _write(site[key], sheets)


class TestDiscovery:
    def test_editions_newest_first_xlsx_preferred_and_unparseable_links_ignored(self, site):
        editions = uof.list_editions()
        assert list(editions.period_end.dt.date) == [dt.date(2026, 9, 30), dt.date(2025, 3, 31), dt.date(2023, 3, 31)]
        assert list(editions.period_type) == ["rolling_12_months", "financial_year", "financial_year"]
        assert list(editions.format) == ["xlsx", "ods", "xlsx"]
        assert editions.url.str.startswith("https://www.psni.police.uk/").all()

    def test_fetch_failure_is_a_not_found_error(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise RuntimeError("403")

        monkeypatch.setattr(uof, "fetch_soup", boom)
        with pytest.raises(PSNIDataNotFoundError, match="publication page"):
            uof.list_editions()

    def test_no_workbook_links(self, monkeypatch):
        monkeypatch.setattr(uof, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup("<p/>", "html.parser"))
        with pytest.raises(PSNIDataNotFoundError, match="No workbook links"):
            uof.list_editions()

    def test_unpublished_period_raises_listing_what_exists(self, site):
        with pytest.raises(PSNIDataNotFoundError, match="2026-09-30, 2025-03-31, 2023-03-31"):
            uof.get_summary("2024-03-31")

    def test_period_accepts_a_date_and_an_older_edition(self, site):
        assert set(uof.get_by_location(dt.date(2025, 3, 31)).period_type) == {"financial_year"}
        assert set(uof.get_by_location("2023-03-31").year_ending) == {2023}

    def test_period_must_match_the_workbook_titles(self, site):
        def edit(s):
            s["Table 1"][3] = ["Table 1: Police use of force between 1 April 2023 and 31 March 2024 x"]

        _rewrite(site, FINANCIAL_KEY, edit)
        with pytest.raises(PSNIValidationError, match="differs from the file name"):
            uof.get_summary("2025-03-31")


class TestSummary:
    def test_both_periods_with_per_row_dates_and_types(self, site):
        df = uof.get_summary()
        assert set(df.period_end.dt.date) == {dt.date(2025, 9, 30), dt.date(2026, 9, 30)}
        assert set(df.period_type) == {"rolling_12_months"}
        assert set(df.year_ending) == {2025, 2026}
        assert df.period_start.min() == pd.Timestamp("2024-10-01")
        assert len(df) == 10

    def test_footnotes_and_withheld_markers(self, site):
        df = uof.get_summary()
        latest = df[df.period_end == "2026-09-30"].set_index("force_type").uses
        assert latest["AEP pointed"] == 55
        assert pd.isna(latest["AEP discharged"])  # "-" is withheld, never zero
        assert latest["Total"] == 151
        assert df[(df.period_end == "2025-09-30") & (df.force_type == "Total")].uses.iloc[0] == 1210
        assert not df[df.force_type == "Police dog"].empty  # "(4)" marker dropped from the label
        assert df.set_index("force_type").is_total[["AEP Total", "Total"]].all()
        assert "% change" not in " ".join(df.columns)

    def test_financial_year_edition_is_labelled_not_spliced(self, site):
        df = uof.get_summary("2025-03-31")
        assert set(df.period_type) == {"financial_year"}
        assert set(df.period_start.dt.date) == {dt.date(2023, 4, 1), dt.date(2024, 4, 1)}
        assert set(df.year_start) == {2023, 2024}

    def test_no_period_columns(self, site):
        def edit(s):
            s["Table 1"][HEADER_ROW] = ["Use of Force", "Something", "Else"]

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="No period columns"):
            uof.get_summary()


class TestCountTables:
    def test_district_codes_and_totals(self, site):
        df = uof.get_by_district()
        districts = df[~df.is_total]
        assert set(districts.lgd_code) == {lgd.code for lgd in LGDS}
        ni = df[df.district == "Northern Ireland"]
        assert ni.lgd_code.isna().all() and ni.is_total.all()
        assert {"% of Use of Force", "Uses per 1,000 population"}.isdisjoint(df.force_type)
        assert {"period_start", "period_end", "period_type", "year_start", "year_ending", "uses"} <= set(df.columns)

    def test_district_totals_add_up(self, site):
        row = uof.get_by_district().query("force_type == 'AEP pointed'")
        assert row[~row.is_total].uses.sum() == row[row.is_total].uses.iloc[0]

    @pytest.mark.parametrize(
        ("loader", "column", "label"),
        [
            (uof.get_by_location, "location", "Other"),
            (uof.get_by_incident_type, "incident_type", "Crime"),
            (uof.get_by_officer_duty_type, "duty_type", "Custody"),
        ],
    )
    def test_category_tables(self, site, loader, column, label):
        df = loader()
        assert label in set(df[column])
        assert df[df.force_type == "Total"].is_total.all()
        assert uof.validate_data(df)

    def test_suppressed_count_is_nan_and_skips_the_sum_check(self, site):
        def edit(s):
            s["Table 5"][FIRST_BODY_ROW][1] = "-"

        _rewrite(site, ROLLING_KEY, edit)
        assert uof.get_by_location().uses.isna().sum() == 1

    def test_row_that_does_not_sum_is_rejected(self, site):
        def edit(s):
            s["Table 5"][FIRST_BODY_ROW][-1] = 99

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="does not sum"):
            uof.get_by_location()

    def test_unexpected_text_in_a_count(self, site):
        def edit(s):
            s["Table 5"][FIRST_BODY_ROW][1] = "many"

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="non-numeric"):
            uof.get_by_location()

    def test_missing_total_row(self, site):
        def edit(s):
            del s["Table 6"][FIRST_BODY_ROW + len(FORCE)]

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="No Total row"):
            uof.get_by_incident_type()

    def test_missing_and_duplicate_tables(self, site):
        _rewrite(site, ROLLING_KEY, lambda s: s.pop("Table 7"))
        with pytest.raises(PSNIValidationError, match="found 0"):
            uof.get_by_officer_duty_type()

        def edit(s):
            s["Table 7b"] = s["Table 7"]

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="found 2"):
            uof.get_by_officer_duty_type()


class TestSubjectTables:
    def test_gender_and_age(self, site):
        df = uof.get_subject_gender_and_age()
        assert set(df.age_group) == {"12 and under", "13-17", "Total"}
        assert df[(df.gender == "Female") & (df.age_group == "13-17")].subject_records.iloc[0] == 5
        assert df[df.gender == "Total"].is_total.all()

    def test_gender_and_age_rejects_bad_sums_headers_and_missing_total(self, site):
        def bad_sum(s):
            s["Figure 13"][6][-1] = 4

        _rewrite(site, ROLLING_KEY, bad_sum)
        with pytest.raises(PSNIValidationError, match="does not sum"):
            uof.get_subject_gender_and_age()

        def no_header(s):
            s["Figure 13"][HEADER_ROW] = ["Gender", "12 and under"]

        _rewrite(site, ROLLING_KEY, no_header)
        with pytest.raises(PSNIValidationError, match="No header row"):
            uof.get_subject_gender_and_age()

        def no_total(s):
            del s["Figure 13"][8]

        _rewrite(site, ROLLING_KEY, no_total)
        with pytest.raises(PSNIValidationError, match="No Total row"):
            uof.get_subject_gender_and_age()

    def test_profiles_carry_shares_and_record_counts(self, site):
        gender = uof.get_subject_profile("gender")
        assert set(gender.gender) == {"Male", "Female", "Unknown"}
        total = gender[gender.is_total].set_index("gender")
        assert total.share["Male"] == 0.82 and total.total_records.iloc[0] == 19596
        assert pd.isna(total.share["Unknown"])  # "<1%" is a bound, not a value
        assert set(uof.get_subject_profile("age_group").age_group) == {"13-17", "18-24"}
        assert set(uof.get_subject_profile("ethnicity").ethnicity) == {"White", "Asian"}

    def test_unknown_dimension(self, site):
        with pytest.raises(ValueError, match="dimension"):
            uof.get_subject_profile("religion")  # ty: ignore[invalid-argument-type]

    def test_profile_without_total_columns(self, site):
        def edit(s):
            s["Table 8"][HEADER_ROW] = ["Use of Force", "Male", "Female"]
            for row in s["Table 8"][FIRST_BODY_ROW : FIRST_BODY_ROW + 3]:
                del row[3:]

        _rewrite(site, ROLLING_KEY, edit)
        with pytest.raises(PSNIValidationError, match="Missing Total columns"):
            uof.get_subject_profile("gender")


class TestAllAndValidation:
    def test_get_all_data(self, site):
        data = uof.get_all_data()
        assert set(data) == {
            "summary",
            "district",
            "location",
            "incident_type",
            "officer_duty_type",
            "gender_and_age",
            "profile_gender",
            "profile_age_group",
            "profile_ethnicity",
        }
        assert all(uof.validate_data(df) for df in data.values())

    def test_validate_rejects_bad_frames(self, site):
        good = uof.get_subject_profile("gender")
        with pytest.raises(PSNIValidationError, match="Empty frame"):
            uof.validate_data(good.iloc[0:0])
        with pytest.raises(PSNIValidationError, match="missing columns"):
            uof.validate_data(good.drop(columns="period_type"))
        with pytest.raises(PSNIValidationError, match="precedes"):
            uof.validate_data(good.assign(period_end=pd.Timestamp("2000-01-01")))
        with pytest.raises(PSNIValidationError, match="Negative"):
            uof.validate_data(good.assign(total_records=-1))
        with pytest.raises(PSNIValidationError, match="share"):
            uof.validate_data(good.assign(share=1.5))


@pytest.mark.network
def test_live_smoke():
    """Light check against the real PSNI page (Cloudflare-fronted, #2041): skips if the publisher blocks us."""
    try:
        editions = uof.list_editions()
        summary = uof.get_summary()
    except PSNIDataNotFoundError as e:
        pytest.skip(f"PSNI site unavailable from this IP (Cloudflare, #2041): {e}")
    assert editions.period_end.is_monotonic_decreasing
    assert uof.validate_data(summary)
    assert summary[summary.force_type == "Total"].uses.gt(0).all()
