"""Tests for ``nisra.school_level_enrolments``.

The offline tests build one small workbook per edition in code, in the layout that edition is published in
(header rows at different heights, ``inst_ref_no`` and ``DENI ref`` headers, mainstream/specialist/total column
blocks, references and percentages stored as text in 2025/26, suppression markers), so they need no network.
A single light live smoke test is marked ``integration``.
"""

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner
from openpyxl import Workbook

from bolster.cli import cli
from bolster.data_sources.nisra import school_level_enrolments as sl

# Published enrolment series (a ministerial decision document, DP 729) for two schools, 2009/10 to 2023/24, then
# the two later editions.
BALNAMORE = [87, 104, 104, 110, 102, 103, 103, 103, 97, 90, 71, 52, 45, 29, 16, 11, None]
LEANEY = [314, 292, 303, 310, 313, 299, 287, 282, 297, 301, 302, 321, 306, 299, 287, 266, 261]
YEARS = list(range(2009, 2026))
PLACES_YEARS = list(range(2016, 2026))

NAMES = {
    3016447: lambda y: (
        "BALNAMORE PRIMARY SCHOOL     "
        if y < 2014
        else "Balnamore Primary School"
        if y < 2018
        else "Balnamore Primary School, Ballymoney"
    ),
    3013325: lambda y: "Leaney Primary School" if y < 2018 else "Leaney Primary School, Ballymoney",
    1010012: lambda y: "Belmont Primary School" if y < 2018 else "Belmont Primary School, Belfast",
    1010063: lambda y: "Currie Primary School",
    1230001: lambda y: "Belfast Prep Department",
    # Two different schools carry the same name in different years.
    1010100: lambda y: "Mill Primary School",
    2020200: lambda y: "Mill Primary School",
}


def _split(total, nursery=0):
    """Reception and years 1-7 that, with ``nursery``, add up to ``total``."""
    rest = total - nursery
    base = rest // 7
    return [0, rest - 6 * base, *([base] * 6)]  # reception, year 1 .. year 7


def _schools(year):
    """The schools present in an edition: (ref, total, nursery_ft, nursery_pt, spim_extra, type, mgmt, lgd, rural)."""
    out = [
        (3016447, BALNAMORE[year - 2009], 0, 0, 0, "Primary", "Controlled", "Causeway Coast and Glens", "Rural"),
        (3013325, LEANEY[year - 2009], 0, 0, 0, "Primary", "RC Maintained", "Causeway Coast and Glens", "Rural"),
        (1010012, 230, 6, 4, 0, "Primary", "GMI", "Belfast", "Urban"),
        (1010063, 190, 0, 0, 0, "Primary", "Controlled", "Belfast", "Urban"),
        (1230001, 40, 0, 0, 0, "Prep dept", "Voluntary", "Belfast", "Urban"),
    ]
    if year < 2013:
        out.append((1010100, 120, 0, 0, 0, "Primary", "Controlled", "Mid Ulster", "Rural"))
    else:
        out.append((2020200, 125, 0, 0, 0, "Primary", "Controlled", "Mid Ulster", "Rural"))
    return [row for row in out if row[1] is not None]


def _kind(year):
    return {2014: "mid14", 2015: "mid", 2024: "blocks", 2025: "prefixed"}.get(
        year, "old" if year < 2014 else ("mid" if year < 2022 else "new")
    )


def _total_row(year, school):
    ref, total, ft, pt, _, *_ = school
    nursery = ft + pt
    return [ref, NAMES[ref](year), nursery, *_split(total, nursery), total]


def _reference_sheet(ws, year, schools):
    kind = _kind(year)
    ws.append(["Reference data"])
    ws.append([])
    if kind == "old":
        ws.append(
            [
                "inst_ref_no",
                "Institution_Name",
                "Address_Line_1",
                "Town_Name",
                "Postcode",
                "Type",
                "Board",
                "Management",
                "District Council",
                "Irish medium school",
                "Urban/Rural marker",
            ]
        )
        for ref, _t, _f, _p, _s, typ, mgmt, _lgd, rural in schools:
            ws.append(
                [
                    ref,
                    NAMES[ref](year),
                    "1 Road",
                    "Town  ",
                    "BT42AG  ",
                    typ,
                    "Northern",
                    mgmt,
                    "BALLYMONEY",
                    "N",
                    rural.upper(),
                ]
            )
        return
    if kind == "mid14":
        header = [
            "De ref",
            "school name",
            "address 1",
            "town",
            "postcode",
            "ELB",
            "school type",
            "management type",
            "council",
            "council '14",
            "rural     ",
        ]
    elif kind in ("mid", "blocks"):
        header = [
            "De ref",
            "school name",
            "address 1",
            "town",
            "postcode",
            "school type",
            "management type",
            "council",
            "rural     ",
        ]
    else:
        header = [
            "De ref",
            "school name",
            "address 1",
            "town",
            "postcode",
            "school type",
            "management type",
            "district council (2014)",
            "ward (2014)",
            "urban/ rural     ",
        ]
    if kind == "blocks":
        header = [*header[:2], "Building number", *header[2:]]
    if kind == "prefixed":
        header = [
            "DENI ref",
            "School name",
            "Address Line",
            "Town",
            "Postcode",
            "School Type",
            "Management Type",
            "District Council (2014)",
            "Ward (2014)",
            "Urban/ Rural",
        ]
    ws.append(header)
    for ref, _t, _f, _p, _s, typ, mgmt, lgd, rural in schools:
        shown_ref = str(ref) if kind == "prefixed" else ref
        lgd_text = lgd.upper() if kind == "mid" else lgd
        row = {
            "mid14": [
                shown_ref,
                NAMES[ref](year),
                "1 Road",
                "Town",
                "BT42AG",
                "ELB",
                typ,
                mgmt,
                "BALLYMONEY",
                lgd,
                rural.upper(),
            ],
            "mid": [shown_ref, NAMES[ref](year), "1 Road", "Town", "BT42AG", typ, mgmt, lgd_text, rural.upper()],
            "blocks": [
                shown_ref,
                NAMES[ref](year),
                5,
                "1 Road",
                "Town",
                "BT42AG",
                typ.upper(),
                mgmt,
                lgd_text,
                rural.upper(),
            ],
            "new": [shown_ref, NAMES[ref](year), "1 Road", "Town", "BT42AG", typ, mgmt, lgd, "Ward", rural],
            "prefixed": [
                shown_ref,
                NAMES[ref](year),
                "1 Road",
                "Town",
                "BT42AG",
                typ,
                mgmt.replace("GMI", "Gmi"),
                lgd.upper().replace("AND", "And"),
                "Ward",
                rural,
            ],
        }[kind]
        ws.append(row)


def _enrolments_sheet(ws, year, schools):
    kind = _kind(year)
    if kind == "prefixed":
        for note in ("Notes:", "1. Includes pupils in nursery", "2. Includes specialist provision", "Revised", ""):
            ws.append([note])
        ws.append([])
        ws.append([])
    else:
        ws.append(["Data on pupils attending primary schools"])
        ws.append([])
        ws.append(["", "", "Year of enrolment"])
    groups = ["Year 1", "Year 2", "Year 3", "Year 4", "Year 5", "Year 6", "Year 7"]
    if kind in ("old", "mid14"):
        ws.append(
            [
                "DE ref",
                "school name",
                "nursery pupils",
                "reception pupils",
                *[g.lower() for g in groups],
                "total enrolment",
            ]
        )
    elif kind == "mid":
        if year == 2015:
            ws.append(
                [
                    "DE ref",
                    "school name",
                    "Nursery full-time",
                    "Nursery part-time",
                    "nursery pupils",
                    "reception pupils",
                    *[g.lower() for g in groups],
                    "total enrolment",
                ]
            )
        else:
            ws.append(
                [
                    "DE ref",
                    "school name",
                    "nursery pupils",
                    "reception pupils",
                    *[g.lower() for g in groups],
                    "total enrolment",
                ]
            )
    elif kind == "new":
        ws.append(
            [
                "DE ref",
                "school name",
                "nursery full-time",
                "nursery part-time",
                "reception pupils",
                *[g.lower() for g in groups],
                "total enrolment",
            ]
        )
    elif kind == "blocks":
        main = ["Nursery FT", "Nursery PT", "Reception", *groups, "Total"]
        spim = ["Pre-school age", *groups, "Total"]
        total = ["Nursery FT", "Nursery PT", "Pre-school age SPiM", "Reception", *groups, "Total"]
        ws.append(
            ["", "", "Mainstream class", *[""] * 10, "Special Provision in Mainstream", *[""] * 8, "Total Enrolment"]
        )
        ws.append(["DENI ref", "School Name", *main, *spim, *total])
    else:
        pre = ["Mainstream class: ", "Specialist Provision in Mainstream: ", "Total: "]
        main = [
            f"{pre[0]}Nursery FT",
            f"{pre[0]}Nursery PT",
            f"{pre[0]}Reception",
            *[f"{pre[0]}{g}" for g in groups],
            "Mainstream: Total",
        ]
        spim = [f"{pre[1]}Pre-school age", *[f"{pre[1]}{g}" for g in groups], f"{pre[1]}Total"]
        total = [
            f"{pre[2]}Nursery FT",
            f"{pre[2]}Nursery PT",
            f"{pre[2]}Pre-school age",
            f"{pre[2]}Reception",
            *[f"{pre[2]}{g}" for g in groups],
            "Total enrolment",
        ]
        ws.append(["DENI ref", "School name", *main, *spim, *total])
    for school in schools:
        ref, total, ft, pt, extra, *_ = school
        reception, *years = _split(total, ft + pt)
        shown_ref = str(ref) if kind == "prefixed" else ref
        if kind in ("old", "mid14"):
            row = [shown_ref, NAMES[ref](year), ft + pt, reception, *years, total]
        elif kind == "mid" and year == 2015:
            row = [shown_ref, NAMES[ref](year), ft, pt, ft + pt, reception, *years, total]
        elif kind == "mid":
            row = [shown_ref, NAMES[ref](year), ft + pt, reception, *years, total]
        elif kind == "new":
            row = [shown_ref, NAMES[ref](year), ft, pt, reception, *years, total]
        else:
            # A specialist-provision pupil (pre-school age) is in the total block only.
            spim_pupils = 2 if ref == 1010012 else 0
            mainstream = total - spim_pupils
            reception, *years = _split(total, ft + pt + spim_pupils)
            main_row = [ft, pt, reception, *years, mainstream]
            spim_row = [spim_pupils, *[0] * 7, spim_pupils]
            total_row = [ft, pt, spim_pupils, reception, *years, total]
            row = [shown_ref, NAMES[ref](year), *main_row, *spim_row, *total_row]
        ws.append(row)
    ws.append([])
    ws.append(["Source: NI school census"])


def _fsm_sheet(ws, year, schools):
    kind = _kind(year)
    if kind == "prefixed":
        for note in ("Notes", "1. FSM", "2. Includes", "", "x", ""):
            ws.append([note])
        header = ["DENI ref", "School name", "Total enrolment", "fsme", "% fsme"]
    elif year >= 2023:
        ws.append(["Data on pupils attending primary schools: FSM"])
        ws.append([])
        header = ["DE ref", "School name", "total enrolment", "fsme", "% fsme"]
    else:
        ws.append(["Data on pupils"])
        ws.append([])
        ws.append(["", "", "", "", "% pupils entitled to"])
        header = ["DE ref", "Schoolname", "total enrolment", "fsme", "free school meals"]
    ws.append(header)
    for ref, total, *_ in schools:
        shown_ref = str(ref) if kind == "prefixed" else ref
        if ref == 1010063:
            fsme, share = "*", "*"
        elif ref == 3013325:
            fsme, share = 25.999999999999993, 26 / total
            share = "8.4%" if kind == "prefixed" else share
        else:
            fsme, share = 12, "5.4%" if kind == "prefixed" else 12 / total
        ws.append([shown_ref, NAMES[ref](year), total, fsme, share])
    ws.append([])
    ws.append(["Source: NI school census"])


def _sen_sheet(ws, year, schools):
    kind = _kind(year)
    new_code = year >= 2021
    stages = "Stage 1 - 2" if new_code else "Stage 1 - 4"
    total_stages = "(Stage 1 - 3 on code of practice)" if new_code else "(Stage 1 - 5 on code of practice)"
    if kind == "prefixed":
        ws.append(["1. Includes pupils in nursery. Figures include pupils at new stages 1 - 3 on the Code of Practice"])
        ws.append(["Revised - Data was revised"])
        ws.append([])
        ws.append(
            [
                "DENIref",
                "SchoolName",
                "Pupils with statement of Special Educational Needs (at Stage 3)",
                f"Pupils at {stages} Special Educational Needs Code of Practice",
                f"Total pupils with Special Educational needs {total_stages}",
            ]
        )
    else:
        for _ in range(3 if year == 2015 else 0):
            ws.append([])
        ws.append(["Data on Pupils attending primary schools: SEN data"])
        ws.append(["", "", "", f"Pupils at {stages} of", "Total pupils with"])
        ws.append(["", "", "Pupils with statement of", "Special Educational Needs", "Special Educational needs"])
        ws.append(["DE ref", "Schoolname", "Special Educational Needs", "Code of Practice", total_stages])
    for ref, _total, *_ in schools:
        shown_ref = str(ref) if kind == "prefixed" else ref
        row = (
            [shown_ref, NAMES[ref](year), "*", "#", 12] if ref == 1010063 else [shown_ref, NAMES[ref](year), 7, 20, 27]
        )
        ws.append(row)


def _unfilled_sheet(ws, year, schools):
    ws.append(["Approved enrolments and unfilled places"])
    if year == 2015:
        ws.append([])
        ws.append(["", "", "", "Reception - year 7", "", "Nursery units"])
        ws.append(
            [
                "DE ref",
                "school name",
                "Approved admissions",
                "Approved enrolments",
                "Unfilled places",
                "Approved enrolments",
                "Unfilled places",
            ]
        )
        for ref, _total, *_ in schools:
            ws.append(
                [ref, NAMES[ref](year), 16, 111, 12, "-", "-"] if ref == 1010063 else [ref, "x", 46, 319, 42, 40, 4]
            )
    elif year == 2014:
        ws.append([])
        ws.append([])
        ws.append(["DE ref", "school name", "Unfilled Places (Reception to Year 7)", "Unfilled nursery places"])
        for ref, *_ in schools:
            ws.append([ref, "x", 12, "-"])
    else:
        ws.append([])
        ws.append([])
        ws.append(
            [
                "DE ref",
                "school name",
                "Approved nursery enrolment Number",
                "Unfilled nursery places",
                "Approved Enrolment Number (Reception to Year 7)",
                "Unfilled Places (Reception to Year 7)",
            ]
        )
        for ref, *_ in schools:
            ws.append([ref, "x", 0, 0, 111, "*"] if ref == 1010063 else [ref, "x", "-", "-", "n.a.", 4])


def _workbook(path, year):
    schools = _schools(year)
    wb = Workbook()
    wb.remove(wb.active)
    prefixed = _kind(year) == "prefixed"
    if prefixed:
        for name in ("Cover sheet", "Metadata", "Contents"):
            wb.create_sheet(name).append([name])
    names = {
        "ref": "Reference Data" if prefixed else "reference data",
        "enrol": "Enrolments" if year >= 2020 else "enrolments",
        "fsm": "FSM" if prefixed else ("Free School Meals" if year >= 2020 else "free school meals"),
        "sen": "SEN",
    }
    wb.create_sheet("meta data").append(["Metadata"]) if not prefixed else None
    _reference_sheet(wb.create_sheet(names["ref"]), year, schools)
    _enrolments_sheet(wb.create_sheet(names["enrol"]), year, schools)
    wb.create_sheet("Sex" if prefixed else "gender").append(["N/A"])
    _fsm_sheet(wb.create_sheet(names["fsm"]), year, schools)
    _sen_sheet(wb.create_sheet(names["sen"]), year, schools)
    if 2010 <= year <= 2015:
        _unfilled_sheet(wb.create_sheet("unfilled places"), year, schools)
    wb.save(path)


def _places_workbook(path, year):
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet("School level data")
    ws.append([f"Available places - primary schools, {year}/{str(year + 1)[2:]}"])
    ws.append([])
    if year >= 2023:
        ws.append(
            [
                "DENI Ref",
                "School Name",
                "Approved enrolments",
                "Actual enrolments",
                "Supernumerary pupils",
                "Available places",
            ]
        )
    else:
        ws.append(["", "", "Approved enrolments", "Actual enrolments", "Supernumerary pupils", "Available places"])
    for ref, total, ft, pt, _, typ, *_ in _schools(year):
        if typ == "Prep dept":
            continue  # approved enrolment is not set for preparatory departments, which the workbook leaves out
        ref_cell = str(ref) if year == 2025 else ref
        actual = total - ft - pt
        if ref == 1010063:
            ws.append([ref_cell, NAMES[ref](year), 111, actual, "*", "!"])
        else:
            ws.append([ref_cell, NAMES[ref](year), 250, actual, 5, max(0, 250 - actual + 5)])
    ws.append([])
    ws.append(["2. Approved Enrolment - the number set annually by the Department"])
    wb.create_sheet("Overall").append(["Overall"])
    wb.save(path)


def _page(links):
    body = "".join(f'<a href="{href}">{text}</a>' for href, text in links)
    return f"<html><body>{body}</body></html>"


def _slug(year):
    if year == 2025:
        return "school-enrolment-school-level-data-20252026"
    if year == 2020:
        return "school-enrolment-school-level-date-202021"
    kind = "school-enrolments-school-level-data" if year < 2017 else "school-enrolment-school-level-data"
    return f"{kind}-{year}{str(year + 1)[2:]}"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """Fake hub, edition pages and workbook files: url -> html, url -> path."""
    root = tmp_path_factory.mktemp("school_level")
    pages = {}
    files = {}
    hub_links = [(f"/publications/{_slug(y)}", f"School enrolments {y}/{y + 1}") for y in YEARS]
    hub_links += [("/publications/school-enrolments-school-level-data-200915", "not consecutive"), ("/about", "About")]
    pages[sl.HUB_URL] = _page(hub_links)
    for y in YEARS:
        path = root / f"primary_{y}.xlsx"
        _workbook(path, y)
        primary_url = f"https://www.education-ni.gov.uk/sites/default/files/Primary%20schools%20{y}.xlsx"
        files[primary_url] = path
        links = [
            (primary_url, f"School level - primary schools data {y}/{y + 1} Microsoft Excel (300 KB)"),
            ("/sites/default/files/Post%20primary%20data.XLSX", "School level - post primary schools data"),
            ("/sites/default/files/special.xlsx", "School level - special schools data"),
            ("/sites/default/files/nursery.XLS", "School level - nursery schools data"),
            ("/sites/default/files/Primary-guide.pdf", "Primary guidance"),
        ]
        if y in PLACES_YEARS:
            places = root / f"places_{y}.xlsx"
            _places_workbook(places, y)
            places_url = (
                f"https://www.education-ni.gov.uk/sites/default/files/Available%20places%20-%20Primary%20{y}.xlsx"
            )
            files[places_url] = places
            links += [
                (places_url, f"Available places - primary {y}/{y + 1}"),
                ("/sites/default/files/available%20places%20post-primary.xlsx", "Available places - post-primary"),
            ]
        pages[f"https://www.education-ni.gov.uk/publications/{_slug(y)}"] = _page(links)
    return pages, files


@pytest.fixture
def offline(monkeypatch, site):
    pages, files = site
    calls = []

    def fake_soup(url, force_refresh=False):
        calls.append(("page", url, force_refresh))
        if url not in pages:
            raise OSError("no such page")
        return BeautifulSoup(pages[url], "html.parser")

    def fake_download(url, cache_ttl_hours=0, force_refresh=False):
        calls.append(("file", url, force_refresh))
        return files[url]

    monkeypatch.setattr(sl, "fetch_soup", fake_soup)
    monkeypatch.setattr(sl, "download_file", fake_download)
    return calls


class TestEditions:
    def test_editions_oldest_first_with_both_slug_styles(self, offline):
        editions = sl.list_editions()
        assert [e["academic_year"] for e in editions][:2] == ["2009/10", "2010/11"]
        assert editions[-1] == {
            "academic_year": "2025/26",
            "year_start": 2025,
            "year_ending": 2026,
            "url": "https://www.education-ni.gov.uk/publications/school-enrolment-school-level-data-20252026",
        }
        assert len(editions) == len(YEARS)  # the non-consecutive slug and the About link are skipped
        assert any("school-level-date-202021" in e["url"] for e in editions)

    def test_hub_without_editions_or_unreachable_raises(self, monkeypatch):
        monkeypatch.setattr(
            sl, "fetch_soup", lambda url, force_refresh=False: BeautifulSoup("<a href='/x'>x</a>", "html.parser")
        )
        with pytest.raises(sl.SchoolLevelNotFoundError, match="No school-level edition"):
            sl.list_editions()

        def boom(url, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(sl, "fetch_soup", boom)
        with pytest.raises(sl.SchoolLevelNotFoundError, match="Could not fetch"):
            sl.list_editions()

    def test_workbook_urls_are_found_by_link_text_not_built(self, offline):
        assert sl.get_workbook_url("2023/24").endswith("Primary%20schools%202023.xlsx")
        assert sl.get_workbook_url(2023, "available_places").endswith("Primary%202023.xlsx")

    def test_unpublished_year_lists_published_years(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="2008/09.*published: 2009/10, 2010/11"):
            sl.get_workbook_url(2008)

    def test_missing_available_places_lists_years_that_have_one(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="published for: 2016/17, 2017/18"):
            sl.get_workbook_url(2013, "available_places")

    def test_unknown_kind(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="Unknown workbook kind"):
            sl.get_workbook_url(2023, "nursery")

    def test_several_or_no_workbooks_on_a_page(self, monkeypatch, offline):
        edition = "https://www.education-ni.gov.uk/publications/school-enrolments-school-level-data-200910"
        original = sl.fetch_soup
        twice = _page([("/a/Primary%20one.xlsx", "Primary schools"), ("/a/Primary%20two.xlsx", "Primary schools data")])
        monkeypatch.setattr(
            sl,
            "fetch_soup",
            lambda url, force_refresh=False: (
                BeautifulSoup(twice, "html.parser") if url == edition else original(url, force_refresh)
            ),
        )
        with pytest.raises(sl.SchoolLevelNotFoundError, match="several primary school_level workbooks"):
            sl.get_workbook_url(2009)
        none = _page([("/a/post-primary.xlsx", "Post-primary")])
        monkeypatch.setattr(
            sl,
            "fetch_soup",
            lambda url, force_refresh=False: (
                BeautifulSoup(none, "html.parser") if url == edition else original(url, force_refresh)
            ),
        )
        with pytest.raises(sl.SchoolLevelNotFoundError, match="No primary school-level workbook"):
            sl.get_workbook_url(2009)

    def test_edition_page_unreachable(self, monkeypatch, offline):
        original = sl.fetch_soup

        def flaky(url, force_refresh=False):
            if "200910" in url and url != sl.HUB_URL:
                raise OSError("down")
            return original(url, force_refresh)

        monkeypatch.setattr(sl, "fetch_soup", flaky)
        with pytest.raises(sl.SchoolLevelNotFoundError, match="Could not fetch"):
            sl.get_workbook_url(2009)

    @pytest.mark.parametrize(
        ("year", "start"), [(2023, 2023), ("2023", 2023), ("2023/24", 2023), ("2023-24", 2023), (" 2009/10 ", 2009)]
    )
    def test_year_forms(self, year, start):
        assert sl._year_start(year) == start

    def test_bad_year_form(self):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="not a school year"):
            sl._year_start("2023/25")

    def test_force_refresh_reaches_page_and_file(self, offline):
        sl.get_enrolments(2023, force_refresh=True)
        assert ("file", sl.get_workbook_url(2023), True) in offline
        assert any(c[0] == "page" and c[2] for c in offline)


class TestEnrolments:
    @pytest.mark.parametrize("year", YEARS)
    def test_every_layout_gives_the_same_shape_and_validates(self, offline, year):
        df = sl.get_enrolments(year)
        assert sl.validate_enrolments(df)
        assert df["school_ref"].dtype == "int64"
        assert df["school_ref"].is_unique
        assert set(df["academic_year"]) == {sl.financial_year_label(year)}
        assert (df["year_ending"] == year + 1).all()
        row = df.set_index("school_ref").loc[3013325]
        assert row["total_enrolment"] == LEANEY[year - 2009]
        assert str(df["total_enrolment"].dtype) == "Int64"

    def test_header_row_height_is_found_by_scanning(self, offline):
        old = sl._read_table(sl._sheet(sl._open(2009, "school_level", False)[1], {"enrolments"}, "e", "x"), "e").labels[
            :3
        ]
        late = sl._read_table(
            sl._sheet(sl._open(2025, "school_level", False)[1], {"enrolments"}, "e", "x"), "e"
        ).labels[:3]
        assert old[0] == "DE ref"
        assert late[0] == "DENI ref"

    def test_text_stored_refs_and_labels_with_prefixes(self, offline):
        df = sl.get_enrolments("2025/26")
        belmont = df.set_index("school_ref").loc[1010012]
        # The total block includes the specialist-provision pupil that the mainstream block does not.
        assert belmont["total_enrolment"] == 230
        assert belmont["pre_school_age_specialist_provision"] == 2
        assert belmont["nursery"] == 10
        assert df.set_index("school_ref").loc[3013325, "total_enrolment"] == 261

    def test_nursery_columns_by_layout(self, offline):
        old = sl.get_enrolments(2009).set_index("school_ref").loc[1010012]
        assert (
            old["nursery"] == 10
            and pd.isna(old["nursery_full_time"])
            and pd.isna(old["pre_school_age_specialist_provision"])
        )
        y2015 = sl.get_enrolments(2015).set_index("school_ref").loc[1010012]
        assert (y2015["nursery_full_time"], y2015["nursery_part_time"], y2015["nursery"]) == (6, 4, 10)
        y2022 = sl.get_enrolments(2022).set_index("school_ref").loc[1010012]
        assert (y2022["nursery_full_time"], y2022["nursery_part_time"], y2022["nursery"]) == (6, 4, 10)

    def test_reference_fields_are_normalised(self, offline):
        df = sl.get_enrolments(2022).set_index("school_ref")
        assert df.loc[3013325, "management_type"] == "Catholic Maintained"
        assert df.loc[1010012, "management_type"] == "GMI"
        assert df.loc[1230001, "school_type"] == "Preparatory department"
        assert df.loc[3016447, "school_type"] == "Primary"
        assert df.loc[3016447, "urban_rural"] == "Rural"
        assert df.loc[3016447, "lgd"] == "Causeway Coast and Glens"
        assert df.loc[3016447, "lgd_code"] == "N09000004"
        text = sl.get_enrolments(2025).set_index("school_ref")
        assert text.loc[1010012, "management_type"] == "GMI"
        assert text.loc[3013325, "lgd"] == "Causeway Coast and Glens"

    def test_no_lgd_before_2014_and_the_2014_column_is_used_in_2014(self, offline):
        old = sl.get_enrolments(2012)
        assert old["lgd"].isna().all() and old["lgd_code"].isna().all()
        assert old["urban_rural"].notna().all()
        y2014 = sl.get_enrolments(2014).set_index("school_ref")
        assert y2014.loc[1010012, "lgd"] == "Belfast"
        assert y2014.loc[3016447, "lgd_code"] == "N09000004"
        assert sl.get_enrolments(2015).set_index("school_ref").loc[1010012, "lgd"] == "Belfast"

    def test_names_are_per_edition_and_whitespace_is_collapsed(self, offline):
        assert sl.get_enrolments(2009).set_index("school_ref").loc[3016447, "school_name"] == "BALNAMORE PRIMARY SCHOOL"
        assert (
            sl.get_enrolments(2022).set_index("school_ref").loc[3016447, "school_name"]
            == "Balnamore Primary School, Ballymoney"
        )

    def test_reference_frame(self, offline):
        ref = sl.get_school_reference(2012)
        assert list(ref.columns)[:5] == ["school_ref", "school_name", "academic_year", "year_start", "year_ending"]
        assert ref.set_index("school_ref").loc[1010012, "postcode"] == "BT42AG"
        assert ref.set_index("school_ref").loc[1010012, "town"] == "Town"

    def test_missing_reference_row_leaves_nan(self, offline, monkeypatch):
        original = sl._reference

        def without_first(workbook, start):
            frame = original(workbook, start)
            return frame.iloc[1:]

        monkeypatch.setattr(sl, "_reference", without_first)
        df = sl.get_enrolments(2022)
        assert df["management_type"].isna().sum() == 1

    def test_unpublished_year(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="published: 2009/10"):
            sl.get_enrolments(2008)


class TestFreeSchoolMealsAndSen:
    @pytest.mark.parametrize("year", [2009, 2013, 2018, 2023, 2025])
    def test_free_school_meals_markers_are_nan_never_zero(self, offline, year):
        df = sl.get_free_school_meals(year).set_index("school_ref")
        assert pd.isna(df.loc[1010063, "fsme"]) and pd.isna(df.loc[1010063, "fsme_share"])
        assert df.loc[3013325, "fsme"] == 26  # stored as 25.999999999999993
        assert df.loc[1010012, "fsme"] == 12

    def test_text_percentages(self, offline):
        df = sl.get_free_school_meals(2025).set_index("school_ref")
        assert df.loc[1010012, "fsme_share"] == pytest.approx(0.054)
        assert df.loc[3013325, "fsme_share"] == pytest.approx(0.084)
        assert sl.get_free_school_meals(2012).set_index("school_ref").loc[1010012, "fsme_share"] == pytest.approx(
            12 / 230, abs=1e-6
        )

    @pytest.mark.parametrize("year", [2009, 2015, 2020, 2021, 2023, 2025])
    def test_sen_markers_and_labels(self, offline, year):
        df = sl.get_special_educational_needs(year).set_index("school_ref")
        assert pd.isna(df.loc[1010063, "pupils_with_statement"]) and pd.isna(df.loc[1010063, "pupils_at_stages"])
        assert df.loc[1010063, "pupils_with_sen"] == 12
        assert df.loc[1010012, "pupils_with_statement"] == 7
        stages = ("Stage 1-2", "Stage 1-3") if year >= 2021 else ("Stage 1-4", "Stage 1-5")
        assert (df.loc[1010012, "stages_label"], df.loc[1010012, "total_label"]) == stages

    def test_missing_sheet_and_columns(self, offline, monkeypatch):
        wb = sl._open(2009, "school_level", False)[1]
        with pytest.raises(sl.SchoolLevelNotFoundError, match="No nothing sheet in the x workbook"):
            sl._sheet(wb, {"nothing"}, "nothing", "x")
        with pytest.raises(sl.SchoolLevelValidationError, match="lacks columns"):
            sl._require({}, ("fsme",), "Free school meals", 2009)
        sen = pd.DataFrame([["DE ref", "name", "Pupils"], [1010012, "x", 3]])
        monkeypatch.setattr(sl, "_sheet", lambda *a, **k: sen)
        with pytest.raises(sl.SchoolLevelValidationError, match="SEN sheet"):
            sl._special_educational_needs(wb, 2009)
        with pytest.raises(sl.SchoolLevelValidationError, match="Free school meals sheet"):
            sl._free_school_meals(wb, 2009)
        with pytest.raises(sl.SchoolLevelValidationError, match="Enrolments sheet"):
            sl._enrolments(wb, 2009)


class TestPlaces:
    @pytest.mark.parametrize("year", [2010, 2011, 2013, 2014, 2015])
    def test_unfilled_places_layouts(self, offline, year):
        df = sl.get_unfilled_places(year).set_index("school_ref")
        assert list(df.columns)[-5:] == list(sl._UNFILLED_COLUMNS)
        row = df.loc[1010063]
        if year == 2014:
            assert pd.isna(row["approved_enrolment"]) and row["unfilled_places"] == 12
        elif year == 2015:
            assert (row["approved_admissions"], row["approved_enrolment"], row["unfilled_places"]) == (16, 111, 12)
            assert pd.isna(row["approved_nursery_enrolment"])  # "-" is not applicable
            other = df.loc[3013325]
            assert (other["approved_nursery_enrolment"], other["unfilled_nursery_places"]) == (40, 4)
        else:
            assert row["approved_enrolment"] == 111 and pd.isna(row["unfilled_places"])  # "*"
            assert pd.isna(df.loc[3013325, "approved_enrolment"])  # "n.a."

    def test_unfilled_places_only_in_their_years(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="2010/11.*2015/16 only, not 2020/21"):
            sl.get_unfilled_places(2020)

    @pytest.mark.parametrize("year", [2016, 2020, 2023, 2025])
    def test_available_places_with_and_without_reference_headers(self, offline, year):
        df = sl.get_available_places(year)
        assert sl.validate_available_places(df)
        assert "prep" not in " ".join(df["school_name"]).lower()  # no approved enrolment for prep departments
        row = df.set_index("school_ref").loc[1010063]
        assert row["approved_enrolment"] == 111
        assert row["actual_enrolment_reception_to_year_7"] == 190
        assert pd.isna(row["supernumerary_pupils"]) and pd.isna(row["available_places"])
        belmont = df.set_index("school_ref").loc[1010012]
        # Nursery pupils (10) are not in the actual enrolment, so it is not the school total (230).
        assert belmont["actual_enrolment_reception_to_year_7"] == 220

    def test_available_places_before_2016(self, offline):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="published for: 2016/17"):
            sl.get_available_places(2013)

    def test_validation_failures(self):
        good = pd.DataFrame(
            {
                "school_ref": [1, 2],
                "approved_enrolment": [100, 100],
                "actual_enrolment_reception_to_year_7": [90, 80],
                "available_places": [10, None],
            }
        )
        assert sl.validate_available_places(good)
        with pytest.raises(sl.SchoolLevelValidationError, match="No school rows"):
            sl.validate_available_places(good.iloc[:0])
        with pytest.raises(sl.SchoolLevelValidationError, match="more than once"):
            sl.validate_available_places(pd.concat([good, good]))
        with pytest.raises(sl.SchoolLevelValidationError, match="actual enrolment is missing"):
            sl.validate_available_places(good.assign(actual_enrolment_reception_to_year_7=[90, None]))
        with pytest.raises(sl.SchoolLevelValidationError, match="exceed approved"):
            sl.validate_available_places(good.assign(available_places=[500, None]))


class TestHistory:
    def test_balnamore_and_leaney_history_slice(self, offline):
        history = sl.get_enrolment_history([3016447, 3013325], years=["2009/10", "2010/11", "2011/12", "2012/13", 2022])
        pivot = history.pivot(index="school_ref", columns="year_start", values="value")
        assert pivot.loc[3016447].tolist() == [87, 104, 104, 110, 29]
        assert pivot.loc[3013325].tolist() == [314, 292, 303, 310, 299]
        assert set(history["measure"]) == {"total_enrolment"} and set(history["source"]) == {"enrolments"}

    def test_full_history_matches_published_series_and_latest_name_is_carried(self, offline):
        history = sl.get_enrolment_history([3016447, 3013325])
        series = {ref: g["value"].tolist() for ref, g in history.groupby("school_ref")}
        assert series[3016447] == [v for v in BALNAMORE if v is not None]  # absent from the newest edition
        assert series[3013325] == LEANEY
        names = history.groupby("school_ref")["school_name"].first()
        assert names[3016447] == "Balnamore Primary School, Ballymoney"  # one name for every year, the latest
        assert history["value"].dtype == "Int64"

    def test_same_name_different_schools_stay_apart(self, offline):
        history = sl.get_enrolment_history([1010100, 2020200], years=[2012, 2013])
        assert history.groupby("school_ref")["year_start"].apply(list).to_dict() == {1010100: [2012], 2020200: [2013]}
        assert history["school_name"].nunique() == 1

    def test_all_schools_and_a_single_year(self, offline):
        history = sl.get_enrolment_history(years=2012)
        assert len(history) == len(_schools(2012))

    def test_each_measure_carries_its_own_source_and_years(self, offline):
        history = sl.get_enrolment_history(
            [1010063],
            measures=[
                "approved_admissions",
                "approved_enrolment",
                "unfilled_places",
                "places_approved_enrolment",
                "places_actual_enrolment_reception_to_year_7",
                "available_places",
            ],
        )
        by = {m: g for m, g in history.groupby("measure")}  # noqa: C416 (dict() would read GroupBy.keys)
        assert by["approved_admissions"]["year_start"].tolist() == [2015]
        assert by["approved_admissions"]["value"].tolist() == [16]
        assert by["approved_enrolment"]["year_start"].tolist() == [2010, 2011, 2012, 2013, 2015]
        assert by["unfilled_places"]["year_start"].tolist() == [2010, 2011, 2012, 2013, 2014, 2015]
        assert by["places_approved_enrolment"]["year_start"].tolist() == PLACES_YEARS
        assert set(by["available_places"]["source"]) == {"available places"}
        assert by["available_places"]["value"].isna().all()  # "!" is not zero
        assert set(by["unfilled_places"]["source"]) == {"unfilled places"}

    def test_a_measure_not_published_for_a_requested_year_is_an_error(self, offline):
        with pytest.raises(
            sl.SchoolLevelNotFoundError, match="'available_places' is not published for 2013/14; published: 2016/17"
        ):
            sl.get_enrolment_history([3016447], years=[2013], measures=["available_places"])
        with pytest.raises(sl.SchoolLevelNotFoundError, match="'approved_enrolment' is not published for 2014/15"):
            sl.get_enrolment_history([3016447], years=[2014], measures=["approved_enrolment"])

    def test_unpublished_year_unknown_measure_and_bad_ref(self, offline):
        with pytest.raises(
            sl.SchoolLevelNotFoundError, match="No school-level edition for 2008/09; published: 2009/10"
        ):
            sl.get_enrolment_history(years=[2008])
        with pytest.raises(sl.SchoolLevelNotFoundError, match="Unknown measures"):
            sl.get_enrolment_history(measures=["pupils"])
        with pytest.raises(sl.SchoolLevelNotFoundError, match="seven-digit"):
            sl.get_enrolment_history(["12"])

    def test_no_measures_gives_an_empty_frame_with_the_schema(self, offline):
        empty = sl.get_enrolment_history(measures=[])
        assert empty.empty and list(empty.columns)[-3:] == ["measure", "value", "source"]

    def test_year_group_measures(self, offline):
        history = sl.get_enrolment_history([1010012], years=[2022], measures=["nursery", "year_1"])
        assert history.set_index("measure")["value"].to_dict() == {"nursery": 10, "year_1": 220 - 6 * (220 // 7)}

    def test_force_refresh_is_passed_down(self, offline):
        sl.get_enrolment_history([3016447], years=[2023], force_refresh=True)
        assert ("file", sl.get_workbook_url(2023), True) in offline


class TestTotals:
    def test_totals_are_sums_of_the_school_rows(self, offline):
        totals = sl.get_ni_totals([2009, "2025/26"])
        assert totals["is_total"].all()
        assert totals["year_start"].tolist() == [2009, 2025]
        first = sl.get_enrolments(2009)
        assert totals.loc[0, "total_enrolment"] == first["total_enrolment"].sum()
        assert totals.loc[0, "schools"] == len(first)
        assert totals.loc[0, "reception_to_year_7"] == totals.loc[0, "total_enrolment"] - first["nursery"].sum()

    def test_default_is_every_edition_and_unknown_year_errors(self, offline):
        assert len(sl.get_ni_totals()) == len(YEARS)
        with pytest.raises(sl.SchoolLevelNotFoundError, match="2030/31"):
            sl.get_ni_totals([2030])


class TestCells:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (3016447, 3016447),
            (3016447.0, 3016447),
            ("3016447", 3016447),
            (" 3016447 ", 3016447),
            ("DE ref", None),
            (None, None),
            (float("nan"), None),
            (True, None),
            (30164.5, None),
            ("123456", None),
            (4.2e9, None),
        ],
    )
    def test_ref_of(self, value, expected):
        assert sl._ref_of(value) == expected

    @pytest.mark.parametrize("marker", ["*", "#", "!", "N/A", "n.a.", "-", " * ", "", None])
    def test_markers_are_nan(self, marker):
        assert pd.isna(sl._figure(marker, "x"))

    def test_figures(self):
        assert sl._figure("12", "x") == 12
        assert sl._figure(12, "x") == 12
        with pytest.raises(sl.SchoolLevelValidationError, match="non-numeric"):
            sl._figure("twelve", "x")
        with pytest.raises(sl.SchoolLevelValidationError, match="Negative"):
            sl._figure(-1, "x")

    def test_counts_remove_float_noise_but_reject_fractions(self):
        assert sl._count(25.999999999999993, "x") == 26
        assert pd.isna(sl._count("*", "x"))
        with pytest.raises(sl.SchoolLevelValidationError, match="whole number"):
            sl._count(2.5, "x")

    def test_shares(self):
        assert sl._share("5.4%", "x") == 0.054
        assert sl._share(0.0541234567, "x") == 0.054123
        assert pd.isna(sl._share("*", "x"))
        with pytest.raises(sl.SchoolLevelValidationError, match="Unreadable percentage"):
            sl._share("five%", "x")


class TestTables:
    def test_no_school_rows(self):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="No school rows"):
            sl._read_table(pd.DataFrame([["DE ref", "name"], ["note", None]]), "t")

    def test_no_header_row(self):
        with pytest.raises(sl.SchoolLevelNotFoundError, match="No header row"):
            sl._read_table(pd.DataFrame([[1010012, "x"]]), "t")

    def test_duplicate_reference(self):
        with pytest.raises(sl.SchoolLevelValidationError, match="appears twice"):
            sl._read_table(pd.DataFrame([["DE ref", "n"], [1010012, "a"], [1010012, "b"]]), "t")

    def test_blank_rows_between_header_and_data_and_footnotes_are_skipped(self):
        table = sl._read_table(
            pd.DataFrame(
                [["Title", None], ["DE ref", "n"], [None, None], [1010012, "a"], ["Source: x", None], [1010063, "b"]]
            ),
            "t",
        )
        assert [ref for ref, _ in table.rows] == [1010012, 1010063]

    def test_validate_enrolments_failures(self, offline):
        good = sl.get_enrolments(2022)
        assert sl.validate_enrolments(good)
        with pytest.raises(sl.SchoolLevelValidationError, match="No school rows"):
            sl.validate_enrolments(good.iloc[:0])
        with pytest.raises(sl.SchoolLevelValidationError, match="more than once"):
            sl.validate_enrolments(pd.concat([good, good]))
        with pytest.raises(sl.SchoolLevelValidationError, match="missing or negative"):
            sl.validate_enrolments(good.assign(total_enrolment=pd.array([None] * len(good), dtype="Int64")))
        with pytest.raises(sl.SchoolLevelValidationError, match="do not add up"):
            sl.validate_enrolments(good.assign(year_3=good["year_3"] + 1))


class TestEdgeLayouts:
    def test_classify_ignores_other_sectors_and_repeated_links(self):
        found = sl._classify(
            [
                ("https://x/a/Primary.xlsx", "Primary school data"),
                ("https://x/a/Primary.xlsx", "Primary school data"),
                ("https://x/a/Post-primary.xlsx", "Post-primary"),
                ("https://x/a/nursery.xlsx", "Nursery schools"),
                ("https://x/a/Avail.xlsx", "Available places - Primary"),
            ]
        )
        assert found == {"school_level": ["https://x/a/Primary.xlsx"], "available_places": ["https://x/a/Avail.xlsx"]}

    def test_lgd_column_absent(self):
        assert sl._lgd_column(["DE ref", "name", "town"], 2020) is None
        assert sl._lgd_column(["DE ref", "name", "council"], 2012) is None
        assert sl._lgd_column(["DE ref", "name", "council"], 2016) == 2

    def test_reference_sheet_with_few_columns(self, monkeypatch):
        sheet = pd.DataFrame([["DE ref", "name", "school type"], [1010012, "A School", "Primary"]])
        monkeypatch.setattr(sl, "_sheet", lambda *a, **k: sheet)
        ref = sl._reference(None, 2016)
        assert ref.loc[0, "school_type"] == "Primary"
        assert pd.isna(ref.loc[0, "lgd"]) and pd.isna(ref.loc[0, "lgd_code"]) and pd.isna(ref.loc[0, "town"])

    def test_unfilled_sheet_with_an_unrecognised_column(self, monkeypatch):
        sheet = pd.DataFrame([["DE ref", "name", "Unfilled places", "Comments"], [1010012, "A School", 3, "closed"]])
        monkeypatch.setattr(sl, "_sheet", lambda *a, **k: sheet)
        frame = sl._unfilled_places(None, 2014)
        assert frame.loc[0, "unfilled_places"] == 3 and frame.loc[0, "approved_enrolment"] is pd.NA


class TestCli:
    def test_each_dataset(self, offline):
        runner = CliRunner()
        for args, expect in (
            (["--year", "2023/24"], "school_ref"),
            (["--dataset", "free-school-meals", "--year", "2023"], "fsme_share"),
            (["--dataset", "sen", "--year", "2023"], "stages_label"),
            (["--dataset", "unfilled-places", "--year", "2012"], "approved_nursery_enrolment"),
            (["--dataset", "available-places", "--year", "2023"], "supernumerary_pupils"),
            (["--dataset", "reference"], "urban_rural"),
            (["--dataset", "editions"], "2025/26"),
            (["--dataset", "totals", "--year", "2009"], "is_total"),
            (["--dataset", "history", "--school-ref", "3016447", "--measure", "total_enrolment"], "measure"),
            (["--dataset", "history", "--school-ref", "3016447", "--year", "2010"], "104"),
        ):
            result = runner.invoke(cli, ["nisra", "school-level-enrolments", "--format", "csv", *args])
            assert result.exit_code == 0, (args, result.output)
            assert expect in result.output

    def test_json_and_save(self, offline, tmp_path):
        runner = CliRunner()
        result = runner.invoke(
            cli, ["nisra", "school-level-enrolments", "--format", "csv", "--format", "json", "--year", "2023"]
        )
        assert result.exit_code == 0 and '"total_enrolment"' in result.output
        out = tmp_path / "x.csv"
        assert (
            runner.invoke(cli, ["nisra", "school-level-enrolments", "--format", "csv", "--export", str(out)]).exit_code
            == 0
        )
        assert "school_ref" in out.read_text()
        out_json = tmp_path / "x.json"
        assert (
            runner.invoke(
                cli, ["nisra", "school-level-enrolments", "--format", "csv", "--export", str(out_json)]
            ).exit_code
            == 0
        )
        assert out_json.read_text().startswith("[")

    def test_errors_abort(self, offline):
        runner = CliRunner()
        assert (
            runner.invoke(cli, ["nisra", "school-level-enrolments", "--format", "csv", "--year", "2008"]).exit_code != 0
        )
        two = runner.invoke(
            cli, ["nisra", "school-level-enrolments", "--format", "csv", "--year", "2009", "--year", "2010"]
        )
        assert two.exit_code != 0 and "one --year" in two.output


@pytest.mark.integration
def test_live_school_level_smoke():
    try:
        editions = sl.list_editions()
        df = sl.get_enrolments(editions[-1]["year_start"])
    except sl.SchoolLevelNotFoundError as e:
        pytest.skip(f"education-ni.gov.uk unavailable: {e}")
    assert len(editions) >= 17 and editions[0]["academic_year"] == "2009/10"
    assert sl.validate_enrolments(df)
    assert 700 < len(df) < 900
    assert df["total_enrolment"].between(1, 1500).all()
    history = sl.get_enrolment_history([3016447, 3013325], years=[2009, 2023])
    published = {3016447: (87, 16), 3013325: (314, 287)}
    for ref, (first, last) in published.items():
        values = history.loc[history["school_ref"] == ref, "value"].tolist()
        if values != [first, last]:
            import warnings

            warnings.warn(f"School {ref}: published {first} and {last}, read {values}", stacklevel=1)
