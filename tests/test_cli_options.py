"""Shared CLI options: tagged options, the --save alias and emit()."""

import json

import click
import pandas as pd
import pytest
from click.testing import CliRunner

from bolster.cli_options import ROLE_CACHE, ROLE_OUTPUT, emit, note, output_options, parameter_role, refresh_option

DF = pd.DataFrame({"name": ["a", "b"], "n": [1, 2], "when": pd.to_datetime(["2024-01-01", "2024-01-08"])})


@click.command()
@click.option("--year", type=int)
@output_options
@refresh_option
def demo(year, output_format, export, force_refresh):
    click.echo(f"year={year} format={output_format} export={export} refresh={force_refresh}")


def _run(*args):
    return CliRunner().invoke(demo, list(args))


def test_roles_are_tagged_and_domain_params_are_not():
    roles = {p.name: parameter_role(p) for p in demo.params}
    assert roles["year"] is None
    assert roles["output_format"] == ROLE_OUTPUT
    assert roles["export"] == ROLE_OUTPUT
    assert roles["save_deprecated"] == ROLE_OUTPUT
    assert roles["force_refresh"] == ROLE_CACHE


def test_defaults_and_choices():
    r = _run()
    assert r.exit_code == 0
    assert "format=table export=None refresh=False" in r.output
    fmt = next(p for p in demo.params if p.name == "output_format")
    assert list(fmt.type.choices) == ["table", "csv", "json"]
    assert _run("--format", "yaml").exit_code != 0


def test_tag_is_not_shown_in_help_and_save_is_hidden():
    out = _run("--help").output
    assert "--export" in out and "--format" in out and "--force-refresh" in out
    assert "--save" not in out
    assert "role" not in out.lower()


def test_save_is_a_deprecated_alias_for_export():
    r = CliRunner().invoke(demo, ["--save", "x.csv"])
    assert r.exit_code == 0
    assert "export=x.csv" in r.output
    assert "--save is deprecated" in r.output  # CliRunner merges stderr into output


def test_explicit_export_wins_over_save():
    r = CliRunner().invoke(demo, ["--save", "old.csv", "--export", "new.csv"])
    assert "export=new.csv" in r.output


def test_emit_csv_and_json(capsys):
    @click.command()
    @click.option("--fmt", default="csv")
    def c(fmt):
        emit(DF, fmt)

    csv_out = CliRunner().invoke(c, ["--fmt", "csv"]).output
    assert csv_out.splitlines()[0] == "name,n,when"
    data = json.loads(CliRunner().invoke(c, ["--fmt", "json"]).output)
    assert data[0] == {"name": "a", "n": 1, "when": "2024-01-01T00:00:00.000"}


def test_emit_table_uses_rich_and_reports_row_count():
    @click.command()
    def c():
        emit(DF, "table")

    out = CliRunner().invoke(c).output
    assert "name" in out and "2 rows" in out


def test_emit_empty_frame_does_not_crash():
    @click.command()
    def c():
        emit(pd.DataFrame({"x": []}), "table")

    assert CliRunner().invoke(c).exit_code == 0


def test_emit_dict_of_frames_csv_and_json():
    frames = {"one": DF, "two": DF.head(1)}

    @click.command()
    @click.option("--fmt", default="csv")
    def c(fmt):
        emit(frames, fmt)

    assert "# one" in CliRunner().invoke(c, ["--fmt", "csv"]).output
    assert set(json.loads(CliRunner().invoke(c, ["--fmt", "json"]).output)) == {"one", "two"}


@pytest.mark.parametrize(
    ("name", "fmt", "suffix"), [("o.csv", "table", ".csv"), ("o.json", "table", ".json"), ("o", "json", "")]
)
def test_export_single_frame(tmp_path, name, fmt, suffix):
    target = tmp_path / name
    emit(DF, fmt, str(target))
    assert target.exists()
    text = target.read_text()
    assert text.lstrip().startswith("[") if (suffix == ".json" or fmt == "json") else text.startswith("name,n,when")


def test_export_dict_writes_one_file_per_table(tmp_path):
    emit({"a": DF, "b": DF}, "csv", str(tmp_path / "out.csv"))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out_a.csv", "out_b.csv"]


def test_table_cells_drop_midnight_and_pluralise():
    @click.command()
    def c():
        emit(DF.head(1), "table")

    out = CliRunner().invoke(c).output
    assert "2024-01-01" in out and "00:00:00" not in out
    assert "1 row" in out and "1 rows" not in out


def test_table_is_capped_but_csv_is_not():
    big = pd.DataFrame({"x": range(250)})

    @click.command()
    @click.option("--fmt", default="table")
    def c(fmt):
        emit(big, fmt)

    table = CliRunner().invoke(c).output
    assert "showing the first 200 of 250 rows" in table
    assert len(CliRunner().invoke(c, ["--fmt", "csv"]).output.splitlines()) == 251


def test_unexpected_errors_are_reported_on_stderr_and_abort():
    @click.command()
    @output_options
    @refresh_option
    def boom(output_format, export, force_refresh):
        raise ValueError("source is down")

    r = CliRunner().invoke(boom, [])
    assert r.exit_code == 1
    assert "source is down" in r.output
    assert "--force-refresh" in r.output


def test_click_exceptions_pass_through_the_guard():
    @click.command()
    @output_options
    def bad(output_format, export):
        raise click.UsageError("nope")

    r = CliRunner().invoke(bad, [])
    assert r.exit_code == 2 and "nope" in r.output


def test_note_goes_to_stderr_not_stdout():
    @click.command()
    def c():
        note("hello")
        click.echo("data")

    r = CliRunner().invoke(c, [])
    assert r.stdout == "data\n"
    assert "hello" in r.stderr


def test_empty_frame_is_reported_not_rendered():
    @click.command()
    def c():
        emit(pd.DataFrame({"x": []}), "table")

    r = CliRunner().invoke(c, [])
    assert "No rows" in r.stderr and r.stdout.strip() == ""
