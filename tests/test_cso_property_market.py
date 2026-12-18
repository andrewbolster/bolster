"""Tests for the CSO Ireland property market module (offline cubes built in code, one live smoke test)."""

import pandas as pd
import pytest

from bolster.data_sources import cso_property_market as cpm
from bolster.data_sources import cso_pxstat
from tests.jsonstat_fixtures import build_cube, serve_json

MONTHS = {"202509": "2025 September", "202510": "2025 October"}


def _rppi_cube(matrix, base_unit, index_values):
    stats = {f"{matrix}C0{i}": f"stat {i}" for i in (1, 2, 3, 4)}
    dims = {
        "STATISTIC": ("Statistic", stats),
        "TLIST(M1)": ("Month", MONTHS),
        "C1": (
            "Type of Residential Property",
            {"-": "National - all residential properties", "05": "Dublin - all residential properties"},
        ),
    }
    values = {}
    for (month, area), index in index_values.items():
        values[(f"{matrix}C01", month, area)] = index
        values[(f"{matrix}C02", month, area)] = 0.3
        values[(f"{matrix}C03", month, area)] = 1.1
        values[(f"{matrix}C04", month, area)] = 4.4
    units = {"STATISTIC": {f"{matrix}C01": base_unit, f"{matrix}C02": "%", f"{matrix}C03": "%", f"{matrix}C04": "%"}}
    return build_cube(dims, values, units=units, role={"time": ["TLIST(M1)"], "metric": ["STATISTIC"]})


RPPI_VALUES = {("202509", "-"): 210.2, ("202510", "-"): 211.1, ("202510", "05"): 180.2}


def _status_cube():
    dims = {
        "STATISTIC": ("Statistic", {"HPQ01C01": "i", "HPQ01C02": "q", "HPQ01C03": "a"}),
        "TLIST(Q1)": ("Quarter", {"20262": "2026Q2", "20263": "2026Q3"}),
        "C2": ("Dwelling Status", {"-": "All Dwelling Statuses", "01": "New"}),
    }
    values = {("HPQ01C01", "20263", "-"): 210.0, ("HPQ01C02", "20263", "-"): 1.0, ("HPQ01C03", "20263", "-"): 5.0}
    units = {"STATISTIC": {"HPQ01C01": "Base 2015=100", "HPQ01C02": "%", "HPQ01C03": "%"}}
    return build_cube(dims, values, units=units, role={"time": ["TLIST(Q1)"], "metric": ["STATISTIC"]})


def _rtb_cube(matrix, tlist, periods):
    dims = {
        "STATISTIC": ("Statistic", {matrix: "RTB Average Monthly Rent Report"}),
        tlist: ("Period", periods),
        "B": ("Number of Bedrooms", {"-": "All bedrooms", "01": "One bed"}),
        "P": ("Property Type", {"-": "All property types", "04": "Apartment"}),
        "L": ("Location", {"120500": "Dublin", "169300": "Wicklow"}),
    }
    first = list(periods)[0]
    last = list(periods)[-1]
    values = {
        (matrix, first, "-", "-", "120500"): 2068.66,
        (matrix, last, "-", "-", "120500"): 2158.8,
        (matrix, last, "01", "04", "120500"): 1700.0,
        (matrix, last, "-", "-", "169300"): 1729.91,
    }
    return build_cube(
        dims, values, units={"STATISTIC": {matrix: "Euro"}}, role={"time": [tlist], "metric": ["STATISTIC"]}
    )


def _completions_cube():
    dims = {
        "STATISTIC": ("Statistic", {"NDQ01": "Original", "NDQ01C02": "Seasonally adjusted"}),
        "TLIST(Q1)": ("Quarter", {"20262": "2026Q2", "20263": "2026Q3"}),
        "H": ("Type of House", {"-": "All house types", "08": "Apartment"}),
    }
    values = {
        ("NDQ01", "20262", "-"): 8823,
        ("NDQ01", "20263", "-"): 10154,
        ("NDQ01C02", "20262", "-"): 9000,
    }
    units = {"STATISTIC": {"NDQ01": "Number", "NDQ01C02": "Number"}}
    return build_cube(dims, values, units=units, role={"time": ["TLIST(Q1)"], "metric": ["STATISTIC"]})


def _la_cube():
    dims = {
        "STATISTIC": ("Statistic", {"NDQ06": "Completions"}),
        "TLIST(Q1)": ("Quarter", {"20262": "2026Q2", "20263": "2026Q3"}),
        "H": ("Type of House", {"-": "All house types", "08": "Apartment"}),
        "LA": ("Local Authority", {"g1": "Fingal County Council", "g2": "Cork City Council"}),
    }
    values = {
        ("NDQ06", "20263", "-", "g1"): 972,
        ("NDQ06", "20262", "-", "g1"): 1020,
        ("NDQ06", "20263", "08", "g2"): 55,
    }
    return build_cube(
        dims, values, units={"STATISTIC": {"NDQ06": "Number"}}, role={"time": ["TLIST(Q1)"], "metric": ["STATISTIC"]}
    )


def _annual_cube():
    dims = {
        "STATISTIC": ("Statistic", {"NDA01": "Completions"}),
        "TLIST(A1)": ("Year", {"2024": "2024", "2025": "2025"}),
        "E": ("Eircode Output", {"-": "All", "A41": "A41: Ballyboughal"}),
    }
    values = {("NDA01", "2024", "-"): 30124, ("NDA01", "2025", "-"): 36215, ("NDA01", "2025", "A41"): 5}
    return build_cube(
        dims, values, units={"STATISTIC": {"NDA01": "Number"}}, role={"time": ["TLIST(A1)"], "metric": ["STATISTIC"]}
    )


@pytest.fixture
def served(tmp_path):
    def _served(**payloads):
        return serve_json(cso_pxstat, tmp_path, {f"/{matrix}/": payload for matrix, payload in payloads.items()})

    return _served


class TestRppi:
    def test_columns_values_and_nan(self, served):
        with served(HPM09=_rppi_cube("HPM09", "Base 2015=100", RPPI_VALUES)):
            frame = cpm.get_residential_property_price_index()
        assert list(frame.columns) == cpm.RPPI_COLUMNS
        national = frame[frame["area_code"] == "-"].set_index("period")
        assert national.loc["2025-10", "index_2015_100"] == 211.1
        assert national.loc["2025-10", "change_12m_pct"] == 4.4
        assert national["date"].iloc[0] == pd.Timestamp("2025-09-01")
        assert frame.loc[(frame["area_code"] == "05") & (frame["period"] == "2025-09"), "index_2015_100"].isna().all()

    def test_area_period_and_base_2005(self, served):
        with served(HPM06=_rppi_cube("HPM06", "Base Jan 2005 = 100", RPPI_VALUES)):
            frame = cpm.get_residential_property_price_index(
                base="2005", area="Dublin - all residential properties", period="2025-10"
            )
        assert "index_jan2005_100" in frame.columns and "index_2015_100" not in frame.columns
        assert frame["index_jan2005_100"].tolist() == [180.2]

    def test_unpublished_period_lists_published(self, served):
        with (
            served(HPM09=_rppi_cube("HPM09", "Base 2015=100", RPPI_VALUES)),
            pytest.raises(cso_pxstat.CSONotFoundError, match="no period '2030-01'.*2025-09.*2025-10"),
        ):
            cpm.get_residential_property_price_index(period="2030-01")

    def test_unknown_base_area_and_wrong_unit(self, served):
        with pytest.raises(cso_pxstat.CSONotFoundError, match="Unsupported base"):
            cpm.get_residential_property_price_index(base="2010")
        with (
            served(HPM09=_rppi_cube("HPM09", "Base 2015=100", RPPI_VALUES)),
            pytest.raises(cso_pxstat.CSONotFoundError, match="no category 'Cork'"),
        ):
            cpm.get_residential_property_price_index(area="Cork")
        with (
            served(HPM09=_rppi_cube("HPM09", "Base 2020=100", RPPI_VALUES)),
            pytest.raises(cso_pxstat.CSOError, match="expected 'Base 2015=100'"),
        ):
            cpm.get_residential_property_price_index()


class TestDwellingStatus:
    def test_values(self, served):
        with served(HPQ01=_status_cube()):
            frame = cpm.get_rppi_by_dwelling_status()
            one = cpm.get_rppi_by_dwelling_status(period="2026Q3")
        assert list(frame.columns) == cpm.DWELLING_STATUS_COLUMNS
        row = one[one["status_code"] == "-"].iloc[0]
        assert (row["index_2015_100"], row["change_1q_pct"], row["change_4q_pct"]) == (210.0, 1.0, 5.0)
        assert row["date"] == pd.Timestamp("2026-07-01")
        assert one.loc[one["status_code"] == "01", "index_2015_100"].isna().all()


class TestRtbRents:
    def test_annual_default_filters(self, served):
        with served(RIA02=_rtb_cube("RIA02", "TLIST(A1)", {"2024": "2024", "2025": "2025"})):
            frame = cpm.get_rtb_average_rents()
        assert list(frame.columns) == cpm.RTB_COLUMNS
        assert set(frame["bedrooms"]) == {"All bedrooms"} and set(frame["property_type"]) == {"All property types"}
        dublin = frame[frame["location"] == "Dublin"].set_index("period")
        assert dublin.loc["2025", "rent_eur_per_month"] == 2158.8
        assert (
            frame.loc[(frame["location"] == "Wicklow") & (frame["period"] == "2024"), "rent_eur_per_month"].isna().all()
        )

    def test_quarterly_unfiltered_dimensions(self, served):
        payload = _rtb_cube("RIQ02", "TLIST(Q1)", {"20254": "2025Q4", "20261": "2026Q1"})
        with served(RIQ02=payload):
            frame = cpm.get_rtb_average_rents(
                "quarterly", location="Dublin", bedrooms=None, property_type=None, period="2026Q1"
            )
        assert len(frame) == 4
        assert (
            frame.loc[
                (frame["bedrooms"] == "One bed") & (frame["property_type"] == "Apartment"), "rent_eur_per_month"
            ].iloc[0]
            == 1700.0
        )
        assert (frame["date"] == pd.Timestamp("2026-01-01")).all()

    def test_half_yearly(self, served):
        with served(RIH02=_rtb_cube("RIH02", "TLIST(H1)", {"20251": "2025H1", "20252": "2025H2"})):
            frame = cpm.get_rtb_average_rents("half-yearly", location=["Dublin", "169300"])
        assert set(frame["period"]) == {"2025H1", "2025H2"} and set(frame["location_code"]) == {"120500", "169300"}

    def test_errors(self, served):
        with pytest.raises(cso_pxstat.CSONotFoundError, match="Unsupported frequency"):
            cpm.get_rtb_average_rents("weekly")
        with (
            served(RIA02=_rtb_cube("RIA02", "TLIST(A1)", {"2024": "2024", "2025": "2025"})),
            pytest.raises(cso_pxstat.CSONotFoundError, match="no period '2030'.*2024.*2025"),
        ):
            cpm.get_rtb_average_rents(period="2030")
            with pytest.raises(cso_pxstat.CSONotFoundError, match="no category 'Nowhere'"):
                cpm.get_rtb_average_rents(location="Nowhere")


class TestCompletions:
    def test_national_quarterly(self, served):
        with served(NDQ01=_completions_cube()):
            frame = cpm.get_new_dwelling_completions()
            latest = cpm.get_new_dwelling_completions(period="2026Q3")
        assert list(frame.columns) == cpm.COMPLETIONS_COLUMNS
        assert set(frame["adjustment"]) == {"original", "seasonally_adjusted"}
        original = latest[(latest["adjustment"] == "original") & (latest["house_type_code"] == "-")]
        assert original["completions"].iloc[0] == 10154
        assert latest.loc[latest["adjustment"] == "seasonally_adjusted", "completions"].isna().all()

    def test_local_authority(self, served):
        with served(NDQ06=_la_cube()):
            frame = cpm.get_new_dwelling_completions_by_local_authority("Fingal County Council")
            every = cpm.get_new_dwelling_completions_by_local_authority(house_type=None, period="2026Q3")
        assert list(frame.columns) == cpm.LOCAL_AUTHORITY_COLUMNS
        assert frame.set_index("period").loc["2026Q3", "completions"] == 972
        assert len(every) == 4 and set(every["house_type"]) == {"All house types", "Apartment"}

    def test_annual(self, served):
        with served(NDA01=_annual_cube()):
            national = cpm.get_new_dwelling_completions_annual()
            everything = cpm.get_new_dwelling_completions_annual(None, period="2025")
        assert list(national.columns) == cpm.ANNUAL_COMPLETIONS_COLUMNS
        assert national.set_index("period")["completions"].to_dict() == {"2024": 30124.0, "2025": 36215.0}
        assert len(everything) == 2
        with served(NDA01=_annual_cube()), pytest.raises(cso_pxstat.CSONotFoundError, match="no period '2011'"):
            cpm.get_new_dwelling_completions_annual(period="2011")


@pytest.mark.integration
class TestLiveSmoke:
    """Real CSO cubes: published units, contiguous months, rate of change consistent with the index."""

    def test_rppi_and_rents(self):
        rppi = cpm.get_residential_property_price_index(area="National - all residential properties")
        months = rppi["date"].dt.to_period("M")
        assert (months.diff().dropna().map(lambda d: d.n) == 1).all()
        index = rppi.set_index("period")["index_2015_100"]
        latest = rppi["period"].iloc[-1]
        year_ago = f"{int(latest[:4]) - 1}{latest[4:]}"
        recomputed = (index[latest] / index[year_ago] - 1) * 100
        assert abs(recomputed - rppi["change_12m_pct"].iloc[-1]) < 0.15
        rents = cpm.get_rtb_average_rents("quarterly", location="Dublin")
        assert rents["rent_eur_per_month"].dropna().between(500, 6000).all()
        assert cpm.get_new_dwelling_completions_annual()["completions"].dropna().between(1_000, 100_000).all()
