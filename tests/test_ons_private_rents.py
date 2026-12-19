"""Tests for the ONS Price Index of Private Rents (monthly and historical workbooks).

Offline tests build workbooks in code and patch workbook discovery; the live smoke test (marked
``integration``) reconciles the real ONS workbooks.
"""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import ons_private_rents as pr
from bolster.data_sources._ons_datasets import ONSDataNotFoundError
from bolster.data_sources.ons_cpi import ONSDataError
from bolster.utils.excel import ExcelFile

MONTHLY_TITLE = "Price Index of Private Rents, UK: monthly price statistics [note 1, 2, 3]"
HEADER = [
    "Time period",
    "Area code",
    "Area name",
    "Region or country name",
    "Index",
    "Monthly change",
    "Annual change",
    "Rental price",
    "Index one bed",
    "Monthly change one bed",
    "Annual change one bed",
    "Rental price one bed",
]
MONTHS = pd.to_datetime(["2015-12-01", "2016-12-01", "2017-01-01"])


def _row(date, code, name, region, base, bed=None):
    """One monthly row: index, monthly, annual, rent for all properties, then the same for one bed."""

    def block(values):
        return ["[x]"] * 4 if values is None else list(values)

    return [date, code, name, region, *block(base), *block(bed)]


def _monthly_rows():
    rows = []
    for i, date in enumerate(MONTHS):
        rows.append(
            _row(
                date,
                "K02000001",
                "United Kingdom",
                "[z]",
                (100 + i, 0.5, "[x]" if i == 0 else 2.0, 900 + i),
                (90, 0.1, 1.0, 700),
            )
        )
        rows.append(_row(date, "E92000001", "England", "[z]", (100 + i, 0.4, 3.0, 950 + i)))
        rows.append(_row(date, "E12000006", "East of England", "[z]", (110 + i, 0.3, 4.0, 1500 + i)))
        rows.append(_row(date, "E06000001", "Hartlepool", "North East", (95 + i, 0.2, 1.0, 600 + i)))
        rows.append(_row(date, "W06000015", "Cardiff", "Wales", (105, 0.1, 2.0, 800)))
        rows.append(_row(date, "S33000001", "Aberdeen and Shire", "Scotland", (101, 0.1, 1.5, 700)))
        ni_missing = i == 2
        ni = None if ni_missing else (80 + i, 0.2, "[x]" if i == 0 else 1.0, 530 + i)
        rows.append(_row(date, "N92000002", "Northern Ireland", "[z]", ni))
        rows.append(_row(date, "[z]", "Belfast BRMA", "Northern Ireland", ni))
    rows.append(_row(MONTHS[0], "K03000001", "Great Britain", "[z]", (100, 0.1, "[x]", 920)))
    return rows


def _write(path: Path, sheets: dict[str, list[list]]):
    with pd.ExcelWriter(path) as writer:
        for name, rows in sheets.items():
            width = max(len(r) for r in rows)
            pd.DataFrame([r + [None] * (width - len(r)) for r in rows]).to_excel(
                writer, sheet_name=name, header=False, index=False
            )


def _monthly_book(path: Path, header=None, rows=None, title=MONTHLY_TITLE):
    _write(
        path,
        {
            "Cover sheet": [["Price Index of Private Rents (PIPR), UK: monthly price statistics"]],
            "Table 1": [[title], ["This worksheet contains one table."], header or HEADER, *(rows or _monthly_rows())],
        },
    )
    return path


def _historical_book(path: Path, drop_table=None):
    names = ["Time period and Region Code", "United Kingdom", "England", "Northern Ireland", "East", "Spare"]
    codes = ["Region Code", "K02000001", "E92000001", "N92000002", "E12000006", None]
    dates = pd.to_datetime(["2014-11-01", "2014-12-01", "2015-01-01"])
    suffix = {
        "Table 1": "Indices by countries and regions",
        "Table 2": "Annual percentage change by countries and regions",
        "Table 3": "Rent price (£) by countries and regions",
    }
    sheets = {}
    for sheet, tail in suffix.items():
        if sheet == drop_table:
            continue
        base = {"Table 1": 70.0, "Table 2": 2.0, "Table 3": 700.0}[sheet]
        rows = [
            [
                "Price Index of Private Rents: Historical series chain-linked to Index of Private Housing Rental Prices - "
                f"{tail} [note 1, 2]"
            ],
            ["This worksheet contains one table."],
            names,
            codes,
        ]
        for i, date in enumerate(dates):
            uk_ni = "[x]" if i < 2 else base + i
            rows.append([date, uk_ni, base + i, uk_ni, base + 1 + i, None])
        sheets[sheet] = rows
    _write(path, sheets)
    return path


@pytest.fixture
def served(tmp_path):
    """Patch workbook discovery so each dataset page serves its fixture workbook."""
    monthly = _monthly_book(tmp_path / "monthly.xlsx")
    history = _historical_book(tmp_path / "history.xlsx")
    books = {pr.DATASET_URL: monthly, pr.HISTORICAL_URL: history}

    def open_latest(page_url, force_refresh=False):
        return ExcelFile(books[page_url]), f"https://ons.example/{Path(books[page_url]).name}"

    with patch.object(pr, "open_latest_workbook", side_effect=open_latest) as patched:
        yield patched


class TestAreaType:
    @pytest.mark.parametrize(
        ("code", "region", "expected"),
        [
            ("K02000001", "[z]", "uk"),
            ("K03000001", "[z]", "great_britain"),
            ("N92000002", "[z]", "country"),
            ("E12000001", "[z]", "english_region"),
            ("E07000001", "East", "local_authority"),
            ("W06000001", "Wales", "local_authority"),
            ("S33000001", "Scotland", "brma"),
            (float("nan"), "Northern Ireland", "brma"),
        ],
    )
    def test_known_areas(self, code, region, expected):
        assert pr.area_type_of(code, region) == expected

    @pytest.mark.parametrize(
        ("code", "region"), [("X99", "Mars"), (float("nan"), float("nan")), ("S33000001", "Wales")]
    )
    def test_unknown_area_raises(self, code, region):
        with pytest.raises(ONSDataError, match="Unrecognised area"):
            pr.area_type_of(code, region)


class TestGetPrivateRents:
    def test_tidy_schema_and_blank_cells(self, served):
        df = pr.get_private_rents()
        assert list(df.columns) == [
            "date",
            "period",
            "area_code",
            "area",
            "area_type",
            "region",
            "breakdown",
            *pr.RENT_COLUMNS,
        ]
        assert df.attrs["source_url"].endswith("monthly.xlsx")
        assert df["breakdown"].unique().tolist() == ["all"]
        assert df["period"].tolist() == sorted(df["period"])
        ni = df[df["area_code"] == pr.NI_CODE].set_index("period")
        assert ni.loc["2016-12", "average_rent_gbp"] == 531.0
        assert ni.loc["2016-12", "annual_change_pct"] == 1.0
        assert ni.loc["2015-12", "annual_change_pct"] != ni.loc["2015-12", "annual_change_pct"]  # [x] is NaN
        assert ni.loc["2017-01", pr.RENT_COLUMNS].isna().all()  # the latest month NI lags: blank, never zero
        assert (df[pr.RENT_COLUMNS].fillna(0) >= 0).all().all()  # NaN stays NaN, never a zero or negative

    def test_ni_brma_has_no_code(self, served):
        brma = pr.get_private_rents(area_type="brma")
        ni = brma[brma["region"] == "Northern Ireland"]
        assert ni["area"].unique().tolist() == ["Belfast BRMA"]
        assert ni["area_code"].isna().all()
        assert brma[brma["region"] == "Scotland"]["area_code"].tolist() == ["S33000001"] * 3

    def test_period_and_area_type_filters(self, served):
        one = pr.get_private_rents(period="2016-12", area_type="country")
        assert one["period"].unique().tolist() == ["2016-12"]
        assert one["area_code"].tolist() == ["E92000001", pr.NI_CODE]
        with pytest.raises(ONSDataNotFoundError, match="2015-12.*2016-12.*2017-01"):
            pr.get_private_rents(period="2019-01")
        with pytest.raises(ONSDataNotFoundError, match="available:.*country"):
            pr.get_private_rents(area_type="ward")

    def test_breakdowns(self, served):
        both = pr.get_private_rents(breakdown=None, area_type="uk")
        assert sorted(both["breakdown"].unique()) == ["all", "one_bed"]
        bed = pr.get_private_rents(breakdown="one_bed", area_type="uk")
        assert bed["average_rent_gbp"].tolist() == [700.0] * 3
        with pytest.raises(ONSDataNotFoundError, match="available: .*one_bed"):
            pr.get_private_rents(breakdown="detached")

    def test_unknown_breakdown_header_raises(self, tmp_path):
        header = [*HEADER[:8], "Index purple", "Monthly change purple", "Annual change purple", "Rental price purple"]
        book = _monthly_book(tmp_path / "m.xlsx", header=header)
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataError, match="purple"),
        ):
            pr.get_private_rents()

    def test_incomplete_breakdown_is_skipped(self, tmp_path):
        header = [*HEADER[:8], "Index three bed"]
        rows = [r[:9] for r in _monthly_rows()]
        book = _monthly_book(tmp_path / "m.xlsx", header=header, rows=rows)
        with patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")):
            assert pr.get_private_rents(breakdown=None)["breakdown"].unique().tolist() == ["all"]
            with pytest.raises(ONSDataNotFoundError, match="available: \\['all'\\]"):
                pr.get_private_rents(breakdown="three_bed")

    def test_missing_columns_and_header(self, tmp_path):
        book = _monthly_book(tmp_path / "m.xlsx", header=["Time period", "Index"], rows=[[MONTHS[0], 1]])
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataError, match="lacks columns"),
        ):
            pr.get_private_rents()
        book = _monthly_book(tmp_path / "n.xlsx", header=["Month", "Index"], rows=[[MONTHS[0], 1]])
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataError, match="Time period"),
        ):
            pr.get_private_rents()

    def test_wrong_table_title_raises(self, tmp_path):
        book = _monthly_book(tmp_path / "m.xlsx", title="Something else entirely")
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataNotFoundError, match="monthly price statistics"),
        ):
            pr.get_private_rents()

    def test_unparseable_value_raises(self, tmp_path):
        rows = _monthly_rows()
        rows[0][4] = "abc"
        book = _monthly_book(tmp_path / "m.xlsx", rows=rows)
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataError, match="abc"),
        ):
            pr.get_private_rents()

    def test_force_refresh_is_passed_on(self, served):
        pr.get_private_rents(force_refresh=True)
        served.assert_called_once_with(pr.DATASET_URL, force_refresh=True)


class TestHistorical:
    def test_join_of_three_tables(self, served):
        df = pr.get_historical_rents()
        assert list(df.columns) == [
            "date",
            "period",
            "area_code",
            "area",
            "methodology",
            "index",
            "annual_change_pct",
            "average_rent_gbp",
        ]
        assert sorted(df["area_code"].unique()) == ["E12000006", "E92000001", "K02000001", "N92000002"]
        assert df[df["date"] < pr.PIPR_START]["methodology"].unique().tolist() == ["IPHRP"]
        assert df[df["date"] >= pr.PIPR_START]["methodology"].unique().tolist() == ["PIPR"]
        uk = df[df["area_code"] == "K02000001"].set_index("period")
        assert uk.loc[["2014-11", "2014-12"], pr.RENT_COLUMNS[0]].isna().all()
        assert uk.loc["2015-01", "index"] == 72.0
        assert uk.loc["2015-01", "average_rent_gbp"] == 702.0
        assert df.attrs["source_url"].endswith("history.xlsx")

    def test_period_filter(self, served):
        assert pr.get_historical_rents(period="2015-01")["period"].unique().tolist() == ["2015-01"]
        with pytest.raises(ONSDataNotFoundError, match="2014-11"):
            pr.get_historical_rents(period="1999-01")

    def test_missing_table_raises(self, tmp_path):
        book = _historical_book(tmp_path / "h.xlsx", drop_table="Table 3")
        with (
            patch.object(pr, "open_latest_workbook", return_value=(ExcelFile(book), "u")),
            pytest.raises(ONSDataNotFoundError, match="rent price"),
        ):
            pr.get_historical_rents()


class TestLongRun:
    def test_joins_at_the_methodology_break(self, served):
        df = pr.get_long_run_rents()
        assert list(df.columns) == ["date", "period", "area_code", "area", "methodology", "source", *pr.RENT_COLUMNS]
        # only areas the historical series covers, from both workbooks, with the monthly names
        assert set(df["area_code"]) == {"E12000006", "E92000001", "K02000001", "N92000002"}
        assert (df["area"][df["area_code"] == "E12000006"] == "East of England").all()
        assert df[df["date"] < pr.PIPR_START]["source"].unique().tolist() == ["historical"]
        assert df[df["date"] >= pr.PIPR_START]["source"].unique().tolist() == ["monthly"]
        assert df[df["source"] == "historical"]["monthly_change_pct"].isna().all()
        assert df[df["source"] == "monthly"]["methodology"].unique().tolist() == ["PIPR"]
        assert (df["area"][df["area_code"] == "N92000002"] == "Northern Ireland").all()
        assert not df.duplicated(["area_code", "date"]).any()


@pytest.mark.integration
class TestLiveSmoke:
    """Reconcile the real workbooks: NI coverage, internal consistency and the historical join."""

    def test_ni_rents_are_consistent_and_join_cleanly(self):
        df = pr.get_private_rents()
        countries = df[df["area_type"] == "country"]
        assert set(countries["area_code"]) == {"E92000001", "W92000004", "S92000003", pr.NI_CODE}
        ni = df[df["area_code"] == pr.NI_CODE].set_index("period")
        published = ni.dropna(subset=["average_rent_gbp"])
        # Northern Ireland lags the other nations: blank at the end, never zero
        assert published.index.max() < df["period"].max()
        assert ni.loc[ni.index > published.index.max(), pr.RENT_COLUMNS].isna().all().all()
        # the eight NI BRMAs are present
        brma = df[(df["area_type"] == "brma") & (df["region"] == "Northern Ireland")]
        assert brma["area"].nunique() == 8
        assert brma["area_code"].isna().all()
        # annual change is the 12-month change of the index
        for code in ("K02000001", "E92000001", pr.NI_CODE):
            area = df[df["area_code"] == code].set_index("period")
            recomputed = (area["index"] / area["index"].shift(12) - 1) * 100
            both = pd.concat([recomputed, area["annual_change_pct"]], axis=1).dropna()
            assert (both.iloc[:, 0] - both.iloc[:, 1]).abs().max() < 1e-3
        # the historical series agrees with the monthly workbook where they overlap
        history = pr.get_historical_rents()
        merged = history.merge(df[df["area_code"].notna()], on=["area_code", "period"], suffixes=("_h", "_m"))
        merged = merged.dropna(subset=["index_h", "index_m"])
        assert len(merged) > 1000
        assert (merged["index_h"] - merged["index_m"]).abs().max() < 0.1
