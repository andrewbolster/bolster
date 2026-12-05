"""Tests for DfC Universal Credit statistics.

Offline tests build small workbooks that mirror the published layouts (an ODS in the 2025-26 layout,
and an XLSX in the 2022-24 layout where table numbers and some titles differ), so title-based table
lookup, parsing, suppression handling and validation run without a network. One light live smoke
test follows the repo's integration-test style.
"""

import math

import openpyxl
import pandas as pd
import pytest

from bolster.data_sources.dfc import universal_credit as uc

_DISTRICTS = [
    "Antrim and Newtownabbey",
    "Armagh City, Banbridge and Craigavon",
    "Ards and North Down",
    "Belfast",
    "Causeway Coast and Glens",
    "Derry City and Strabane",
    "Fermanagh and Omagh",
    "Lisburn and Castlereagh",
    "Mid and East Antrim",
    "Mid Ulster",
    "Newry, Mourne and Down",
]


def _lgd_rows(unknown_label="Unknown", scale=10):
    rows = []
    for month, base in (("Jul 2026", 1), ("Aug 2026", 2)):
        counts = [f"{(i + 1) * scale * base:,}" for i in range(11)]
        total = sum((i + 1) * scale * base for i in range(11)) + 20
        rows.append([month, *counts, "20", f"{total:,}"])
    header = ["Month", *_DISTRICTS, unknown_label, "Total Claimants"]
    return [header, *rows]


_AGE_HEADER = ["Month", "16 - 24", "25 - 29", "60+", "Unknown", "Total Claimants"]
_AGE_ROWS = [["Jul 2026", "100", "200", "300", "-", "600"], ["Aug 2026", "110", "210", "310", "10", "640"]]


def _sheet(title, header, rows):
    return (title.split(" - ")[0].removeprefix("Table "), [[title, "", "Contents"], header, *rows])


def _current_sheets(lgd_title="Table 07 - Claimants by Local Government Districts, August 2021 to August 2026"):
    return [
        ("Contents", [["Universal Credit Statistics - August 2026"]]),
        _sheet(
            "Table 01 - Claimants on Universal Credit at Each Month, August 2021 to August 2026",
            ["Month", "Claimants"],
            [["Jul 2026", "272,460"], ["Aug 2026", "272,360"]],
        ),
        (
            "02",
            [
                ["Table 02 - Claimants by Age and Gender at August 2026", "", "Contents"],
                ["Gender", "16 - 24", "25 - 29", "Unknown", "Total Claimants"],
                ["Male", "9,760", "9,530", "110", "19,400"],
                ["Female", "11,120", "14,530", "210", "25,860"],
                ["Unknown", "20", "-", "20", "40"],
                ["Total", "20,900", "24,060", "340", "45,300"],
            ],
        ),
        ("03", [["Table 03 - Claimants by Age, August 2021 to August 2026"], _AGE_HEADER, *_AGE_ROWS]),
        ("04", [["Table 04 - Claimants by Gender, August 2021 to August 2026"], ["Month", "Male"], ["Aug 2026", "1"]]),
        ("07", [[lgd_title], *_lgd_rows()]),
        (
            "10",
            [
                ["Table 10 - Households on Universal Credit, August 2021 to August 2026"],
                ["Month", "Total Households", "Households In Payment", "Households Not In Payment"],
                ["Aug 2026", "239,450", "227,140", "12,310"],
            ],
        ),
        (
            "12",
            [
                ["Table 12 - Households by Family Type (in payment) at Each Month, August 2021 to August 2026"],
                ["Month", "Couple without children", "Lone Parents", "Total Households"],
                ["Aug 2026", "10,880", "69,980", "227,140"],
            ],
        ),
        (
            "13",
            [
                ["Table 13 - Average (mean) Payment by Family Type (in payment) at Each Month, August 2021 to Aug"],
                ["Month", "Couple without children", "Lone Parents", "Total Households"],
                ["Aug 2026", "£916", "£1,401", "£1,053"],
            ],
        ),
        (
            "21",
            [
                ["Table 21 - Households who Availed of a New Claim Advance, August 2021 to August 2026"],
                ["Month", "Households availing of an advance", "Average Advance"],
                ["Aug 2026", "880", "£647"],
            ],
        ),
        (
            "22",
            [
                ["Table 22 - Households who Availed of a New Claim Advance by Family Type, August 2021 to Aug"],
                ["Month", "Lone Parents"],
                ["Aug 2026", "1"],
            ],
        ),
        (
            "24",
            [
                ["Table 24 - Number of Claimants with Payment Amount Reduced due to a UC Sanction, Aug 2021 to Aug"],
                ["Month", "Claimants Sanctioned [note 1]"],
                ["Aug 2026", "1,490"],
            ],
        ),
    ]


def _write_ods(path, sheets):
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets:
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, header=False, index=False)


def _write_xlsx(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)


@pytest.fixture
def current_sheets(tmp_path):
    path = tmp_path / "current.ods"
    _write_ods(path, _current_sheets())
    return uc.read_sheets(path)


def _old_sheets():
    """The 2024 layout: lettered table numbers, the district table is 5c and its unallocated column is 'NA'."""
    return [
        (
            "1c",
            [
                ["Table 1c - Claimants on Universal Credit at each month, October 2017 to August 2024"],
                ["Month", "Claimants"],
                ["Aug 2024", "190000"],
            ],
        ),
        ("5c", [["Table 5c - Claimants by Local Government Districts, October 2017 to August 2024"], *_lgd_rows("NA")]),
        (
            "6a",
            [
                ["Table 6a - Proportion of claimants with payment amount reduced due to a UC sanction, Oct 2017"],
                ["Month", "Claimants Sanctioned"],
                ["Aug 2024", "1"],
            ],
        ),
    ]


class TestTitleLookup:
    def test_same_table_has_different_number_across_releases(self, tmp_path, current_sheets):
        old = tmp_path / "old.xlsx"
        _write_xlsx(old, _old_sheets())
        old_sheets = uc.read_sheets(old)
        assert [n for n, _ in current_sheets if n == "07"] and [n for n, _ in old_sheets if n == "5c"]
        new_lgd = uc.parse_lgd_table(uc.find_table(current_sheets, uc._TITLE_LGD, "2026-08"), "2026-08")
        old_lgd = uc.parse_lgd_table(uc.find_table(old_sheets, uc._TITLE_LGD, "2024-08"), "2024-08")
        assert set(new_lgd["lgd_name"].dropna()) == set(old_lgd["lgd_name"].dropna()) == set(uc.LGD_NAMES)
        # the unallocated column is labelled "NA" in the older workbook and still resolves to no district
        assert old_lgd[old_lgd["district"] == "NA"]["lgd_code"].isna().all()

    def test_title_prefix_and_note_markers_are_ignored(self):
        assert uc._title_of([["Table 14 - Claimants by Age [note 1]"]]) == "claimants by age"
        assert uc._title_of([]) == ""
        assert uc._title_of([[]]) == ""

    def test_age_and_age_sex_titles_do_not_collide(self, current_sheets):
        age = uc.find_table(current_sheets, uc._TITLE_AGE, "2026-08")
        age_sex = uc.find_table(current_sheets, uc._TITLE_AGE_SEX, "2026-08")
        assert age[1][0] == "Month" and age_sex[1][0] == "Gender"

    def test_advance_title_excludes_family_type_variant(self, current_sheets):
        rows = uc.find_table(current_sheets, uc._TABLE_TITLES["advances"], "2026-08")
        assert rows[1][1] == "Households availing of an advance"

    def test_missing_table_names_the_release(self, tmp_path):
        old = tmp_path / "old.xlsx"
        _write_xlsx(old, _old_sheets())
        with pytest.raises(uc.UCTableNotFoundError, match=r"2024-08 workbook has no table titled like .*sanction"):
            uc.find_table(uc.read_sheets(old), uc._TABLE_TITLES["sanctions"], "2024-08")

    def test_ambiguous_title(self, current_sheets):
        sheets = [*current_sheets, ("07b", [["Table 07b - Claimants by Local Government District"]])]
        with pytest.raises(uc.UCTableNotFoundError, match=r"several tables.*07, 07b"):
            uc.find_table(sheets, uc._TITLE_LGD, "2026-08")

    def test_header_row_missing(self):
        with pytest.raises(uc.UCTableNotFoundError, match="no header row starting 'Month'"):
            uc.parse_monthly(
                [["Table 1c - Claimants on Universal Credit"], ["October 2017 to November 2021"]], "r", "w"
            )


class TestParsing:
    def test_parse_count(self):
        assert uc.parse_count("272,360") == 272360
        assert uc.parse_count("£1,401") == 1401
        assert uc.parse_count("33%") == 33
        assert uc.parse_count("1,490 [note 2]") == 1490
        assert math.isnan(uc.parse_count("-")) and math.isnan(uc.parse_count("[x]"))
        with pytest.raises(uc.UCDataError, match="Unrecognised cell value 'abc'"):
            uc.parse_count("abc")

    def test_series(self, current_sheets):
        claimants = uc.parse_monthly(uc.find_table(current_sheets, uc._TABLE_TITLES["claimants"], "r"), "r", "w")
        assert list(claimants["month"]) == [pd.Timestamp("2026-07-01"), pd.Timestamp("2026-08-01")]
        assert claimants["claimants"].tolist() == [272460, 272360]
        pay = uc.parse_monthly(uc.find_table(current_sheets, uc._TABLE_TITLES["average_payment"], "r"), "r", "w")
        assert pay["lone_parents"].iloc[0] == 1401
        sanctions = uc.parse_monthly(uc.find_table(current_sheets, uc._TABLE_TITLES["sanctions"], "r"), "r", "w")
        assert list(sanctions.columns) == ["release", "month", "claimants_sanctioned"]

    def test_monthly_rows_stop_at_footer_and_short_rows_are_nan(self):
        rows = [["t"], ["Month", "A", "B"], ["Jan 2026", "1"], ["Notes"], ["Feb 2026", "2", "3"]]
        df = uc.parse_monthly(rows, "r", "w")
        assert len(df) == 1 and math.isnan(df["b"].iloc[0])

    def test_no_monthly_rows(self):
        with pytest.raises(uc.UCDataError, match="has no monthly rows"):
            uc.parse_monthly([["t"], ["Month", "A"], ["Notes"]], "r", "w")

    def test_parse_month(self):
        assert uc.parse_month("Aug 2021") == pd.Timestamp("2021-08-01")
        assert uc.parse_month("Total") is None

    def test_lgd_table(self, current_sheets):
        df = uc.parse_lgd_table(uc.find_table(current_sheets, uc._TITLE_LGD, "2026-08"), "2026-08")
        assert len(df) == 2 * 12
        belfast = df[(df["lgd_name"] == "Belfast") & (df["month"] == "2026-08-01")].iloc[0]
        assert belfast["lgd_code"] == "N09000003" and belfast["claimants"] == 80
        unknown = df[df["district"] == "Unknown"]
        assert unknown["lgd_code"].isna().all() and unknown["claimants"].tolist() == [20, 20]
        assert list(df.columns) == [
            "release",
            "month",
            "district",
            "lgd_code",
            "lgd_name",
            "claimants",
            "total_claimants",
        ]
        assert df["district"].iloc[0] == "Antrim and Newtownabbey"
        assert uc.validate_data(df)

    def test_lgd_table_errors(self):
        rows = _lgd_rows()
        rows[0][2] = "Atlantis"
        with pytest.raises(uc.UCDataError, match="Unknown local government district 'Atlantis'"):
            uc.parse_lgd_table([["t"], *rows], "r")
        short = [[c for i, c in enumerate(r) if i != 2] for r in _lgd_rows()]
        with pytest.raises(uc.UCDataError, match="missing districts"):
            uc.parse_lgd_table([["t"], *short], "r")
        no_total = [r[:-1] for r in _lgd_rows()]
        with pytest.raises(uc.UCDataError, match="no 'Total Claimants' column"):
            uc.parse_lgd_table([["t"], *no_total], "r")

    def test_age_table_normalises_bands_and_keeps_suppressed_as_nan(self, current_sheets):
        df = uc.parse_age_table(uc.find_table(current_sheets, uc._TITLE_AGE, "2026-08"), "2026-08")
        assert list(df["age_band"].unique()) == ["16-24", "25-29", "60+", "Unknown"]
        suppressed = df[(df["age_band"] == "Unknown") & (df["month"] == "2026-07-01")]
        assert suppressed["claimants"].isna().all()
        assert uc.validate_data(df)

    def test_age_sex_table(self, current_sheets):
        df = uc.parse_age_sex_table(uc.find_table(current_sheets, uc._TITLE_AGE_SEX, "2026-08"), "2026-08")
        assert set(df["month"]) == {pd.Timestamp("2026-08-01")}
        assert set(df["gender"]) == {"Male", "Female", "Unknown"}
        assert df.attrs["published_total"] == 45300
        assert df[(df["gender"] == "Unknown") & (df["age_band"] == "25-29")]["claimants"].isna().all()
        assert df[(df["gender"] == "Male") & (df["age_band"] == "16-24")]["claimants"].iloc[0] == 9760

    def test_age_sex_table_errors(self):
        header = ["Gender", "16 - 24", "Total Claimants"]
        with pytest.raises(uc.UCDataError, match="no 'at <month> <year>'"):
            uc.parse_age_sex_table([["Table 2 - Claimants by Age and Gender"], header, ["Male", "1", "1"]], "r")
        title = ["Table 2 - Claimants by Age and Gender at August 2026"]
        with pytest.raises(uc.UCDataError, match="no 'at <month> <year>'"):
            uc.parse_age_sex_table([], "r")
        with pytest.raises(uc.UCDataError, match="no 'Total' column"):
            uc.parse_age_sex_table([title, ["Gender", "16 - 24"], ["Male", "1"]], "r")
        with pytest.raises(uc.UCDataError, match="no gender rows"):
            uc.parse_age_sex_table([title, header, [""], ["Total", "1", "1"]], "r")

    def test_age_sex_table_without_total_row_or_short_rows(self):
        rows = [["Claimants by Age and Gender at May 2026"], ["Gender", "16 - 24", "25 - 29", "Total"], ["Male", "1"]]
        df = uc.parse_age_sex_table(rows, "r")
        assert math.isnan(df["claimants"].iloc[1]) and math.isnan(df.attrs["published_total"])
        short_total = [*rows, ["Total", "1"]]
        assert math.isnan(uc.parse_age_sex_table(short_total, "r").attrs["published_total"])


class TestPublicApi:
    @pytest.fixture
    def offline(self, tmp_path, monkeypatch):
        path = tmp_path / "current.ods"
        _write_ods(path, _current_sheets())
        monkeypatch.setattr(uc, "_open_release", lambda release, force_refresh: ("2026-08", uc.read_sheets(path)))

    @pytest.mark.parametrize(
        ("series", "column", "expected"),
        [
            ("claimants", "claimants", 272360),
            ("households", "households_in_payment", 227140),
            ("family_types", "lone_parents", 69980),
            ("average_payment", "total_households", 1053),
            ("advances", "average_advance", 647),
            ("sanctions", "claimants_sanctioned", 1490),
        ],
    )
    def test_get_series(self, offline, series, column, expected):
        df = uc.get_series(series)
        assert df[column].iloc[-1] == expected
        assert set(df["release"]) == {"2026-08"}

    def test_unknown_series(self, offline):
        with pytest.raises(uc.UCDataError, match="Unknown series 'rent'"):
            uc.get_series("rent")  # type: ignore[arg-type]

    def test_snapshots_and_districts(self, offline):
        assert uc.get_claimants_by_lgd()["lgd_code"].nunique() == 11
        assert uc.get_claimants_by_age()["age_band"].nunique() == 4
        assert uc.get_claimants_by_age_sex()["gender"].nunique() == 3

    def test_older_layout_lacking_a_table_raises_rather_than_substituting(self, tmp_path, monkeypatch):
        old = tmp_path / "old.xlsx"
        _write_xlsx(old, _old_sheets())
        monkeypatch.setattr(uc, "_open_release", lambda release, force_refresh: ("2024-08", uc.read_sheets(old)))
        assert uc.get_series("claimants")["claimants"].iloc[0] == 190000
        assert uc.get_claimants_by_lgd()["release"].iloc[0] == "2024-08"
        with pytest.raises(uc.UCTableNotFoundError, match="2024-08"):
            uc.get_series("sanctions")
        with pytest.raises(uc.UCTableNotFoundError, match="claimants by age"):
            uc.get_claimants_by_age()


class TestValidation:
    def _frame(self, claimants=(100.0, 100.0), total=200.0, release=("r", "r"), months=("2026-08-01", "2026-08-01")):
        return pd.DataFrame(
            {
                "release": list(release),
                "month": pd.to_datetime(list(months)),
                "claimants": list(claimants),
                "total_claimants": total,
            }
        )

    def test_valid_within_rounding(self):
        assert uc.validate_data(self._frame(claimants=(100.0, 109.0)))
        assert uc.validate_data(self._frame(claimants=(100.0, float("nan")), total=105.0))

    def test_failures(self):
        with pytest.raises(uc.UCValidationError, match="empty"):
            uc.validate_data(pd.DataFrame())
        with pytest.raises(uc.UCValidationError, match="single release"):
            uc.validate_data(self._frame(release=("a", "b")))
        with pytest.raises(uc.UCValidationError, match="no 'total_claimants'"):
            uc.validate_data(self._frame().drop(columns="total_claimants"))
        with pytest.raises(uc.UCValidationError, match="Negative"):
            uc.validate_data(self._frame(claimants=(-5.0, 205.0)))
        with pytest.raises(uc.UCValidationError, match=r"2026-08: claimants sum to 300 but the published total is 200"):
            uc.validate_data(self._frame(claimants=(100.0, 200.0)))


def _soup(html):
    from bs4 import BeautifulSoup

    return BeautifulSoup(html, "html.parser")


def _topic_page(monkeypatch, releases):
    anchors = "".join(f'<a href="/publications/universal-credit-statistics-{r}">x</a>' for r in releases)
    monkeypatch.setattr(uc, "fetch_soup", lambda url, force_refresh=False: _soup(anchors + '<a href="/other">y</a>'))


class TestDiscovery:
    def test_publications_sorted_newest_first_and_skip_datafiles_entry(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026", "february-2022-datafiles", "november-2025"])
        pubs = uc.list_publications()
        assert [p["release"] for p in pubs] == ["2026-08", "2026-02", "2025-11"]
        assert (
            pubs[0]["url"] == "https://www.communities-ni.gov.uk/publications/universal-credit-statistics-august-2026"
        )

    def test_fetch_failure_is_wrapped(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise ConnectionError("down")

        monkeypatch.setattr(uc, "fetch_soup", boom)
        with pytest.raises(uc.UCDataNotFoundError, match="Could not fetch .*down"):
            uc.list_publications()

    def test_page_without_releases(self, monkeypatch):
        _topic_page(monkeypatch, [])
        with pytest.raises(uc.UCDataNotFoundError, match="No Universal Credit statistics releases found"):
            uc.list_publications()

    def test_resolve_publication(self, monkeypatch):
        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        assert uc._resolve_publication(None)["release"] == "2026-08"
        assert uc._resolve_publication("2026-02")["release"] == "2026-02"
        with pytest.raises(uc.UCDataNotFoundError, match=r"release '2020-01'.*Available releases: 2026-08, 2026-02"):
            uc._resolve_publication("2020-01")

    def test_file_url_prefers_ods_then_xlsx(self, monkeypatch):
        by_extension = {".ods": [], ".xlsx": [{"url": "https://x/t.xlsx"}]}
        monkeypatch.setattr(
            uc, "scrape_file_links", lambda url, file_extension, force_refresh: by_extension[file_extension]
        )
        assert uc._publication_file_url({"url": "p"}) == "https://x/t.xlsx"
        by_extension[".ods"] = [{"url": "https://x/t.ods"}]
        assert uc._publication_file_url({"url": "p"}) == "https://x/t.ods"

    def test_file_url_failures(self, monkeypatch):
        monkeypatch.setattr(uc, "scrape_file_links", lambda url, file_extension, force_refresh: [])
        with pytest.raises(uc.UCDataNotFoundError, match="No .ods or .xlsx tables file linked on p"):
            uc._publication_file_url({"url": "p"})

        def boom(url, file_extension, force_refresh):
            raise TimeoutError("slow")

        monkeypatch.setattr(uc, "scrape_file_links", boom)
        with pytest.raises(uc.UCDataNotFoundError, match="Could not fetch p: slow"):
            uc._publication_file_url({"url": "p"})

    def test_find_latest_and_open_release(self, tmp_path, monkeypatch):
        path = tmp_path / "current.ods"
        _write_ods(path, _current_sheets())
        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        monkeypatch.setattr(uc, "_publication_file_url", lambda publication, force_refresh=False: "https://x/t.ods")
        monkeypatch.setattr(uc, "download_file", lambda url, force_refresh=False: path)
        latest = uc.find_latest_publication()
        assert latest["release"] == "2026-08" and latest["file_url"] == "https://x/t.ods"
        release, sheets = uc._open_release("2026-02", False)
        assert release == "2026-02" and "07" in [name for name, _ in sheets]


class TestCli:
    def test_series_csv_output(self, tmp_path, monkeypatch):
        from click.testing import CliRunner

        from bolster.cli import cli

        path = tmp_path / "current.ods"
        _write_ods(path, _current_sheets())
        monkeypatch.setattr(uc, "_open_release", lambda release, force_refresh: ("2026-08", uc.read_sheets(path)))
        result = CliRunner().invoke(cli, ["dfc", "universal-credit", "--table", "advances", "--format", "csv"])
        assert result.exit_code == 0, result.output
        assert "households_availing_of_an_advance" in result.output

    def test_district_and_age_tables_and_errors(self, tmp_path, monkeypatch):
        from click.testing import CliRunner

        from bolster.cli import cli

        path = tmp_path / "current.ods"
        _write_ods(path, _current_sheets())
        monkeypatch.setattr(uc, "_open_release", lambda release, force_refresh: ("2026-08", uc.read_sheets(path)))
        for table, expected in (("lgd", "N09000003"), ("age", "60+"), ("age-sex", "Female")):
            result = CliRunner().invoke(cli, ["dfc", "universal-credit", "--table", table, "--format", "csv"])
            assert result.exit_code == 0, result.output
            assert expected in result.output

        def boom(release, force_refresh):
            raise uc.UCDataNotFoundError("no such release")

        monkeypatch.setattr(uc, "_open_release", boom)
        failed = CliRunner().invoke(cli, ["dfc", "universal-credit"])
        assert failed.exit_code != 0 and "no such release" in failed.output

    def test_list_releases(self, monkeypatch):
        from click.testing import CliRunner

        from bolster.cli import cli

        _topic_page(monkeypatch, ["february-2026", "august-2026"])
        result = CliRunner().invoke(cli, ["dfc", "universal-credit", "--list-releases"])
        assert result.exit_code == 0, result.output
        assert "2026-08" in result.output and "2026-02" in result.output


@pytest.mark.integration
class TestLiveSmoke:
    """One light live check: the latest release's district and age tables reconcile with the claimant series."""

    @pytest.fixture(scope="class")
    def latest(self):
        try:
            return uc.find_latest_publication()
        except uc.UCDataNotFoundError as e:
            pytest.skip(f"communities-ni.gov.uk unavailable: {e}")

    def test_latest_release(self, latest):
        lgd = uc.get_claimants_by_lgd(latest["release"])
        age = uc.get_claimants_by_age(latest["release"])
        series = uc.get_series("claimants", latest["release"])
        assert uc.validate_data(lgd) and uc.validate_data(age)
        assert set(lgd["lgd_name"].dropna()) == set(uc.LGD_NAMES)
        last = series["month"].max()
        assert lgd[lgd["month"] == last]["total_claimants"].iloc[0] == series["claimants"].iloc[-1]
        assert age[age["month"] == last]["total_claimants"].iloc[0] == series["claimants"].iloc[-1]
