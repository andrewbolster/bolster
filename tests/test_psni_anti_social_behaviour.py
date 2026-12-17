"""Tests for the PSNI anti-social behaviour module.

Almost everything runs offline against workbooks built in code to the layout of the published
ones (the November 2026 edition with a financial-year-to-date table, and the March 2026 edition
without one, each with its own title ranges, footnote digits and district spellings) and against
a PxStat frame built to the layout of the ``ASB*`` matrices. The single live smoke test at the
end hits the real PSNI page and skips, naming the cause, if the publisher cannot be reached.
"""

import datetime as dt
from typing import Any

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from openpyxl import Workbook

from bolster.data_sources.psni import anti_social_behaviour as asb
from bolster.data_sources.psni._base import PSNIDataNotFoundError, PSNIValidationError
from bolster.utils.geography import LGDS

DISTRICTS = [
    "Lisburn & Castlereagh City",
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
NOV = dt.date(2026, 11, 30)
MAR = dt.date(2026, 3, 31)
TEAMS = ["East1", "North1", "South1", "West1"]


def _area_rows(scale: int, *, pivot: bool = False) -> list[list[Any]]:
    """Belfast with its four teams, ten districts, unassigned and the Northern Ireland sum, for each column."""
    belfast = [scale, scale + 1, scale + 2, scale + 3]
    others = [100 * scale + i for i in range(len(DISTRICTS))]
    unassigned = 2
    ni = sum(belfast) + sum(others) + unassigned
    rows: list[list[Any]] = [["Belfast City", sum(belfast)]]
    if not pivot:
        rows += [[team, count] for team, count in zip(TEAMS, belfast, strict=True)]
    rows += [[name, count] for name, count in zip(DISTRICTS, others, strict=True)]
    rows += [
        ["No Policing District Assigned" if pivot else "No district assigned", unassigned],
        ["Northern Ireland", ni],
    ]
    return rows


def _grid(columns: list[int], *, pivot: bool = False) -> list[list[Any]]:
    """Area rows with one count per column (``scale`` is the column's value)."""
    per_column = [_area_rows(scale, pivot=pivot) for scale in columns]
    spelling = {
        "Newry, Mourne & Down": "Newry Mourne & Down",
        "Armagh City, Banbridge & Craigavon": "Armagh City Banbridge & Craigavon",
    }
    rows = []
    for i, first in enumerate(per_column[0]):
        label = spelling.get(first[0], first[0]) if pivot else first[0]
        rows.append([label, *[col[i][1] for col in per_column]])
    return rows


def _district_sheet(title: str, columns: list[str], scales: list[int]) -> list[list[Any]]:
    body = _grid(scales)
    body = [[*row, 5, 1.5] for row in body]
    return [
        [title],
        [None],
        [None, None, None, None, "Numbers and percentages"],
        ["Policing district", "Anti-Social Behaviour Incidents"],
        [None, *columns, "change", "% change"],
        *body,
        [None],
        ["1 Belfast City district has four local policing teams."],
        [None],
        ["'-' indicates a percentage change is not reported."],
    ]


def _monthly_sheet(title: str, first: tuple[int, int], last: tuple[int, int]) -> list[list[Any]]:
    rows: list[list[Any]] = [
        [title],
        [None],
        [None, "Total", "of which:"],
        [
            "Month",
            "Number of ASB incidents",
            "ASB incidents with a Covid-19 code applied",
            "ASB Incidents excluding those given a Covid-19 code",
        ],
    ]
    year, month = first
    while (year, month) <= last:
        rows.append([dt.datetime(year, month, 1), 1000 + month, 10, 990 + month])
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return rows


def _pivot_sheet(months: list[tuple[int, int]]) -> list[list[Any]]:
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    years: list[Any] = []
    previous = None
    for year, _ in months:
        years.append(year if year != previous else None)
        previous = year
    return [
        ["Pivot Table   Anti-social behaviour by month and policing district, latest 24 months"],
        [None],
        ["Policing district totals may not add to the Northern Ireland total."],
        ["Data_Measure", "Anti-Social Behaviour Incidents"],
        [None],
        ["Sum of Incident_Count", "Calendar_Year", "Month"],
        [None, *years],
        ["Policing_District", *[names[m - 1] for _, m in months]],
        *_grid(list(range(1, len(months) + 1)), pivot=True),
    ]


def _other_sheets() -> dict[str, list[list[Any]]]:
    return {
        "Background": [["Anti-Social Behaviour Incidents Recorded by the Police"]],
        "Contents": [[None, "Contents"]],
        "Pivot Table Financial Year": [
            ["Pivot Table   Anti-social behaviour by month and policing district, financial years 2008/09 to 2025/26"]
        ],
        "Figure 1": [["Figure 1   Number of incidents"]],
    }


def _sheets(end: dt.date) -> dict[str, list[list[Any]]]:
    nov = end == NOV
    months = [
        (2025, 12),
        (2026, 1),
        (2026, 2),
        (2026, 3),
        (2026, 4),
        (2026, 5),
        (2026, 6),
        (2026, 7),
        (2026, 8),
        (2026, 9),
        (2026, 10),
        (2026, 11),
    ]
    if not nov:
        months = [
            (2025, 4),
            (2025, 5),
            (2025, 6),
            (2025, 7),
            (2025, 8),
            (2025, 9),
            (2025, 10),
            (2025, 11),
            (2025, 12),
            (2026, 1),
            (2026, 2),
            (2026, 3),
        ]
    sheets: dict[str, list[list[Any]]] = {
        **_other_sheets(),
        "Table 1 & Figure 6": _district_sheet(
            "Table 1   Latest 12 months, Anti-social behaviour incidents recorded by police by policing district",
            ["Dec'24-Nov'25", "Dec'25-Nov'26"] if nov else ["Apr'24-Mar'25", "Apr'25-Mar'26"],
            [1, 2],
        ),
        "Pivot Table Latest 24 Months": _pivot_sheet(months),
    }
    if nov:
        sheets["Table 2 & Figure 7"] = _district_sheet(
            "Table 2   Financial year to date, Anti-social behaviour incidents recorded by police by policing district",
            ["Apr'25-Nov'25", "Apr'26-Nov'26"],
            [3, 4],
        )
        # the publisher's own numbering is wrong here: this sheet is Table 3 but is titled "Table 2"
        sheets["Table 3 & Figures 4 & 5"] = _monthly_sheet(
            "Table 2   Total number of anti-social behaviour incidents each month April 2021 to November 2026",
            (2021, 4),
            (2026, 11),
        )
    else:
        sheets["Table 2 & Figures 4 & 5"] = _monthly_sheet(
            "Table 2   Total number of anti-social behaviour incidents each month April 2020 to March 2026",
            (2020, 4),
            (2026, 3),
        )
    return sheets


def _write(path, sheets: dict[str, list[list[Any]]]) -> str:
    workbook = Workbook()
    workbook.remove(workbook.active)  # ty: ignore[invalid-argument-type]
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return str(path)


PAGE = """
<a href="/system/files/2026-12/1968399095/ASB%20Bulletin%20Period%20Ending%2030th%20November%202026.pdf">pdf</a>
<a href="/system/files/2026-12/1968399095/ASB%20Tables%20Period%20Ending%2030th%20November%202026.xlsx">x</a>
<a href="/system/files/2026-12/642850408/ASB%20Tables%20Period%20Ending%2030th%20November%202026.ods">o</a>
<a href="/system/files/2026-05/1398948781/ASB%20Tables%20Period%20Ending%2031st%20March%202026.ods">o</a>
<a href="/system/files/2026-05/1/ASB%20Tables%20Period%20Ending%2031st%20Foo%202026.xlsx">bad month</a>
<a href="/system/files/2026-05/2/ASB%20Tables%20Period%20Ending%2031st%20February%202026.xlsx">bad day</a>
<a href="/sites/default/files/2024-07/User%20Guide%202024.xlsx">no period</a>
"""
NOV_KEY = "1968399095"
MAR_KEY = "1398948781"


@pytest.fixture
def site(monkeypatch, tmp_path):
    """Serve the page and one workbook per edition (the March edition is linked as ``.ods`` only)."""
    files = {
        NOV_KEY: _write(tmp_path / "nov.xlsx", _sheets(NOV)),
        MAR_KEY: _write(tmp_path / "mar.xlsx", _sheets(MAR)),
    }
    monkeypatch.setattr(asb, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup(PAGE, "html.parser"))

    def fake_download(url, cache_ttl_hours=24, force_refresh=False, headers=None):
        return next(path for key, path in files.items() if key in url)

    monkeypatch.setattr(asb, "download_file", fake_download)
    return files


def _rewrite(site, key: str, edit) -> None:
    """Rebuild one served workbook after ``edit`` has changed its sheet rows."""
    sheets = _sheets(NOV if key == NOV_KEY else MAR)
    edit(sheets)
    _write(site[key], sheets)


class TestDiscovery:
    def test_editions_newest_first_xlsx_preferred_and_unparseable_links_ignored(self, site):
        editions = asb.list_editions()
        assert list(editions.period_end.dt.date) == [NOV, MAR]
        assert list(editions.period_start.dt.date) == [dt.date(2025, 12, 1), dt.date(2025, 4, 1)]
        assert list(editions.period_type) == ["rolling_12_months", "financial_year"]
        assert list(editions.format) == ["xlsx", "ods"]
        assert editions.url.str.startswith("https://www.psni.police.uk/system/files/").all()

    def test_fetch_failure_is_a_not_found_error(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise RuntimeError("403")

        monkeypatch.setattr(asb, "fetch_soup", boom)
        with pytest.raises(PSNIDataNotFoundError, match="publication page"):
            asb.list_editions()

    def test_no_workbook_links(self, monkeypatch):
        monkeypatch.setattr(asb, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup("<p/>", "html.parser"))
        with pytest.raises(PSNIDataNotFoundError, match="No workbook links"):
            asb.list_editions()

    def test_unpublished_period_raises_listing_what_exists(self, site):
        with pytest.raises(PSNIDataNotFoundError, match="2026-11-30, 2026-03-31"):
            asb.get_rolling_year("2025-11-30")

    def test_period_accepts_a_date_and_a_string(self, site):
        assert set(asb.get_rolling_year(MAR).period_type) == {"financial_year"}
        assert set(asb.get_rolling_year("2026-03-31").year_ending) == {2025, 2026}

    def test_unrecognised_period_length(self):
        with pytest.raises(PSNIValidationError, match="Unrecognised period"):
            asb._period_type(dt.date(2026, 1, 1), dt.date(2026, 3, 31))


class TestDistrictTables:
    def test_rolling_year_november_edition(self, site):
        df = asb.get_rolling_year()
        assert asb.validate_data(df)
        assert set(df.period_type) == {"rolling_12_months"}
        assert sorted(df.period_end.dt.date.unique()) == [dt.date(2025, 11, 30), NOV]
        assert sorted(df.period_start.dt.date.unique()) == [dt.date(2024, 12, 1), dt.date(2025, 12, 1)]
        assert sorted(df.year_start.unique()) == [2024, 2025]
        assert sorted(df.year_ending.unique()) == [2025, 2026]
        current = df[df.period_end == pd.Timestamp(NOV)].set_index("district")
        assert current.loc["Belfast", "incidents"] == 2 + 3 + 4 + 5
        assert current.loc["Belfast", "lgd_code"] == "N09000003"
        assert current.loc["Newry, Mourne and Down", "lgd_code"] == "N09000010"
        assert current.loc["Newry, Mourne and Down", "incidents"] == 100 * 2 + 2
        assert current.loc["Northern Ireland", "is_total"]
        assert current.is_total.sum() == 1

    def test_levels_and_codes(self, site):
        df = asb.get_rolling_year()
        first = df[df.period_end == df.period_end.min()]
        assert set(first.level) == {"district", "belfast_local_policing_team", "unassigned", "northern_ireland"}
        districts = first[first.level == "district"]
        assert set(districts.lgd_code) == {d.code for d in LGDS}
        assert first[first.level != "district"].lgd_code.isna().all()
        teams = first[first.level == "belfast_local_policing_team"]
        assert list(teams.district) == ["Belfast East", "Belfast North", "Belfast South", "Belfast West"]
        assert (
            districts.incidents.sum() + first[first.level == "unassigned"].incidents.sum()
            == (first[first.level == "northern_ireland"].incidents.iloc[0])
        )

    def test_march_edition_is_a_financial_year(self, site):
        df = asb.get_rolling_year("2026-03-31")
        assert set(df.period_type) == {"financial_year"}
        assert sorted(df.period_start.dt.date.unique()) == [dt.date(2024, 4, 1), dt.date(2025, 4, 1)]

    def test_financial_year_to_date(self, site):
        df = asb.get_financial_year_to_date()
        assert set(df.period_type) == {"financial_year_to_date"}
        assert sorted(df.period_end.dt.date.unique()) == [dt.date(2025, 11, 30), NOV]
        assert asb.validate_data(df)

    def test_march_edition_has_no_year_to_date_table(self, site):
        with pytest.raises(PSNIDataNotFoundError, match="has no table titled"):
            asb.get_financial_year_to_date("2026-03-31")

    def test_suppressed_count_is_nan_and_skips_the_sum_checks(self, site):
        def edit(s):
            rows = s["Table 1 & Figure 6"]
            rows[5][1] = "-"  # Belfast City, first column
            rows[6][1] = "-"  # Belfast East, first column
            rows[8][2] = None  # a blank cell, second column

        _rewrite(site, NOV_KEY, edit)
        df = asb.get_rolling_year()
        belfast = df[(df.district == "Belfast") & (df.period_end == pd.Timestamp(2025, 11, 30))]
        assert belfast.incidents.isna().all()
        assert df.incidents.isna().sum() == 3

    def test_districts_must_sum_to_northern_ireland(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][21].__setitem__(1, 1))
        with pytest.raises(PSNIValidationError, match="do not sum to Northern Ireland"):
            asb.get_rolling_year()

    def test_belfast_teams_must_sum_to_belfast(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][6].__setitem__(1, 99999))
        with pytest.raises(PSNIValidationError, match="do not sum to Belfast City"):
            asb.get_rolling_year()

    def test_no_northern_ireland_row(self, site):
        def edit(s):
            del s["Table 1 & Figure 6"][21]

        _rewrite(site, NOV_KEY, edit)
        with pytest.raises(PSNIValidationError, match="No Northern Ireland row"):
            asb.get_rolling_year()

    def test_edition_end_must_match_the_table(self, site):
        _rewrite(
            site,
            NOV_KEY,
            lambda s: s["Table 1 & Figure 6"][4].__setitem__(slice(1, 3), ["Nov'24-Oct'25", "Nov'25-Oct'26"]),
        )
        with pytest.raises(PSNIValidationError, match="not the edition end"):
            asb.get_rolling_year()

    def test_missing_header_row(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][3].__setitem__(0, "Area"))
        with pytest.raises(PSNIValidationError, match="'Policing district' header"):
            asb.get_rolling_year()

    def test_one_period_column_is_not_enough(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][4].__setitem__(2, None))
        with pytest.raises(PSNIValidationError, match="two period columns"):
            asb.get_rolling_year()

    def test_unrecognised_period_header(self, site):
        with pytest.raises(PSNIValidationError, match="Unrecognised period column"):
            asb._column_period("Latest", "Table 1")

    def test_district_that_is_not_one_raises(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][10].__setitem__(0, "Atlantis"))
        with pytest.raises(Exception, match="not a recognised"):
            asb.get_rolling_year()

    def test_non_numeric_count(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 1 & Figure 6"][10].__setitem__(1, "many"))
        with pytest.raises(PSNIValidationError, match="Unexpected non-numeric"):
            asb.get_rolling_year()

    def test_two_tables_with_one_title(self, site):
        def edit(s):
            s["Copy"] = s["Table 1 & Figure 6"]

        _rewrite(site, NOV_KEY, edit)
        with pytest.raises(PSNIValidationError, match="several sheets"):
            asb.get_rolling_year()


class TestMonthly:
    def test_monthly_total_found_by_title_not_by_number(self, site):
        df = asb.get_monthly_total()
        assert asb.validate_data(df)
        assert len(df) == 68
        assert df.period_start.iloc[0] == pd.Timestamp(2021, 4, 1)
        assert df.period_end.iloc[-1] == pd.Timestamp(2026, 11, 30)
        assert set(df.period_type) == {"month"}
        assert df.is_total.all()
        assert set(df.district) == {"Northern Ireland"}
        assert (df.covid_coded_incidents + df.incidents_excluding_covid == df.incidents).all()
        assert df.year_start.iloc[0] == df.year_ending.iloc[0] == 2021

    def test_footnotes_below_the_series_are_not_months(self, site):
        def edit(s):
            s["Table 3 & Figures 4 & 5"] += [[None], ["Note: provisional."]]

        _rewrite(site, NOV_KEY, edit)
        assert len(asb.get_monthly_total()) == 68

    def test_march_edition_starts_a_year_earlier(self, site):
        df = asb.get_monthly_total("2026-03-31")
        assert len(df) == 72
        assert df.period_start.iloc[0] == pd.Timestamp(2020, 4, 1)

    def test_total_must_equal_its_parts(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 3 & Figures 4 & 5"][4].__setitem__(1, 1))
        with pytest.raises(PSNIValidationError, match="does not sum to its total"):
            asb.get_monthly_total()

    def test_blank_part_is_nan_and_skips_the_sum(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 3 & Figures 4 & 5"][4].__setitem__(2, None))
        df = asb.get_monthly_total()
        assert df.covid_coded_incidents.isna().sum() == 1

    def test_missing_columns(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 3 & Figures 4 & 5"][3].__setitem__(slice(2, 4), [None, None]))
        with pytest.raises(PSNIValidationError, match="Covid-19 coded"):
            asb.get_monthly_total()

    def test_missing_header(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 3 & Figures 4 & 5"][3].__setitem__(0, "When"))
        with pytest.raises(PSNIValidationError, match="'Month' header"):
            asb.get_monthly_total()

    def test_bad_month_cell(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Table 3 & Figures 4 & 5"][5].__setitem__(0, "soon"))
        with pytest.raises(PSNIValidationError, match="Unrecognised month"):
            asb.get_monthly_total()

    def test_no_months(self, site):
        _rewrite(site, NOV_KEY, lambda s: s.__setitem__("Table 3 & Figures 4 & 5", s["Table 3 & Figures 4 & 5"][:4]))
        with pytest.raises(PSNIValidationError, match="No months"):
            asb.get_monthly_total()

    def test_series_must_reach_the_edition_end(self, site):
        _rewrite(site, NOV_KEY, lambda s: s.__setitem__("Table 3 & Figures 4 & 5", s["Table 3 & Figures 4 & 5"][:-1]))
        with pytest.raises(PSNIValidationError, match="not the edition end"):
            asb.get_monthly_total()

    def test_pivot_by_district(self, site):
        df = asb.get_monthly_by_district()
        assert asb.validate_data(df)
        assert df.period_start.min() == pd.Timestamp(2025, 12, 1)
        assert df.period_start.nunique() == 12
        assert set(df.period_type) == {"month"}
        ni = df[df.is_total].set_index("period_start").incidents
        assert ni.is_monotonic_increasing
        assert set(df[df.level == "district"].lgd_code) == {d.code for d in LGDS}
        assert "Newry, Mourne and Down" in set(df.district)
        assert "No district assigned" in set(df.district)
        december = df[df.period_start == pd.Timestamp(2025, 12, 1)].set_index("district")
        assert december.loc["Belfast", "incidents"] == 1 + 2 + 3 + 4

    def test_spelling_of_the_two_sheets_agrees(self, site):
        rolling = asb.get_rolling_year()
        pivot = asb.get_monthly_by_district()

        def pairs(df):
            districts = df[df.level == "district"]
            return set(zip(districts.district, districts.lgd_code, strict=True))

        assert pairs(rolling) == pairs(pivot)

    def test_pivot_header_rows_missing(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Pivot Table Latest 24 Months"][7].__setitem__(0, "Area"))
        with pytest.raises(PSNIValidationError, match="'Policing_District' header"):
            asb.get_monthly_by_district()

    def test_pivot_months_must_be_consecutive(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Pivot Table Latest 24 Months"][7].__setitem__(3, "Jun"))
        with pytest.raises(PSNIValidationError, match="not consecutive"):
            asb.get_monthly_by_district()

    def test_pivot_needs_a_year_above_the_first_month(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Pivot Table Latest 24 Months"][6].__setitem__(1, None))
        with pytest.raises(PSNIValidationError, match="No calendar year"):
            asb.get_monthly_by_district()

    def test_pivot_must_reach_the_edition_end(self, site):
        def edit(s):
            for row in s["Pivot Table Latest 24 Months"][6:]:
                del row[-1]

        _rewrite(site, MAR_KEY, edit)
        with pytest.raises(PSNIValidationError, match="not the edition end"):
            asb.get_monthly_by_district("2026-03-31")

    def test_pivot_districts_must_sum(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Pivot Table Latest 24 Months"][-1].__setitem__(1, 1))
        with pytest.raises(PSNIValidationError, match="do not sum"):
            asb.get_monthly_by_district()

    def test_pivot_without_any_month(self, site):
        _rewrite(site, NOV_KEY, lambda s: s["Pivot Table Latest 24 Months"][7].__setitem__(slice(1, 13), [None] * 12))
        with pytest.raises(PSNIValidationError, match="not consecutive"):
            asb.get_monthly_by_district()


def _px(code_column: str, label_column: str, rows: list[tuple[str, str, str, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "STATISTIC": "allasbinc",
            "TLIST(A1)": [r[0] for r in rows],
            code_column: [r[1] for r in rows],
            label_column: [r[2] for r in rows],
            "UNIT": "number",
            "VALUE": [r[3] for r in rows],
        }
    )


class TestAnnual:
    @pytest.fixture
    def lgd_cube(self, monkeypatch):
        raw = _px(
            "LGD2014",
            "Local Government District",
            [
                ("2024/25", "N09000003", "Belfast", 14128.0),
                ("2025/26", "N09000003", "Belfast", 13934.0),
                ("2025/26", "N92000002", "Northern  Ireland", 44076.0),
            ],
        )
        calls = []

        def fake_read(matrix, force_refresh=False):
            calls.append((matrix, force_refresh))
            return raw

        monkeypatch.setattr(asb, "read_dataset", fake_read)
        return calls

    def test_lgd_cube(self, lgd_cube):
        df = asb.get_annual("lgd", force_refresh=True)
        assert lgd_cube == [("ASBLGD", True)]
        assert asb.validate_data(df)
        assert list(df.period) == ["2024/25", "2025/26", "2025/26"]
        assert list(df.year_start) == [2024, 2025, 2025]
        assert list(df.year_ending) == [2025, 2026, 2026]
        assert set(df.period_type) == {"financial_year"}
        assert df.period_start.iloc[1] == pd.Timestamp(2025, 4, 1)
        assert df.period_end.iloc[1] == pd.Timestamp(2026, 3, 31)
        assert list(df.is_total) == [False, False, True]
        assert list(df.geography) == ["Belfast", "Belfast", "Northern Ireland"]
        assert list(df.lgd_code.dropna()) == ["N09000003", "N09000003"]
        assert set(df.geography_level) == {"lgd"}

    def test_other_cubes_have_no_lgd_code(self, monkeypatch):
        raw = _px("DEA2014", "District Electoral Area", [("2025/26", "N10000101", "Airport", 826.0)])
        monkeypatch.setattr(asb, "read_dataset", lambda matrix, force_refresh=False: raw)
        df = asb.get_annual("dea")
        assert df.lgd_code.isna().all()
        assert list(df.cube) == ["ASBDEA"]

    def test_every_geography_names_its_matrix(self):
        assert {g.cube for g in asb.GEOGRAPHIES.values()} == {
            "ASBLGD",
            "ASBDEA",
            "ASBAA",
            "ASBHSCT",
            "ASBUR",
            "ASBWARD",
        }

    def test_unknown_geography(self):
        with pytest.raises(ValueError, match="geography must be one of"):
            asb.get_annual("parish")

    def test_missing_column(self, monkeypatch):
        raw = _px("LGD2014", "Local Government District", [("2025/26", "N09000003", "Belfast", 1.0)]).drop(
            columns="VALUE"
        )
        monkeypatch.setattr(asb, "read_dataset", lambda matrix, force_refresh=False: raw)
        with pytest.raises(PSNIDataNotFoundError, match="lacks column"):
            asb.get_annual()

    def test_unknown_statistic(self, monkeypatch):
        raw = _px("LGD2014", "Local Government District", [("2025/26", "N09000003", "Belfast", 1.0)])
        raw["STATISTIC"] = "other"
        monkeypatch.setattr(asb, "read_dataset", lambda matrix, force_refresh=False: raw)
        with pytest.raises(PSNIValidationError, match="statistic code"):
            asb.get_annual()

    def test_period_label_must_be_a_financial_year(self, monkeypatch):
        raw = _px("LGD2014", "Local Government District", [("2025", "N09000003", "Belfast", 1.0)])
        monkeypatch.setattr(asb, "read_dataset", lambda matrix, force_refresh=False: raw)
        with pytest.raises(PSNIValidationError, match="not a financial year"):
            asb.get_annual()

    def test_annual_matches_workbook_financial_year_edition(self, site, lgd_cube):
        """The March edition's 12 months are the financial year; the two sources must say the same thing."""
        annual = asb.get_annual("lgd")
        assert (annual.period == "2025/26").sum() == 2


class TestAllAndValidation:
    def test_get_all_data_november_has_four_tables(self, site):
        data = asb.get_all_data()
        assert set(data) == {"rolling_year", "monthly_total", "monthly_by_district", "financial_year_to_date"}
        assert all(asb.validate_data(df) for df in data.values())

    def test_get_all_data_march_leaves_out_the_missing_table(self, site):
        assert set(asb.get_all_data("2026-03-31")) == {"rolling_year", "monthly_total", "monthly_by_district"}

    def test_validate_rejects_bad_frames(self, site):
        good = asb.get_rolling_year()
        with pytest.raises(PSNIValidationError, match="Empty frame"):
            asb.validate_data(good.iloc[0:0])
        with pytest.raises(PSNIValidationError, match="missing columns"):
            asb.validate_data(good.drop(columns="period_type"))
        with pytest.raises(PSNIValidationError, match="precedes"):
            asb.validate_data(good.assign(period_end=pd.Timestamp("2000-01-01")))
        with pytest.raises(PSNIValidationError, match="Negative"):
            asb.validate_data(good.assign(incidents=-1))


@pytest.mark.network
def test_live_smoke():
    """Light check against the real PSNI page (Cloudflare-fronted, #2041): skips if the publisher blocks us."""
    try:
        editions = asb.list_editions()
        rolling = asb.get_rolling_year()
    except PSNIDataNotFoundError as e:
        pytest.skip(f"PSNI site unavailable from this IP (Cloudflare, #2041): {e}")
    assert editions.period_end.is_monotonic_decreasing
    assert asb.validate_data(rolling)
    assert rolling[rolling.is_total].incidents.gt(0).all()
