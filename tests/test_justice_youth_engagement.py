"""Tests for ``justice.youth_engagement``.

The offline tests build a small OpenDocument workbook in code that mirrors the published layout (a ``Worksheet N:``
title in the first cell, one-cell label rows above each block, ``[note N]`` markers, float age headers), so they need
no network. A single light live smoke test is marked ``integration``.
"""

import math

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.justice import youth_engagement as ye
from tests.frames import ragged_frame

YEARS = ["2023-24", "2024-25", "2025-26"]
PERIOD = "2023-24 to 2025-26"


def _title(number, text, period="2025-26", notes="[note 1]"):
    return [f"Worksheet {number}: {text} {period} {notes}"]


def _years(first, rows, share=False):
    header = [first, *YEARS, *(["2025-26 %"] if share else [])]
    return [header, *rows]


def _referrals(referred=(1189, 1084, 1082), other=(1999, 1515, 1437), awaiting=(168, 113, 195), total=None):
    total = total or tuple(a + b + c for a, b, c in zip(referred, other, awaiting, strict=True))
    return [
        _title(1, "Table 1a and 1b - Youth Engagement Referrals and Cases with Other Outcomes", PERIOD),
        ["This worksheet contains two tables."],
        ["Table 1a: Numbers of Youth Engagement Referrals and Cases with Other Outcomes"],
        *_years(
            "Referrals",
            [
                ["Referred for Youth Engagement", *referred],
                ["Other Outcomes", *other],
                ["Awaiting PPS decision", *awaiting],
                ["Total", *total],
            ],
        ),
        [],
        ["Table 1b: Percentage of Youth Engagement Referrals and Cases with Other Outcomes"],
        *_years("Referrals", [["Referred for Youth Engagement", 0.4, 0.4, 0.4], ["Total", 1.0, 1.0, 1.0]]),
    ]


def _gender(rows=None, labels=("Referred for Youth Engagement", "Other Outcomes", "Awaiting PPS decision")):
    rows = rows or [
        [labels[0], 301, 781, 1082],
        [labels[1], 386, 1051, 1437],
        [labels[2], 26, 169, 195],
        ["Total", 713, 2001, 2714],
    ]
    return [
        _title(
            2, "Table 2a and 2b - Youth Engagement Referrals and Cases with Other Outcomes by Gender", notes="[note 4]"
        ),
        ["This worksheet contains two tables."],
        ["Some cells refer to notes which can be found on the notes worksheet."],
        ["Table 2a: Numbers of Youth Engagement Referrals and Cases with Other Outcomes by gender"],
        ["Number of Cases", "Female", "Male [note 4]", "Total"],
        *rows,
        [],
        ["Table 2b: Percentage"],
        ["% Cases", "Female", "Male [note 4]", "Total"],
        ["Total", 0.263, 0.737, 1.0],
    ]


def _age_referrals(suitable=False):
    header = (
        ["Age at Offence", "Suitable", "Not Suitable (see Table 4)", "Awaiting PPS decision", "Total"]
        if suitable
        else [
            "Age at Offence",
            "Youth Engagement Referrals",
            "Other Outcomes (see Table 4)",
            "Awaiting PPS decision",
            "Total",
        ]
    )
    return [
        _title(3, "Table 3a, 3b and 3c - Referrals and outcomes by age group of young person at the date of offence"),
        ["This worksheet contains three tables."],
        ["Percentages may not sum to 100 due to rounding."],
        ["Table 3a: Number of referrals and cases by age group at date of offence"],
        header,
        ["10 - 13", 260, 226, 49, 535],
        [14, 217, 266, 19, 502],
        [15, 238, 290, 27, 555],
        [16, 200, 232, 32, 464],
        [17, 167, 423, 68, 658],
        ["Total", 1082, 1437, 195, 2714],
        [],
        ["Table 3b: Percentage of categories"],
        ["Age at Offence", "% Referred for Youth Engagement", "% Other Outcomes", "Total"],
        ["10 - 13", 0.24, 0.16, 0.2],
    ]


def _reasons(rows=None):
    rows = rows or [["Prosecution", 679], ["No Further Action", 742], ["Reason Unknown/other", 16], ["Total", 1437]]
    return [
        _title(4, "Table 4 - Reasons Cases Assessed for Other Outcomes"),
        ["This worksheet contains one table."],
        ["Other Outcomes", "Number of Cases", "% Cases"],
        *[[*row, 0.5] for row in rows],
    ]


CLINIC_ROWS = [
    ["No Further Action", 27, 38, 33],
    ["Informed Warning", 283, 181, 245],
    ["Restorative Caution", 198, 156, 142],
    ["Youth Conference", 545, 565, 520],
    ["Outcome Pending", 40, 50, 53],
    ["Removed Post Clinic (see Table 8)", 96, 93, 89],
    ["Other/unknown", 0, 1, 0],
    ["Total", 1189, 1084, 1082],
]


def _clinic(rows=None):
    rows = rows or CLINIC_ROWS
    return [
        _title(5, "Table 5 - Outcomes of Youth Engagement Clinics", PERIOD, "[note 1] [note 2] [note 6]"),
        ["This worksheet contains one table."],
        *_years("Outcome", [[*row, 0.1] for row in rows], share=True),
    ]


def _clinic_gender():
    rows = [
        ["No Further Action", 9, 24, 33],
        ["Informed Warning", 51, 194, 245],
        ["Restorative Caution", 40, 102, 142],
        ["Youth Conference", 146, 374, 520],
        ["Outcome Pending", 26, 27, 53],
        ["Removed Post Clinic (see Table 8)", 29, 60, 89],
        ["Other/unknown", 0, 0, 0],
        ["Total", 301, 781, 1082],
    ]
    return [
        _title(6, "Table 6a and 6b - Outcomes of Youth Engagement Clinics by Gender of Young Person Involved"),
        ["This worksheet contains two tables."],
        ["Some cells refer to notes which can be found on the notes worksheet."],
        ["Table 6a: Number of Outcomes of Youth Engagement Clinics by gender"],
        ["Number of Cases", "Female", "Male [note 4]", "Total"],
        *rows,
    ]


def _clinic_age():
    ages = ["10 - 13", 14.0, 15.0, 16.0, 17.0, "Total"]
    rows = [
        ["No Further Action", 8, 7, 7, 7, 4, 33],
        ["Informed Warning", 75, 48, 47, 41, 34, 245],
        ["Restorative Caution", 25, 25, 33, 27, 32, 142],
        ["Youth Conference", 123, 114, 121, 90, 72, 520],
        ["Outcome Pending", 8, 8, 19, 11, 7, 53],
        ["Removed Post Clinic (see Table 8)", 21, 15, 11, 24, 18, 89],
        ["Other/unknown", 0, 0, 0, 0, 0, 0],
        ["Total", 260, 217, 238, 200, 167, 1082],
    ]
    return [
        _title(
            7, "Table 7a and 7b - Outcomes of Youth Engagement Clinics by Age of Young Person at the date of offence"
        ),
        ["This worksheet contains two tables."],
        ["Percentages may not sum to 100 due to rounding."],
        ["Table 7a:  Outcomes by number of cases and age"],
        ["Number of cases", *ages],
        *rows,
    ]


def _removal(rows=None):
    rows = rows or [
        ["Did not attend", 3, 5, 9],
        ["Diversion refused", 8, 1, 7],
        ["Returned for PPS Decision", 85, 87, 73],
        ["Total", 96, 93, 89],
    ]
    return [
        _title(8, "Table 8 - Reason for removal from process post-clinic", PERIOD),
        ["This worksheet contains one table."],
        *_years("Outcome", [[*row, 0.1] for row in rows], share=True),
    ]


def _stages(stat_rows=None):
    def block(letter, stage, description, values):
        rows = stat_rows or [
            ["Median", *values[0]],
            ["80th Percentile", *values[1]],
            ["Minimum", *values[2]],
            ["Maximum", *values[3]],
        ]
        return [[f"Table 9{letter}: {stage} - {description}"], *_years(stage, rows), []]

    flat = ([17, 16, 16], [34, 34, 34], [0, 0, 0], [325, 411, 308])
    return [
        _title(9, "Table 9a, 9b, 9c and 9d - Length of Stages in the Youth Engagement Process (Days)", PERIOD),
        ["This worksheet contains four tables."],
        *block("a", "Stage 1", "Date accused informed to date file submitted to PPS", flat),
        *block(
            "b",
            "Stage 2",
            "Date file submitted to PPS to date of PPS decision",
            ([4, 4, 6], [25, 18, 32], [0, 0, 0], [317, 420, 376]),
        ),
        *block(
            "c",
            "Stage 3",
            "Date of PPS decision to date of clinic",
            ([28, 40, 41], [75, 115, 100], [0, 0, 0], [510, 461, 412]),
        ),
        *block(
            "d",
            "End to End",
            "Date accused informed to date of clinic",
            ([67, 77, 87], [133, 170, 164], [4, 1, 0], [541, 521, 489]),
        ),
    ]


def _legal():
    return [
        _title(10, "Table 10a and 10b - Cases with Legal representation at clinics", PERIOD, "[note 8] [note 10]"),
        ["This worksheet contains two tables."],
        ["Table 10a: Number of cases with legal representation at clinics"],
        *_years(
            "Number of Cases",
            [
                ["Legal representation attendance at clinic", 63, 60, 74],
                ["Legal advice obtained prior to clinic", 147, 156, 128],
                ["Legal representation offered, but declined by family", 649, 435, 416],
            ],
        ),
    ]


def _victim(cell="-"):
    return [
        _title(
            11,
            "Table 11  - Number and percentage of cases with victim/representative involvement – Restorative Cautions only",
            PERIOD,
            "[note 9]",
        ),
        ["This worksheet contains one table."],
        ["Some shorthand is used in this table, [z] = not applicable."],
        ["Table 11: Number and percentage of cases with victim/representative involvement at clinics"],
        ["Cases", *YEARS, "% cases in which there was a victim 2025-26"],
        ["Victim or their representative present", 11, 25, 3, 0.019],
        ["Victim views obtained & shared by Youth Diversion Officer", 95, 105, 96, 0.619],
        ["No Victim ", 98, 73, cell, "z"],
    ]


def _survey(number, who, question, rows):
    return [
        _title(
            number,
            f"Table {number} - YJA Youth Engagement Clinic Satisfaction Survey - {who} survey",
            notes="[note 10]",
        ),
        ["This worksheet contains one table."],
        [question, "Number", "%"],
        *[[*row, 0.5] for row in rows],
    ]


YOUNG = [["Yes", 187], ["No ", 0], ["Don't know", 1], ["Total", 188]]
PARENT = [["Yes", 177], ["No", 0], ["Don't know", 1], ["Total", 178]]


def _sheets(**overrides):
    sheets = {
        "Metadata": [["Youth Engagement Statistics for Northern Ireland 1 April 2025 to 31 March 2026"]],
        "Index": [["Table Index"], ["Metadata"]],
        "Notes": [["Notes"], ["Note number", "Note text"], ["note 1", "Tables 1 to 9 relate to cases."]],
        "1": _referrals(),
        "2": _gender(),
        "3": _age_referrals(),
        "4": _reasons(),
        "5": _clinic(),
        "6": _clinic_gender(),
        "7": _clinic_age(),
        "8": _removal(),
        "9": _stages(),
        "10": _legal(),
        "11": _victim(),
        "12": _survey(12, "Young Person", "The clinic helped me understand the choices", YOUNG),
        "13": _survey(13, "Parent/Carer", "The clinic helped me understand the choices for the young person", PARENT),
    }
    sheets.update(overrides)
    return sheets


def _write(path, sheets):
    with pd.ExcelWriter(path, engine="odf") as writer:
        for name, rows in sheets.items():
            ragged_frame(rows).to_excel(writer, sheet_name=name, header=False, index=False)
    return path


EDITIONS = pd.DataFrame(
    {
        "financial_year": ["2025/26", "2024/25"],
        "year_start": [2025, 2024],
        "url": ["https://x/publications/ye-2025-26", "https://x/publications/ye-2024-25"],
    }
)


def _offline(monkeypatch, path, calls=None):
    def fake_download(url, **kwargs):
        if calls is not None:
            calls.append((url, kwargs))
        return path

    monkeypatch.setattr(ye, "list_editions", lambda force_refresh=False: EDITIONS)
    monkeypatch.setattr(ye, "get_workbook_url", lambda year=None, force_refresh=False: "https://x/tables.ods")
    monkeypatch.setattr(ye, "download_file", fake_download)


@pytest.fixture
def workbook(tmp_path):
    return _write(tmp_path / "ye.ods", _sheets())


@pytest.fixture
def offline(monkeypatch, workbook):
    _offline(monkeypatch, workbook)


def _with(monkeypatch, tmp_path, **overrides):
    _offline(monkeypatch, _write(tmp_path / "x.ods", _sheets(**overrides)))


def _soup(hrefs):
    return BeautifulSoup("".join(f'<a href="{h}">link</a>' for h in hrefs), "html.parser")


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


class TestDiscovery:
    def test_editions_newest_first_skipping_bad_years(self, monkeypatch):
        hrefs = [
            "/publications/youth-engagement-statistics-northern-ireland-2023-24",
            "/publications/youth-engagement-statistics-northern-ireland-2025-26/",
            "/publications/youth-engagement-statistics-northern-ireland-2024-25",
            "/publications/youth-engagement-statistics-northern-ireland-2024-27",
            "/publications/youth-engagement-background-quality-report",
            "/publications/youth-engagement-statistics-northern-ireland-2024-25",
        ]
        monkeypatch.setattr(ye, "fetch_soup", lambda url, force_refresh=False: _soup(hrefs))
        out = ye.list_editions()
        assert out["financial_year"].tolist() == ["2025/26", "2024/25", "2023/24"]
        assert out["year_start"].tolist() == [2025, 2024, 2023]
        assert out["url"].iloc[0].startswith("https://www.justice-ni.gov.uk/publications/youth-engagement")

    def test_no_edition_and_unreachable_page(self, monkeypatch):
        monkeypatch.setattr(ye, "fetch_soup", lambda url, force_refresh=False: _soup(["/other"]))
        with pytest.raises(ye.YouthEngagementNotFoundError, match="links no edition"):
            ye.list_editions()

        def boom(url, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(ye, "fetch_soup", boom)
        with pytest.raises(ye.YouthEngagementNotFoundError, match="down"):
            ye.list_editions()

    def test_edition_selection(self, monkeypatch):
        monkeypatch.setattr(ye, "list_editions", lambda force_refresh=False: EDITIONS)
        assert ye._select_edition(None, False)["financial_year"] == "2025/26"
        assert ye._select_edition(2024, False)["financial_year"] == "2024/25"
        with pytest.raises(ye.YouthEngagementNotFoundError, match="2025/26, 2024/25"):
            ye._select_edition(2010, False)

    def test_workbook_url(self, monkeypatch):
        seen = []

        def links(url, file_extension, base_url=None, force_refresh=False):
            seen.append((url, file_extension, force_refresh))
            return [{"url": "https://x/a.ods", "text": "tables"}, {"url": "https://x/b.ods", "text": "other"}]

        monkeypatch.setattr(ye, "list_editions", lambda force_refresh=False: EDITIONS)
        monkeypatch.setattr(ye, "scrape_file_links", links)
        assert ye.get_workbook_url(2024, force_refresh=True) == "https://x/a.ods"
        assert seen == [("https://x/publications/ye-2024-25", ".ods", True)]

    def test_workbook_missing_or_unreachable(self, monkeypatch):
        monkeypatch.setattr(ye, "list_editions", lambda force_refresh=False: EDITIONS)
        monkeypatch.setattr(ye, "scrape_file_links", lambda *a, **k: [])
        with pytest.raises(ye.YouthEngagementNotFoundError, match="No ODS workbook"):
            ye.get_workbook_url()

        def boom(*args, **kwargs):
            raise OSError("down")

        monkeypatch.setattr(ye, "scrape_file_links", boom)
        with pytest.raises(ye.YouthEngagementNotFoundError, match="down"):
            ye.get_workbook_url()

    def test_force_refresh_and_year_reach_the_download(self, monkeypatch, workbook):
        calls = []
        _offline(monkeypatch, workbook, calls)
        urls = []
        monkeypatch.setattr(
            ye, "get_workbook_url", lambda year=None, force_refresh=False: urls.append((year, force_refresh)) or "u"
        )
        ye.get_referral_outcomes(year=2025, force_refresh=True)
        assert calls == [("u", {"force_refresh": True})]
        assert urls == [(2025, True)]


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


class TestTables:
    def test_referral_outcomes(self, offline):
        df = ye.get_referral_outcomes()
        assert list(df.columns) == ["financial_year", "year_start", "year_ending", "outcome", "cases", "is_total"]
        assert len(df) == 12
        latest = df[df["year_start"] == 2025].set_index("outcome")["cases"]
        assert latest.to_dict() == {
            "Referred for Youth Engagement": 1082,
            "Other Outcomes": 1437,
            "Awaiting PPS decision": 195,
            "Total": 2714,
        }
        assert (df["year_ending"] == df["year_start"] + 1).all()
        assert df["is_total"].sum() == 3

    def test_by_gender(self, offline):
        df = ye.get_referral_outcomes_by_gender()
        assert set(df["gender"]) == {"Female", "Male", "Total"}
        assert df["financial_year"].unique().tolist() == ["2025/26"]
        row = df[(df["outcome"] == "Awaiting PPS decision") & (df["gender"] == "Female")]
        assert row["cases"].iloc[0] == 26
        assert not row["is_total"].iloc[0]
        assert df[df["outcome"] == "Total"]["is_total"].all()

    def test_by_age_with_bounds(self, offline):
        df = ye.get_referral_outcomes_by_age()
        assert df["age_group"].unique().tolist() == ["10-13", "14", "15", "16", "17", "Total"]
        bounds = df.drop_duplicates("age_group").set_index("age_group")[["age_min", "age_max"]]
        assert bounds.loc["10-13"].tolist() == [10, 13]
        assert bounds.loc["16"].tolist() == [16, 16]
        assert bounds.loc["Total"].isna().all()
        assert (
            df[(df["age_group"] == "17") & (df["outcome"] == "Referred for Youth Engagement")]["cases"].iloc[0] == 167
        )

    def test_older_edition_labels_map_to_current_names(self, monkeypatch, tmp_path):
        older = _referrals()
        older[3][0] = "Referrals"
        for row in older:
            if row and row[0] == "Referred for Youth Engagement":
                row[0] = "Suitable for Youth Engagement"
            elif row and row[0] == "Other Outcomes":
                row[0] = "Not suitable for Youth Engagement"
        _with(monkeypatch, tmp_path, **{"1": older, "3": _age_referrals(suitable=True)})
        assert set(ye.get_referral_outcomes()["outcome"]) == {
            "Referred for Youth Engagement",
            "Other Outcomes",
            "Awaiting PPS decision",
            "Total",
        }
        assert "Other Outcomes" in set(ye.get_referral_outcomes_by_age()["outcome"])

    def test_other_outcome_reasons(self, offline):
        df = ye.get_other_outcome_reasons()
        assert df.set_index("reason")["cases"].to_dict() == {
            "Prosecution": 679,
            "No Further Action": 742,
            "Reason Unknown/other": 16,
            "Total": 1437,
        }

    def test_clinic_outcomes(self, offline):
        df = ye.get_clinic_outcomes()
        assert len(df) == 24
        assert "Removed Post Clinic" in set(df["outcome"])
        zero = df[(df["outcome"] == "Other/unknown") & (df["year_start"] == 2025)]["cases"].iloc[0]
        assert zero == 0 and not math.isnan(zero)

    def test_clinic_by_gender_and_age(self, offline):
        gender = ye.get_clinic_outcomes_by_gender()
        assert gender[(gender["outcome"] == "Youth Conference") & (gender["gender"] == "Male")]["cases"].iloc[0] == 374
        age = ye.get_clinic_outcomes_by_age()
        assert age["age_group"].unique().tolist() == ["10-13", "14", "15", "16", "17", "Total"]
        assert age[(age["outcome"] == "Total") & (age["age_group"] == "Total")]["cases"].iloc[0] == 1082

    def test_removal_reasons(self, offline):
        df = ye.get_removal_reasons()
        assert df[(df["reason"] == "Returned for PPS Decision") & (df["year_start"] == 2025)]["cases"].iloc[0] == 73

    def test_stage_durations(self, offline):
        df = ye.get_stage_durations()
        assert list(df.columns) == [
            "financial_year",
            "year_start",
            "year_ending",
            "stage",
            "stage_description",
            "statistic",
            "days",
        ]
        assert df["stage"].unique().tolist() == ["Stage 1", "Stage 2", "Stage 3", "End to End"]
        end = df[(df["stage"] == "End to End") & (df["statistic"] == "Median") & (df["year_start"] == 2025)]
        assert end["days"].iloc[0] == 87
        assert end["stage_description"].iloc[0] == "Date accused informed to date of clinic"

    def test_stage_statistics_out_of_order(self, monkeypatch, tmp_path):
        rows = [["Median", 5, 5, 5], ["80th Percentile", 4, 4, 4], ["Minimum", 0, 0, 0], ["Maximum", 9, 9, 9]]
        _with(monkeypatch, tmp_path, **{"9": _stages(rows)})
        with pytest.raises(ye.YouthEngagementValidationError, match="not in order"):
            ye.get_stage_durations()

    def test_stage_statistics_not_recognised_are_not_checked(self, monkeypatch, tmp_path):
        _with(monkeypatch, tmp_path, **{"9": _stages([["Mean", 5, 4, 3]])})
        assert set(ye.get_stage_durations()["statistic"]) == {"Mean"}

    def test_legal_representation_has_no_totals(self, offline):
        df = ye.get_legal_representation()
        assert "is_total" not in df
        assert df[df["representation"].str.startswith("Legal representation attendance")]["cases"].tolist() == [
            63,
            60,
            74,
        ]

    def test_victim_involvement_withheld_cell_is_nan(self, monkeypatch, tmp_path):
        _with(monkeypatch, tmp_path)
        df = ye.get_victim_involvement()
        assert set(df["involvement"]) == {
            "Victim or their representative present",
            "Victim views obtained & shared by Youth Diversion Officer",
            "No Victim",
        }
        none = df[(df["involvement"] == "No Victim") & (df["year_start"] == 2025)]["cases"].iloc[0]
        assert math.isnan(none)
        assert df[df["involvement"] == "No Victim"]["cases"].iloc[:2].tolist() == [98, 73]

    def test_surveys(self, offline):
        young = ye.get_clinic_survey()
        assert young["respondent"].unique().tolist() == ["young_person"]
        assert young.set_index("answer")["responses"].to_dict() == {"Yes": 187, "No": 0, "Don't know": 1, "Total": 188}
        parent = ye.get_clinic_survey("parent_carer")
        assert parent["responses"].iloc[-1] == 178 and parent["is_total"].iloc[-1]
        with pytest.raises(ValueError, match="respondent"):
            ye.get_clinic_survey("teacher")

    def test_survey_without_total_and_with_wrong_total(self, monkeypatch, tmp_path):
        _with(monkeypatch, tmp_path, **{"12": _survey(12, "Young Person", "Q", YOUNG[:3])})
        assert len(ye.get_clinic_survey()) == 3
        _with(monkeypatch, tmp_path, **{"12": _survey(12, "Young Person", "Q", [*YOUNG[:3], ["Total", 200]])})
        with pytest.raises(ye.YouthEngagementValidationError, match="answers sum to 188"):
            ye.get_clinic_survey()

    def test_list_tables(self, offline):
        df = ye.list_tables()
        assert df["sheet"].tolist() == [str(n) for n in range(1, 14)]
        assert df["title"].iloc[0] == "youth engagement referrals and cases with other outcomes"
        assert df["title"].iloc[4] == "outcomes of youth engagement clinics"


# ---------------------------------------------------------------------------
# Reconciliation and validation
# ---------------------------------------------------------------------------


class TestReconciliation:
    def test_consistency_checks_agree(self, offline):
        df = ye.get_consistency_checks()
        assert list(df.columns) == ["check", "left", "right", "agree"]
        assert len(df) == 3 * 2 + 8 + 3
        assert df["agree"].all()

    def test_consistency_checks_flag_a_disagreement(self, monkeypatch, tmp_path):
        reasons = [["Prosecution", 678], ["No Further Action", 742], ["Reason Unknown/other", 16], ["Total", 1436]]
        _with(monkeypatch, tmp_path, **{"4": _reasons(reasons)})
        df = ye.get_consistency_checks()
        bad = df[~df["agree"]]
        assert bad["check"].tolist() == ["2025/26: other outcomes (Table 1 vs Table 4)"]

    def test_parts_must_sum_to_total(self, monkeypatch, tmp_path):
        _with(monkeypatch, tmp_path, **{"1": _referrals(total=(3356, 2712, 2720))})
        with pytest.raises(ye.YouthEngagementValidationError, match="sum to 2714, not the total 2720"):
            ye.get_referral_outcomes()

    def test_withheld_part_skips_the_sum_check(self):
        df = pd.DataFrame(
            {
                "year_start": [2025, 2025, 2025],
                "outcome": ["A", "B", "Total"],
                "cases": [1.0, float("nan"), 50.0],
            }
        )
        ye._check_sums(df, "t", ("outcome",))
        df.loc[2, "cases"] = float("nan")
        df.loc[1, "cases"] = 2.0
        ye._check_sums(df, "t", ("outcome",))

    def test_period_in_title_must_match_the_edition(self, monkeypatch, tmp_path):
        stale = _referrals()
        stale[0] = _title(
            1, "Table 1a - Youth Engagement Referrals and Cases with Other Outcomes", "2022-23 to 2024-25"
        )
        _with(monkeypatch, tmp_path, **{"1": stale})
        with pytest.raises(ye.YouthEngagementValidationError, match="titled for 2024-25"):
            ye.get_referral_outcomes()

    def test_title_without_a_period(self, monkeypatch, tmp_path):
        undated = _age_referrals()
        undated[0] = ["Worksheet 3: Table 3a - Referrals and outcomes by age group of young person"]
        _with(monkeypatch, tmp_path, **{"3": undated})
        with pytest.raises(ye.YouthEngagementValidationError, match="no period"):
            ye.get_referral_outcomes_by_age()

    def test_year_columns_must_span_the_title(self, monkeypatch, tmp_path):
        short = _referrals()
        short[0] = _title(
            1, "Table 1a - Youth Engagement Referrals and Cases with Other Outcomes", "2022-23 to 2025-26"
        )
        _with(monkeypatch, tmp_path, **{"1": short})
        with pytest.raises(ye.YouthEngagementValidationError, match="do not span"):
            ye.get_referral_outcomes()

    def test_bad_year_header_and_no_year_header(self, monkeypatch, tmp_path):
        bad = _removal()
        bad[2][2] = "2024-27"
        _with(monkeypatch, tmp_path, **{"8": bad})
        with pytest.raises(ye.YouthEngagementValidationError, match="consecutive"):
            ye.get_removal_reasons()
        none = _removal()
        none[2] = ["Outcome", "A", "B", "C"]
        _with(monkeypatch, tmp_path, **{"8": none})
        with pytest.raises(ye.YouthEngagementValidationError, match="no financial-year columns"):
            ye.get_removal_reasons()

    def test_non_numeric_and_negative_cells(self, monkeypatch, tmp_path):
        _with(monkeypatch, tmp_path, **{"8": _removal([["Did not attend", "many", 5, 9], ["Total", 96, 93, 89]])})
        with pytest.raises(ye.YouthEngagementValidationError, match="non-numeric"):
            ye.get_removal_reasons()
        _with(monkeypatch, tmp_path, **{"8": _removal([["Did not attend", -3, 5, 9], ["Total", -3, 5, 9]])})
        with pytest.raises(ye.YouthEngagementValidationError, match="Negative"):
            ye.get_removal_reasons()

    def test_missing_ambiguous_and_unlabelled_tables(self, monkeypatch, tmp_path):
        sheets = _sheets()
        del sheets["4"]
        _offline(monkeypatch, _write(tmp_path / "a.ods", sheets))
        with pytest.raises(ye.YouthEngagementNotFoundError, match="no worksheet titled like Table 4"):
            ye.get_other_outcome_reasons()
        _with(monkeypatch, tmp_path, **{"14": _reasons()})
        with pytest.raises(ye.YouthEngagementNotFoundError, match="several worksheets"):
            ye.get_other_outcome_reasons()
        unlabelled = _referrals()
        unlabelled[2] = ["Table 9z: something else"]
        unlabelled[8] = ["Table 9y: something else"]
        _with(monkeypatch, tmp_path, **{"1": unlabelled})
        with pytest.raises(ye.YouthEngagementNotFoundError, match="no block labelled like Table 1"):
            ye.get_referral_outcomes()

    def test_a_sheet_with_two_blocks_where_one_is_expected(self, monkeypatch, tmp_path):
        two = _reasons() + [[], ["Other Outcomes", "Number of Cases"], ["Prosecution", 1]]
        _with(monkeypatch, tmp_path, **{"4": two})
        with pytest.raises(ye.YouthEngagementValidationError, match="holds 2 blocks"):
            ye.get_other_outcome_reasons()


def test_unit_helpers():
    assert ye._age_group("Unknown") == "Unknown"
    assert ye._age_group(14.0) == "14"
    assert ye._text("Male [note 4]") == "Male"
    assert ye._text("Removed Post Clinic (see Table 8)") == "Removed Post Clinic"
    assert ye._title_of(pd.DataFrame([["Notes"]])) is None
    assert ye._title_of(pd.DataFrame()) is None


# ---------------------------------------------------------------------------
# CLI and live
# ---------------------------------------------------------------------------


class TestCli:
    def test_csv_json_and_save(self, offline, tmp_path):
        runner = CliRunner()
        out = runner.invoke(cli, ["justice", "youth-engagement", "--format", "csv"])
        assert out.exit_code == 0 and "Referred for Youth Engagement" in out.output
        out = runner.invoke(
            cli, ["justice", "youth-engagement", "--format", "csv", "--table", "referrals-age", "--format", "json"]
        )
        assert out.exit_code == 0 and '"age_group":"10-13"' in out.output
        target = tmp_path / "out.json"
        out = runner.invoke(
            cli, ["justice", "youth-engagement", "--format", "csv", "--table", "tables", "--export", str(target)]
        )
        assert out.exit_code == 0 and target.exists()
        csv = tmp_path / "out.csv"
        out = runner.invoke(
            cli,
            [
                "justice",
                "youth-engagement",
                "--format",
                "csv",
                "--table",
                "checks",
                "--format",
                "json",
                "--export",
                str(csv),
            ],
        )
        assert out.exit_code == 0 and csv.exists()
        out = runner.invoke(
            cli,
            ["justice", "youth-engagement", "--format", "csv", "--table", "survey-parent-carer", "--export", str(csv)],
        )
        assert out.exit_code == 0 and "parent_carer" in csv.read_text()

    def test_unlisted_year_aborts(self, offline):
        result = CliRunner().invoke(cli, ["justice", "youth-engagement", "--format", "csv", "--period", "2010"])
        assert result.exit_code != 0


@pytest.mark.integration
def test_live_youth_engagement_smoke():
    try:
        df = ye.get_referral_outcomes()
        checks = ye.get_consistency_checks()
    except ye.YouthEngagementNotFoundError as e:
        pytest.skip(f"justice-ni.gov.uk unavailable: {e}")
    assert df["year_start"].nunique() >= 5
    assert df.groupby("outcome")["year_start"].apply(lambda years: years.is_monotonic_increasing).all()
    assert checks["agree"].all()
