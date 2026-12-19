"""Tests for Census household tenure (PxStat TS031 by district and TS001 history).

Offline tests build PxStat-shaped frames in code; one live smoke test checks the real cubes.
"""

from unittest.mock import patch

import pandas as pd
import pytest

from bolster.data_sources.nisra import census_tenure as ct
from bolster.data_sources.nisra._base import NISRADataNotFoundError

TENURES = [(1, "Owner occupied: Owns outright"), (6, ct.PRIVATE_RENTED)]


def _ts031():
    rows = []
    for year in (2011, 2021):
        for code, lgd in (("N09000003", "Belfast"), ("N09000001", "Antrim and Newtownabbey")):
            for tenure_code, tenure in TENURES:
                rows.append(
                    {
                        "TLIST(A1)": year,
                        "LGD2014": code,
                        "Local Government District": lgd,
                        "HH_TENURE_AGG8": tenure_code,
                        "Tenure": tenure,
                        "VALUE": 1000 + year + tenure_code,
                    }
                )
    return pd.DataFrame(rows)


def _ts001():
    return pd.DataFrame(
        {
            "TLIST(A1)": [2021, 1981],
            "HH_TENURE_HIST": [3, 3],
            "Household Tenure": ["Private rented", "Private rented"],
            "VALUE": [120, 41605],
        }
    )


class TestByLgd:
    def test_tidy(self):
        with patch.object(ct, "read_dataset", return_value=_ts031()) as read:
            df = ct.get_household_tenure_by_lgd(force_refresh=True)
        read.assert_called_once_with("TS031", force_refresh=True)
        assert list(df.columns) == ["year", "lgd_code", "lgd", "tenure_code", "tenure", "households"]
        assert df["year"].tolist() == [2011] * 4 + [2021] * 4
        assert df["lgd_code"].tolist()[:2] == ["N09000001", "N09000001"]
        assert str(df["households"].dtype) == "Int64"
        private = df[(df["tenure"] == ct.PRIVATE_RENTED) & (df["year"] == 2021) & (df["lgd"] == "Belfast")]
        assert private["households"].tolist() == [1000 + 2021 + 6]

    def test_year_filter(self):
        with patch.object(ct, "read_dataset", return_value=_ts031()):
            assert ct.get_household_tenure_by_lgd(year=2021)["year"].unique().tolist() == [2021]
            with pytest.raises(NISRADataNotFoundError, match="2011, 2021"):
                ct.get_household_tenure_by_lgd(year=2001)


def test_history():
    with patch.object(ct, "read_dataset", return_value=_ts001()) as read:
        df = ct.get_household_tenure_history()
    read.assert_called_once_with("TS001", force_refresh=False)
    assert list(df.columns) == ["year", "tenure_code", "tenure", "households"]
    assert df["year"].tolist() == [1981, 2021]
    assert df["households"].tolist() == [41605, 120]


@pytest.mark.integration
class TestLiveSmoke:
    def test_cubes_are_complete(self):
        by_lgd = ct.get_household_tenure_by_lgd()
        assert len(by_lgd) == 2 * 11 * 8
        assert by_lgd["households"].notna().all()
        assert by_lgd["lgd_code"].nunique() == 11
        history = ct.get_household_tenure_history()
        assert history["year"].tolist()[0] == 1981
        assert history["year"].max() == 2021
        private = history[history["tenure"] == "Private rented"].set_index("year")["households"]
        assert private.loc[2021] > private.loc[1981]
