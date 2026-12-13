"""Tests for the life expectancy module.

Offline tests use PxStat-shaped frames and a workbook built in code; two smoke tests
(one per source) hit the live services.
"""

import pandas as pd
import pytest
from openpyxl import Workbook

from bolster.data_sources.nisra import life_expectancy as le
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError

PERIODS = ["2019-21", "2020-22", "2021-23", "2022-24", "2023-25"]


# ---------------------------------------------------------------------------
# PxStat-shaped fixtures
# ---------------------------------------------------------------------------


def _cube(code_col, label_col, sex_col, areas, periods=("2021-23", "2022-24"), values=None):
    rows = []
    for p in periods:
        for code, label in areas:
            for sex in (1, 2):
                rows.append({"TLIST(A1)": p, code_col: code, label_col: label, sex_col: sex, "VALUE": 80.0 + sex})
    df = pd.DataFrame(rows)
    if values is not None:
        df["VALUE"] = values
    return df


@pytest.fixture
def lgd_cube(monkeypatch):
    df = _cube("LGD2014", "Local Government District", "SEX", [("N09000003", "Belfast"), ("N92000002", "NI")])
    monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: df)
    return df


class TestParsePeriod:
    def test_window(self):
        assert le.parse_period("2022-24") == (2022, 2024)

    def test_century_rollover(self):
        assert le.parse_period("1998-00") == (1998, 2000)

    @pytest.mark.parametrize("label", ["2022", "2022-23", "abc", "2022-26"])
    def test_rejects(self, label):
        with pytest.raises(NISRAValidationError):
            le.parse_period(label)


class TestPxStat:
    def test_columns_and_source(self, lgd_cube):
        df = le.get_life_expectancy("birth", "lgd")
        assert list(df.columns[:7]) == [
            "period",
            "period_start",
            "period_end",
            "measure",
            "level",
            "geography_code",
            "geography",
        ]
        assert set(df["source"]) == {"pxstat:LELGD"}
        assert set(df["sex"]) == {"Female", "Male"}
        assert df["period_end"].tolist()[0] - df["period_start"].tolist()[0] == 2
        assert le.validate_life_expectancy(df)

    def test_period_filter(self, lgd_cube):
        df = le.get_life_expectancy("birth", "lgd", period="2022-24")
        assert set(df["period"]) == {"2022-24"}

    def test_unpublished_period_is_an_error(self, lgd_cube):
        with pytest.raises(NISRADataNotFoundError, match="2021-23 to 2022-24") as exc:
            le.get_life_expectancy("birth", "lgd", period="2023-25")
        assert "workbook" in str(exc.value)

    def test_bad_arguments(self):
        with pytest.raises(ValueError, match="measure"):
            le.get_life_expectancy("x", "lgd")
        with pytest.raises(ValueError, match="level"):
            le.get_life_expectancy("birth", "x")

    def test_missing_columns(self, monkeypatch):
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: pd.DataFrame({"VALUE": [1]}))
        with pytest.raises(NISRAValidationError, match="missing expected columns"):
            le.get_life_expectancy("birth", "lgd")

    def test_unknown_sex_code(self, monkeypatch):
        df = _cube("HSCT", "Health and Social Care Trust", "Sex", [("BHSCT", "Belfast")])
        df["Sex"] = 9
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: df)
        with pytest.raises(NISRAValidationError, match="sex codes"):
            le.get_life_expectancy("age65", "hsct")

    def test_nan_is_kept_not_zeroed(self, monkeypatch):
        df = _cube("AA", "Assembly Area", "SEX", [("N06000001", "Belfast East")], values=[None, 80.0, 81.0, 82.0])
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: df)
        out = le.get_life_expectancy("birth", "aa")
        assert out["value"].isna().sum() == 1
        assert (out["value"].dropna() > 0).all()

    def test_dfle_by_quintile(self, monkeypatch):
        rows = [
            {
                "TLIST(A1)": "2022-24",
                "MDM_Quintile": q,
                "Deprivation quintile": f"Q{q}",
                "SEX": sex,
                "VALUE": 50.0 + sex,
            }
            for q in (1, "N92000002")
            for sex in (1, 2)
        ]
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: pd.DataFrame(rows))
        df = le.get_dfle_by_deprivation_quintile("2022-24")
        assert set(df["deprivation_quintile_code"]) == {"1", "N92000002"}
        assert set(df["source"]) == {"pxstat:DFLEDEPQUIN"}
        assert le.validate_life_expectancy(df)
        with pytest.raises(NISRADataNotFoundError):
            le.get_dfle_by_deprivation_quintile("2023-25")

    def test_dfle_missing_columns(self, monkeypatch):
        monkeypatch.setattr(le, "read_dataset", lambda matrix, **_: pd.DataFrame({"VALUE": [1]}))
        with pytest.raises(NISRAValidationError):
            le.get_dfle_by_deprivation_quintile()


class TestValidate:
    def _frame(self, **over):
        base = {"period": ["2022-24"], "sex": ["Male"], "source": ["s"], "value": [78.0]}
        base.update(over)
        return pd.DataFrame(base)

    def test_ok(self):
        assert le.validate_life_expectancy(self._frame())

    def test_missing_columns(self):
        with pytest.raises(NISRAValidationError, match="Missing"):
            le.validate_life_expectancy(pd.DataFrame())

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            le.validate_life_expectancy(self._frame().iloc[0:0])

    def test_zero(self):
        with pytest.raises(NISRAValidationError, match="Zero"):
            le.validate_life_expectancy(self._frame(value=[0.0]))

    def test_range(self):
        with pytest.raises(NISRAValidationError, match="plausible"):
            le.validate_life_expectancy(self._frame(value=[150.0]))

    def test_bad_period(self):
        with pytest.raises(NISRAValidationError):
            le.validate_life_expectancy(self._frame(period=["2022"]))

    def test_gap_rows_exempt_from_range(self):
        df = self._frame(group=["inequality_gap"], value=[7.0])
        assert le.validate_life_expectancy(df)


# ---------------------------------------------------------------------------
# Workbook built in code
# ---------------------------------------------------------------------------

_SUMMARY_ROWS = [
    ("Life Expectancy at Birth", 78.0, 82.0),
    ("Most Deprived", 74.0, 79.0),
    ("Least Deprived", 81.0, 84.0),
    ("Inequality Gap", 7.0, 5.0),
    ("Life Expectancy at 65", 18.0, 20.0),
    ("Most Deprived", 17.0, 19.0),
    ("Least Deprived", 19.0, 21.0),
    ("Inequality Gap", 2.0, 2.0),
    ("Healthy Life Expectancy", 60.0, 62.0),
    ("Most Deprived", 55.0, 52.0),
    ("Least Deprived", 66.0, 67.0),
    ("Inequality Gap", 11.0, 15.0),
    ("Disability-Free Life Expectancy", 58.0, 58.0),
    ("Most Deprived", 52.0, 50.0),
    ("Least Deprived", 62.0, 61.0),
    ("Inequality Gap", 10.0, 11.0),
]


def _write_summary(ws, rows=_SUMMARY_ROWS, bad_label=None, formula_gap=False):
    ws["C3"] = "Male Life Expectancy (Years)"
    ws["I3"] = "Female Life Expectancy (Years)"
    for i, p in enumerate(PERIODS):
        ws.cell(4, 3 + i, p)
        ws.cell(4, 9 + i, p)
    r = 5
    for label, male, female in rows:
        ws.cell(r, 2, bad_label or label)
        for i in range(len(PERIODS)):
            ws.cell(r, 3 + i, male + i * 0.1)
            ws.cell(r, 9 + i, female + i * 0.1)
        r += 1
    if formula_gap:
        ws.cell(5, 3, "=C6-C7")  # no cached value: the file was never calculated
    ws.cell(r + 1, 2, "*Values are rounded independently")
    ws.cell(r + 2, 2, "Ignored after the footnote")


def _write_area(ws, sex, level, names, ni=78.0, period="2023-25", period_via_formula=False):
    ws["B2"] = f"{sex} Life Expectancy at Birth"
    ws["D2"] = period
    for i, n in enumerate(names):
        ws.cell(3, 3 + i, n)
        ws.cell(4, 3 + i, ni)
        ws.cell(5, 3 + i, 70.0 + i)
    ws["B4"] = "NI Life Expectancy (Years)"
    ws["B5"] = f"{level} Life Expectancy (Years)"
    ws["Z4"] = "Contents"


HSCT_NAMES = ["Belfast", "Northern ", "South Eastern", "Southern ", "Western"]
LGD_NAMES = ["Antrim & N'abbey", "Belfast", "Armagh City, Banbridge & Craigavon", "Derry City & Strabane"]


def _build(path, summary=True, trusts=True, lgds=True, **kw):
    wb = Workbook()
    wb.active.title = "Contents"
    decoy = wb.create_sheet("Gap")
    decoy["B4"] = "Male Life Expectancy (Years)"  # same label, but no female title on the row
    if summary:
        _write_summary(wb.create_sheet("Life Expectancy "), **kw)
    if trusts:
        _write_area(wb.create_sheet("Trusts M"), "Male", "Trust", HSCT_NAMES)
        _write_area(wb.create_sheet("Trusts F"), "Female", "Trust", HSCT_NAMES, ni=82.0)
    if lgds:
        _write_area(wb.create_sheet("LGD M"), "Male", "LGD", LGD_NAMES)
        _write_area(wb.create_sheet("LGD F"), "Female", "LGD", LGD_NAMES, ni=82.0)
    wb.save(path)
    return path


@pytest.fixture
def book(tmp_path):
    return _build(tmp_path / "tables.xlsx")


class TestWorkbookSummary:
    def test_parse(self, book):
        df = le.parse_workbook_summary(book, source="workbook:t.xlsx")
        assert set(df["source"]) == {"workbook:t.xlsx"}
        assert set(df["period"]) == set(PERIODS)
        assert set(df["measure"]) == {
            "life_expectancy_birth",
            "life_expectancy_65",
            "healthy_life_expectancy",
            "disability_free_life_expectancy",
        }
        assert set(df["group"]) == {"northern_ireland", "most_deprived", "least_deprived", "inequality_gap"}
        one = df[
            (df["measure"] == "life_expectancy_birth")
            & (df["group"] == "inequality_gap")
            & (df["sex"] == "Female")
            & (df["period"] == "2023-25")
        ]
        assert one["value"].iloc[0] == pytest.approx(5.4)
        assert "Ignored" not in " ".join(df.astype(str).stack())
        assert le.validate_workbook_summary(df, tolerance=1.0)

    def test_table_without_footnote(self, tmp_path):
        from openpyxl import load_workbook

        path = _build(tmp_path / "nf.xlsx")
        wb = load_workbook(path)
        ws = wb["Life Expectancy "]
        for row in ws.iter_rows(min_col=2, max_col=2):
            for cell in row:
                if isinstance(cell.value, str) and ("rounded" in cell.value or "Ignored" in cell.value):
                    cell.value = None
        wb.save(path)
        assert len(le.parse_workbook_summary(path)) == 16 * 10

    def test_missing_cached_value_raises(self, tmp_path):
        path = _build(tmp_path / "f.xlsx", formula_gap=True)
        with pytest.raises(NISRADataNotFoundError, match="no cached value"):
            le.parse_workbook_summary(path)

    def test_title_not_found(self, tmp_path):
        path = _build(tmp_path / "n.xlsx", summary=False)
        with pytest.raises(NISRADataNotFoundError, match="Summary table not found"):
            le.parse_workbook_summary(path)

    def test_unknown_row_label(self, tmp_path):
        path = _build(tmp_path / "u.xlsx", bad_label="Something Else")
        with pytest.raises(NISRAValidationError, match="Unrecognised row label"):
            le.parse_workbook_summary(path)

    def test_group_before_measure(self, tmp_path):
        path = _build(tmp_path / "g.xlsx", rows=[("Most Deprived", 1.0, 1.0)])
        with pytest.raises(NISRAValidationError, match="before any measure"):
            le.parse_workbook_summary(path)

    def test_no_period_headings(self, tmp_path):
        wb = Workbook()
        ws = wb.active
        ws["C3"] = "Male Life Expectancy (Years)"
        ws["I3"] = "Female Life Expectancy (Years)"
        wb.save(tmp_path / "p.xlsx")
        with pytest.raises(NISRADataNotFoundError, match="No period headings"):
            le.parse_workbook_summary(tmp_path / "p.xlsx")

    def test_non_numeric_cell_is_nan_not_zero(self, tmp_path):
        path = _build(tmp_path / "x.xlsx")
        from openpyxl import load_workbook

        wb = load_workbook(path)
        wb["Life Expectancy "]["C6"] = "x"
        wb.save(path)
        df = le.parse_workbook_summary(path)
        cell = df[
            (df["measure"] == "life_expectancy_birth")
            & (df["group"] == "most_deprived")
            & (df["sex"] == "Male")
            & (df["period"] == "2019-21")
        ]
        assert cell["value"].isna().all()

    def test_validate_gap_arithmetic(self, book):
        df = le.parse_workbook_summary(book)
        with pytest.raises(NISRAValidationError, match="Inequality gap"):
            le.validate_workbook_summary(df)  # fixture gaps are deliberately not exact

    def test_validate_missing_columns(self):
        with pytest.raises(NISRAValidationError, match="Missing"):
            le.validate_workbook_summary(pd.DataFrame())

    def test_validate_without_deprivation_groups(self):
        df = pd.DataFrame(
            {
                "period": ["2023-25"],
                "measure": ["m"],
                "group": ["northern_ireland"],
                "sex": ["Male"],
                "value": [78.0],
                "source": ["s"],
            }
        )
        assert le.validate_workbook_summary(df)


class TestWorkbookGeography:
    def test_hsct(self, book):
        df = le.parse_workbook_by_geography(book, "hsct", source="workbook:t.xlsx")
        assert set(df["geography_code"]) == {"BHSCT", "NHSCT", "SEHSCT", "SHSCT", "WHSCT", "N92000002"}
        assert set(df["period"]) == {"2023-25"}
        assert set(df["level"]) == {"hsct"}
        assert df[df["geography_code"] == "NHSCT"]["geography"].iloc[0] == "Northern"
        ni = df[(df["geography_code"] == "N92000002") & (df["sex"] == "Female")]
        assert ni["value"].iloc[0] == 82.0 and len(ni) == 1

    def test_lgd(self, book):
        df = le.parse_workbook_by_geography(book, "lgd")
        assert set(df["geography_code"]) == {"N09000001", "N09000003", "N09000002", "N09000005", "N92000002"}
        assert df[df["geography_code"] == "N09000001"]["geography"].iloc[0] == "Antrim and Newtownabbey"

    def test_bad_level(self, book):
        with pytest.raises(ValueError, match="level"):
            le.parse_workbook_by_geography(book, "dea")

    def test_no_tables(self, tmp_path):
        path = _build(tmp_path / "e.xlsx", trusts=False, lgds=False)
        with pytest.raises(NISRADataNotFoundError, match="No hsct"):
            le.parse_workbook_by_geography(path, "hsct")

    def test_other_level_tables_are_skipped(self, tmp_path):
        path = _build(tmp_path / "o.xlsx", trusts=False)
        with pytest.raises(NISRADataNotFoundError):
            le.parse_workbook_by_geography(path, "hsct")

    def test_unknown_area(self, tmp_path):
        wb = Workbook()
        _write_area(wb.active, "Male", "Trust", ["Atlantis"])
        wb.save(tmp_path / "a.xlsx")
        with pytest.raises(NISRAValidationError, match="Unrecognised hsct area"):
            le.parse_workbook_by_geography(tmp_path / "a.xlsx", "hsct")

    def test_unknown_lgd(self, tmp_path):
        wb = Workbook()
        _write_area(wb.active, "Male", "LGD", ["Atlantis"])
        wb.save(tmp_path / "a.xlsx")
        with pytest.raises(NISRAValidationError, match="Unrecognised lgd area"):
            le.parse_workbook_by_geography(tmp_path / "a.xlsx", "lgd")

    def test_no_period_label(self, tmp_path):
        wb = Workbook()
        ws = wb.active
        _write_area(ws, "Male", "Trust", HSCT_NAMES)
        ws["D2"] = None
        wb.save(tmp_path / "n.xlsx")
        with pytest.raises(NISRAValidationError, match="No window label"):
            le.parse_workbook_by_geography(tmp_path / "n.xlsx", "hsct")

    def test_no_names(self, tmp_path):
        wb = Workbook()
        ws = wb.active
        _write_area(ws, "Male", "Trust", [])
        wb.save(tmp_path / "n.xlsx")
        with pytest.raises(NISRADataNotFoundError, match="No area names"):
            le.parse_workbook_by_geography(tmp_path / "n.xlsx", "hsct")

    def test_ni_figure_must_be_consistent(self, tmp_path):
        wb = Workbook()
        ws = wb.active
        _write_area(ws, "Male", "Trust", HSCT_NAMES)
        ws["D4"] = 79.0
        wb.save(tmp_path / "c.xlsx")
        with pytest.raises(NISRAValidationError, match="differs across columns"):
            le.parse_workbook_by_geography(tmp_path / "c.xlsx", "hsct")


class TestCrossCheck:
    def _pair(self, ni_value):
        summary = pd.DataFrame(
            {
                "period": ["2023-25"],
                "measure": ["life_expectancy_birth"],
                "group": ["northern_ireland"],
                "sex": ["Male"],
                "value": [78.0],
            }
        )
        geo = pd.DataFrame(
            {"period": ["2023-25"], "geography_code": ["N92000002"], "sex": ["Male"], "value": [ni_value]}
        )
        return summary, geo

    def test_agree(self):
        assert le.validate_workbook_vs_geography(*self._pair(78.0))

    def test_disagree(self):
        with pytest.raises(NISRAValidationError, match="differs"):
            le.validate_workbook_vs_geography(*self._pair(79.0))

    def test_no_counterpart(self):
        summary, geo = self._pair(78.0)
        with pytest.raises(NISRAValidationError, match="No matching"):
            le.validate_workbook_vs_geography(summary.iloc[0:0], geo)


class TestDiscoveryAndGetters:
    URL = "https://example.org/files/hscims-life-ni-tables-2023-25.xlsx"

    def test_publication_url_uses_hub_discovery(self, monkeypatch):
        seen = {}

        def fake(hub, **kw):
            seen.update(kw, hub=hub)
            return self.URL

        monkeypatch.setattr(le, "find_publication_link", fake)
        assert le.get_latest_publication_url(force_refresh=True) == self.URL
        assert seen["force_refresh"] is True
        assert seen["file_href_contains"] == "hscims-life-ni-tables"

    def test_get_latest_functions(self, monkeypatch, book):
        monkeypatch.setattr(le, "find_publication_link", lambda hub, **kw: self.URL)
        monkeypatch.setattr(le, "download_file", lambda url, **kw: book)
        summary = le.get_latest_workbook_summary()
        assert set(summary["source"]) == {"workbook:hscims-life-ni-tables-2023-25.xlsx"}
        geo = le.get_latest_workbook_by_geography("hsct")
        assert set(geo["source"]) == {"workbook:hscims-life-ni-tables-2023-25.xlsx"}

    def test_get_latest_by_geography_bad_level(self):
        with pytest.raises(ValueError, match="level"):
            le.get_latest_workbook_by_geography("aa")


# ---------------------------------------------------------------------------
# Live smoke tests: one per source
# ---------------------------------------------------------------------------


@pytest.mark.network
def test_live_pxstat_trusts():
    df = le.get_life_expectancy("birth", "hsct")
    assert le.validate_life_expectancy(df)
    assert {"BHSCT", "N92000002"} <= set(df["geography_code"])
    with pytest.raises(NISRADataNotFoundError):
        le.get_life_expectancy("birth", "hsct", period="2099-01")


@pytest.mark.network
def test_live_workbook_summary():
    df = le.get_latest_workbook_summary()
    assert le.validate_workbook_summary(df)
    assert df["period"].nunique() == 5
