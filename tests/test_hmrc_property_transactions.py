"""Tests for the HMRC monthly property transactions module.

Offline tests build the tables workbook and the gov.uk content API response in code; the live smoke test
(marked ``integration``) reconciles the real release (UK equals the sum of the nations each month).
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import requests

from bolster.data_sources import hmrc_property_transactions as hm
from bolster.utils.cache import DownloadError

HEADER = ["Month and year", "England", "Scotland", "Wales", "Northern Ireland", "UK", "UK (seasonally adjusted)"]
MONTHS = ["July 2026", "August 2026 [provisional]", "September 2026 [revised]", "October 2026 [provisional estimates]"]


def _rows(scale, blank_ni_month=None):
    rows = []
    for i, label in enumerate(MONTHS):
        england, scotland, wales, ni = (scale * 1000 + i * 10, scale * 100, scale * 50, scale * 20 + i * 10)
        uk = england + scotland + wales + ni
        if label == blank_ni_month:
            ni = "[x]"
            uk = england + scotland + wales
        rows.append([label, england, scotland, wales, ni, uk, uk + 5])
    return rows


def _sheet(rows, header=HEADER, end=True):
    body = [["Table 3. Residential property transactions completed in the UK by month."], [], header, *rows]
    if end:
        body.append(["End of worksheet"])
    width = max(len(r) for r in body)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in body])


def _write(path, residential, non_residential, names=("Residential_monthly", "Non-residential_monthly")):
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame([["Contents"]]).to_excel(writer, sheet_name="Document_contents", header=False, index=False)
        residential.to_excel(writer, sheet_name=names[0], header=False, index=False)
        non_residential.to_excel(writer, sheet_name=names[1], header=False, index=False)


@pytest.fixture
def workbook(tmp_path):
    path = Path(tmp_path) / "MPT_Tab_Test.xlsx"
    _write(path, _sheet(_rows(90, blank_ni_month="August 2026 [provisional]")), _sheet(_rows(10)))
    with (
        patch.object(hm, "find_latest_tables_url", return_value="https://assets.publishing.service.gov.uk/x/t.ods"),
        patch.object(hm, "download_file", return_value=path) as download,
    ):
        yield download


class TestParse:
    def test_long_frame(self, workbook):
        df = hm.get_property_transactions()
        assert list(df.columns) == hm.COLUMNS
        assert df.attrs["source_url"] == "https://assets.publishing.service.gov.uk/x/t.ods"
        assert set(df["property_type"]) == {"residential", "non_residential"}
        assert set(df["area_code"]) == {hm.UK_CODE, hm.ENGLAND_CODE, hm.SCOTLAND_CODE, hm.WALES_CODE, hm.NI_CODE}
        # seasonally adjusted is published for the UK only
        assert df[df["seasonally_adjusted"]]["area_code"].unique().tolist() == [hm.UK_CODE]
        assert len(df) == 2 * 4 * 6
        assert set(df["status"]) == {"published", "provisional", "revised"}

    def test_status_and_values_by_month(self, workbook):
        ni = hm.get_property_transactions(area_code=hm.NI_CODE, property_type="residential")
        assert ni["period"].tolist() == ["2026-07", "2026-08", "2026-09", "2026-10"]
        assert ni["date"].iloc[0] == pd.Timestamp("2026-07-01")
        assert ni["status"].tolist() == ["published", "provisional", "revised", "provisional"]
        # the withheld cell is NaN, never zero
        assert ni["transactions"].isna().tolist() == [False, True, False, False]
        assert ni["transactions"].iloc[0] == 1800.0

    def test_uk_is_sum_of_nations(self, workbook):
        df = hm.get_property_transactions(property_type="non_residential", period="2026-07")
        nsa = df[~df["seasonally_adjusted"]].set_index("area_code")["transactions"]
        assert nsa[hm.UK_CODE] == nsa[[hm.ENGLAND_CODE, hm.SCOTLAND_CODE, hm.WALES_CODE, hm.NI_CODE]].sum()

    def test_filters_and_errors(self, workbook):
        with pytest.raises(hm.HMRCDataNotFoundError, match=r"2020-01.*published: \['2026-07'"):
            hm.get_property_transactions(period="2020-01")
        with pytest.raises(hm.HMRCDataNotFoundError, match=r"No area_code 'X'; available: \['E92000001'"):
            hm.get_property_transactions(area_code="X")
        with pytest.raises(hm.HMRCDataNotFoundError, match=r"No property_type 'x'; available: \['non_residential'"):
            hm.get_property_transactions(property_type="x")

    def test_refresh_is_passed_on(self, workbook):
        hm.get_property_transactions(force_refresh=True)
        assert workbook.call_args.kwargs == {"force_refresh": True}


class TestLayoutErrors:
    def test_missing_sheet(self, tmp_path):
        path = Path(tmp_path) / "t.xlsx"
        _write(path, _sheet(_rows(1)), _sheet(_rows(1)), names=("Residential_monthly", "Other"))
        with (
            patch.object(hm, "find_latest_tables_url", return_value="u"),
            patch.object(hm, "download_file", return_value=path),
            pytest.raises(hm.HMRCDataError, match="no sheet 'non-residential_monthly'"),
        ):
            hm.get_property_transactions()

    def test_missing_header(self):
        with pytest.raises(hm.HMRCDataError, match="'Month and year' header row"):
            hm.parse_monthly_sheet(pd.DataFrame([["Nothing"]]), "residential")

    def test_missing_column(self):
        with pytest.raises(hm.HMRCDataError, match=r"lacks columns \['Wales'\]"):
            hm.parse_monthly_sheet(_sheet(_rows(1), header=[h for h in HEADER if h != "Wales"]), "residential")

    def test_bad_month_label(self):
        sheet = _sheet([["Q3 2026", 1, 1, 1, 1, 4, 4]])
        with pytest.raises(hm.HMRCDataError, match="Unrecognised month label 'Q3 2026'"):
            hm.parse_monthly_sheet(sheet, "residential")

    def test_non_numeric_count(self):
        sheet = _sheet([["July 2026", "lots", 1, 1, 1, 4, 4]])
        with pytest.raises(hm.HMRCDataError, match="non-numeric"):
            hm.parse_monthly_sheet(sheet, "residential")

    def test_table_without_an_end_marker(self):
        sheet = _sheet(_rows(1), end=False)
        assert hm.parse_monthly_sheet(sheet, "residential")["period"].nunique() == 4

    def test_stops_at_a_non_text_label(self):
        sheet = _sheet(
            [
                ["July 2026", 1, 1, 1, 1, 4, 4],
                [None, None, None, None, None, None, None],
                ["August 2026", 1, 1, 1, 1, 4, 4],
            ]
        )
        assert hm.parse_monthly_sheet(sheet, "residential")["period"].unique().tolist() == ["2026-07"]


ATTACHMENTS = [
    {"title": "UK monthly property transactions commentary", "attachment_type": "html", "url": "/government/x"},
    {
        "title": "UK monthly property transactions tables",
        "attachment_type": "file",
        "filename": "MPT_Tab_Nov_26.ods",
        "url": "https://assets.publishing.service.gov.uk/media/abc123/MPT_Tab_Nov_26.ods",
    },
]


class TestDiscovery:
    def test_picks_the_tables_file(self):
        assert hm.pick_tables_url(ATTACHMENTS).endswith("/MPT_Tab_Nov_26.ods")

    def test_no_tables_attachment_lists_what_there_is(self):
        with pytest.raises(
            hm.HMRCDataError, match=r"attachments found: \['UK monthly property transactions commentary'\]"
        ):
            hm.pick_tables_url(ATTACHMENTS[:1])

    def test_foreign_host_is_refused(self):
        evil = [{**ATTACHMENTS[1], "url": "https://assets.publishing.service.gov.uk.evil.com/a.ods"}]
        with pytest.raises(hm.HMRCDataError, match="not hosted on"):
            hm.pick_tables_url(evil)

    def test_reads_the_content_api(self):
        response = MagicMock()
        response.json.return_value = {"details": {"attachments": ATTACHMENTS}}
        with patch.object(hm.session, "get", return_value=response) as get:
            assert hm.find_latest_tables_url(force_refresh=True).endswith("MPT_Tab_Nov_26.ods")
        assert get.call_args.args[0] == hm.PAGE_API_URL and get.call_args.kwargs == {"force_refresh": True}

    @pytest.mark.parametrize("failure", [requests.ConnectionError("down"), KeyError("details"), ValueError("not json")])
    def test_unreadable_page(self, failure):
        response = MagicMock()
        response.json.side_effect = failure
        response.raise_for_status.side_effect = failure if isinstance(failure, requests.ConnectionError) else None
        with (
            patch.object(hm.session, "get", return_value=response),
            pytest.raises(hm.HMRCDataError, match="Failed to read the HMRC property transactions page"),
        ):
            hm.find_latest_tables_url()


class TestDownload:
    def test_returns_cached_path(self, tmp_path):
        with patch.object(hm._downloader, "download", return_value=tmp_path / "x") as mocked:
            assert hm.download_file("https://example/x.ods", force_refresh=True) == tmp_path / "x"
        assert mocked.call_args.kwargs["force_refresh"] is True

    def test_failure_is_a_domain_error(self):
        with (
            patch.object(hm._downloader, "download", side_effect=DownloadError("gone")),
            pytest.raises(hm.HMRCDataError, match="gone"),
        ):
            hm.download_file("https://example/x.ods")


@pytest.mark.integration
class TestLiveSmoke:
    """The real release: contiguous months from 2005-04 and UK equal to the sum of the nations."""

    def test_uk_is_the_sum_of_the_nations_with_no_gaps(self):
        df = hm.get_property_transactions()
        assert df["period"].min() == "2005-04"
        for _, kind in df.groupby("property_type"):
            months = pd.period_range(kind["period"].min(), kind["period"].max(), freq="M").strftime("%Y-%m")
            assert sorted(kind["period"].unique()) == months.tolist()
            nsa = kind[~kind["seasonally_adjusted"]].pivot(index="period", columns="area_code", values="transactions")
            nations = nsa[[hm.ENGLAND_CODE, hm.SCOTLAND_CODE, hm.WALES_CODE, hm.NI_CODE]].sum(axis=1)
            assert (nsa[hm.UK_CODE] - nations).abs().max() <= 20  # published rounded to the nearest 10
        ni = df[(df["area_code"] == hm.NI_CODE) & (df["property_type"] == "residential")]
        assert ni["transactions"].notna().all() and ni["transactions"].between(100, 10_000).all()
