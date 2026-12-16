"""Tests for the DAERA agricultural census module: offline fixtures built in code, plus one live smoke test."""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import pytest

from bolster.data_sources import daera_agricultural_census as census
from bolster.utils.excel import ExcelFile

LGDS = {
    "N09000001": "Antrim and Newtownabbey",
    "N09000003": "Belfast",
    census.NI_CODE: "Northern Ireland",
}


def _raw_lgd() -> pd.DataFrame:
    """A FCLGD-shaped CSV: 2012 has only the NI row, 2026 has a suppressed Belfast pig count."""
    rows = []
    for stat in ("F", "P", "AVGSOF"):
        s = census.STATISTICS[stat]
        for year in (2012, 2026):
            for code, name in LGDS.items():
                value = {"F": 10.0, "P": 5.0, "AVGSOF": 50.0}[stat]
                if code == census.NI_CODE:
                    value *= 2
                if year == 2012 and code != census.NI_CODE:
                    value = np.nan
                if stat == "P" and year == 2026 and code == "N09000003":
                    value = np.nan
                rows.append(
                    {
                        "STATISTIC": stat,
                        "Statistic Label": s.label,
                        "TLIST(A1)": year,
                        "Year": year,
                        "LGD2014": code,
                        "Local Government District": name,
                        "UNIT": "Euro (€), Thousands" if stat == "AVGSOF" else "Number",
                        "VALUE": value,
                    }
                )
    return pd.DataFrame(rows)


@pytest.fixture
def fake_pxstat(monkeypatch):
    calls = []

    def read_dataset(matrix, force_refresh=False, **_):
        calls.append((matrix, force_refresh))
        raw = _raw_lgd()
        if matrix == "FCAA":
            raw = raw.rename(columns={"LGD2014": "AA", "Local Government District": "Assembly Area"})
            raw["AA"] = raw["AA"].replace({"N09000001": "N06000001", "N09000003": "N06000002"})
        if matrix == "FCWARD":
            raw = raw.rename(columns={"LGD2014": "Ward2014", "Local Government District": "Ward"})
        return raw

    monkeypatch.setattr(census.pxstat, "read_dataset", read_dataset)
    return calls


def test_get_census_long_frame(fake_pxstat):
    df = census.get_census("lgd", force_refresh=True)
    assert list(df.columns) == [*census._CENSUS_COLUMNS, "lgd_code"]
    assert fake_pxstat == [("FCLGD", True)]
    ni = df[df["is_total"]]
    assert set(ni["geography_code"]) == {census.NI_CODE}
    assert ni["lgd_code"].isna().all()
    assert df[~df["is_total"]]["lgd_code"].eq(df[~df["is_total"]]["geography_code"]).all()
    assert df["year"].dtype.kind == "i"
    assert census.validate_data(df)


def test_suppressed_and_unpublished_cells_are_nan_never_zero(fake_pxstat):
    df = census.get_census("lgd")
    belfast_pigs = df[(df.geography_code == "N09000003") & (df.statistic == "P") & (df.year == 2026)]
    assert belfast_pigs["value"].isna().all()
    assert df[(df.year == 2012) & ~df.is_total]["value"].isna().all()
    assert not (df["value"] == 0).any()


def test_statistic_and_year_filters(fake_pxstat):
    df = census.get_census("lgd", statistic=["F", "P"], year=2026)
    assert set(df["statistic"]) == {"F", "P"}
    assert set(df["year"]) == {2026}
    assert set(census.get_census("lgd", statistic="F")["statistic"]) == {"F"}
    assert set(census.get_lgd_census("F", 2026)["statistic"]) == {"F"}


def test_errors_are_clear_not_silent(fake_pxstat):
    with pytest.raises(census.CensusYearNotPublishedError, match="2030"):
        census.get_census("lgd", year=2030)
    with pytest.raises(ValueError, match="Unknown statistic"):
        census.get_census("lgd", statistic="XX")
    with pytest.raises(ValueError, match="Unknown geography"):
        census.get_census("county")


def test_other_geographies_have_no_lgd_code(fake_pxstat):
    df = census.get_census("assembly_area", year=2026)
    assert "lgd_code" not in df.columns
    assert fake_pxstat[-1][0] == "FCAA"
    assert census.get_ward_census(year=2026).shape[0] > 0
    assert fake_pxstat[-1][0] == "FCWARD"


def test_latest_year(fake_pxstat):
    assert census.get_latest_year("lgd") == 2026


def test_lgd_profile_is_wide_and_join_ready(fake_pxstat):
    profile = census.get_lgd_profile(year=2026)
    assert list(profile.columns[:4]) == ["year", "geography_code", "geography", "is_total"]
    assert profile.columns[-1] == "lgd_code"
    assert {"farms", "pigs", "avg_standard_output_keur", "cattle"} <= set(profile.columns)
    assert profile["cattle"].isna().all()  # statistic absent from fixture, not zero
    assert len(profile) == 3
    assert profile.loc[profile.is_total, "lgd_code"].isna().all()


def test_validate_data_rejects_bad_frames(fake_pxstat):
    good = census.get_census("lgd")
    with pytest.raises(census.CensusValidationError, match="Missing"):
        census.validate_data(good.drop(columns=["unit"]))
    with pytest.raises(census.CensusValidationError, match="empty"):
        census.validate_data(good.iloc[0:0])
    with pytest.raises(census.CensusValidationError, match="Unknown statistics"):
        census.validate_data(good.assign(statistic="ZZ"))
    with pytest.raises(census.CensusValidationError, match="Negative"):
        census.validate_data(good.assign(value=-1.0))
    with pytest.raises(census.CensusValidationError, match="Duplicate"):
        census.validate_data(pd.concat([good, good]))
    with pytest.raises(census.CensusValidationError, match="is_total"):
        census.validate_data(good.assign(is_total=False))
    with pytest.raises(census.CensusValidationError, match="is_total"):
        census.validate_data(good.assign(is_total=True))


# ── workbook ─────────────────────────────────────────────────────────────────


def _workbook() -> ExcelFile:
    """A workbook shaped like the DAERA one: numbers as strings, [s] marks, stacked tables on one sheet."""
    sheet1 = [
        ["Table 3.1: Crop areas, Northern Ireland, 2022-2026 (hectares)", None, None],
        [None, None, None],
        ["Crop", 2025, 2026],
        ["Cereals - Oats", "1,814", "1,698"],
        ["Cereals - Wheat", 8761, "[s]"],
        ["Total Cereals", "10,575", None],
        ["Other Crops [1]", " 3,092", "3,147"],
        ["[1] Other Crops - Oilseed Rape and others.", None, None],
    ]
    sheet2 = [
        ["Table 3.3: Sheep, Northern Ireland, 2022-2026", None, None],
        [None, None, None],
        ["Sheep", 2025, 2026],
        ["Total Sheep", "1,819,386", "1,830,054"],
        [None, None, None],
        ["Table 3.4: Horses and ponies, Northern Ireland, 2022-2026", None, None],
        [None, None, None],
        ["Horses/Ponies", 2025, 2026],
        ["Total Horses/Ponies", "5,550", "5,217"],
    ]
    sheet3 = [["Table 3.5: Goats, Northern Ireland", None], [None, None], ["Goats", 2026], ["Total Goats", "oops"]]
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(sheet1).to_excel(writer, sheet_name="Table 3.1", header=False, index=False)
        pd.DataFrame(sheet2).to_excel(writer, sheet_name="Table 3.3-3.4", header=False, index=False)
        pd.DataFrame(sheet3).to_excel(writer, sheet_name="Table 3.5", header=False, index=False)
        pd.DataFrame().to_excel(writer, sheet_name="Blank", header=False, index=False)
    return ExcelFile(io.BytesIO(buffer.getvalue()))


@pytest.fixture
def fake_workbook(monkeypatch):
    seen = {}

    def url(year, force_refresh):
        seen["release"] = (year, force_refresh)
        return "https://example.test/census.xlsx"

    monkeypatch.setattr(census, "get_workbook_url", url)
    monkeypatch.setattr(census, "load_workbook", lambda *_a, **_k: _workbook())
    return seen


def test_detailed_crops_parse_strings_and_suppression(fake_workbook):
    df = census.get_detailed_table("crops", force_refresh=True)
    assert fake_workbook["release"] == (None, True)
    assert list(df.columns) == census._DETAILED_COLUMNS
    oats = df[df["item"] == "Oats"].set_index("year")["value"]
    assert oats.to_dict() == {2025: 1814.0, 2026: 1698.0}
    assert df[(df["item"] == "Wheat") & (df["year"] == 2026)]["value"].isna().all()
    assert df[df["item"] == "Total Cereals"]["is_total"].all()
    assert df[df["item"] == "Oats"]["category"].eq("Cereals").all()
    other = df[df["item"] == "Other Crops"]
    assert other["category"].isna().all()
    assert other["value"].tolist() == [3092.0, 3147.0]
    assert set(df["unit"]) == {"hectares"}
    assert census.validate_detailed(df)


def test_detailed_finds_stacked_table_by_title(fake_workbook):
    horses = census.get_detailed_table("horses", year=2026, release_year=2026)
    assert horses["value"].tolist() == [5217.0]
    assert fake_workbook["release"] == (2026, False)
    assert census.get_detailed_table("sheep")["value"].tolist() == [1819386.0, 1830054.0]


def test_detailed_errors(fake_workbook):
    with pytest.raises(ValueError, match="Unknown table"):
        census.get_detailed_table("yields")
    with pytest.raises(census.CensusYearNotPublishedError, match="2019"):
        census.get_detailed_table("crops", year=2019)
    with pytest.raises(census.DAERADataNotFoundError, match="found 0"):
        census.get_detailed_table("pigs")
    with pytest.raises(census.DAERADataNotFoundError, match="non-numeric"):
        census.get_detailed_table("goats")


def test_duplicate_title_and_headerless_table_are_rejected(monkeypatch):
    buffer = io.BytesIO()
    rows = [["Table 3.3: Sheep, Northern Ireland"], ["Table 3.9: Sheep, Northern Ireland"]]
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(writer, sheet_name="Table 3.3", header=False, index=False)
    book = ExcelFile(io.BytesIO(buffer.getvalue()))
    with pytest.raises(census.DAERADataNotFoundError, match="found 2"):
        census._find_block(book, "sheep")
    sheet = pd.DataFrame([["Table 3.3: Sheep"], [None]])
    with pytest.raises(census.DAERADataNotFoundError, match="no header"):
        census._parse_block(sheet, 0, "head")


def test_validate_detailed_rejects_bad_frames(fake_workbook):
    good = census.get_detailed_table("crops")
    with pytest.raises(census.CensusValidationError, match="Missing"):
        census.validate_detailed(good.drop(columns=["unit"]))
    with pytest.raises(census.CensusValidationError, match="empty"):
        census.validate_detailed(good.iloc[0:0])
    with pytest.raises(census.CensusValidationError, match="Negative"):
        census.validate_detailed(good.assign(value=-1.0))
    with pytest.raises(census.CensusValidationError, match="No total"):
        census.validate_detailed(good.assign(is_total=False))


def test_workbook_url_discovery(monkeypatch):
    monkeypatch.setattr(census, "get_latest_year", lambda *_a, **_k: 2026)
    pages = {}

    def links(page, ext, base_url=None, force_refresh=False):
        pages["page"] = page
        return [{"url": "https://x/y.xlsx", "text": "t"}]

    monkeypatch.setattr(census, "scrape_file_links", links)
    assert census.get_workbook_url() == "https://x/y.xlsx"
    assert pages["page"].endswith("agricultural-census-northern-ireland-2026")

    monkeypatch.setattr(census, "scrape_file_links", lambda *a, **k: [])
    with pytest.raises(census.CensusYearNotPublishedError, match="No census workbook"):
        census.get_workbook_url(2020)

    def boom(*a, **k):
        raise OSError("404")

    monkeypatch.setattr(census, "scrape_file_links", boom)
    with pytest.raises(census.CensusYearNotPublishedError, match="2031"):
        census.get_workbook_url(2031)


@pytest.mark.network
def test_live_smoke():
    df = census.get_census("lgd", statistic="F", year=2026)
    assert census.validate_data(df)
    assert df.loc[df["is_total"], "value"].iloc[0] > 20000
