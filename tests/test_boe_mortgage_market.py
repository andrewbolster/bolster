"""Tests for the Bank of England mortgage market module (quoted rates and approvals).

Offline tests build the IADB CSV in code and patch the download; the live smoke test (marked ``integration``)
checks the real endpoint.
"""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources import boe_mortgage_market as boe
from bolster.utils.cache import DownloadError

CODES = list(boe.QUOTED_RATE_SERIES)
APPROVAL_CODES = list(boe.APPROVALS_SERIES)


def _csv(codes, rows):
    lines = ["DATE," + ",".join(codes)]
    lines += [f"{date}," + ",".join(values) for date, values in rows]
    return "\n".join(lines) + "\n"


@pytest.fixture
def served(tmp_path):
    """Serve a CSV for whichever series set the loader requests."""

    def fake(url, force_refresh=False):
        codes = url.split("SeriesCodes=")[1].split("&")[0].split(",")
        values = {
            "IUMBV34": "5.1",
            "IUMB482": "5.6",
            "IUMZICQ": "..",
            "IUMBV42": "5.0",
            "LPMVTVX": "54419",
            "LPMB4B3": "",
        }
        rows = [("31 Aug 2026", [values[c] for c in codes]), ("30 Sep 2026", [values[c] for c in codes])]
        rows.append(("31 Oct 2026", ["4.9" if c.startswith("IUM") else "50000" for c in codes]))
        path = Path(tmp_path) / ("-".join(codes) + ".csv")
        path.write_text("﻿" + _csv(codes, rows), encoding="utf-8")
        return path

    with patch.object(boe, "download_file", side_effect=fake) as mocked:
        yield mocked


class TestParse:
    def test_values_and_blanks(self):
        text = _csv(["A", "B"], [("31 Jan 2026", ["3.93", ".."]), ("28 Feb 2026", ["", "4"])])
        out = boe.parse_iadb_csv(text, ["A", "B"])
        assert out.index.tolist() == [pd.Timestamp("2026-01-31"), pd.Timestamp("2026-02-28")]
        assert out["A"].iloc[0] == 3.93 and pd.isna(out["B"].iloc[0])
        assert pd.isna(out["A"].iloc[1]) and out["B"].iloc[1] == 4.0

    def test_not_a_csv(self):
        with pytest.raises(boe.BoEDataError, match="not an IADB CSV"):
            boe.parse_iadb_csv("<html>Access denied</html>", ["A"])

    def test_missing_series(self):
        with pytest.raises(boe.BoEDataError, match=r"lacks series \['B'\]"):
            boe.parse_iadb_csv(_csv(["A"], [("31 Jan 2026", ["1"])]), ["A", "B"])

    def test_bad_date(self):
        with pytest.raises(boe.BoEDataError, match="Unparseable dates"):
            boe.parse_iadb_csv(_csv(["A"], [("soon", ["1"])]), ["A"])


class TestLoaders:
    def test_quoted_rates(self, served):
        df = boe.get_quoted_mortgage_rates()
        assert list(df.columns) == boe.QUOTED_RATE_COLUMNS
        assert set(df["series_code"]) == set(CODES)
        two_year_75 = df[df["series_code"] == "IUMBV34"]
        assert two_year_75["rate_pct"].tolist() == [5.1, 5.1, 4.9]
        assert two_year_75[["fixation_years", "ltv_pct"]].drop_duplicates().values.tolist() == [[2, 75]]
        assert two_year_75["period"].tolist() == ["2026-08", "2026-09", "2026-10"]
        assert two_year_75["date"].iloc[0] == pd.Timestamp("2026-08-01")
        assert df[df["series_code"] == "IUMZICQ"]["rate_pct"].iloc[:2].isna().all()
        assert df["description"].str.contains("fixed rate mortgage to households").all()
        assert df["series_code"].tolist() == sorted(df["series_code"].tolist())

    def test_approvals_blank_is_nan_not_zero(self, served):
        df = boe.get_mortgage_approvals()
        assert list(df.columns) == boe.APPROVALS_COLUMNS
        purchase = df[df["purpose"] == "house_purchase"]
        assert purchase["approvals"].tolist() == [54419.0, 54419.0, 50000.0]
        remortgage = df[df["purpose"] == "remortgaging"]
        assert remortgage["approvals"].iloc[:2].isna().all() and remortgage["approvals"].iloc[2] == 50000.0

    def test_period_filter_and_error(self, served):
        one = boe.get_mortgage_approvals(period="2026-09")
        assert one["period"].unique().tolist() == ["2026-09"] and len(one) == 2
        with pytest.raises(boe.BoEDataNotFoundError, match=r"2026-01.*published: \['2026-08', '2026-09', '2026-10'\]"):
            boe.get_quoted_mortgage_rates(period="2026-01")

    def test_request_url_and_refresh(self, served):
        boe.get_quoted_mortgage_rates(start_year=2021, force_refresh=True)
        url = served.call_args.args[0]
        assert "Datefrom=01/Jan/2021" in url and "SeriesCodes=IUMBV34,IUMB482,IUMZICQ,IUMBV42" in url
        assert served.call_args.kwargs == {"force_refresh": True}


class TestDownload:
    def test_sends_browser_headers(self, tmp_path):
        with patch.object(boe._downloader, "download", return_value=tmp_path / "x.csv") as mocked:
            assert boe.download_file("https://example/x", force_refresh=True) == tmp_path / "x.csv"
        assert mocked.call_args.kwargs["headers"] == boe.BROWSER_HEADERS
        assert mocked.call_args.kwargs["force_refresh"] is True

    def test_failure_is_a_domain_error(self):
        with (
            patch.object(boe._downloader, "download", side_effect=DownloadError("boom")),
            pytest.raises(boe.BoEDataError, match="boom"),
        ):
            boe.download_file("https://example/x")


@pytest.mark.integration
class TestLiveSmoke:
    """The live IADB CSV is complete and plausible."""

    def test_series_are_published_and_plausible(self):
        rates = boe.get_quoted_mortgage_rates(start_year=2021)
        approvals = boe.get_mortgage_approvals(start_year=2021)
        assert set(rates["series_code"]) == set(CODES) and set(approvals["series_code"]) == set(APPROVAL_CODES)
        latest = rates[rates["series_code"] == "IUMBV34"].dropna(subset=["rate_pct"])
        assert 0 < latest["rate_pct"].min() < latest["rate_pct"].max() < 15
        purchase = approvals[approvals["purpose"] == "house_purchase"].dropna(subset=["approvals"])
        assert purchase["approvals"].between(10_000, 200_000).all()
        months = pd.period_range(purchase["period"].min(), purchase["period"].max(), freq="M").strftime("%Y-%m")
        assert purchase["period"].tolist() == months.tolist()
