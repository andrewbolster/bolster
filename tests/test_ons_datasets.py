"""Tests for the shared ONS workbook helpers (release discovery and blank markers).

Offline: the dataset page and the download are patched; nothing touches the network.
"""

import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import _ons_datasets as ods
from bolster.data_sources.ons_cpi import ONSDataError

BASE = "https://www.ons.gov.uk/file?uri=/economy/x/datasets/y"


def _links(*urls):
    return [{"url": url, "text": "xlsx"} for url in urls]


class TestReleaseDate:
    def test_parses_version_folder(self):
        assert ods.release_date(f"{BASE}/16december2026/y.xlsx") == datetime.date(2026, 12, 16)
        assert ods.release_date(f"{BASE}/9october2026/y.xlsx") == datetime.date(2026, 10, 9)

    def test_no_folder_or_bad_month(self):
        assert ods.release_date(f"{BASE}/latest/y.xlsx") is None
        assert ods.release_date(f"{BASE}/16smarch2026/y.xlsx") is None


class TestFindLatestWorkbookUrl:
    def test_newest_dated_release_wins_regardless_of_order(self):
        links = _links(f"{BASE}/18november2026/y.xlsx", f"{BASE}/16december2026/y10.xlsx", f"{BASE}/latest/y.xlsx")
        with patch.object(ods, "scrape_file_links", return_value=links) as scrape:
            assert ods.find_latest_workbook_url("https://page", force_refresh=True).endswith("16december2026/y10.xlsx")
        scrape.assert_called_once_with("https://page", ".xlsx", base_url=ods.ONS_ORIGIN, force_refresh=True)

    def test_no_dated_link_lists_what_was_found(self):
        with (
            patch.object(ods, "scrape_file_links", return_value=_links(f"{BASE}/latest/y.xlsx")),
            pytest.raises(ods.ONSDataNotFoundError, match="latest/y.xlsx"),
        ):
            ods.find_latest_workbook_url("https://page")

    def test_unreachable_page(self):
        with (
            patch.object(ods, "scrape_file_links", side_effect=RuntimeError("403")),
            pytest.raises(ods.ONSDataNotFoundError, match="403"),
        ):
            ods.find_latest_workbook_url("https://page")

    def test_error_is_an_ons_data_error(self):
        assert issubclass(ods.ONSDataNotFoundError, ONSDataError)


def test_open_latest_workbook(tmp_path: Path):
    path = tmp_path / "book"
    pd.DataFrame([[1]]).to_excel(path.with_suffix(".xlsx"), index=False, header=False)
    path.with_suffix(".xlsx").rename(path)
    url = f"{BASE}/16december2026/y.xlsx"
    with (
        patch.object(ods, "find_latest_workbook_url", return_value=url),
        patch.object(ods, "download_file", return_value=path) as download,
    ):
        workbook, found = ods.open_latest_workbook("https://page", force_refresh=True)
    download.assert_called_once_with(url, force_refresh=True)
    assert found == url
    assert workbook.sheet_names == ["Sheet1"]


class TestNumeric:
    def test_blank_markers_are_nan_never_zero(self):
        out = ods.numeric(pd.Series([1, "2.5", "[x]", " [z] ", "", None, float("nan")]), "what")
        assert out.tolist()[:2] == [1.0, 2.5]
        assert out.iloc[2:].isna().all()
        assert out.dtype == "float64"

    def test_unparseable_cell_raises(self):
        with pytest.raises(ONSDataError, match="what.*abc"):
            ods.numeric(pd.Series([1, "abc"]), "what")


class TestRequirePeriod:
    frame = pd.DataFrame({"period": ["2026-01", "2026-02"], "v": [1, 2]})

    def test_none_keeps_all(self):
        assert len(ods.require_period(self.frame, None, "x")) == 2

    def test_filter(self):
        assert ods.require_period(self.frame, "2026-02", "x")["v"].tolist() == [2]

    def test_unpublished_lists_available(self):
        with pytest.raises(ods.ONSDataNotFoundError, match=r"2026-01.*2026-02"):
            ods.require_period(self.frame, "2019-01", "x")
