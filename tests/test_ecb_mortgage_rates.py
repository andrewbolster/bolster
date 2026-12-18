"""Tests for the ECB MIR house-purchase lending rate and volume module.

Offline tests build the SDMX CSV in code and patch the download; the live smoke test (marked ``integration``)
checks the real Data Portal series.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from bolster.data_sources import ecb_mortgage_rates as ecb
from bolster.utils.cache import DownloadError

COLUMNS = ["KEY", "REF_AREA", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "TITLE_COMPL", "UNIT", "UNIT_MULT"]
EURO = "Euro area (changing composition)"


def _csv(template, rows, unit="PCPA", mult="0", drop=None):
    columns = [c for c in COLUMNS if c != drop]
    lines = [",".join(columns)]
    for area, period, value, status in rows:
        record = {
            "KEY": "MIR." + template.format(area=area),
            "REF_AREA": area,
            "TIME_PERIOD": period,
            "OBS_VALUE": value,
            "OBS_STATUS": status,
            "TITLE_COMPL": f'"{area}, lending for house purchase"',
            "UNIT": unit,
            "UNIT_MULT": mult,
        }
        lines.append(",".join(record[c] for c in columns))
    return "\n".join(lines) + "\n"


RATE_ROWS = [
    ("IE", "2026-09", "3.51", "A"),
    ("IE", "2026-10", "3.49", "A"),
    ("U2", "2026-09", "3.62", "A"),
    ("U2", "2026-10", "3.71", "P"),
]


@pytest.fixture
def serve(tmp_path):
    def _serve(text):
        path = Path(tmp_path) / "ecb.csv"
        path.write_text(text, encoding="utf-8")
        return patch.object(ecb, "download_file", return_value=path)

    return _serve


class TestRates:
    def test_both_areas(self, serve):
        with serve(_csv(ecb.RATE_KEY, RATE_ROWS)) as mocked:
            df = ecb.get_house_purchase_rates()
        assert list(df.columns) == ecb.RATE_COLUMNS
        assert mocked.call_args.args[0] == f"{ecb.API_URL}/M.IE+U2.B.A2C.AM.R.A.2250.EUR.N?format=csvdata"
        assert df["rate_pct"].tolist() == [3.51, 3.49, 3.62, 3.71]
        assert df["area"].tolist() == ["Ireland", "Ireland", EURO, EURO]
        assert df["period"].tolist() == ["2026-09", "2026-10", "2026-09", "2026-10"]
        assert df["obs_status"].tolist() == ["A", "A", "A", "P"]
        assert df["series_key"].iloc[0] == "MIR.M.IE.B.A2C.AM.R.A.2250.EUR.N"

    def test_single_area_and_period(self, serve):
        rows = [r for r in RATE_ROWS if r[0] == "IE"]
        with serve(_csv(ecb.RATE_KEY, rows)) as mocked:
            df = ecb.get_house_purchase_rates(["IE"], period="2026-10", force_refresh=True)
        assert df["rate_pct"].tolist() == [3.49]
        assert mocked.call_args.args[0].endswith("M.IE.B.A2C.AM.R.A.2250.EUR.N?format=csvdata")
        assert mocked.call_args.kwargs == {"force_refresh": True}

    def test_unpublished_period_lists_available(self, serve):
        with (
            serve(_csv(ecb.RATE_KEY, RATE_ROWS)),
            pytest.raises(ecb.ECBDataNotFoundError, match=r"2027-01.*\['2026-09', '2026-10'\]"),
        ):
            ecb.get_house_purchase_rates(period="2027-01")

    def test_unsupported_area(self):
        with pytest.raises(
            ecb.ECBDataNotFoundError, match=r"Unsupported area\(s\) \['FR'\]; supported: \['IE', 'U2'\]"
        ):
            ecb.get_house_purchase_rates(["FR"])


class TestVolumes:
    def test_volumes(self, serve):
        rows = [("IE", "2026-10", "1980.43", "A"), ("U2", "2026-10", "76277.02", "P")]
        with serve(_csv(ecb.VOLUME_KEY, rows, unit="EUR", mult="6")):
            df = ecb.get_house_purchase_volumes()
        assert list(df.columns) == ecb.VOLUME_COLUMNS
        assert df["volume_eur_million"].tolist() == [1980.43, 76277.02]


class TestParseErrors:
    def test_missing_columns(self, serve):
        with (
            serve(_csv(ecb.RATE_KEY, RATE_ROWS, drop="OBS_STATUS")),
            pytest.raises(ecb.ECBDataError, match=r"lacks columns \['OBS_STATUS'\]"),
        ):
            ecb.get_house_purchase_rates()

    def test_missing_series(self, serve):
        with (
            serve(_csv(ecb.RATE_KEY, RATE_ROWS[:2])),
            pytest.raises(ecb.ECBDataNotFoundError, match=r"has no series MIR\.M\.U2"),
        ):
            ecb.get_house_purchase_rates()

    def test_unit_drift(self, serve):
        with (
            serve(_csv(ecb.VOLUME_KEY, [("IE", "2026-10", "1", "A")], unit="EUR", mult="3")),
            pytest.raises(ecb.ECBDataError, match="differ from the expected"),
        ):
            ecb.get_house_purchase_volumes(["IE"])

    def test_bad_value(self, serve):
        with (
            serve(_csv(ecb.RATE_KEY, [("IE", "2026-10", "n/a", "A")])),
            pytest.raises(ecb.ECBDataError, match="unparseable values"),
        ):
            ecb.get_house_purchase_rates(["IE"])

    def test_bad_period(self, serve):
        with (
            serve(_csv(ecb.RATE_KEY, [("IE", "Q4", "3.5", "A")])),
            pytest.raises(ecb.ECBDataError, match="unparseable periods"),
        ):
            ecb.get_house_purchase_rates(["IE"])


class TestDownload:
    def test_returns_cached_path(self, tmp_path):
        with patch.object(ecb._downloader, "download", return_value=tmp_path / "x") as mocked:
            assert ecb.download_file("https://example/x", force_refresh=True) == tmp_path / "x"
        assert mocked.call_args.kwargs["force_refresh"] is True

    def test_failure_is_a_domain_error(self):
        with (
            patch.object(ecb._downloader, "download", side_effect=DownloadError("503")),
            pytest.raises(ecb.ECBDataError, match="503"),
        ):
            ecb.download_file("https://example/x")


@pytest.mark.integration
class TestLiveSmoke:
    """Real MIR series: both areas, contiguous months, plausible rates, volumes in millions of euro."""

    def test_series(self):
        rates = ecb.get_house_purchase_rates()
        volumes = ecb.get_house_purchase_volumes(["IE"])
        assert set(rates["area_code"]) == {"IE", "U2"}
        for _, frame in rates.groupby("area_code"):
            months = frame["date"].dt.to_period("M")
            assert (months.diff().dropna().map(lambda d: d.n) == 1).all()
        assert rates["rate_pct"].between(0.5, 10).all()
        assert volumes["volume_eur_million"].between(100, 10_000).all()
