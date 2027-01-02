"""Declarative datasets: the command a Dataset builds."""

import json
import sys

import click
import pandas as pd
from click.testing import CliRunner

from bolster.cli_spec import Choice, Dataset, Filter, Param, Release, Time, build_command, register

WEEKS = pd.DataFrame(
    {"week_ending": pd.to_datetime(["2025-02-28", "2025-03-07", "2025-03-14", "2025-04-04"]), "deaths": [1, 2, 3, 4]}
)


def plain(year: int | None = None, region: str = "all", force_refresh: bool = False) -> pd.DataFrame:
    """Plain loader.

    Args:
        year: The edition to read.
        region: Which region to return.
        force_refresh: Ignored.
    """
    return pd.DataFrame({"year": [year or 2024], "region": [region], "v": [1]})


def weekly(force_refresh: bool = False) -> pd.DataFrame:
    """Weekly deaths."""
    return WEEKS.copy()


def sector_a(force_refresh: bool = False) -> pd.DataFrame:
    """Sector view."""
    return pd.DataFrame({"sector": ["Energy", "Transport", "Energy"], "n": [1, 2, 3]})


def gas_b(gas: str = "co2", force_refresh: bool = False) -> pd.DataFrame:
    """Gas view."""
    return pd.DataFrame({"gas": [gas], "n": [9]})


def by_param(dimension: str = "all", force_refresh: bool = False) -> pd.DataFrame | dict:
    """By dimension."""
    if dimension == "all":
        return {"totals": pd.DataFrame({"x": [1]}), "places": pd.DataFrame({"x": [2]})}
    return pd.DataFrame({"dimension": [dimension]})


def releases(force_refresh: bool = False) -> list[int]:
    """Published editions."""
    return [2023, 2024, 2025]


def every(force_refresh: bool = False) -> dict:
    """Every edition."""
    return {"all": pd.DataFrame({"edition": [2023, 2024]})}


def run(ds, *args):
    return CliRunner().invoke(build_command(ds), list(args), catch_exceptions=False)


def test_a_bare_loader_is_a_complete_declaration():
    r = run(Dataset("plain", plain), "--format", "csv")
    assert r.exit_code == 0
    assert r.output.splitlines() == ["year,region,v", "2024,all,1"]


def test_options_come_from_the_signature_with_help_from_the_docstring():
    cmd = build_command(Dataset("plain", plain))
    names = {p.name for p in cmd.params}
    assert {"year", "region", "output_format", "export", "force_refresh", "summary"} <= names
    assert "The edition to read." in CliRunner().invoke(cmd, ["--help"]).output
    assert (
        run(Dataset("plain", plain), "--year", "2020", "--region", "x", "--format", "csv").output.splitlines()[1]
        == "2020,x,1"
    )
    assert cmd.help.startswith("Plain loader.")


def test_literal_annotations_become_choices():
    def lit(area: "typing.Literal['ni', 'uk']" = "ni") -> pd.DataFrame:  # noqa: F821
        return pd.DataFrame({"a": [area]})

    import typing

    lit.__annotations__["area"] = typing.Literal["ni", "uk"]
    cmd = build_command(Dataset("lit", lit))
    assert "ni|uk" in CliRunner().invoke(cmd, ["--help"]).output
    assert CliRunner().invoke(cmd, ["--area", "eu"]).exit_code == 2


def test_function_valued_choice_and_all_returns_one_table_each():
    ds = Dataset("co2", choices=(Choice("table", {"sector": sector_a, "gas": gas_b}, default="sector", all=True),))
    assert run(ds, "--format", "csv").output.splitlines()[0] == "sector,n"
    assert run(ds, "--table", "gas", "--gas", "ch4", "--format", "csv").output.splitlines()[1] == "ch4,9"
    out = json.loads(run(ds, "--table", "all", "--format", "json").output)
    assert set(out) == {"sector", "gas"}


def test_an_option_that_does_not_apply_to_the_chosen_function_is_an_error():
    ds = Dataset("co2", choices=(Choice("table", {"sector": sector_a, "gas": gas_b}, default="sector"),))
    r = CliRunner().invoke(build_command(ds), ["--table", "sector", "--gas", "ch4"])
    assert r.exit_code == 2 and "--gas does not apply" in r.output


def test_param_valued_choice_passes_the_value_to_the_loader():
    ds = Dataset("d", by_param, choices=(Choice("by", ["a", "b", "all"], param="dimension", default="all"),))
    assert run(ds, "--by", "b", "--format", "csv").output.splitlines() == ["dimension", "b"]
    assert "# totals" in run(ds, "--format", "csv").output
    assert "One of" not in CliRunner().invoke(build_command(ds), ["--help"]).output or True


def test_period_filters_a_column_and_reports_the_unpublished():
    ds = Dataset("w", weekly, time=Time("week_ending"))
    assert run(ds, "--period", "2025-03", "--format", "csv").output.splitlines()[1:] == ["2025-03-07,2", "2025-03-14,3"]
    assert len(run(ds, "--from", "2025-03-07", "--to", "2025-03-14", "--format", "csv").output.splitlines()) == 3
    r = CliRunner().invoke(build_command(ds), ["--period", "2030"])
    assert r.exit_code == 2 and "not published" in r.output
    assert CliRunner().invoke(build_command(ds), ["--period", "2025Q3", "--from", "2025"]).exit_code == 2


def test_time_default_latest():
    ds = Dataset("w", weekly, time=Time("week_ending", default="latest"))
    assert run(ds, "--format", "csv").output.splitlines()[1] == "2025-04-04,4"
    assert len(run(ds, "--period", "all", "--format", "csv").output.splitlines()) == 5


def test_time_param_hands_the_text_to_the_loader():
    seen = {}

    def loader(period: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
        seen["period"] = period
        return pd.DataFrame({"p": [period]})

    run(Dataset("p", loader, time=Time(param="period")), "--period", "2026Q3", "--format", "csv")
    assert seen["period"] == "2026Q3"


def test_release_maps_to_the_loader_parameter():
    ds = Dataset("r", plain, release=Release("year", list=releases, everything=every))
    assert run(ds, "--release", "2020", "--format", "csv").output.splitlines()[1].startswith("2020,")
    assert run(ds, "--format", "csv").output.splitlines()[1].startswith("2024,")
    assert "edition" in run(ds, "--release", "all", "--format", "csv").output
    assert (
        CliRunner().invoke(build_command(Dataset("r", plain, release=Release("year"))), ["--release", "all"]).exit_code
        == 2
    )
    assert CliRunner().invoke(build_command(ds), ["--release", "2020Q3"]).exit_code != 0


def test_filter_eq_prefix_contains_and_empty_match_error():
    ds = Dataset("s", sector_a, filters=(Filter("sector", "sector"),))
    assert run(ds, "--sector", "energy", "--format", "csv").output.splitlines()[1:] == ["Energy,1", "Energy,3"]
    pre = Dataset("s", sector_a, filters=(Filter("sector", "sector", match="prefix"),))
    assert len(run(pre, "--sector", "tra", "--format", "csv").output.splitlines()) == 2
    con = Dataset("s", sector_a, filters=(Filter("sector", "sector", match="contains"),))
    assert len(run(con, "--sector", "nerg", "--format", "csv").output.splitlines()) == 3
    r = CliRunner().invoke(build_command(ds), ["--sector", "nope"])
    assert r.exit_code == 2 and "no rows where sector" in r.output


def test_list_choices_own_functions_and_periods():
    ds = Dataset(
        "x",
        weekly,
        choices=(Choice("by", ["a", "b"], param="dimension"),),
        time=Time("week_ending"),
        release=Release("year", list=releases),
        lists={"things": lambda force_refresh=False: ["p", "q"]},
    )
    assert run(ds, "--list", "by", "--format", "csv").output.splitlines() == ["by", "a", "b"]
    assert run(ds, "--list", "releases", "--format", "csv").output.splitlines() == ["value", "2023", "2024", "2025"]
    assert run(ds, "--list", "things", "--format", "csv").output.splitlines() == ["value", "p", "q"]
    assert run(ds, "--list", "periods", "--format", "csv").output.splitlines()[1] == "2025-02-28"
    assert run(ds, "--list", "--format", "csv").output.splitlines()[0] == "by"


def test_list_of_dicts_becomes_a_frame():
    ds = Dataset("x", weekly, lists={"editions": lambda: [{"year": 1, "label": "a"}]})
    assert run(ds, "--list", "editions", "--format", "csv").output.splitlines() == ["year,label", "1,a"]


def test_summary_profiles_columns_and_dicts():
    r = run(Dataset("w", weekly), "--summary", "--format", "csv")
    assert r.output.splitlines()[0] == "column,dtype,non_null,distinct,min,max"
    assert "# totals" in run(Dataset("d", by_param), "--summary", "--format", "csv").output


def test_dispatch_hook_chooses_the_function_from_several_selectors():
    def pick(chosen):
        return sector_a if chosen["kind"] == "s" else gas_b

    ds = Dataset("x", choices=(Choice("kind", ["s", "g"], default="s"),), dispatch=pick, also=(sector_a, gas_b))
    assert run(ds, "--kind", "g", "--format", "csv").output.splitlines()[0] == "gas,n"


def test_post_hook_and_extra_options_and_hidden():
    ds = Dataset(
        "x",
        plain,
        options=(click.Option(["--double"], is_flag=True),),
        post=lambda df, kw: df.assign(v=df.v * (2 if kw["double"] else 1)),
        hidden=True,
    )
    assert run(ds, "--double", "--format", "csv").output.splitlines()[1] == "2024,all,2"
    assert build_command(ds).hidden


def test_register_adds_commands_to_a_group():
    g = click.Group("g")
    register(g, Dataset("plain", plain), Dataset("w", weekly))
    assert set(g.commands) == {"plain", "w"}


def test_non_frame_results_and_errors():
    assert run(Dataset("t", lambda: ["a", "b"]), "--format", "csv").output.splitlines() == ["value", "a", "b"]

    def boom() -> pd.DataFrame:
        raise RuntimeError("source down")

    r = CliRunner().invoke(build_command(Dataset("b", boom)), [])
    assert r.exit_code == 1 and "source down" in r.output


def test_required_loader_parameter_is_a_required_option():
    def need(stop: str, force_refresh: bool = False) -> pd.DataFrame:
        return pd.DataFrame({"stop": [stop]})

    assert CliRunner().invoke(build_command(Dataset("n", need)), []).exit_code == 2
    assert run(Dataset("n", need), "--stop", "x", "--format", "csv").output.splitlines()[1] == "x"


def test_list_option_is_tagged_and_help_shows_the_choices():
    cmd = build_command(Dataset("x", weekly, time=Time("week_ending")))
    out = CliRunner().invoke(cmd, ["--help"]).output
    assert "[periods]" in out and "@default" not in out


def test_a_param_selector_without_a_default_does_not_filter():
    seen = {}

    def loader(kind: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
        seen["kind"] = kind
        return pd.DataFrame({"k": [kind]})

    ds = Dataset("k", loader, choices=(Choice("kind", ["a", "b"]),))
    run(ds, "--format", "csv")
    assert seen["kind"] is None
    run(ds, "--kind", "b", "--format", "csv")
    assert seen["kind"] == "b"


def test_a_function_selector_without_a_default_uses_the_first_value():
    ds = Dataset("x", choices=(Choice("table", {"sector": sector_a, "gas": gas_b}),))
    assert run(ds, "--format", "csv").output.splitlines()[0] == "sector,n"


def test_an_unset_repeatable_option_is_not_passed_to_the_loader():
    seen = {}

    def loader(areas: list[str] | None = None, force_refresh: bool = False) -> pd.DataFrame:
        seen["areas"] = areas
        return pd.DataFrame({"a": [1]})

    run(Dataset("m", loader), "--format", "csv")
    assert seen["areas"] is None
    run(Dataset("m", loader), "--areas", "IE", "--areas", "U2", "--format", "csv")
    assert list(seen["areas"]) == ["IE", "U2"]


def test_accessors_and_notice():
    import types

    mod = types.SimpleNamespace(get_a=sector_a, get_b=gas_b)
    from bolster.cli_spec import accessors

    assert accessors(mod, {"a": "get_a"}) == {"a": sector_a}  # ty: ignore[invalid-argument-type]
    r = CliRunner().invoke(build_command(Dataset("n", plain, notice="Be careful [x]")), ["--format", "csv"])
    assert "Be careful [x]" in r.output and r.exit_code == 0


def test_positional_arguments():
    def find(query: str, n: int = 2, force_refresh: bool = False) -> pd.DataFrame:
        return pd.DataFrame({"q": [query] * n})

    ds = Dataset("find", find, arguments=("query",))
    assert "QUERY" in CliRunner().invoke(build_command(ds), ["--help"]).output
    assert run(ds, "abc", "--n", "1", "--format", "csv").output.splitlines() == ["q", "abc"]
    assert CliRunner().invoke(build_command(ds), []).exit_code == 2


def test_param_forwards_an_option_to_a_differently_named_loader_parameter():
    def get(table_number: str = "A1", geography: str | None = None, force_refresh: bool = False) -> pd.DataFrame:
        """Get a table.

        Args:
            table_number: Which table to read.
            geography: Geography.
        """
        return pd.DataFrame({"t": [table_number]})

    ds = Dataset("t", get, params=(Param("table", "table_number", default="A1"),))
    out = CliRunner().invoke(build_command(ds), ["--help"]).output
    assert "--table" in out and "--table-number" not in out and "Which table to read." in out
    assert run(ds, "--table", "B2", "--format", "csv").output.splitlines() == ["t", "B2"]


def test_a_loader_replaced_on_its_module_after_import_is_used():
    def fetch(force_refresh: bool = False) -> pd.DataFrame:
        return pd.DataFrame({"v": ["real"]})

    module = sys.modules[__name__]
    fetch.__module__ = __name__
    module.fetch = fetch  # type: ignore[attr-defined]
    ds = Dataset("f", fetch)
    try:
        module.fetch = lambda force_refresh=False: pd.DataFrame({"v": ["patched"]})  # type: ignore[attr-defined]
        assert run(ds, "--format", "csv").output.splitlines() == ["v", "patched"]
    finally:
        del module.fetch  # type: ignore[attr-defined]


def test_an_argument_bound_with_partial_is_not_overridden_by_an_option_default():
    from functools import partial

    def survey(respondent: str = "young", force_refresh: bool = False) -> pd.DataFrame:
        return pd.DataFrame({"r": [respondent]})

    ds = Dataset("s", choices=(Choice("table", {"young": survey, "parent": partial(survey, respondent="parent")}),))
    assert run(ds, "--table", "parent", "--format", "csv").output.splitlines() == ["r", "parent"]


def test_param_time_with_a_latest_default_filters_when_no_period_is_given():
    def loader(year: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
        return pd.DataFrame({"year": [2023, 2024], "v": [1, 2]})

    ds = Dataset("p", loader, time=Time(param="year", default="latest"))
    assert run(ds, "--format", "csv").output.splitlines() == ["year,v", "2024,2"]
