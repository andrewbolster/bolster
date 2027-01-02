"""Parsing tests for the cancer waiting times workbook, using a generated workbook."""

import pandas as pd
import pytest

from bolster.data_sources.health_ni import cancer_waiting_times as cwt


def _table(category: str, verb: str, days: int, rows: list[list]) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        columns=[
            "Month",
            category,
            f"Patients {verb} Within {days} Days",
            f"Patients {verb} Over {days} Days",
            f"Total Patients {verb}",
        ],
    )


@pytest.fixture
def workbook(tmp_path, monkeypatch):
    path = tmp_path / "cwt.xlsx"
    oct_25 = pd.Timestamp("2025-10-31")
    mar_25 = pd.Timestamp("2025-03-31")
    with pd.ExcelWriter(path) as writer:
        _table(
            "Tumour Site",
            "Treated",
            62,
            [[oct_25, "Leuk", 1, 1, 2], [oct_25, "Leukaemia", 4, 2, 6], [oct_25, "Lung Cancer", "NA", "NA", "NA"]],
        ).to_excel(writer, sheet_name="Table 5", index=False)
        _table("HSC Trust", "Seen", 14, [[mar_25, "Belfast", 1, 3, 4]]).to_excel(
            writer, sheet_name="Table 6", index=False
        )
        _table("HSC Trust", "Seen", 14, [[oct_25, "Northern Ireland", 5, 5, 10]]).to_excel(
            writer, sheet_name="Table 7", index=False
        )
        pd.DataFrame([[oct_25, "Belfast"]], columns=["Month", "HSC Trust"]).to_excel(
            writer, sheet_name="Table 8", index=False
        )
    monkeypatch.setattr(cwt, "find_latest_xlsx", lambda *args, **kwargs: "https://example.invalid/cwt.xlsx")
    monkeypatch.setattr(cwt, "download_file", lambda *args, **kwargs: path)


def test_rows_for_one_site_are_added_together(workbook):
    df = cwt.get_latest_62_day_by_tumour().set_index("tumour_site")

    assert df.loc["Leukaemia", ["within_target", "over_target", "total"]].tolist() == [5, 3, 8]
    assert df.loc["Leukaemia", "date"] == pd.Timestamp("2025-10-01")
    assert pd.isna(df.loc["Lung Cancer", "total"])


def test_14_day_continues_with_the_regional_rows(workbook):
    df = cwt.get_latest_14_day_breast()

    assert df["trust"].tolist() == ["Belfast", "Northern Ireland"]
    assert df["performance_rate"].tolist() == [0.25, 0.5]


def test_unpublished_year_raises(workbook):
    with pytest.raises(cwt.NISRADataNotFoundError, match="available: 2025-2025"):
        cwt.get_latest_cancer_waiting_times(target="14-day", year=2019)


def test_missing_sheet_raises(workbook):
    with pytest.raises(cwt.NISRAValidationError, match="Table 2"):
        cwt.get_latest_31_day_by_trust()


@pytest.mark.parametrize("force_refresh", [True, False])
def test_force_refresh_reaches_the_download(workbook, monkeypatch, force_refresh):
    original = cwt.download_file
    seen = []

    def download(url, **kwargs):
        seen.append(kwargs["force_refresh"])
        return original(url, **kwargs)

    monkeypatch.setattr(cwt, "download_file", download)
    cwt.get_latest_cancer_waiting_times(target="14-day", force_refresh=force_refresh)

    assert seen == [force_refresh]


def test_missing_column_raises(workbook):
    with pytest.raises(cwt.NISRAValidationError, match="Missing columns"):
        cwt.get_latest_breast_referrals()


def test_31_day_tables_are_read(workbook, monkeypatch):
    seen = []
    monkeypatch.setattr(cwt, "_performance", lambda *args: seen.append(args[:4]))
    cwt.get_latest_31_day_by_trust()
    cwt.get_latest_31_day_by_tumour()

    assert seen == [(["Table 2"], "Treated", 31, "trust"), (["Table 3"], "Treated", 31, "tumour_site")]


@pytest.mark.parametrize(("dimension", "table"), [("trust", "Table 4"), ("tumour", "Table 5")])
def test_62_day_dispatch_reads_the_right_table(monkeypatch, dimension, table):
    seen = []

    def performance(sheets, *args):
        seen.extend(sheets)
        return pd.DataFrame({"year": []})

    monkeypatch.setattr(cwt, "_performance", performance)
    cwt.get_latest_cancer_waiting_times(target="62-day", dimension=dimension)

    assert seen == [table]
