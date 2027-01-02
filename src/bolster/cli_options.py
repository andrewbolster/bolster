"""Shared building blocks for ``bolster`` CLI commands.

Every data command used to declare its own ``--format``, ``--save`` and ``--force-refresh`` options and its own
output code. This module declares them once:

* :func:`output_options` adds ``--format table|csv|json`` (default ``table``) and ``--export PATH``. ``--save`` is
  still accepted as a deprecated, hidden alias and warns on stderr.
* :func:`refresh_option` adds ``--force-refresh``.
* :func:`emit` renders a DataFrame (or a dict of DataFrames) to the terminal or to file(s).

Each option carries a ``role`` tag (:class:`ToolingOption`). The tag is metadata only: it never appears in
``--help``. Other front ends (for example an MCP gateway) read it to decide what to do with a parameter, instead
of guessing from names. Roles: ``"output"`` (presentation and export), ``"cache"`` (bypass the local cache).
"""

from __future__ import annotations

import functools
from pathlib import Path
from typing import TYPE_CHECKING, Any

import click
import pandas as pd
from rich.console import Console
from rich.markup import escape
from rich.table import Table

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

FORMATS = ("table", "csv", "json")
TABLE_MAX_ROWS = 200
ROLE_OUTPUT = "output"
ROLE_CACHE = "cache"


_status: Any = None


def note(message: str, style: str | None = None, err: bool = True) -> None:  # noqa: ARG001
    """Print a human message to stderr so it never mixes with piped csv/json.

    ``err`` exists so calls converted from ``click.echo(..., err=True)`` keep working; notes always go to stderr.
    """
    _stop_status()
    Console(stderr=True, soft_wrap=True).print(message, style=style)


def _start_status(text: str) -> None:
    """Show a spinner on stderr while a command fetches data (terminals only)."""
    global _status
    console = Console(stderr=True)
    if console.is_terminal:
        _status = console.status(f"[bold green]{text}")
        _status.start()


def _stop_status() -> None:
    global _status
    if _status is not None:
        _status.stop()
        _status = None


class ToolingOption(click.Option):
    """A ``click.Option`` that carries a ``role`` tag for non-CLI consumers. The tag is invisible to the user."""

    def __init__(self, *args: Any, role: str | None = None, **kwargs: Any) -> None:
        """Accept everything ``click.Option`` does, plus the ``role`` tag."""
        super().__init__(*args, **kwargs)
        self.role = role


def parameter_role(param: click.Parameter) -> str | None:
    """The role tag of a parameter, or ``None`` for an ordinary (domain) parameter."""
    return getattr(param, "role", None)


def refresh_option(func: Callable) -> Callable:
    """Add ``--force-refresh`` (role ``cache``). The command receives ``force_refresh: bool``."""
    return click.option(
        "--force-refresh",
        "force_refresh",
        is_flag=True,
        default=False,
        cls=ToolingOption,
        role=ROLE_CACHE,
        help="Force re-download even if cached",
    )(func)


def _warn_save_deprecated(ctx: click.Context, param: click.Parameter, value: str | None) -> str | None:
    if value is not None:
        click.echo("Warning: --save is deprecated; use --export.", err=True)
    return value


def output_options(func: Callable) -> Callable:
    """Add ``--format`` and ``--export`` (plus the deprecated hidden ``--save``).

    The command receives ``output_format: str`` and ``export: str | None``; the deprecated ``--save`` value is
    folded into ``export`` before the command runs.
    """

    @functools.wraps(func)
    def wrapper(*args: Any, save_deprecated: str | None = None, **kwargs: Any) -> Any:
        if save_deprecated is not None and kwargs.get("export") is None:
            kwargs["export"] = save_deprecated
        _start_status("Fetching data...")
        try:
            return func(*args, **kwargs)
        except (click.ClickException, click.exceptions.Exit, click.Abort):
            raise
        except Exception as e:
            _stop_status()
            note(f"[bold red]Error:[/bold red] {escape(str(e))}")
            if kwargs.get("force_refresh") is False:
                note("[dim]Try again with --force-refresh to bypass the cache.[/dim]")
            raise click.Abort() from e
        finally:
            _stop_status()

    decorators = (
        click.option(
            "--save",
            "save_deprecated",
            cls=ToolingOption,
            role=ROLE_OUTPUT,
            hidden=True,
            callback=_warn_save_deprecated,
            help="Deprecated alias of --export.",
        ),
        click.option(
            "--export",
            "export",
            cls=ToolingOption,
            role=ROLE_OUTPUT,
            metavar="PATH",
            help="Write the data to a file instead of printing it (.json gives JSON, otherwise CSV; "
            "several tables are written as PATH_<name>.<ext>).",
        ),
        click.option(
            "--format",
            "output_format",
            type=click.Choice(FORMATS, case_sensitive=False),
            default="table",
            show_default=True,
            cls=ToolingOption,
            role=ROLE_OUTPUT,
            help="Output format.",
        ),
    )
    for decorate in decorators:
        wrapper = decorate(wrapper)
    return wrapper


def _records_json(df: pd.DataFrame) -> str:
    return df.to_json(orient="records", indent=2, date_format="iso") or "[]"


def _cell(value: Any) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, pd.Timestamp) and value == value.normalize():
        return value.strftime("%Y-%m-%d")
    return str(value)


def _wide_console() -> Console:
    """A console for tables: the terminal's width, or 200 columns when piped so headers do not fold."""
    console = Console()
    if not console.is_terminal:
        console = Console(width=200)
    return console


def _render_table(df: pd.DataFrame, console: Console, title: str | None = None) -> None:
    if df.empty:
        note("[yellow]No rows.[/yellow]")
        return
    shown = df.head(TABLE_MAX_ROWS)
    table = Table(title=title, title_justify="left", header_style="bold", row_styles=["", "dim"])
    for i, col in enumerate(shown.columns):
        numeric = pd.api.types.is_numeric_dtype(shown[col])
        table.add_column(str(col), justify="right" if numeric else "left", overflow="fold", no_wrap=i == 0)
    for row in shown.itertuples(index=False):
        table.add_row(*(_cell(v) for v in row))
    console.print(table)
    count = f"{len(df):,} row{'' if len(df) == 1 else 's'}"
    if len(df) > TABLE_MAX_ROWS:
        count = f"showing the first {TABLE_MAX_ROWS} of {count}; use --format csv or --export for all"
    console.print(f"[dim]{count}[/dim]")


def _export(frames: Mapping[str, pd.DataFrame] | pd.DataFrame, path: str, output_format: str) -> list[str]:
    """Write ``frames`` to ``path`` (or ``stem_<name>.ext`` per table); return the files written."""
    target = Path(path)
    as_json = output_format == "json" or target.suffix.lower() == ".json"
    written = []
    items = {"": frames} if isinstance(frames, pd.DataFrame) else dict(frames)
    for name, df in items.items():
        out = target if not name else target.with_name(f"{target.stem}_{name}{target.suffix or '.csv'}")
        if as_json:
            out.write_text(_records_json(df) + "\n")
        else:
            df.to_csv(out, index=False)
        written.append(str(out))
    return written


def emit(
    data: pd.DataFrame | Mapping[str, pd.DataFrame],
    output_format: str = "table",
    export: str | None = None,
    *,
    console: Console | None = None,
    title: str | None = None,
) -> None:
    """Render ``data`` in the requested format, or write it to ``export``.

    ``data`` is one DataFrame or a ``{name: DataFrame}`` mapping. Tables go through rich; csv and json go to stdout
    untouched so they can be piped. Status messages go to stderr so they never corrupt piped data.
    """
    _stop_status()
    fmt = (output_format or "table").lower()
    status = Console(stderr=True, soft_wrap=True)
    if export:
        for path in _export(data, export, fmt):
            status.print(f"[green]Exported to {path}[/green]")
        return
    frames = {"": data} if isinstance(data, pd.DataFrame) else dict(data)
    many = len(frames) > 1 or (len(frames) == 1 and "" not in frames)
    if fmt == "json":
        if many:
            click.echo("{" + ",".join(f'"{k}": {_records_json(v)}' for k, v in frames.items()) + "}")
        else:
            click.echo(_records_json(next(iter(frames.values()))))
    elif fmt == "csv":
        for name, df in frames.items():
            if many:
                click.echo(f"# {name}")
            click.echo(df.to_csv(index=False), nl=False)
    else:
        console = console or _wide_console()
        for name, df in frames.items():
            _render_table(df, console, title=name or title)
