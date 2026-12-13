"""Offline tests for the ``is_total`` / ``level`` / ``is_unallocated`` columns that mark totals among categories.

Each fixture is built from a structure the source publishes explicitly (a ``Sub-total`` or ``Totals`` row, a
``Total`` column, a ``Northern Ireland`` row, a PxStat total category code), and each frame is summed by the rule
its docstring gives and reconciled to the published total.
"""

from __future__ import annotations

import pandas as pd
import pytest
from openpyxl import Workbook

from bolster.data_sources.dfc import personal_independence_payment as pip
from bolster.data_sources.dfe import higher_education_enrolments as enrolments
from bolster.data_sources.nisra import homelessness as h
from bolster.data_sources.nisra import housing_bulletin as hb
from bolster.data_sources.nisra import school_leavers
from tests.frames import ragged_frame
from tests.test_dfc_personal_independence_payment_integrity import _LGD_HEADER, _LGD_ROWS

# --- housing bulletin: supply sheets ---------------------------------------------------------------------------

SUPPLY = [
    ["Table 1.1 Social Housing Starts"],
    [],
    [None, None, "2023/24", "2024/25", "2025/26", "2025/26"],
    [None, None, None, None, "Apr-Jun", "Total"],
    ["Shared", "New Build", 5, 6, 1, 1],
    [None, "Rehabilitation", 1, 2, 0, 0],
    [None, "Sub-total", 6, 8, 1, 1],
    ["Self-Contained", "New Build", 10, 20, 3, 3],
    [None, "Off-the-Shelf", 4, 5, 1, 1],
    [None, "Sub-total", 14, 25, 4, 4],
    [None, "Totals", 20, 33, 5, 5],
    [None, None, None, None, None, None],
    [None, "Ignored", 99, 99, 99, 99],
]


class TestSupplySheetIsTotal:
    @pytest.fixture
    def starts(self):
        return hb._parse_supply_sheet(ragged_frame(SUPPLY), "starts")

    def test_flags_the_published_sub_total_and_totals_rows_only(self, starts):
        assert set(starts[starts["is_total"]]["housing_type"]) == {"Sub-total", "Totals"}
        assert not starts[~starts["is_total"]]["housing_type"].isin({"Sub-total", "Totals"}).any()
        assert starts["is_total"].dtype == bool

    def test_whole_frame_sum_double_counts_but_documented_rule_reconciles(self, starts):
        year = starts[(starts["financial_year"] == "2024/25") & (starts["period"] == "Total")]
        assert year["starts"].sum() == 2 * 33 + 33  # every dwelling counted three times
        parts = year[~year["is_total"]]["starts"].sum()
        published = year[year["housing_type"] == "Totals"]["starts"].iloc[0]
        assert parts == published == 33

    def test_each_tenure_sub_total_reconciles_to_its_parts(self, starts):
        year = starts[(starts["financial_year"] == "2023/24") & (starts["tenure"] != "All")]
        parts = year[~year["is_total"]].groupby("tenure")["starts"].sum().sort_index()
        published = year[year["housing_type"] == "Sub-total"].set_index("tenure")["starts"].sort_index()
        pd.testing.assert_series_equal(parts, published, check_names=False)

    def test_in_progress_year_quarters_are_flagged_too(self, starts):
        quarter = starts[(starts["financial_year"] == "2025/26") & (starts["period"] == "Apr-Jun")]
        assert quarter[quarter["is_total"]]["housing_type"].tolist() == ["Sub-total", "Sub-total", "Totals"]

    def test_original_columns_are_unchanged(self, starts):
        assert list(starts.columns) == ["financial_year", "period", "tenure", "housing_type", "starts", "is_total"]


# --- housing bulletin: by-reason / by-household-type tables ----------------------------------------------------

REASONS = [
    ["2.4  Households Presenting As Homeless By Reason"],
    [],
    [
        "Reason",
        "Domestic abuse",
        "Intimidation",
        "Intimidation: ASB",
        "Intimidation: Paramilitary",
        "Accommodation not reasonable",
        "ANR: Mental Health",
        "ANR: Overcrowding",
        "Total",
    ],
    [],
    ["2024-25"],
    ["Apr-Jun", 10, 7, 3, 4, 20, 12, 8, 37],
    ["Total", 10, 7, 3, 4, 20, 12, 8, 37],
]
HOUSEHOLD_TYPES = [
    ["2.5  Households Presenting As Homeless By Household Type"],
    [],
    [
        "Household Type",
        "Single males16-25 yrs",
        "Single males 26-59 yrs",
        "Single males Total",
        "Couples",
        "Total Households Presenting",
    ],
    [],
    ["2024-25"],
    ["Apr-Jun", 3, 4, 7, 5, 12],
]


class TestLevel:
    @pytest.fixture
    def reasons(self):
        return hb._parse_levelled_period_table(
            ragged_frame(REASONS), "reason", hb._classify_reason, "reason", "parent_reason"
        )

    @pytest.fixture
    def household_types(self):
        return hb._parse_levelled_period_table(
            ragged_frame(HOUSEHOLD_TYPES),
            "household type",
            hb._classify_household_type,
            "household_type",
            "parent_type",
        )

    def test_reason_levels_follow_the_classifier(self, reasons):
        quarter = reasons[reasons["period"] == "Apr-Jun"].set_index("reason")["level"].to_dict()
        assert quarter == {
            "Domestic abuse": "parent",
            "Intimidation": "parent",
            "Intimidation: ASB": "child",
            "Intimidation: Paramilitary": "child",
            "Accommodation not reasonable": "parent",
            "ANR: Mental Health": "child",
            "ANR: Overcrowding": "child",
            "Total": "total",
        }

    def test_level_agrees_with_the_parent_column(self, reasons):
        assert reasons["parent_reason"].notna().eq(reasons["level"] == "child").all()

    def test_parents_sum_to_the_published_total_and_children_to_their_parent(self, reasons):
        year = reasons[reasons["period"] == "Total"]
        assert year["households"].sum() == 37 + 27 + 37  # parents + children + total
        assert (
            year[year["level"] == "parent"]["households"].sum() == year[year["level"] == "total"]["households"].iloc[0]
        )
        children = year[year["level"] == "child"].groupby("parent_reason")["households"].sum()
        parents = year[year["level"] == "parent"].set_index("reason")["households"]
        assert children.to_dict() == parents[children.index].to_dict()

    def test_household_type_levels(self, household_types):
        levels = household_types.set_index("household_type")["level"].to_dict()
        assert levels == {
            "Single males 16-25 yrs": "child",
            "Single males 26-59 yrs": "child",
            "Single males": "parent",
            "Couples": "parent",
            "Total": "total",
        }
        parents = household_types[household_types["level"] == "parent"]["households"].sum()
        assert parents == household_types[household_types["level"] == "total"]["households"].iloc[0] == 12

    def test_the_unlevelled_parser_keeps_its_original_columns(self):
        table = hb._parse_period_table(ragged_frame(REASONS), "reason", hb._classify_reason, "reason", "parent_reason")
        assert list(table.columns) == ["financial_year", "period", "reason", "parent_reason", "households", "status"]


# --- homelessness individuals tables ---------------------------------------------------------------------------

LGDS = [
    "Antrim and Newtownabbey",
    "Ards and North Down",
    "Armagh City, Banbridge and Craigavon",
    "Belfast",
    "Causeway Coast and Glens",
    "Derry City and Strabane",
    "Fermanagh and Omagh",
    "Lisburn and Castlereagh",
    "Mid and East Antrim",
    "Mid Ulster",
    "Newry, Mourne and Down",
]
REASON = [
    ["1.1 Individuals presenting as homeless by reason"],
    ["Reason", "Domestic abuse", "Other", "Total"],
    ["2026-27", None, None, None],
    ["Apr-Sep", 10, 15, 25],
    ["Total", None, None, None],
]
DISTRICT = (
    [["1.2 Individuals presenting as homeless by local government district"]]
    + [[None, "2026/27"], [None, "Apr-Sep"]]
    + [["Local government district (LGD)", "Individuals presenting as homeless"]]
    + [[lgd, 10] for lgd in LGDS]
    + [["Northern Ireland", 110]]
)
LENGTH_OF_STAY = [
    ["3.3 Individuals in temporary accommodation by banded length of stay and accommodation type"],
    [None, None, "< 6 Months", "6 Months to < 12 Month", "Total"],
    [None, "HMO", 3, 1, 4],
    ["Oct", "Hotel\\B&B", 5, 0, 5],
    ["2026", "Total", 8, 1, 9],
]


def _workbook(path, sheets):
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return path


class TestHomelessnessIndividualsIsTotal:
    @pytest.fixture
    def workbook(self, tmp_path):
        return _workbook(tmp_path / "i.xlsx", {"A": REASON, "B": DISTRICT, "C": LENGTH_OF_STAY})

    def test_reason_total_column_is_flagged_and_categories_reconcile(self, workbook):
        df = h.parse_individuals_table(workbook, "presentations_by_reason")
        assert df.set_index("reason")["is_total"].to_dict() == {"Domestic abuse": False, "Other": False, "Total": True}
        assert df[~df["is_total"]]["individuals"].sum() == df[df["is_total"]]["individuals"].iloc[0] == 25

    def test_district_northern_ireland_row_is_the_total(self, workbook):
        df = h.parse_individuals_table(workbook, "presentations_by_district")
        assert df[df["is_total"]]["lgd"].tolist() == ["Northern Ireland"]
        assert df[~df["is_total"]]["individuals"].sum() == df[df["is_total"]]["individuals"].iloc[0] == 110

    def test_length_of_stay_flags_total_row_and_column(self, workbook):
        df = h.parse_individuals_table(workbook, "length_of_stay")
        flagged = df[df["is_total"]]
        assert set(zip(flagged["accommodation_type"], flagged["length_of_stay"], strict=True)) == {
            ("HMO", "Total"),
            ("Hotel\\B&B", "Total"),
            ("Total", "< 6 Months"),
            ("Total", "6 Months to < 12 Month"),
            ("Total", "Total"),
        }
        cells = df[~df["is_total"]]["individuals"].sum()
        assert (
            cells
            == df[(df["accommodation_type"] == "Total") & (df["length_of_stay"] == "Total")]["individuals"].iloc[0]
        )


# --- higher education enrolments ------------------------------------------------------------------------------


class TestEnrolmentsIsTotal:
    @pytest.fixture
    def table(self, tmp_path):
        rows = [
            ["Table 1: Example", None, None],
            [None, None, None],
            [None, "Group A", None],
            [None, "Location", None],
            ["Mode and Year", "X", "Y"],
            ["Full-time", None, None],
            ["2020/21", 10, 20],
            ["Part-time", None, None],
            ["2020/21", 1, 2],
            ["Total", None, None],
            ["2020/21", 11, 22],
            ["Source: Example", None, None],
        ]
        path = tmp_path / "t.xlsx"
        with pd.ExcelWriter(path) as writer:
            pd.DataFrame(rows).to_excel(writer, sheet_name="Sheet1", header=False, index=False)
        return enrolments._parse_wide_table(path, "Sheet1")

    def test_total_mode_is_flagged(self, table):
        assert table.set_index("mode")["is_total"].to_dict() == {"full_time": False, "part_time": False, "total": True}

    def test_modes_sum_to_the_published_total(self, table):
        numbers = [c for c in table.columns if c not in {"mode", "year", "is_total", "year_start"}]
        parts = table[~table["is_total"]][numbers].sum()
        total = table[table["is_total"]][numbers].iloc[0]
        assert parts.tolist() == total.tolist() == [11, 22]

    def test_validation_ignores_the_flag_column(self, table):
        assert enrolments.validate_data(table) is True
        flag_only = table[["mode", "year", "is_total"]]
        with pytest.raises(enrolments.DfEValidationError, match="No data columns"):
            enrolments.validate_data(flag_only)


# --- school leavers (PxStat) ----------------------------------------------------------------------------------


def _px(code_column, label_column, categories, geographies):
    rows = []
    for year in ("2023/24", "2024/25"):
        for geo_code, geo in geographies:
            for code, label, count in categories:
                for statistic, value in (("NumSL", count), ("PercSL", 100.0 * count / categories[0][2])):
                    rows.append(
                        {
                            "STATISTIC": statistic,
                            "Academic year": year,
                            "SETTLEMENT": geo_code,
                            "Settlement Label": geo,
                            code_column: code,
                            label_column: label,
                            "FSME": "all",
                            "Free school meal entitlement": "All persons",
                            "VALUE": value,
                        }
                    )
    return pd.DataFrame(rows)


class TestSchoolLeaversIsTotal:
    GEOGRAPHIES = [("N92000002", "Northern Ireland"), ("URBAN", "Urban")]

    def test_destination_total_leavers_flagged_by_code_and_destinations_add_to_it(self, monkeypatch):
        categories = [
            ("SchoolLeavers", "Total leavers", 100),
            ("destHE", "School leavers with destination: higher education", 60),
            ("destFE", "School leavers with destination: further education", 40),
        ]
        monkeypatch.setattr(
            school_leavers,
            "read_dataset",
            lambda matrix, force_refresh=False: _px("DESTINATION", "Destination Label", categories, self.GEOGRAPHIES),
        )
        df = school_leavers.get_latest_school_leavers("destination", "settlement")
        assert set(df[df["is_total"]]["category"]) == {"Total leavers"}
        assert df["is_total"].dtype == bool
        one_year = df[df["academic_year"] == "2024/25"]
        parts = one_year[~one_year["is_total"]].groupby("geography")["count"].sum()
        published = one_year[one_year["is_total"]].set_index("geography")["count"]
        pd.testing.assert_series_equal(parts, published, check_names=False)
        assert list(df.columns[:-2]) == [
            "academic_year",
            "year_ending",
            "geography_code",
            "geography",
            "category",
            "fsm_entitlement",
            "count",
            "percentage",
        ]

    def test_attainment_total_leavers_is_flagged_by_code_not_label(self, monkeypatch):
        categories = [
            ("SchoolLeavers", "total LEAVERS", 100),
            ("fivegcseatoc", "At least 5 GCSEs", 70),
        ]
        monkeypatch.setattr(
            school_leavers,
            "read_dataset",
            lambda matrix, force_refresh=False: _px("ATTAIN", "Attainment", categories, self.GEOGRAPHIES),
        )
        df = school_leavers.get_latest_school_leavers("attainment", "settlement")
        assert set(df[df["is_total"]]["category"]) == {"total LEAVERS"}
        assert set(df[~df["is_total"]]["category"]) == {"At least 5 GCSEs"}

    def test_equality_group_total_leavers(self, monkeypatch):
        rows = []
        for group in ("Sex - Female", "Sex - Male", "Northern Ireland"):
            for code, label, count in (("All", "Total leavers", 50), ("1", "At least 3 A-levels", 20)):
                for statistic in ("NumSL", "PercSL"):
                    rows.append(
                        {
                            "STATISTIC": statistic,
                            "Academic year": "2024/25",
                            "Equality group": group,
                            "ATTAIN": code,
                            "Attainment": label,
                            "VALUE": float(count),
                        }
                    )
        monkeypatch.setattr(school_leavers, "read_dataset", lambda matrix, force_refresh=False: pd.DataFrame(rows))
        df = school_leavers.get_attainment_by_equality_group()
        assert set(df[df["is_total"]]["category"]) == {"Total leavers"}
        assert df["is_total"].sum() == 3
        assert list(df.columns[-4:]) == ["count", "percentage", "is_total", "year_start"]


# --- PIP claims by district -----------------------------------------------------------------------------------


class TestPipIsUnallocated:
    @pytest.fixture
    def lgd(self):
        rows = [["Table 9: x"], ["at 31 August 2026"], _LGD_HEADER, *_LGD_ROWS]
        return pip.parse_lgd_table(rows, "2026-08")

    def test_not_listed_row_is_flagged(self, lgd):
        assert lgd[lgd["is_unallocated"]]["district"].tolist() == ["Not Listed"]
        assert lgd[lgd["is_unallocated"]]["lgd_name"].isna().all()
        assert lgd["lgd_name"][~lgd["is_unallocated"]].notna().all()

    def test_name_join_drops_not_listed_but_the_flag_reconciles_to_the_published_total(self, lgd):
        by_name = lgd.groupby("lgd_name")["total_claims"].sum().sum()
        published = lgd.attrs["published_total"]
        assert by_name == lgd[~lgd["is_unallocated"]]["total_claims"].sum()
        assert by_name + lgd[lgd["is_unallocated"]]["total_claims"].sum() == pytest.approx(published, rel=0.001)
        assert pip.validate_data(lgd)
