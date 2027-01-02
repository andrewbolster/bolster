"""Tests for health_ni.direct_payments.

Offline tests patch page discovery and the download with small CSVs built in code, shaped like the
Department of Health files; one light live smoke test reads the real release.
"""

from unittest.mock import patch

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.health_ni import direct_payments as dp
from bolster.data_sources.health_ni._base import NISRADataNotFoundError, NISRAValidationError

_MOD = "bolster.data_sources.health_ni.direct_payments"
NOTE = "Note 1: A regional minimum rate may cause inconsistency. Note 2: Western recoding."

TRUST_CSV = f"""Quarter_Ending,HSC_Trust,Payments,Amount_GBP,"{NOTE}"
30/09/2026,Belfast HSC Trust,"1,161","4,057,644.79",
30/09/2026,Western HSC Trust,"1,802","6,347,054.32",
30/06/2026,Western HSC Trust,100,400.50,
30/06/2026,Belfast HSC Trust,0,0,
"""

GROUP_CSV = f"""Quarter_Ending,Area,Client_group,Payments,Amount_GBP,"{NOTE}"
30/09/2026,Northern Ireland,Elderly,"2,000","7,575,527.10",
30/09/2026,Northern Ireland,Primary Health and Adult Community,0,0,
30/06/2026,Northern Ireland,Elderly,50,100.00,
"""


@pytest.fixture
def serve(tmp_path):
    """Patch discovery and download so the module reads a CSV given as text."""

    def _serve(text, name="file.csv"):
        path = tmp_path / name
        path.write_text(text)
        patches = [
            patch(
                f"{_MOD}.list_dated_publications",
                return_value=pd.DataFrame({"url": ["https://x/pub-b", "https://x/pub-a"]}),
            ),
            patch(f"{_MOD}.find_publication_csv", return_value="https://x/file.csv"),
            patch(f"{_MOD}.download_file", return_value=path),
        ]
        for p in patches:
            p.start()
        return patches

    started = []

    def run(text):
        started.extend(_serve(text))

    yield run
    for p in started:
        p.stop()


class TestByTrust:
    def test_parses_codes_dates_and_numbers(self, serve):
        serve(TRUST_CSV)
        df = dp.get_by_trust()
        assert list(df["trust_code"]) == ["BHSCT", "WHSCT", "BHSCT", "WHSCT"]
        assert df["quarter_end"].min() == pd.Timestamp("2026-06-30")
        assert df["quarter_end"].is_monotonic_increasing
        top = df[(df.trust_code == "BHSCT") & (df.quarter_end == "2026-09-30")].iloc[0]
        assert top["payments"] == 1161 and top["amount_gbp"] == pytest.approx(4057644.79)
        assert top["avg_payment_gbp"] == pytest.approx(4057644.79 / 1161)
        assert df.attrs["notes"].startswith("Note 1")
        assert df.attrs["source_url"] == "https://x/file.csv"

    def test_zero_payments_have_no_average(self, serve):
        serve(TRUST_CSV)
        df = dp.get_by_trust(force_refresh=True)
        zero = df[(df.trust_code == "BHSCT") & (df.quarter_end == "2026-06-30")].iloc[0]
        assert zero["payments"] == 0 and pd.isna(zero["avg_payment_gbp"])

    def test_unknown_trust_raises(self, serve):
        serve(TRUST_CSV.replace("Belfast HSC Trust", "Atlantis HSC Trust"))
        with pytest.raises(NISRAValidationError, match="Atlantis"):
            dp.get_by_trust()

    def test_duplicate_rows_raise(self, serve):
        serve(TRUST_CSV + "30/06/2026,Belfast HSC Trust,1,1.00,\n")
        with pytest.raises(NISRAValidationError, match="Duplicate"):
            dp.get_by_trust()


class TestByClientGroup:
    def test_parses_group_codes(self, serve):
        serve(GROUP_CSV)
        df = dp.get_by_client_group()
        assert set(df["client_group_code"]) == {"elderly", "primary_health_and_adult_community"}
        assert set(df["area"]) == {"Northern Ireland"}
        zero = df[df.client_group_code == "primary_health_and_adult_community"].iloc[0]
        assert zero["payments"] == 0 and pd.isna(zero["avg_payment_gbp"])
        assert df.attrs["notes"].startswith("Note 1")

    def test_markers_become_nan_not_numbers(self, serve):
        serve(GROUP_CSV.replace("0,0,\n30/06", "[c],-,\n30/06"))
        df = dp.get_by_client_group()
        masked = df[df.client_group_code == "primary_health_and_adult_community"].iloc[0]
        assert pd.isna(masked["payments"]) and pd.isna(masked["amount_gbp"]) and pd.isna(masked["avg_payment_gbp"])


class TestErrors:
    def test_garbage_number(self, serve):
        serve(TRUST_CSV.replace('"1,161"', "lots"))
        with pytest.raises(NISRAValidationError, match="Non-numeric"):
            dp.get_by_trust()

    def test_bad_date(self, serve):
        serve(TRUST_CSV.replace("30/09/2026,Belfast", "2026-09-30,Belfast"))
        with pytest.raises(NISRAValidationError, match="Quarter_Ending"):
            dp.get_by_trust()

    def test_missing_column(self, serve):
        serve("Quarter_Ending,HSC_Trust,Payments\n30/09/2026,Belfast HSC Trust,5\n")
        with pytest.raises(NISRAValidationError, match="Amount_GBP"):
            dp.get_by_trust()

    def test_no_rows(self, serve):
        serve("Quarter_Ending,HSC_Trust,Payments,Amount_GBP\n")
        with pytest.raises(NISRADataNotFoundError, match="no rows"):
            dp.get_by_trust()

    def test_empty_file(self, serve):
        serve("")
        with pytest.raises(NISRADataNotFoundError, match="could not be read"):
            dp.get_by_trust()

    def test_publication_not_found_propagates(self):
        with (
            patch(f"{_MOD}.list_dated_publications", side_effect=NISRADataNotFoundError("none")),
            pytest.raises(NISRADataNotFoundError, match="none"),
        ):
            dp.get_by_trust()

    def test_latest_release_is_first_listed(self, serve):
        serve(TRUST_CSV)
        assert dp.latest_release_url() == "https://x/pub-b"


class TestValidate:
    def test_valid(self):
        assert dp.validate_data(pd.DataFrame({"payments": [1.0], "amount_gbp": [2.0]}), key=["payments"])

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            dp.validate_data(pd.DataFrame({"payments": [], "amount_gbp": []}))

    def test_negative(self):
        with pytest.raises(NISRAValidationError, match="Negative"):
            dp.validate_data(pd.DataFrame({"payments": [-1.0], "amount_gbp": [2.0]}))


class TestCli:
    @pytest.mark.parametrize(("dataset", "text"), [("trust", TRUST_CSV), ("client-group", GROUP_CSV)])
    def test_datasets_csv(self, serve, dataset, text):
        serve(text)
        result = CliRunner().invoke(cli, ["nisra", "direct-payments", "--format", "csv", "--table", dataset])
        assert result.exit_code == 0, result.output
        assert "quarter_end" in result.output

    def test_json_and_save(self, serve, tmp_path):
        serve(TRUST_CSV)
        as_json = CliRunner().invoke(cli, ["nisra", "direct-payments", "--format", "csv", "--format", "json"])
        saved_json = CliRunner().invoke(
            cli, ["nisra", "direct-payments", "--format", "csv", "--export", str(tmp_path / "o.json")]
        )
        saved_csv = CliRunner().invoke(
            cli, ["nisra", "direct-payments", "--format", "csv", "--export", str(tmp_path / "o.csv")]
        )
        assert as_json.exit_code == saved_json.exit_code == saved_csv.exit_code == 0
        assert "BHSCT" in (tmp_path / "o.json").read_text()
        assert "BHSCT" in (tmp_path / "o.csv").read_text()

    def test_error_aborts(self):
        with patch(f"{_MOD}.list_dated_publications", side_effect=NISRADataNotFoundError("none")):
            result = CliRunner().invoke(cli, ["nisra", "direct-payments", "--format", "csv"])
        assert result.exit_code != 0


@pytest.mark.network
def test_live_smoke_trust_and_client_group():
    trust = dp.get_by_trust(force_refresh=True)
    assert set(trust["trust_code"]) == set(dp.TRUST_CODES.values())
    assert trust["quarter_end"].min() == pd.Timestamp("2016-12-31")
    assert trust["payments"].min() > 0
    groups = dp.get_by_client_group()
    assert "elderly" in set(groups["client_group_code"])
    assert groups["quarter_end"].max() == trust["quarter_end"].max()
