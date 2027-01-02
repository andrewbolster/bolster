"""Offline tests for the housing bulletin tables 2.1a, 2.2a and 2.4 to 2.7.

The workbook is built in code from a trimmed copy of the real sheet layouts
(title row, header block, financial-year rows each followed by quarters and a
total, footnote rows) so these tests need no network.
"""

from __future__ import annotations

import warnings

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import housing_bulletin as hb
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.fallback import FallbackWarning
from tests.frames import ragged_frame

URL = "https://example.org/system/files/2026-12/ni-housing-bulletin-jul-sep26-tables.ODS"

_REASON_HEADER = [
    "Reason",
    "Sharing breakdown/ family dispute",
    "Intimidation5",
    "Intimidation: ASB",
    "Accommodation not reasonable2",
    "Accommodation not reasonable -Generic",
    "ANR: Physical Health/ Disability",
    "Violence/Risk of Violence",
    "Total",
]

PRESENTING_REASON = [
    ["2.4  Households Presenting As Homeless By Reason1,2,3"],
    [None, None, "Click above for breakdown"],
    _REASON_HEADER,
    [],
    ["2016-2017 "],
    ["Apr-Jun", 953, 193, "..", 1066, "..", "..", None, 2212],
    ["Jul-Sep", 1017, 199, "..", 1071, "..", "..", None, 2287],
    ["Total", 1970, 392, "..", 2137, "..", "..", None, 4499],
    [],
    ["2025-26"],
    ["Apr-Jun", 862, 0, 0, 955, 20, 593, 107, 2524],
    ["Oct - Dec", 820, 0, "*", 804, 11, 523, 138, 2285],
    ["Jan - Mar(R)", 936, 0, "-", 975, 12, 607, 146, 2057],
    ["Total", 2618, 0, 0, 2734, 43, 1723, 391, 6866],
    ["2026-27"],
    ["Jul - Sep(P)", 952, 0, 0, 930, 18, 562, 178, 2060],
    [None, None, "Source: NIHE"],
    ["1. Due to the live nature of the NIHE reporting system"],
]

ACCEPTED_REASON = [
    ["2.6  Homeless Households Accepted As Full Duty Applicants By Reason1,2"],
    [None, None, "Click above for breakdown"],
    [
        "Reason",
        "Domestic abuse",
        "Intimidation8,11",
        "Intimidation: Paramilitary",
        None,
        "Total12",
        "End of Quarter status of households",
    ],
    [None, None, None, None, None, None, " accepted during the Quarter"],
    [None, None, None, None, None, None, "Live Full Duty Applicants1", "Discharged Full Duty Applicants"],
    ["2016-2017"],
    ["Apr-Jun", 182, 130, "..", "..", 312, 250, 62],
    ["Jul-Sep", 219, 140, "..", "..", 359, 300, 59],
    ["Totals", 401, 270, "..", "..", 671, 550, 121],
]

_TYPE_HEADER = [
    "Household Type",
    "Single males16-25 yrs",
    "Single males 26-59 yrs",
    "Single males Total",
    "Couples",
]

PRESENTING_TYPE = [
    ["2.5  Households Presenting As Homeless By Household Type1,2,3,4"],
    [],
    [*_TYPE_HEADER, "Total Households Presenting", "Total Individuals in  Presenting Households"],
    [],
    ["2025-26 "],
    ["Apr-Jun", 285, 1077, 1362, 171, 1533],
    ["Total", 285, 1077, 1362, 171, 1533],
    ["2026-27"],
    ["Apr-Jun", 278, 1037, 1315, 160, 1475, 2400],
    ["Total", 278, 1037, 1315, 160, 1475, 2400],
    [None, None, None, None, None, "Source: NIHE"],
]

ACCEPTED_TYPE = [
    ["2.7  Households Accepted As Homeless By Household Type1,2"],
    [],
    [*_TYPE_HEADER, "Total Households Accepted", "Total Individuals in Accepted Households"],
    ["2021-22"],
    ["Apr-Jun", 174, 594, 768, 114, 882],
    ["Total", 174, 594, 768, 114, 882],
]

WAITING_LIST_INDIVIDUALS = [
    ["2.1a   Social rented sector waiting lists (individuals) 1,2,3"],
    [],
    [None, "Social housing waiting list"],
    [
        "Quarter",
        "Total individuals in applicant households",
        "Number of individuals in households in housing stress",
        "Number of individuals in households with FDA status",
    ],
    ["2025-26"],
    ["Jul - Sep", 90819, 71394, 62314],
    ["Oct - Dec", 91122, 71863, 62888],
    ["2026-27"],
    ["Apr - Jun", 92700, 73223, 64417],
    [None, None, None, "SOURCE: NIHE"],
]

WAITING_LIST_INDIVIDUALS_LGD = [
    ["2.2a Social rented sector waiting lists by local government district (individuals) 1,2"],
    [],
    ["New local government district", "Total individuals", "Housing stress", "FDA status"],
    ["Antrim & Newtownabbey", 6525, 5470, 4849],
    ["Belfast", 25655, 22095, 20510],
    ["Northern Ireland", 93531, 73998, 65218],
    [None, None, None, "SOURCE: NIHE"],
]

SHEETS = {
    "Contents": [["Northern Ireland Housing Bulletin July - September 2026"]],
    "T2_1a": WAITING_LIST_INDIVIDUALS,
    "T2_2a": WAITING_LIST_INDIVIDUALS_LGD,
    "T2_4": PRESENTING_REASON,
    "T2_5": PRESENTING_TYPE,
    "T2_6": ACCEPTED_REASON,
    "T2_7": ACCEPTED_TYPE,
}


def _write_workbook(path, sheets):
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets.items():
            ragged_frame(rows).to_excel(writer, sheet_name=name, header=False, index=False)
    return path


@pytest.fixture
def workbook(tmp_path, monkeypatch):
    """Serve a trimmed workbook as the latest bulletin."""
    path = _write_workbook(tmp_path / "bulletin.ods", SHEETS)
    monkeypatch.setattr(hb, "_download", lambda force_refresh=False, allow_fallback=False: hb._Source(path, None, URL))
    return path


def _serve(monkeypatch, tmp_path, sheets):
    path = _write_workbook(tmp_path / "other.ods", sheets)
    monkeypatch.setattr(hb, "_download", lambda force_refresh=False, allow_fallback=False: hb._Source(path, None, URL))


def _raw(rows):
    return ragged_frame(rows)


class TestLabelHandling:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("Intimidation8,11", "Intimidation"),
            ("Total12", "Total"),
            ("Live Full Duty Applicants1", "Live Full Duty Applicants"),
            ("Single males16-25 yrs", "Single males 16-25 yrs"),
            ("Single males 26-59 yrs", "Single males 26-59 yrs"),
            ("Marital /relationship breakdown", "Marital/relationship breakdown"),
            ("ANR: Physical Health/ Disability", "ANR: Physical Health/Disability"),
            ("Accommodation not reasonable -Generic", "Accommodation not reasonable - generic"),
            ("Accommodation not reasonable - generic", "Accommodation not reasonable - generic"),
            ("Total Individuals in  Presenting Households", "Total Individuals in Presenting Households"),
        ],
    )
    def test_clean_label(self, raw, expected):
        assert hb._clean_label(raw) == expected

    @pytest.mark.parametrize(
        ("label", "expected"),
        [
            ("Total", hb._Column("Total")),
            ("Live Full Duty Applicants", hb._Column("Total", extra="live_full_duty")),
            ("Discharged Full Duty Applicants", hb._Column("Total", extra="discharged_full_duty")),
            ("Intimidation: ASB", hb._Column("Intimidation: ASB", parent="Intimidation")),
            ("ANR: Other", hb._Column("ANR: Other", parent="Accommodation not reasonable")),
            (
                "Accommodation not reasonable - generic",
                hb._Column("Accommodation not reasonable - generic", parent="Accommodation not reasonable"),
            ),
            ("Accommodation not reasonable", hb._Column("Accommodation not reasonable")),
            ("Domestic abuse", hb._Column("Domestic abuse")),
        ],
    )
    def test_classify_reason(self, label, expected):
        assert hb._classify_reason(label) == expected

    @pytest.mark.parametrize(
        ("label", "expected"),
        [
            ("Total Individuals in Presenting Households", hb._Column("Total", extra="individuals")),
            ("Total Households Accepted", hb._Column("Total")),
            ("Single females 16-25 yrs", hb._Column("Single females 16-25 yrs", parent="Single females")),
            ("Single males Total", hb._Column("Single males")),
            ("Pensioner Households", hb._Column("Pensioner Households")),
        ],
    )
    def test_classify_household_type(self, label, expected):
        assert hb._classify_household_type(label) == expected

    @pytest.mark.parametrize(
        ("label", "expected"),
        [("Apr-Jun", "Apr-Jun"), ("Oct - Dec ", "Oct-Dec"), ("Totals", "Total"), ("Total", "Total"), ("1. Note", None)],
    )
    def test_period_of(self, label, expected):
        assert hb._period_of(label) == expected

    def test_four_digit_financial_year_end(self):
        assert hb.normalise_financial_year("2016-2017 ") == "2016/17"
        assert hb.normalise_financial_year("2021-22") == "2021/22"


class TestParsePeriodTable:
    @pytest.fixture
    def reasons(self):
        return hb._parse_period_table(_raw(PRESENTING_REASON), "reason", hb._classify_reason, "reason", "parent_reason")

    def test_columns_and_years(self, reasons):
        assert list(reasons.columns) == [
            "financial_year",
            "period",
            "reason",
            "parent_reason",
            "households",
            "status",
        ]
        assert list(reasons["financial_year"].unique()) == ["2016/17", "2025/26", "2026/27"]
        assert set(reasons["period"]) == {"Apr-Jun", "Jul-Sep", "Oct-Dec", "Jan-Mar", "Total"}

    def test_sub_reasons_name_their_parent(self, reasons):
        parents = reasons.dropna(subset=["parent_reason"]).set_index("reason")["parent_reason"].to_dict()
        assert parents == {
            "Intimidation: ASB": "Intimidation",
            "Accommodation not reasonable - generic": "Accommodation not reasonable",
            "ANR: Physical Health/Disability": "Accommodation not reasonable",
        }

    def test_unavailable_and_suppressed_cells_are_omitted(self, reasons):
        early = reasons[reasons["financial_year"] == "2016/17"]
        assert "Intimidation: ASB" not in set(early["reason"])
        assert "Violence/Risk of Violence" not in set(early["reason"])
        q3 = reasons[(reasons["financial_year"] == "2025/26") & (reasons["period"] == "Oct-Dec")]
        assert "Intimidation: ASB" not in set(q3["reason"])
        q4 = reasons[(reasons["financial_year"] == "2025/26") & (reasons["period"] == "Jan-Mar")]
        assert "Intimidation: ASB" not in set(q4["reason"])

    def test_provisional_and_revised_markers_become_status(self, reasons):
        status = reasons.groupby(["financial_year", "period"])["status"].first()
        assert status[("2026/27", "Jul-Sep")] == "provisional"
        assert status[("2025/26", "Jan-Mar")] == "revised"
        assert status[("2025/26", "Apr-Jun")] == "final"
        assert status[("2016/17", "Total")] == "final"

    def test_values_and_total_rows(self, reasons):
        total = reasons[(reasons["reason"] == "Total") & (reasons["period"] == "Total")]
        assert total.set_index("financial_year")["households"].to_dict() == {
            "2016/17": 4499.0,
            "2025/26": 6866.0,
        }
        assert reasons["households"].dtype == float

    def test_extras_attach_to_the_total_row_only(self):
        df = hb._parse_period_table(_raw(ACCEPTED_REASON), "reason", hb._classify_reason, "reason", "parent_reason")
        assert list(df.columns)[-3:] == ["discharged_full_duty", "live_full_duty", "status"]
        total = df[(df["reason"] == "Total") & (df["period"] == "Apr-Jun")].iloc[0]
        assert (total["households"], total["live_full_duty"], total["discharged_full_duty"]) == (312, 250, 62)
        assert df[df["reason"] != "Total"][["live_full_duty", "discharged_full_duty"]].isna().all().all()
        assert "Intimidation: Paramilitary" not in set(df["reason"])  # '..' everywhere

    def test_household_types(self):
        df = hb._parse_period_table(
            _raw(PRESENTING_TYPE), "household type", hb._classify_household_type, "household_type", "parent_type"
        )
        assert set(df["household_type"]) == {
            "Single males 16-25 yrs",
            "Single males 26-59 yrs",
            "Single males",
            "Couples",
            "Total",
        }
        band = df[df["household_type"] == "Single males 16-25 yrs"].iloc[0]
        assert band["parent_type"] == "Single males"
        individuals = df.dropna(subset=["individuals"])
        assert set(individuals["household_type"]) == {"Total"}
        assert set(individuals["financial_year"]) == {"2026/27"}

    def test_suppressed_total_leaves_extras_unattached(self):
        rows = [
            ["Reason", "Total", "Live Full Duty Applicants"],
            ["2025-26"],
            ["Apr-Jun", "*", 5],
        ]
        with pytest.raises(NISRAValidationError, match="no data rows"):
            hb._parse_period_table(_raw(rows), "reason", hb._classify_reason, "reason", "parent_reason")

    def test_row_with_unreadable_values_attaches_nothing(self):
        rows = [
            ["Reason", "Domestic abuse", "Total", "Live Full Duty Applicants"],
            ["2025-26"],
            ["Apr-Jun", 4, "*", 5],
            ["Jul-Sep", 6, 6, 5],
        ]
        df = hb._parse_period_table(_raw(rows), "reason", hb._classify_reason, "reason", "parent_reason")
        assert df[df["period"] == "Apr-Jun"]["live_full_duty"].isna().all()
        assert df[(df["period"] == "Jul-Sep") & (df["reason"] == "Total")]["live_full_duty"].tolist() == [5.0]

    def test_missing_header_row_raises(self):
        with pytest.raises(NISRAValidationError, match="header row"):
            hb._parse_period_table(_raw([["Nothing"], ["2025-26"]]), "reason", hb._classify_reason, "r", "p")

    def test_header_without_year_rows_raises(self):
        with pytest.raises(NISRAValidationError, match="header row"):
            hb._parse_period_table(_raw([["Reason", "Total"], ["Apr-Jun", 1]]), "reason", hb._classify_reason, "r", "p")


class TestSheetLocation:
    def test_expected_sheet_name_is_used(self, workbook):
        source = hb._Source(workbook, None, URL)
        book = hb._open_workbook(workbook)
        assert hb._locate_sheet(book, "T2_4", hb._TITLE_PRESENTING_REASON, source) == "T2_4"

    def test_renumbered_sheet_is_found_by_title(self, monkeypatch, tmp_path):
        renamed = {("T2_9" if name == "T2_4" else name): rows for name, rows in SHEETS.items()}
        _serve(monkeypatch, tmp_path, renamed)
        df = hb.get_presentations_by_reason()
        assert "Total" in set(df["reason"])

    def test_wrong_title_under_expected_name_is_not_used(self, monkeypatch, tmp_path):
        swapped = {**SHEETS, "T2_4": SHEETS["T2_5"]}
        _serve(monkeypatch, tmp_path, swapped)
        with pytest.raises(NISRADataNotFoundError, match="Households Presenting As Homeless By Reason"):
            hb.get_presentations_by_reason()

    def test_missing_sheet_names_edition_and_sheets(self, monkeypatch, tmp_path):
        _serve(monkeypatch, tmp_path, {k: v for k, v in SHEETS.items() if k != "T2_7"})
        with pytest.raises(NISRADataNotFoundError) as excinfo:
            hb.get_acceptances_by_household_type()
        message = str(excinfo.value)
        assert "ni-housing-bulletin-jul-sep26-tables.ODS" in message
        assert "expected T2_7" in message
        assert "T2_6" in message

    def test_empty_sheet_is_skipped(self, monkeypatch, tmp_path):
        _serve(monkeypatch, tmp_path, {"Contents": [[None]], **{k: v for k, v in SHEETS.items() if k != "T2_6"}})
        with pytest.raises(NISRADataNotFoundError, match="expected T2_6"):
            hb.get_acceptances_by_reason()


class TestAccessors:
    def test_waiting_list_individuals(self, workbook):
        df = hb.get_waiting_list_individuals()
        assert list(df.columns) == [
            "financial_year",
            "quarter",
            "total_individuals",
            "individuals_in_housing_stress",
            "individuals_with_fda_status",
        ]
        assert df["quarter"].tolist() == ["Jul-Sep", "Oct-Dec", "Apr-Jun"]
        assert df["financial_year"].tolist() == ["2025/26", "2025/26", "2026/27"]
        assert df["total_individuals"].iloc[0] == 90819

    def test_waiting_list_individuals_by_district(self, workbook):
        df = hb.get_waiting_list_individuals_by_district()
        assert df["lgd"].tolist() == ["Antrim and Newtownabbey", "Belfast", "Northern Ireland"]
        assert df.set_index("lgd").loc["Belfast", "individuals_with_fda_status"] == 20510
        assert hb.validate_data(df, {"lgd", "total_individuals"})

    def test_presentations_by_reason(self, workbook):
        df = hb.get_presentations_by_reason()
        assert hb.validate_data(df, {"reason", "households"})
        assert set(df.attrs) == {"release"}  # no "fallback" marker

    def test_presentations_by_household_type(self, workbook):
        df = hb.get_presentations_by_household_type()
        assert {"household_type", "parent_type", "individuals"} <= set(df.columns)

    def test_acceptances_by_reason(self, workbook):
        df = hb.get_acceptances_by_reason()
        assert {"live_full_duty", "discharged_full_duty"} <= set(df.columns)

    def test_acceptances_by_household_type(self, workbook):
        df = hb.get_acceptances_by_household_type()
        assert df["financial_year"].unique().tolist() == ["2021/22"]

    @pytest.mark.parametrize(
        "table",
        [
            "waiting-list-individuals",
            "waiting-list-individuals-district",
            "presentations-reason",
            "presentations-household-type",
            "acceptances-reason",
            "acceptances-household-type",
        ],
    )
    def test_dispatch(self, workbook, table):
        assert table in hb.list_tables()
        assert not hb.get_latest_data(table).empty

    def test_pinned_edition_is_marked(self, workbook, monkeypatch):
        reason = "connection refused"
        monkeypatch.setattr(
            hb, "_download", lambda force_refresh=False, allow_fallback=False: hb._Source(workbook, reason, URL)
        )
        with pytest.warns(FallbackWarning):
            df = hb.get_presentations_by_reason(allow_fallback=True)
        assert df["fallback_used"].all()

    def test_bulletin_without_the_tables_raises_instead_of_substituting(self, monkeypatch, tmp_path):
        _serve(monkeypatch, tmp_path, {"Contents": [["Jan - Mar 2026"]], "T2_3": [["2.3 Total allocations"]]})
        for getter in (
            hb.get_waiting_list_individuals,
            hb.get_waiting_list_individuals_by_district,
            hb.get_presentations_by_reason,
            hb.get_presentations_by_household_type,
            hb.get_acceptances_by_reason,
            hb.get_acceptances_by_household_type,
        ):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                with pytest.raises(NISRADataNotFoundError, match="no sheet titled"):
                    getter()


class TestCli:
    def test_list_tables_names_the_new_tables(self):
        result = CliRunner().invoke(cli, ["nisra", "housing-bulletin", "--format", "csv", "--list", "tables"])
        assert result.exit_code == 0
        for name in ("presentations-reason", "acceptances-household-type", "waiting-list-individuals"):
            assert name in result.output
