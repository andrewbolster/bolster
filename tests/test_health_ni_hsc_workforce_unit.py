"""Offline tests for bulletin discovery when the series page links only the latest bulletins."""

import pandas as pd
import pytest

from bolster.data_sources.health_ni import _base, hsc_workforce
from bolster.data_sources.health_ni._base import NISRADataNotFoundError

SERIES_HTML = """
<html><body>
<a href="/publications/northern-ireland-health-and-social-care-hsc-workforce-statistics-june-2026">June</a>
<a href="/publications/northern-ireland-health-and-social-care-hsc-workforce-statistics-september-2026">Sept</a>
<a href="/publications/unrelated-thing-2026">Other</a>
</body></html>
"""

TURNOVER_TITLE = "HSC Leavers by year"


class _Response:
    def __init__(self, status_code=200, content=b""):
        self.status_code = status_code
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class _FakeSession:
    """Serves the series page on GET and answers HEAD probes from a set of live URLs."""

    def __init__(self, live: set[str]):
        self.live = live
        self.heads: list[str] = []

    def get(self, url, **kwargs):
        return _Response(200, SERIES_HTML.encode())

    def head(self, url, **kwargs):
        self.heads.append(url)
        return _Response(200 if url in self.live else 404)


def _url(month: str, year: int) -> str:
    return hsc_workforce._ARCHIVE_URL.format(month=month, year=year)


@pytest.fixture
def fake_session(monkeypatch):
    def install(live: set[str]) -> _FakeSession:
        fake = _FakeSession(live)
        monkeypatch.setattr(_base, "session", fake)
        return fake

    return install


def _periods(df: pd.DataFrame) -> list[str]:
    return df.period.dt.strftime("%B %Y").tolist()


def test_older_bulletins_are_found_by_probing(fake_session):
    fake_session({_url("march", 2026), _url("december", 2025)})
    found = hsc_workforce._recent_bulletins(5)
    assert _periods(found) == ["September 2026", "June 2026", "March 2026", "December 2025"]
    assert found.url.iloc[2] == _url("march", 2026)


def test_probe_that_returns_404_is_skipped(fake_session):
    fake_session({_url("december", 2025)})
    found = hsc_workforce._recent_bulletins(5)
    assert "March 2026" not in _periods(found)
    assert "December 2025" in _periods(found)


def test_listed_bulletins_are_not_probed_and_not_duplicated(fake_session):
    fake = fake_session({_url("june", 2026), _url("march", 2026)})
    found = hsc_workforce._recent_bulletins(5)
    assert _periods(found).count("June 2026") == 1
    assert _url("june", 2026) not in fake.heads
    assert _url("september", 2026) not in fake.heads
    assert found.period.is_monotonic_decreasing


def test_window_limits_the_result(fake_session):
    fake_session({_url("march", 2026), _url("december", 2025), _url("september", 2025)})
    assert _periods(hsc_workforce._recent_bulletins(3)) == ["September 2026", "June 2026", "March 2026"]


def _stub_data(monkeypatch, with_turnover: set[str]):
    def fake_latest(period=None, force_refresh=False):
        title = TURNOVER_TITLE if pd.Timestamp(period).strftime("%B %Y") in with_turnover else "Table 1: Headcount"
        return pd.DataFrame({"table_title": [title]})

    monkeypatch.setattr(hsc_workforce, "get_latest_data", fake_latest)


def test_turnover_is_found_in_a_delisted_bulletin(fake_session, monkeypatch):
    fake_session({_url("march", 2026), _url("december", 2025)})
    _stub_data(monkeypatch, {"March 2026"})
    data = hsc_workforce.find_turnover_data()
    assert data.table_title.iloc[0] == TURNOVER_TITLE


def test_not_found_error_names_what_was_searched(fake_session, monkeypatch):
    fake_session({_url("march", 2026)})
    monkeypatch.setattr(hsc_workforce, "_TURNOVER_LOOKBACK", 3)
    _stub_data(monkeypatch, set())
    with pytest.raises(NISRADataNotFoundError, match=r"last 3 bulletins.*September 2026, June 2026, March 2026"):
        hsc_workforce.find_turnover_data()
