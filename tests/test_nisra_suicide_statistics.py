"""Tests for the NISRA suicide statistics tables reader.

The workbook is built in code from the real sheet layouts (titles with note references, two-line titles,
header rows below the title block, withheld markers), so everything except the single smoke test is offline.
Sheet names are deliberately scrambled: tables are found by title.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pandas as pd
import pytest
from bs4 import BeautifulSoup
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import suicide_statistics as ss
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError
from bolster.utils.excel import ExcelFile
from bolster.utils.geography import LGDS

if TYPE_CHECKING:
    from pathlib import Path

YEARS = [2023, 2024, 2025]
TOTAL = {2023: 221, 2024: 290, 2025: 262}
MALE = {2023: 171, 2024: 230, 2025: 203}
FEMALE = {y: TOTAL[y] - MALE[y] for y in YEARS}
AGES = ["<20", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75+"]
TRUSTS = ["Belfast", "Northern", "South Eastern", "Southern", "Western"]
METHODS = ["Hanging", "Drug poisoning", "Other"]
NOTE_ROW = (
    "This sheet contains one table. The table title may refer to notes which can be found on the notes worksheet."
)
BACK_ROW = "Please press here to return to the worksheet containing the Table list."
SEX_HEADER = [
    "Registration Year",
    "Persons \nSuicide including Intentional Self-harm and Events of Undetermined Intent",
    "Persons \nThree-year rolling average",
    "Persons \nOf which: Intentional Self-harm",
    "Males \nSuicide including Intentional Self-harm and Events of Undetermined Intent",
    "Males \nOf which: Intentional Self-harm",
    "Females \nSuicide including Intentional Self-harm and Events of Undetermined Intent",
    "Females \nOf which: Intentional Self-harm",
]


def split(total: int, parts: int) -> list[int]:
    base, extra = divmod(total, parts)
    return [base + 1] * extra + [base] * (parts - extra)


def block(totals: dict[str, int], parts: int) -> dict[str, list[int]]:
    """Per-category ``[total, *parts]`` rows plus an ``All`` row that is their element-wise sum."""
    rows = {name: [total, *split(total, parts)] for name, total in totals.items()}
    rows["All"] = [sum(column) for column in zip(*rows.values(), strict=True)]
    return rows


def sheet(title: list[str], header: list[object], body: list[list[object]]) -> list[list[object]]:
    """A table sheet whose header row is always row 4: a one-line title gets the publisher's freeze-panes line."""
    lines = title if len(title) > 1 else [*title, "Freeze panes are turned on."]
    return [*([t] for t in lines), [NOTE_ROW], [BACK_ROW], header, *body]


def sex_measure_rows(year_label: str, years: list[int], missing_average: int = 1) -> list[list[object]]:
    body = []
    for i, y in enumerate(years):
        average = ".." if i < missing_average else round(TOTAL[y] - 10 + 0.123, 3)
        body.append([y, TOTAL[y], average, TOTAL[y] - 10, MALE[y], MALE[y] - 5, FEMALE[y], FEMALE[y] - 5])
    return sheet(
        ["Number of Suicides [notes 1, 3 and 4] Registered in Northern Ireland by Sex, 2023-2025"],
        [year_label, *SEX_HEADER[1:]],
        body,
    )


def tables() -> dict[str, list[list[object]]]:
    """Every table of the workbook, keyed by the key the module uses for its title."""
    out: dict[str, list[list[object]]] = {}
    out["sex"] = sex_measure_rows("Registration Year", YEARS)
    body: list[list[object]] = []
    trust_body: list[list[object]] = []
    for y in YEARS:
        for name, row in block({"Male": MALE[y], "Female": FEMALE[y]}, 13).items():
            body.append([y, name, *row])
        for name, row in block({"Male": MALE[y], "Female": FEMALE[y]}, 5).items():
            trust_body.append([y, name, *row])
    out["age"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Sex and Age, 2023-2025",
            "Freeze panes are turned on.",
        ],
        ["Registration Year", "Sex", "Total", *AGES],
        body,
    )
    out["trust"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Health and Social Care Trust and Sex, 2023-2025"
        ],
        ["Registration Year", "Sex", "Total", *TRUSTS],
        trust_body,
    )
    marital = []
    for y in YEARS:
        parts = split(TOTAL[y], 4)
        marital.append([y, "Number of Suicides", TOTAL[y], *parts])
        marital.append([y, f"Crude Mortality Rate ({2021} Population)", 17.31, 25.3, 10.9, 30.7, 6.2])
    out["marital"] = sheet(
        [
            "Number and Crude Mortality Rate [note 5] per 100,000 Population aged 16+ [note 5] for Suicides [notes 1, 2 and 3] ",
            "Registered in Northern Ireland by Marital Status [note 6], 2023-2025",
        ],
        ["Registration Year", "Number and Rate", "Total", "Single", "Married", "Divorced", "Widowed"],
        marital,
    )
    out["rates"] = sheet(
        [
            "Suicide Rate and Age-Standardised Mortality Rate (ASMR) [note 7] per 100,000 Population for ",
            "Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Sex, 2023-2025",
        ],
        ["Registration Year", "Suicide Rate", "Male", "Female", "ASMR - Total", "ASMR-Male", "ASMR-Female"],
        [[y, 13.64, 21.3, 6.0, 15.8123456, 24.9, 7.0] for y in YEARS],
    )
    matrix = []
    for y in YEARS:
        earlier = TOTAL[y] - 100 - 10
        cells = [earlier, 0, 0, 100, 10] if y == 2025 else [earlier, 0, 100, 10, 0]
        matrix.append([y, TOTAL[y], *cells, 140 + y - 2023])
    out["occurrence_matrix"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Year of Registration and Year of Occurrence [note 8], and Median Time between Occurrence",
            "and Registration [note 9], 2023-2025",
        ],
        [
            "Registration Year",
            "Number of Suicides",
            "Prior to 2005",
            2022.0,
            2023.0,
            2024.0,
            2025.0,
            "Median time taken to register (days)",
        ],
        [[y, TOTAL[y], *cells, med] for y, _, *cells, med in matrix],
    )
    names = [d.short_name for d in LGDS]
    lgd_body = [[name, *[split(TOTAL[y], 11)[i] for y in YEARS]] for i, name in enumerate(names)]
    lgd_body.append(["Northern Ireland", *[TOTAL[y] for y in YEARS]])
    out["lgd"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Local Government District, 2023-2025"
        ],
        ["District Council", *[float(y) for y in YEARS]],
        lgd_body,
    )
    out["trust_rates"] = [
        [
            "Number of Suicides [notes 1, 2 and 3] Registered , Suicide Rate and Age-Standardised Mortality Rate (ASMR) [note 7] per 100,000 Population"
        ],
        ["for Suicides Registered in Northern Ireland by Health and Social Care Trust [note 10], 2023-2025"],
        ["This sheet has no contents, as explained below."],
        [BACK_ROW],
        ["A complete series of population data is currently unavailable at Health and Social Care Trust level."],
    ]
    constituencies = ["Belfast East", "Belfast North", "Foyle"]
    out["constituency"] = sheet(
        [
            "Number of Suicides  [notes 1, 2 and 3] Registered in Northern Ireland by Parliamentary Constituency, 2023-2025"
        ],
        ["Parliamentary Constituency", *[float(y) for y in YEARS]],
        [[c, *[split(TOTAL[y], 3)[i] for y in YEARS]] for i, c in enumerate(constituencies)]
        + [["Northern Ireland", *[TOTAL[y] for y in YEARS]]],
    )
    classes = [
        "Belfast Metropolitan Urban Area",
        "East - Rural",
        "East - Urban",
        "West - Rural",
        "West - Urban",
        "Total Rural",
        "Total Urban",
    ]
    out["urban_rural"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Urban Rural Classification 2023-2025"
        ],
        ["Urban Rural Classification", *[float(y) for y in YEARS]],
        [[c, *[split(TOTAL[y], 7)[i] for y in YEARS]] for i, c in enumerate(classes)],
    )
    quintiles = [
        "Quintile 1 - most deprived",
        "Quintile 2",
        "Quintile 3",
        "Quintile 4",
        "Quintile 5 - least deprived",
        "Total",
    ]
    out["deprivation"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by NI Multiple Deprivation Measure (2017), 2023-2025"
        ],
        ["Registration Year", *quintiles],
        [[y, *split(TOTAL[y], 5), TOTAL[y]] for y in YEARS],
    )
    out["deprivation_rates"] = sheet(
        [
            "Age-Standardised Mortality Rate (ASMR) [note 7] per 100,000 Population for Suicides [notes 1, 2 and 3] Registered  ",
            "in Northern Ireland by NI Multiple Deprivation Measure (2017), 2023-2025 [note 11]",
        ],
        ["Registration Year", *quintiles[:5]],
        [[2023, 20.84, 13.9, 10.6, 13.3, 8.9], [2024, "-", "-", "-", "-", "-"], [2025, "-", "-", "-", "-", "-"]],
    )
    method_sex_body: list[list[object]] = []
    per_year = {}
    for y in YEARS:
        male = dict(zip(METHODS, split(MALE[y], 3), strict=True))
        female = dict(zip(METHODS, split(FEMALE[y], 3), strict=True))
        per_year[y] = {"Male": male, "Female": female}
    for sex in ("All", "Male", "Female"):
        for method in ("All", *METHODS):
            row: list[object] = [sex, method]
            for y in YEARS:
                m, f = per_year[y]["Male"], per_year[y]["Female"]
                parts = {"Male": m, "Female": f, "All": {k: m[k] + f[k] for k in METHODS}}[sex]
                row.append(sum(parts.values()) if method == "All" else parts[method])
            method_sex_body.append(row)
    out["method_sex"] = sheet(
        ["Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Method [note 12] and Sex, 2023-2025"],
        ["Sex", "Method of suicide", *[float(y) for y in YEARS]],
        method_sex_body,
    )
    age_body: list[list[object]] = []
    method_trust_body: list[list[object]] = []
    for y in YEARS:
        totals = dict(zip(METHODS, split(TOTAL[y], 3), strict=True))
        for name, row in block(totals, 13).items():
            age_body.append([y, name, *row])
        for name, row in block(totals, 5).items():
            method_trust_body.append([y, name, *row])
    out["method_age"] = sheet(
        ["Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Method [note 12] and Age, 2023-2025"],
        ["Registration Year", "Method of suicide", "Total", *AGES],
        age_body,
    )
    out["method_trust"] = sheet(
        [
            "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Method [note 12] and Health and Social Care Trust, 2023-2025"
        ],
        ["Registration Year", "Method of suicide", "Total", *TRUSTS],
        method_trust_body,
    )
    occurring = sex_measure_rows("Occurrence Year", YEARS[:2], missing_average=0)
    occurring[0] = ["Number of Suicides [notes 1, 3 and 4] Occurring in Northern Ireland by Sex, 2023-2024 [note 8]"]
    out["occurring"] = occurring
    out["occurring_rates"] = sheet(
        [
            "Age-Standardised Mortality Rate (ASMR) [note 7] per 100,000 Population for Suicides [note 1 and note 3] Registered and Occurring",
            "in Northern Ireland by Sex, 2023-2025 [note 8]",
        ],
        [
            "Year",
            "Registration Year",
            "Registration-Male",
            "Registration - Female",
            "Occurrence Year",
            "Occurrence-Male",
            "Occurrence-Female",
        ],
        [[2023, 13.3, 20.9, 5.9, 15.4, 23.9, 7.2], [2025, 15.8, 24.9, 7.0, "-", "-", "-"]],
    )
    return out


COVER = [["Suicides in Northern Ireland, 2025"], ["Data presented in this spreadsheet is final."]]
GUIDANCE = [
    ["Guidelines on the use and reporting of data on suicide registrations"],
    [None],
    ["Box 1", "Codes", "Notes"],
]
NOTES = [["Notes related to the data in this spreadsheet"], ["Note 1", "In the UK, in considering suicide events..."]]
CORRECTION = [["CORRECTION NOTICE 19/11/26"], ["An error was identified in Table 16."]]


def write_workbook(path: Path, overrides: dict[str, list[list[object]] | None] | None = None, cover=COVER) -> Path:
    content = tables()
    for key, rows in (overrides or {}).items():
        if rows is None:
            del content[key]
        else:
            content[key] = rows
    sheets: dict[str, list[list[object]]] = {
        "Cover_Sheet": cover,
        "Guidance": GUIDANCE,
        "Blank": [[None]],
        "Notes": NOTES,
        "Correction Notice": CORRECTION,
    }
    for i, rows in enumerate(content.values()):
        sheets[f"Table{(i + 3) % 17 + 1}"] = rows
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, rows in sheets.items():
            width = max(len(r) for r in rows)
            pd.DataFrame([[*r, *([None] * (width - len(r)))] for r in rows]).to_excel(
                writer, sheet_name=name, header=False, index=False
            )
    return path


@pytest.fixture
def workbook(tmp_path, monkeypatch):
    """Point the module at a built workbook, with ``overrides`` applied by calling the returned function."""

    def install(**overrides):
        path = write_workbook(tmp_path / "w.xlsx", overrides or None)
        monkeypatch.setattr(
            ss, "get_publication_url", lambda year=None, force_refresh=False: (2025, "https://x/w.xlsx")
        )
        monkeypatch.setattr(ss, "load_workbook", lambda url, download_file, **k: ExcelFile(path))
        return path

    install()
    return install


class TestTitles:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (
                "Number of Suicides [notes 1, 2 and 3] Registered in Northern Ireland by Sex, 2005-2025",
                "number of suicides registered in northern ireland by sex",
            ),
            (
                "Suicides Registered, Suicide Rate [note 7] per 100,000 Population",
                "suicides registered, suicide rate per 100,000 population",
            ),
            ("Registered , Suicide Rate", "registered, suicide rate"),
            ("by Urban Rural Classification 2015-2025", "by urban rural classification"),
            (
                "by NI Multiple Deprivation Measure (2017), 2005-2025 [note 11]",
                "by ni multiple deprivation measure (2017)",
            ),
            ("Occurring in Northern Ireland by Sex, 2004-2024 [note 8]", "occurring in northern ireland by sex"),
        ],
    )
    def test_normalise(self, raw, expected):
        assert ss._normalise_title(raw) == expected

    def test_every_table_found_by_title_despite_scrambled_sheet_names(self, workbook):
        edition = ss._open(None, False)
        assert edition.year == 2025
        for key in ss._TITLES:
            assert not ss._table(edition, key).empty

    def test_missing_table(self, workbook):
        workbook(lgd=None)
        with pytest.raises(NISRADataNotFoundError, match="found 0"):
            ss.get_suicides_by_lgd()

    def test_ambiguous_table(self, workbook, tmp_path, monkeypatch):
        rows = tables()["lgd"]
        path = write_workbook(tmp_path / "dup.xlsx")
        with pd.ExcelWriter(path, engine="openpyxl", mode="a") as writer:
            pd.DataFrame([[*r, *([None] * (len(rows[4]) - len(r)))] for r in rows]).to_excel(
                writer, sheet_name="Copy", header=False, index=False
            )
        monkeypatch.setattr(ss, "load_workbook", lambda url, download_file, **k: ExcelFile(path))
        with pytest.raises(NISRADataNotFoundError, match="found 2"):
            ss.get_suicides_by_lgd()

    def test_workbook_for_another_year_is_refused(self, workbook, tmp_path, monkeypatch):
        path = write_workbook(tmp_path / "other.xlsx", cover=[["Suicides in Northern Ireland, 2024"]])
        monkeypatch.setattr(ss, "load_workbook", lambda url, download_file, **k: ExcelFile(path))
        with pytest.raises(NISRAValidationError, match="2024"):
            ss.get_suicides_by_sex()

    def test_workbook_without_cover_is_refused(self, workbook, tmp_path, monkeypatch):
        path = write_workbook(tmp_path / "nocover.xlsx", cover=[["Something else"]])
        monkeypatch.setattr(ss, "load_workbook", lambda url, download_file, **k: ExcelFile(path))
        with pytest.raises(NISRAValidationError, match="None"):
            ss.get_suicides_by_sex()


class TestCells:
    @pytest.mark.parametrize("marker", ["-", "–", "..", "…", " - "])
    def test_withheld_is_nan(self, marker):
        assert pd.isna(ss._count(marker, "x"))

    def test_blank_is_nan_and_numbers_pass(self):
        assert pd.isna(ss._count(float("nan"), "x"))
        assert pd.isna(ss._count(None, "x"))
        assert ss._count(0, "x") == 0.0
        assert ss._count(12.5, "x") == 12.5

    def test_text_and_negative_raise(self):
        with pytest.raises(NISRAValidationError, match="non-numeric"):
            ss._count("n/a", "here")
        with pytest.raises(NISRAValidationError, match="Negative"):
            ss._count(-1, "here")

    @pytest.mark.parametrize("value", [2015, 2015.0, "2015", " 2015.0 "])
    def test_year_accepts(self, value):
        assert ss._year(value, "x") == 2015

    @pytest.mark.parametrize("value", ["abc", 2015.5, 1800, 3000, None, float("nan"), float("inf")])
    def test_year_rejects(self, value):
        with pytest.raises(NISRAValidationError, match="Expected a year"):
            ss._year(value, "x")


class TestSex:
    def test_shape_and_values(self, workbook):
        df = ss.get_suicides_by_sex()
        assert list(df.columns) == [
            "registration_year",
            "sex",
            "suicides",
            "intentional_self_harm",
            "three_year_rolling_average",
        ]
        assert len(df) == 9
        all_2025 = df[(df.registration_year == 2025) & (df.sex == "All")].iloc[0]
        assert (all_2025.suicides, all_2025.intentional_self_harm) == (262, 252)
        assert all_2025.three_year_rolling_average == 252.1  # published 252.123, shown to one decimal place
        assert ss.validate_data(df)

    def test_unpublished_average_is_nan_not_zero(self, workbook):
        df = ss.get_suicides_by_sex()
        first = df[(df.registration_year == 2023) & (df.sex == "All")].iloc[0]
        assert pd.isna(first.three_year_rolling_average)
        assert df[df.sex != "All"].three_year_rolling_average.isna().all()

    def test_sexes_must_add_up(self, workbook):
        rows = tables()["sex"]
        rows[-1][4] += 1
        workbook(sex=rows)
        with pytest.raises(NISRAValidationError, match="Table 1"):
            ss.get_suicides_by_sex()

    @pytest.mark.parametrize(
        ("index", "text", "match"),
        [
            (1, "Everyone \nSuicide including x", "unexpected column"),
            (1, "Persons \nSomething else", "unexpected column"),
            (2, "Persons \nSuicide including Again", "appears twice"),
        ],
    )
    def test_bad_columns(self, workbook, index, text, match):
        rows = tables()["sex"]
        rows[4][index] = text
        workbook(sex=rows)
        with pytest.raises(NISRAValidationError, match=match):
            ss.get_suicides_by_sex()

    def test_missing_sex_measure(self, workbook):
        rows = [r[:6] for r in tables()["sex"]]
        workbook(sex=rows)
        with pytest.raises(NISRAValidationError, match="no suicides column for Female"):
            ss.get_suicides_by_sex()

    def test_header_row_missing(self, workbook):
        rows = tables()["sex"]
        rows[4][0] = "Year"
        workbook(sex=rows)
        with pytest.raises(NISRAValidationError, match="no header row"):
            ss.get_suicides_by_sex()

    def test_no_data_rows(self, workbook):
        workbook(sex=tables()["sex"][:5])
        with pytest.raises(NISRAValidationError, match="no data"):
            ss.get_suicides_by_sex()

    def test_occurring_disagreement_is_kept_and_warned(self, workbook, caplog):
        rows = tables()["occurring"]
        rows[-1][1] += 1
        workbook(occurring=rows)
        with caplog.at_level(logging.WARNING):
            df = ss.get_suicides_by_occurrence()
        assert "kept as published" in caplog.text
        assert df[(df.occurrence_year == 2024) & (df.sex == "All")].suicides.iloc[0] == TOTAL[2024] + 1

    def test_occurring_shape(self, workbook):
        df = ss.get_suicides_by_occurrence()
        assert df.occurrence_year.tolist()[::3] == [2023, 2024]
        assert df.three_year_rolling_average.notna().any()


class TestCategoryTables:
    def test_age(self, workbook):
        df = ss.get_suicides_by_sex_and_age()
        assert set(df.age_band) == {"Total", *AGES}
        assert set(df.sex) == {"All", "Male", "Female"}
        assert len(df) == 3 * 3 * 14
        assert ss.validate_data(df)

    def test_age_parts_must_add_up(self, workbook):
        rows = tables()["age"]
        rows[5][4] += 1
        workbook(age=rows)
        with pytest.raises(NISRAValidationError, match="Table 2"):
            ss.get_suicides_by_sex_and_age()

    def test_blank_cell_is_nan_and_skips_the_sum_check(self, workbook):
        rows = tables()["method_age"]
        rows[5][4] = None
        workbook(method_age=rows)
        df = ss.get_suicides_by_method_and_age()
        assert df.suicides.isna().sum() == 1

    def test_wrong_category_column(self, workbook):
        rows = tables()["age"]
        rows[4][1] = "Gender"
        workbook(age=rows)
        with pytest.raises(NISRAValidationError, match="expected column 2"):
            ss.get_suicides_by_sex_and_age()

    def test_no_value_columns(self, workbook):
        rows = [r[:2] for r in tables()["age"]]
        workbook(age=rows)
        with pytest.raises(NISRAValidationError, match="no value columns"):
            ss.get_suicides_by_sex_and_age()

    def test_trust_codes(self, workbook):
        df = ss.get_suicides_by_hsc_trust()
        pairs = set(zip(df.hsct_code, df.hsc_trust, strict=True))
        assert pairs == {
            (ss.NI_CODE, "Total"),
            ("BHSCT", "Belfast"),
            ("NHSCT", "Northern"),
            ("SEHSCT", "South Eastern"),
            ("SHSCT", "Southern"),
            ("WHSCT", "Western"),
        }
        assert ss.validate_data(df)

    def test_unknown_trust(self, workbook):
        rows = tables()["trust"]
        rows[4][3] = "Central"
        workbook(trust=rows)
        with pytest.raises(NISRAValidationError, match="Central"):
            ss.get_suicides_by_hsc_trust()

    def test_trust_sexes_must_add_up(self, workbook):
        rows = tables()["trust"]
        rows[-1][3] += 1
        workbook(trust=rows)
        with pytest.raises(NISRAValidationError, match="Table 7"):
            ss.get_suicides_by_hsc_trust()

    def test_method_by_trust_and_age(self, workbook):
        trust = ss.get_suicides_by_method_and_hsc_trust()
        assert set(trust.method) == {"All", *METHODS}
        assert ss.validate_data(trust)
        age = ss.get_suicides_by_method_and_age()
        assert set(age.method) == {"All", *METHODS}
        assert ss.validate_data(age)

    def test_method_by_age_methods_must_add_up(self, workbook):
        rows = tables()["method_age"]
        rows[6][2] += 1
        workbook(method_age=rows)
        with pytest.raises(NISRAValidationError, match="Table 14"):
            ss.get_suicides_by_method_and_age()


class TestWideTables:
    def test_lgd_codes_and_names(self, workbook):
        df = ss.get_suicides_by_lgd()
        assert set(df.lgd_code) == {d.code for d in LGDS} | {ss.NI_CODE}
        assert df[df.lgd_code == "N09000002"].lgd.iloc[0] == "Armagh City, Banbridge and Craigavon"
        assert df[df.lgd_code == ss.NI_CODE].lgd.iloc[0] == "Northern Ireland"
        assert ss.validate_data(df)

    def test_unrecognised_district(self, workbook):
        rows = tables()["lgd"]
        rows[5][0] = "Atlantis"
        workbook(lgd=rows)
        with pytest.raises(NISRAValidationError, match="Atlantis"):
            ss.get_suicides_by_lgd()

    def test_districts_must_add_up(self, workbook):
        rows = tables()["lgd"]
        rows[5][1] += 1
        workbook(lgd=rows)
        with pytest.raises(NISRAValidationError, match="Table 6"):
            ss.get_suicides_by_lgd()

    def test_years_must_be_consecutive(self, workbook):
        rows = tables()["lgd"]
        rows[4][3] = 2026.0
        workbook(lgd=rows)
        with pytest.raises(NISRAValidationError, match="consecutive"):
            ss.get_suicides_by_lgd()

    def test_spacer_rows_and_trailing_header_cells_are_ignored(self, workbook):
        rows = tables()["lgd"]
        rows[4] = [*rows[4], None, "stray"]
        rows.insert(5, [None])
        workbook(lgd=rows)
        df = ss.get_suicides_by_lgd()
        assert len(df) == 12 * 3

    def test_no_year_columns(self, workbook):
        workbook(lgd=[r[:1] for r in tables()["lgd"]])
        with pytest.raises(NISRAValidationError, match="consecutive"):
            ss.get_suicides_by_lgd()

    def test_wrong_label_column(self, workbook):
        rows = tables()["lgd"]
        rows[4][0] = "Council"
        workbook(lgd=rows)
        with pytest.raises(NISRAValidationError, match="no header row"):
            ss.get_suicides_by_lgd()

    def test_second_label_column_checked(self, workbook):
        rows = tables()["method_sex"]
        rows[4][1] = "Cause"
        workbook(method_sex=rows)
        with pytest.raises(NISRAValidationError, match="expected column 2"):
            ss.get_suicides_by_method_and_sex()

    def test_no_data_rows(self, workbook):
        workbook(lgd=tables()["lgd"][:5])
        with pytest.raises(NISRAValidationError, match="no data rows"):
            ss.get_suicides_by_lgd()

    def test_constituency_and_urban_rural(self, workbook):
        constituency = ss.get_suicides_by_constituency()
        assert set(constituency.constituency) == {"Belfast East", "Belfast North", "Foyle", "Northern Ireland"}
        assert ss.validate_data(constituency)
        urban = ss.get_suicides_by_urban_rural()
        assert {"Total Rural", "Total Urban"} <= set(urban.urban_rural)
        assert ss.validate_data(urban)

    def test_constituencies_must_add_up(self, workbook):
        rows = tables()["constituency"]
        rows[5][1] += 1
        workbook(constituency=rows)
        with pytest.raises(NISRAValidationError, match="Table 9"):
            ss.get_suicides_by_constituency()

    def test_method_and_sex(self, workbook):
        df = ss.get_suicides_by_method_and_sex()
        assert len(df) == 3 * 4 * 3
        assert ss.validate_data(df)

    def test_method_and_sex_disagreement_is_kept_and_warned(self, workbook, caplog):
        rows = tables()["method_sex"]
        rows[5][2] += 1
        rows[6][2] += 1
        workbook(method_sex=rows)
        with caplog.at_level(logging.WARNING):
            df = ss.get_suicides_by_method_and_sex()
        assert "kept as published" in caplog.text
        assert len(df) == 36

    def test_method_and_sex_methods_must_add_up(self, workbook):
        rows = tables()["method_sex"]
        rows[5][2] += 1
        workbook(method_sex=rows)
        with pytest.raises(NISRAValidationError, match="Table 13"):
            ss.get_suicides_by_method_and_sex()


class TestDeprivation:
    def test_counts(self, workbook):
        df = ss.get_suicides_by_deprivation()
        assert set(df.quintile) >= {"Quintile 1 - most deprived", "Quintile 5 - least deprived", "Total"}
        assert ss.validate_data(df)

    def test_counts_must_add_up(self, workbook):
        rows = tables()["deprivation"]
        rows[5][1] += 1
        workbook(deprivation=rows)
        with pytest.raises(NISRAValidationError, match="Table 11"):
            ss.get_suicides_by_deprivation()

    def test_rates_not_published_are_nan_not_zero(self, workbook):
        df = ss.get_suicide_rates_by_deprivation()
        assert df[df.registration_year == 2023].asmr.notna().all()
        assert df[df.registration_year >= 2024].asmr.isna().all()
        assert df.asmr.iloc[0] == 20.8


class TestRates:
    def test_marital_status(self, workbook):
        df = ss.get_suicides_by_marital_status()
        assert set(df.marital_status) == {"Total", "Single", "Married", "Divorced", "Widowed"}
        assert set(df.population_year) == {2021}
        assert df.crude_rate_per_100000.iloc[0] == 17.3
        assert ss.validate_data(df)

    @pytest.mark.parametrize(
        ("edit", "match"),
        [
            (lambda r: r[4].__setitem__(1, "Rate"), "expected column 2"),
            (lambda r: r[5].__setitem__(1, "Something"), "unexpected row label"),
            (lambda r: r[6].__setitem__(1, "Crude Mortality Rate"), "no population year"),
            (lambda r: r.pop(), "do not cover the same years"),
            (lambda r: r[5].__setitem__(2, 1), "Table 3"),
        ],
    )
    def test_marital_status_errors(self, workbook, edit, match):
        rows = tables()["marital"]
        edit(rows)
        workbook(marital=rows)
        with pytest.raises(NISRAValidationError, match=match):
            ss.get_suicides_by_marital_status()

    def test_marital_status_without_columns(self, workbook):
        workbook(marital=[r[:2] for r in tables()["marital"]])
        with pytest.raises(NISRAValidationError, match="no marital status columns"):
            ss.get_suicides_by_marital_status()

    def test_rates(self, workbook):
        df = ss.get_suicide_rates()
        assert list(df.columns) == ["registration_year", "sex", "suicide_rate", "asmr"]
        first = df.iloc[0]
        assert (first.sex, first.suicide_rate, first.asmr) == ("All", 13.6, 15.8)
        assert ss.validate_data(df)

    @pytest.mark.parametrize("edit", ["rename", "drop"])
    def test_rates_columns(self, workbook, edit):
        rows = tables()["rates"]
        if edit == "rename":
            rows[4][2] = "Boys"
        else:
            rows = [r[:6] for r in rows]
        workbook(rates=rows)
        with pytest.raises(NISRAValidationError, match="Table 4"):
            ss.get_suicide_rates()

    def test_rates_by_registration_and_occurrence(self, workbook):
        df = ss.get_rates_by_registration_and_occurrence()
        assert list(df.columns) == ["year", "sex", "asmr_registration", "asmr_occurrence"]
        latest = df[df.year == 2025]
        assert latest.asmr_registration.notna().all()
        assert latest.asmr_occurrence.isna().all()
        assert ss.validate_data(df)

    @pytest.mark.parametrize("edit", ["rename", "drop"])
    def test_rates_by_registration_and_occurrence_columns(self, workbook, edit):
        rows = tables()["occurring_rates"]
        if edit == "rename":
            rows[4][1] = "Registrations"
        else:
            rows = [r[:6] for r in rows]
        workbook(occurring_rates=rows)
        with pytest.raises(NISRAValidationError, match="Table 17"):
            ss.get_rates_by_registration_and_occurrence()


class TestOccurrenceMatrix:
    def test_matrix(self, workbook):
        df = ss.get_suicides_by_occurrence_year()
        assert str(df.occurrence_year.dtype) == "Int64"
        prior = df[df.occurrence_period == "Prior to 2005"]
        assert prior.occurrence_year.isna().all()
        assert set(df.occurrence_period) == {"Prior to 2005", "2022", "2023", "2024", "2025"}
        assert df.groupby("registration_year").suicides.sum().to_dict() == TOTAL
        assert ss.validate_data(df)

    def test_median_days(self, workbook):
        df = ss.get_median_days_to_register()
        assert df.median_days_to_register.tolist() == [140.0, 141.0, 142.0]

    def test_row_must_add_up(self, workbook):
        rows = tables()["occurrence_matrix"]
        rows[-1][3] += 1
        workbook(occurrence_matrix=rows)
        with pytest.raises(NISRAValidationError, match="do not add up"):
            ss.get_suicides_by_occurrence_year()

    def test_total_must_be_published(self, workbook):
        rows = tables()["occurrence_matrix"]
        rows[5][1] = None
        workbook(occurrence_matrix=rows)
        with pytest.raises(NISRAValidationError, match="do not add up"):
            ss.get_suicides_by_occurrence_year()

    def test_withheld_cell_skips_the_sum(self, workbook):
        rows = tables()["occurrence_matrix"]
        rows[5][4] = "-"
        workbook(occurrence_matrix=rows)
        assert ss.get_suicides_by_occurrence_year().suicides.isna().sum() == 1

    @pytest.mark.parametrize("column", [1, 7])
    def test_total_and_median_columns_required(self, workbook, column):
        rows = tables()["occurrence_matrix"]
        rows[4][column] = "Other"
        workbook(occurrence_matrix=rows)
        with pytest.raises(NISRAValidationError, match="Table 5"):
            ss.get_median_days_to_register()

    def test_occurrence_columns_required(self, workbook):
        rows = tables()["occurrence_matrix"]
        workbook(occurrence_matrix=[r if len(r) == 1 else [r[0], r[1], r[-1]] for r in rows])
        with pytest.raises(NISRAValidationError, match="no year-of-occurrence"):
            ss.get_suicides_by_occurrence_year()


class TestTable8:
    def test_empty_table_is_a_clear_error_with_the_publishers_reason(self, workbook):
        with pytest.raises(NISRADataNotFoundError, match="empty.*currently unavailable"):
            ss.get_hsc_trust_rates()

    def test_populated_table_is_not_read(self, workbook):
        rows = tables()["trust_rates"]
        rows.append(["Belfast", 1, 2])
        workbook(trust_rates=rows)
        with pytest.raises(NISRAValidationError, match="now holds a table"):
            ss.get_hsc_trust_rates()

    def test_layout_not_recognised(self, workbook):
        workbook(trust_rates=tables()["trust_rates"][:2])
        with pytest.raises(NISRAValidationError, match="Please press"):
            ss.get_hsc_trust_rates()


class TestPublisherNotes:
    def test_sheets_returned_as_published(self, workbook):
        df = ss.get_publisher_notes()
        assert set(df.sheet) == {"Guidance", "Notes", "Correction Notice"}
        assert df[df.sheet == "Guidance"].text.str.contains("Box 1 | Codes | Notes", regex=False).any()

    def test_needs_guidance_and_notes(self, workbook, tmp_path, monkeypatch):
        path = tmp_path / "bare.xlsx"
        pd.DataFrame([["Suicides in Northern Ireland, 2025"]]).to_excel(
            path, header=False, index=False, sheet_name="Cover"
        )
        monkeypatch.setattr(ss, "load_workbook", lambda url, download_file, **k: ExcelFile(path))
        with pytest.raises(NISRADataNotFoundError, match="Guidance sheet and Notes sheet"):
            ss.get_publisher_notes()


class TestValidate:
    def test_ok(self):
        assert ss.validate_data(pd.DataFrame({"registration_year": [2024, 2025], "suicides": [1.0, float("nan")]}))

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            ss.validate_data(pd.DataFrame())

    def test_negative(self):
        with pytest.raises(NISRAValidationError, match="Negative"):
            ss.validate_data(pd.DataFrame({"registration_year": [2024], "suicides": [-1.0]}))

    def test_duplicates(self):
        with pytest.raises(NISRAValidationError, match="Duplicate"):
            ss.validate_data(pd.DataFrame({"registration_year": [2024, 2024], "suicides": [1.0, 2.0]}))


PAGE = """
<a href="/publications/suicide-statistics-2024">2024</a>
<a href="/publications/suicide-statistics-2025/">2025</a>
<a href="/publications/suicide-statistics-2025/">dup</a>
<a href="/publications/suicide-statistics">Suicide statistics</a>
<a href="/publications/review-suicide-statistics-northern-ireland">review</a>
"""


def _soup(html: str):
    return lambda url, force_refresh=False: BeautifulSoup(html, "html.parser")


class TestDiscovery:
    def test_editions(self, monkeypatch):
        monkeypatch.setattr(ss, "fetch_soup", _soup(PAGE))
        assert ss._editions(False) == {
            2024: "https://www.nisra.gov.uk/publications/suicide-statistics-2024",
            2025: "https://www.nisra.gov.uk/publications/suicide-statistics-2025",
        }

    def test_no_editions(self, monkeypatch):
        monkeypatch.setattr(ss, "fetch_soup", _soup("<a href='/x'>x</a>"))
        with pytest.raises(NISRADataNotFoundError, match="No annual publication"):
            ss._editions(False)

    def test_series_page_unreadable(self, monkeypatch):
        def boom(url, force_refresh=False):
            raise OSError("down")

        monkeypatch.setattr(ss, "fetch_soup", boom)
        with pytest.raises(NISRADataNotFoundError, match="series page"):
            ss._editions(False)

    def _links(self, monkeypatch, urls):
        monkeypatch.setattr(ss, "fetch_soup", _soup(PAGE))
        monkeypatch.setattr(ss, "scrape_file_links", lambda *a, **k: [{"url": u, "text": ""} for u in urls])

    def test_newest_by_default_and_requested_year(self, monkeypatch):
        self._links(monkeypatch, ["https://x/files/Suicide%202025%20Tables%20Accessible_r.xlsx"])
        assert ss.get_publication_url()[0] == 2025
        assert ss.get_publication_url(2024)[0] == 2024

    def test_unpublished_year_has_no_fallback(self, monkeypatch):
        self._links(monkeypatch, ["https://x/a.xlsx"])
        with pytest.raises(NISRADataNotFoundError, match=r"No 2023 release.*\[2024, 2025\]"):
            ss.get_publication_url(2023)

    def test_tables_workbook_preferred_among_several(self, monkeypatch):
        self._links(monkeypatch, ["https://x/report.xlsx", "https://x/Tables_r.XLSX?v=1"])
        assert ss.get_publication_url()[1] == "https://x/Tables_r.XLSX?v=1"

    @pytest.mark.parametrize("urls", [[], ["https://x/a.ods"], ["https://x/tables1.xlsx", "https://x/tables2.xlsx"]])
    def test_no_single_workbook(self, monkeypatch, urls):
        self._links(monkeypatch, urls)
        with pytest.raises(NISRADataNotFoundError, match="Expected one .xlsx"):
            ss.get_publication_url()

    def test_publication_page_unreadable(self, monkeypatch):
        monkeypatch.setattr(ss, "fetch_soup", _soup(PAGE))

        def boom(*a, **k):
            raise OSError("down")

        monkeypatch.setattr(ss, "scrape_file_links", boom)
        with pytest.raises(NISRADataNotFoundError, match="publication page"):
            ss.get_publication_url()


class TestCli:
    def _patch(self, monkeypatch, name="get_suicides_by_sex"):
        seen = {}

        def fake(year=None, force_refresh=False):
            seen.update(year=year, force_refresh=force_refresh)
            return pd.DataFrame({"registration_year": [2025], "sex": ["All"], "suicides": [262.0]})

        monkeypatch.setattr(ss, name, fake)
        return seen

    def test_csv_with_guidance_pointer_and_year(self, monkeypatch):
        seen = self._patch(monkeypatch)
        out = CliRunner().invoke(
            cli, ["nisra", "suicide-statistics", "--format", "csv", "--period", "2025", "--force-refresh"]
        )
        assert out.exit_code == 0
        assert "262.0" in out.output
        assert "Samaritans" in out.output and "Lifeline" in out.output
        assert seen == {"year": 2025, "force_refresh": True}

    def test_json_and_table_choice(self, monkeypatch):
        self._patch(monkeypatch, "get_suicides_by_lgd")
        out = CliRunner().invoke(
            cli, ["nisra", "suicide-statistics", "--format", "csv", "--table", "by-lgd", "--format", "json"]
        )
        assert out.exit_code == 0 and '"suicides"' in out.output

    @pytest.mark.parametrize("name", ["o.csv", "o.json"])
    def test_save(self, monkeypatch, tmp_path, name):
        self._patch(monkeypatch)
        target = tmp_path / name
        out = CliRunner().invoke(cli, ["nisra", "suicide-statistics", "--format", "csv", "--export", str(target)])
        assert out.exit_code == 0 and target.exists()

    def test_every_table_choice_names_a_function(self):
        from bolster.cli import _SUICIDE_STATISTICS_TABLES

        for function in _SUICIDE_STATISTICS_TABLES.values():
            assert callable(getattr(ss, function))

    def test_error_aborts_with_message(self, monkeypatch):
        def boom(year=None, force_refresh=False):
            raise NISRADataNotFoundError("Table 8 is [empty]")

        monkeypatch.setattr(ss, "get_hsc_trust_rates", boom)
        out = CliRunner().invoke(cli, ["nisra", "suicide-statistics", "--format", "csv", "--table", "hsc-trust-rates"])
        assert out.exit_code != 0
        assert "[empty]" in out.output


@pytest.mark.network
def test_live_smoke():
    df = ss.get_suicides_by_lgd(force_refresh=True)
    assert ss.validate_data(df)
    ni = df[df.lgd_code == ss.NI_CODE].set_index("registration_year").suicides
    assert ni.index.min() <= 2015 and ni.index.max() >= 2025
    assert (df[df.lgd_code != ss.NI_CODE].groupby("registration_year").suicides.sum() == ni).all()
    with pytest.raises(NISRADataNotFoundError, match="empty"):
        ss.get_hsc_trust_rates()
