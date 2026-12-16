"""Tests for the curated synonym fallback of ``pxstat.search_matrices``.

Offline tests use a small in-memory catalogue; one ``network`` test checks every
mapped term against the live catalogue.

Live verification of the shipped map (1,313 matrices; whole word plus optional plural
against label and code, the default ``search_matrices`` scope). All 52 keys return no rows
from a direct search and every one of the 69 terms matches at least one matrix
(matrices per term):
accommodation 12, agriculture 3, air 2, arts 4, benefit 8, births 10, business 13,
businesses 4, children 10, claimant 5, court 1, culture 4, death 47, deaths 28,
deprivation 9, disability 17, earnings 1, education 29, electricity 7, emissions 6,
employment 19, enterprise 1, environment 5, ethnic 21, export 4, farm 6, farming 1, fuel
3, gas 11, heating 3, hospital 5, house 18, housing 12, illness 1, income 10, justice 5,
labour 4, licence 5, migration 3, mortality 1, mortgage 6, offence 6, patient 13,
pensioner 2, pollution 1, population 91, poverty 2, price 11, prices 4, prison 2,
property 5, pupils 25, renewable 1, rent 1, river 1, road 15, school 43, sentence 1,
sport 5, tenure 10, tourism 3, trade 5, traffic 11, unemployment 4, vehicle 7, vehicles
2, waste 3, water 7, youth 2.
Rows returned per key by default:
energy/wealth 23; power 10; dwelling/dwellings/homes 52; benefits/welfare/worker/workers
24; wage/wages/salary 34; unemployed 32;
holiday/holidays/visitor/visitors/tourist/tourists/hotel/hotels/sewage 15; economy 60;
inflation/museum/museums 11; company/companies 14; climate/jail 13;
rubbish/landfill/recycling/courts 8; rivers 7; cars 27; elderly/ageing/aging 2; kids 54;
exam/exams 85; livestock/crop/crops 9; died 48; demographic/demographics 153;
sick/sickness 35; immigration 3.
"""

import warnings

import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli import cli
from bolster.data_sources.nisra import pxstat
from bolster.data_sources.nisra.pxstat_synonyms import SYNONYMS

_ROWS = [
    ("ELECNI", "Electricity generation", "NI", "Fuel type"),
    ("RENEWLGD", "Renewable capacity", "LGD", "District"),
    ("HOUSNI", "House prices", "NI", "Property type"),
    ("HOUSELGD", "Households by district", "LGD", "District"),
    ("WDTHS", "Deaths registered", "other", "Age group"),
]
CATALOGUE = pd.DataFrame(
    [
        {
            "code": code,
            "label": label,
            "geography": geography,
            "last_updated": pd.Timestamp("2025-01-01", tz="UTC"),
            "first_period": "2020",
            "last_period": "2024",
            "dimensions": dimensions,
            "stale": False,
        }
        for code, label, geography, dimensions in _ROWS
    ]
)
TEST_MAP = {
    "energy": ("electricity", "renewable", "nonsense"),
    "dwelling": ("house", "property"),
    "deaths": ("electricity",),
    "mystery": ("nonsense",),
}


@pytest.fixture
def catalogue(monkeypatch):
    monkeypatch.setattr(pxstat, "_load_catalogue", lambda *args, **kwargs: CATALOGUE)
    monkeypatch.setattr(pxstat, "SYNONYMS", TEST_MAP)


def test_fallback_when_direct_search_is_empty(catalogue):
    found = pxstat.search_matrices("energy")
    assert list(found["code"]) == ["ELECNI", "RENEWLGD"]
    assert list(found["matched_via"]) == ["synonym:electricity", "synonym:renewable"]
    assert list(found.columns)[-1] == "matched_via"


def test_whole_word_match_and_first_term_wins(catalogue):
    # "house" matches the "House prices" row, not "Households"; "property" also hits it
    found = pxstat.search_matrices("Dwelling", details=False)
    assert list(found["code"]) == ["HOUSNI"]
    assert list(found["matched_via"]) == ["synonym:house"]
    assert list(found.columns) == ["code", "label", "geography", "matched_via"]


def test_direct_hits_are_unchanged(catalogue):
    # "deaths" is a map key but already matches directly, so the map is not consulted
    with_synonyms = pxstat.search_matrices("deaths")
    pd.testing.assert_frame_equal(with_synonyms, pxstat.search_matrices("deaths", synonyms=False))
    assert "matched_via" not in with_synonyms.columns
    assert list(with_synonyms["code"]) == ["WDTHS"]


def test_synonyms_false_disables_fallback(catalogue):
    assert pxstat.search_matrices("energy", synonyms=False).empty


def test_unknown_word_and_unmatched_terms_stay_empty(catalogue):
    unknown = pxstat.search_matrices("zzz")
    assert unknown.empty and "matched_via" not in unknown.columns
    assert pxstat.search_matrices("mystery").empty


def test_geography_filter_applies_to_fallback(catalogue):
    assert list(pxstat.search_matrices("energy", geography="LGD")["code"]) == ["RENEWLGD"]
    assert pxstat.search_matrices("dwelling", geography="LGD").empty


def test_order_is_direct_then_synonyms_then_fuzzy(catalogue):
    mapped = pxstat.search_matrices("energy", fuzzy=True)
    assert "matched_via" in mapped.columns and "score" not in mapped.columns
    typo = pxstat.search_matrices("electricty", fuzzy=True)
    assert "score" in typo.columns and "matched_via" not in typo.columns
    assert list(typo["code"])[0] == "ELECNI"
    off = pxstat.search_matrices("energy", fuzzy=True, synonyms=False)
    assert "matched_via" not in off.columns


def test_cli_shows_matched_via_and_can_disable(catalogue):
    runner = CliRunner()
    result = runner.invoke(cli, ["nisra", "pxstat-search", "energy", "--format", "json"])
    assert result.exit_code == 0, result.output
    assert "synonym:electricity" in result.output
    off = runner.invoke(cli, ["nisra", "pxstat-search", "energy", "--no-synonyms"])
    assert off.exit_code == 0 and "ELECNI" not in off.output


def test_map_shape():
    assert len(SYNONYMS) >= 50
    for word, terms in SYNONYMS.items():
        assert word == word.lower() and terms and len(set(terms)) == len(terms)


@pytest.mark.network
def test_live_map_hygiene_warns_on_catalogue_drift():
    """Report (never fail) when the live PxStat catalogue drifts away from the map.

    The catalogue belongs to NISRA: a matrix appearing or disappearing must not block every pull
    request. Dead terms (no live match) and shadowed keys (already match directly, so the fallback
    never applies) are therefore warnings to act on when convenient. The map's own structure is
    checked offline and strictly by ``test_map_shape``.
    """
    live = pxstat._load_catalogue(pxstat.FULL_CATALOGUE_DATE, 24, False, 60)
    dead = sorted(
        {
            term
            for terms in SYNONYMS.values()
            for term in terms
            if pxstat._match(live, pxstat._term_regex(term), False).empty
        }
    )
    shadowed = [word for word in SYNONYMS if not pxstat.search_matrices(word, synonyms=False).empty]
    if dead:
        warnings.warn(f"pxstat synonym map: terms with no live catalogue match: {dead}", UserWarning, stacklevel=1)
    if shadowed:
        warnings.warn(
            f"pxstat synonym map: keys that already match directly (the map never applies): {shadowed}",
            UserWarning,
            stacklevel=1,
        )
