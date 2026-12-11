"""Tests for the central Excel engine selection in :mod:`bolster.utils.excel`."""

import io
import warnings

import pandas as pd
import pytest
from pandas.errors import Pandas4Warning

from bolster.data_sources.nisra import deprivation
from bolster.utils.excel import ExcelFile, excel_engine, read_excel

FRAME = pd.DataFrame({"a": [1, 2], "b": ["x", None]})


@pytest.fixture
def xlsx_path(tmp_path):
    path = tmp_path / "book.xlsx"
    FRAME.to_excel(path, index=False)
    return path


@pytest.fixture
def ods_path(tmp_path):
    path = tmp_path / "book.ods"
    FRAME.to_excel(path, index=False, engine="odf")
    return path


class TestEngineSelection:
    def test_xlsx_content_is_openpyxl(self, xlsx_path):
        assert excel_engine(xlsx_path) == "openpyxl"
        assert excel_engine(str(xlsx_path)) == "openpyxl"

    def test_ods_content_is_odf(self, ods_path):
        assert excel_engine(ods_path) == "odf"

    def test_ole2_content_is_calamine(self, tmp_path):
        path = tmp_path / "legacy.bin"
        path.write_bytes(b"\xd0\xcf\x11\xe0rest")
        assert excel_engine(path) == "calamine"
        assert excel_engine(b"\xd0\xcf\x11\xe0rest") == "calamine"

    def test_buffers_and_bytes(self, xlsx_path, ods_path):
        assert excel_engine(io.BytesIO(xlsx_path.read_bytes())) == "openpyxl"
        assert excel_engine(ods_path.read_bytes()) == "odf"
        assert excel_engine(bytearray(b"junk")) is None

    def test_content_beats_a_wrong_suffix(self, xlsx_path, tmp_path):
        mislabelled = tmp_path / "actually_xlsx.xls"
        mislabelled.write_bytes(xlsx_path.read_bytes())
        assert excel_engine(mislabelled) == "openpyxl"

    def test_suffix_is_the_fallback(self, tmp_path):
        for suffix, engine in ((".xlsx", "openpyxl"), (".xls", "calamine"), (".ods", "odf"), (".csv", None)):
            path = tmp_path / f"unreadable{suffix}"
            path.write_bytes(b"not a workbook")
            assert excel_engine(path) == engine
        assert excel_engine(tmp_path / "missing.xlsm") == "openpyxl"

    def test_corrupt_zip_falls_back_to_openpyxl(self):
        assert excel_engine(b"PK\x03\x04 truncated") == "openpyxl"


class TestNoEngineWarning:
    """Reading each supported format names its engine, so pandas never warns."""

    def test_xlsx_ods_and_xls(self, xlsx_path, ods_path):
        xls_path = deprivation.download_file(deprivation.NIMDM_SOA_URL, cache_ttl_hours=24 * 30)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Pandas4Warning)
            warnings.filterwarnings("error", message="The xlrd engine")
            assert read_excel(xlsx_path).shape == (2, 2)
            assert read_excel(str(xlsx_path), sheet_name=None)["Sheet1"].shape == (2, 2)
            assert read_excel(io.BytesIO(xlsx_path.read_bytes())).shape == (2, 2)
            assert read_excel(ods_path).shape == (2, 2)
            assert not read_excel(xls_path, sheet_name=deprivation._SHEET_NAME).empty
            with ExcelFile(xlsx_path) as book:
                assert read_excel(book, sheet_name="Sheet1").shape == (2, 2)
            with ExcelFile(xls_path) as book:
                assert deprivation._SHEET_NAME in book.sheet_names

    def test_explicit_engine_wins(self, xlsx_path):
        assert read_excel(xlsx_path, engine="calamine").shape == (2, 2)


class TestBuffers:
    def test_open_file_handle_keeps_its_position(self, xlsx_path):
        with open(xlsx_path, "rb") as handle:
            handle.seek(0)
            assert excel_engine(handle) == "openpyxl"
            assert handle.tell() == 0
            with warnings.catch_warnings():
                warnings.simplefilter("error", Pandas4Warning)
                assert read_excel(handle).shape == (2, 2)

    def test_engine_none_means_unspecified(self, xlsx_path):
        with warnings.catch_warnings():
            warnings.simplefilter("error", Pandas4Warning)
            assert read_excel(xlsx_path, engine=None).shape == (2, 2)
