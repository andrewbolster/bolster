"""Tests for property vacancy rates (PxStat PRPTYVRLGD and the OpenDataNI CSVs).

Offline tests build a PxStat-shaped frame and the three OpenDataNI CSVs in code; one live smoke
test compares the real sources.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import _opendatani as odni
from bolster.data_sources.nisra import property_vacancy as pv
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError

# (properties, vacant) by sector for each area: totals are built to be consistent.
AREAS = {
    "Belfast": {"N09000003": {"DMSTC": (1000, 20), "NDMSTC": (100, 25)}},
    "Mid Ulster": {"N09000009": {"DMSTC": (500, 10), "NDMSTC": (50, 5)}},
}
PERIODS = {"2025Q1": "31st March 2025", "2025Q2": "30th June 2025"}


def _pxstat(periods=("2025Q1", "2025Q2"), extra=None):
    rows = []
    for period in periods:
        for name, codes in [
            *AREAS.items(),
            ("Northern Ireland", {pv.NI_CODE: {"DMSTC": (1500, 30), "NDMSTC": (150, 30)}}),
        ]:
            for code, sectors in codes.items():
                sectors = {**sectors, "ALL": tuple(map(sum, zip(*sectors.values(), strict=True)))}
                for sector, (props, vacant) in sectors.items():
                    for stat, value in (
                        ("ALLPRPTY", props),
                        ("VCNTPRPTY", vacant),
                        ("VCNRT", round(vacant / props * 100, 1)),
                    ):
                        rows.append(
                            {
                                "STATISTIC": stat,
                                "TLIST(Q1)": period,
                                "LGD2014": code,
                                "Local Government District": name,
                                "SECTOR": sector,
                                "VALUE": float(value),
                            }
                        )
    frame = pd.DataFrame(rows)
    return pd.concat([frame, pd.DataFrame(extra)], ignore_index=True) if extra else frame


def _csv(period_labels, kind):
    """One OpenDataNI vacancy CSV; ``kind`` is Domestic, Non-Domestic or All."""
    heads = {
        "Domestic": (
            "Number of Domestic Properties (includes Caravans)",
            "Number of Vacant Domestic Properties (includes Caravans)",
            "Domestic Vacancy Rate %",
        ),
        "Non-Domestic": (
            "Number of Non-Domestic Properties",
            "Number of Vacant Non-Domestic Properties",
            "Non-Domestic Vacancy Rate %",
        ),
        "All": ("Number of Properties", "Number of Vacant Properties", "Vacancy Rate %"),
    }[kind]
    lines = [f'Date,District Council,"{heads[0]}","{heads[1]}",{heads[2]}']
    for label in period_labels:
        for name, codes in [*AREAS.items(), ("Northern Ireland", {None: {"DMSTC": (1500, 30), "NDMSTC": (150, 30)}})]:
            for sectors in codes.values():
                sectors = {**sectors, "ALL": tuple(map(sum, zip(*sectors.values(), strict=True)))}
                props, vacant = sectors[{"Domestic": "DMSTC", "Non-Domestic": "NDMSTC", "All": "ALL"}[kind]]
                lines.append(f'{label},"{name}","{props:,}",{vacant},{round(vacant / props * 100, 1)}')
    return "\n".join(lines) + "\n"


NAMES = {
    "Domestic": "Domestic Property Vacancy Rates by District Council",
    "Non-Domestic": "Non-Domestic Property Vacancy Rates by District Council",
    "All": "Property Vacancy Rates by District Council",
}


@pytest.fixture
def serve_odni(tmp_path):
    def _serve(labels, overrides=None):
        files, records = {}, []
        for i, kind in enumerate(NAMES):
            text = (overrides or {}).get(kind) or _csv(labels, kind)
            path = tmp_path / f"{i}.csv"
            path.write_text(text, encoding="utf-8")
            url = f"https://example.test/{i}.csv"
            files[url] = path
            records.append({"name": NAMES[kind], "url": url, "last_modified": "2026-10-01"})
        listing = tmp_path / "listing.json"
        listing.write_text(json.dumps({"success": True, "result": {"resources": records}}))
        files[f"{odni.CKAN_PACKAGE_SHOW}?id={pv._PACKAGE}"] = listing
        return patch.object(odni, "download_file", lambda url, cache_ttl_hours=24, force_refresh=False: files[url])

    return _serve


class TestPxStat:
    def test_tidy_frame(self):
        with patch.object(pv, "read_dataset", return_value=_pxstat()):
            df = pv.get_vacancy_rates_pxstat()
        assert list(df.columns) == [*pv._COLUMNS, "lgd_code"]
        assert df["period"].unique().tolist() == ["2025Q1", "2025Q2"]
        assert df[["year", "quarter"]].drop_duplicates().values.tolist() == [[2025, "Q1"], [2025, "Q2"]]
        assert set(df["sector"]) == set(pv.SECTORS)
        assert (df["source"] == "pxstat").all()
        ni = df[df["is_total"]]
        assert ni["lgd"].unique().tolist() == ["Northern Ireland"]
        assert ni["lgd_code"].isna().all()
        belfast = df[(df["lgd"] == "Belfast") & (df["sector"] == "All") & (df["period"] == "2025Q1")].iloc[0]
        assert (belfast["properties"], belfast["vacant_properties"], belfast["vacancy_rate_pct"]) == (1100, 45, 4.1)
        assert belfast["lgd_code"] == "N09000003"
        assert str(df["properties"].dtype) == "Int64"

    def test_period_filter_and_unpublished_period(self):
        with patch.object(pv, "read_dataset", return_value=_pxstat()):
            assert pv.get_vacancy_rates_pxstat(period="2025Q2")["period"].unique().tolist() == ["2025Q2"]
            with pytest.raises(NISRADataNotFoundError, match=r"2030Q1.*\['2025Q1', '2025Q2'\]"):
                pv.get_vacancy_rates_pxstat(period="2030Q1")

    @pytest.mark.parametrize(("column", "value"), [("STATISTIC", "NEWSTAT"), ("SECTOR", "MIXED")])
    def test_unexpected_dimension_values_raise(self, column, value):
        frame = _pxstat()
        frame.loc[0, column] = value
        with patch.object(pv, "read_dataset", return_value=frame), pytest.raises(NISRAValidationError, match=column):
            pv.get_vacancy_rates_pxstat()


class TestOpenDataNI:
    def test_tidy_frame(self, serve_odni):
        with serve_odni(list(PERIODS.values())):
            df = pv.get_vacancy_rates_opendatani()
        assert list(df.columns) == [*pv._COLUMNS, "lgd_code"]
        assert df["period"].unique().tolist() == ["2025Q1", "2025Q2"]
        assert (df["source"] == "opendatani").all()
        assert df[df["is_total"]]["lgd"].unique().tolist() == ["Northern Ireland"]
        row = df[(df["lgd"] == "Mid Ulster") & (df["sector"] == "Non-domestic") & (df["period"] == "2025Q2")].iloc[0]
        assert (row["properties"], row["vacant_properties"], row["vacancy_rate_pct"]) == (50, 5, 10.0)
        dom = df[(df["lgd"] == "Belfast") & (df["sector"] == "Domestic") & (df["period"] == "2025Q1")].iloc[0]
        assert dom["properties"] == 1000

    def test_blank_cell_is_na(self, serve_odni):
        text = _csv(["31st March 2025"], "All").replace('"1,100",45', '"1,100",')
        with serve_odni(["31st March 2025"], {"All": text}):
            df = pv.get_vacancy_rates_opendatani(period="2025Q1")
        assert df["vacant_properties"].isna().sum() == 1

    def test_unpublished_period(self, serve_odni):
        with serve_odni(["31st March 2025"]), pytest.raises(NISRADataNotFoundError, match="2025Q4"):
            pv.get_vacancy_rates_opendatani(period="2025Q4")

    def test_date_must_be_a_quarter_end(self, serve_odni):
        with serve_odni(["15th March 2025"]), pytest.raises(NISRAValidationError, match="quarter end"):
            pv.get_vacancy_rates_opendatani()

    def test_unexpected_columns(self, serve_odni):
        with (
            serve_odni(["31st March 2025"], {"All": "Date,District Council,Number\n1st,Belfast,1\n"}),
            pytest.raises(NISRAValidationError, match="Unexpected columns"),
        ):
            pv.get_vacancy_rates_opendatani()

    def test_domestic_resource_is_not_confused_with_non_domestic(self, serve_odni):
        with serve_odni(["31st March 2025"]):
            df = pv.get_vacancy_rates_opendatani(period="2025Q1")
        by_sector = df[df["lgd"] == "Belfast"].set_index("sector")["properties"]
        assert by_sector.to_dict() == {"Domestic": 1000, "Non-domestic": 100, "All": 1100}


class TestCombined:
    def test_pxstat_first_with_opendatani_for_other_quarters(self, serve_odni):
        # OpenDataNI holds 2024Q4 (before PxStat), 2025Q1 and Q2 (overlap) and 2025Q3 (after)
        labels = ["31st December 2024", "31st March 2025", "30th June 2025", "30th September 2025"]
        with patch.object(pv, "read_dataset", return_value=_pxstat()), serve_odni(labels):
            df = pv.get_vacancy_rates()
        assert df["period"].unique().tolist() == ["2024Q4", "2025Q1", "2025Q2", "2025Q3"]
        assert df.groupby("period")["source"].unique().map(list).to_dict() == {
            "2024Q4": ["opendatani"],
            "2025Q1": ["pxstat"],
            "2025Q2": ["pxstat"],
            "2025Q3": ["opendatani"],
        }
        assert not df.duplicated(["period", "lgd", "sector"]).any()
        assert df.attrs["periods_by_source"] == {
            "opendatani": ["2024Q4", "2025Q3"],
            "pxstat": ["2025Q1", "2025Q2"],
        }

    def test_period_filter(self, serve_odni):
        with patch.object(pv, "read_dataset", return_value=_pxstat()), serve_odni(["30th September 2025"]):
            one = pv.get_vacancy_rates(period="2025Q3")
            assert one["source"].unique().tolist() == ["opendatani"]
            with pytest.raises(NISRADataNotFoundError, match="2019Q1"):
                pv.get_vacancy_rates(period="2019Q1")


@pytest.mark.integration
class TestLiveSmoke:
    def test_sources_agree_where_they_overlap(self):
        px = pv.get_vacancy_rates_pxstat()
        od = pv.get_vacancy_rates_opendatani()
        merged = px.merge(od, on=["period", "lgd", "sector"], suffixes=("_px", "_od"))
        assert merged["period"].nunique() == 10
        for column in ("properties", "vacant_properties", "vacancy_rate_pct"):
            assert (merged[f"{column}_px"] == merged[f"{column}_od"]).all()
        for frame in (px, od):
            ni = frame[frame["is_total"]].set_index(["period", "sector"])["vacant_properties"]
            districts = frame[~frame["is_total"]].groupby(["period", "sector"])["vacant_properties"].sum()
            assert (ni == districts).all()
            assert frame["lgd_code"][~frame["is_total"]].notna().all()
        combined = pv.get_vacancy_rates()
        assert combined["period"].max() == od["period"].max()
        assert not combined.duplicated(["period", "lgd", "sector"]).any()
        with pytest.raises(NISRADataNotFoundError):
            pv.get_vacancy_rates(period="1999Q1")
