"""Declare a dataset once; get the CLI command from it.

A :class:`Dataset` names a loader (or several, chosen by a :class:`Choice`) and says which of the loader's
parameters mean what.  :func:`build_command` turns it into a ``click`` command whose options, help, period
filtering, ``--list`` and output all follow from that declaration:

* options come from the loader's signature (types, ``Literal`` choices, defaults, ``Args:`` help);
* :class:`Choice` adds a selector (``--by``, ``--table`` ...) whose values are loader arguments or whole functions;
* :class:`Time` adds ``--period``, ``--from`` and ``--to`` over a period column (see :mod:`bolster.utils.periods`);
* :class:`Release` adds ``--release`` for loaders that read one published edition;
* :class:`Filter` adds a column filter (``--sector``, ``--council`` ...);
* ``--list [WHAT]`` lists the values of a selector, the dataset's own ``list_*`` functions, or the periods in the data;
* ``--summary`` profiles the result; ``--format``/``--export``/``--force-refresh`` come from :mod:`bolster.cli_options`.

A dataset pays only for what is different about it: ``Dataset("x", get_x)`` is a complete declaration.  Commands
that are not datasets (live feeds, image downloads) stay ordinary ``@click.command`` functions.
"""

from __future__ import annotations

import collections.abc
import inspect
import re
import sys
import types
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import click
import pandas as pd
from rich.markup import escape

from .cli_options import ROLE_OUTPUT, ToolingOption, emit, note, output_options, refresh_option
from .utils.periods import ALL, LATEST, PeriodError, available_periods, parse_period, select_rows

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

AUTO = "auto"
_TIME_NAMES = (
    "year",
    "period",
    "date",
    "week_ending",
    "month",
    "quarter",
    "financial_year",
    "academic_year",
    "reference_date",
    "release_date",
    "time_period",
    "reference_period",
    "survey_year",
    "release_year",
    "report_year",
)
ROLE_SELECTOR = "selector"
ROLE_PERIOD = "period"
_DEFAULT_LIST = "@default"


@dataclass(frozen=True)
class Choice:
    """A selector option.  ``values`` maps value to loader function, or is a plain list of loader arguments.

    With a mapping the chosen function is called.  With a list, ``param`` names the loader parameter that receives
    the value.  ``all=True`` (mappings only) adds the value ``all``, which calls every function and returns one table
    per value.
    """

    option: str
    values: Mapping[str, Callable[..., Any]] | Sequence[str]
    default: str | None = None
    param: str | None = None
    all: bool = False
    help: str | None = None

    @property
    def functions(self) -> dict[str, Callable[..., Any]]:
        """The value-to-function mapping (empty when the values are plain arguments)."""
        return dict(self.values) if isinstance(self.values, collections.abc.Mapping) else {}

    @property
    def names(self) -> list[str]:
        """Every accepted value, including ``all`` when enabled."""
        names = list(self.values)
        return [*names, ALL] if self.all and ALL not in names else names


@dataclass(frozen=True)
class Time:
    """The data period.

    ``column`` is filtered in the result (``"auto"`` picks a conventionally named or datetime column);
    ``param`` instead hands the value to the loader.
    """

    column: str | None = AUTO
    param: str | None = None
    kinds: tuple[str, ...] = ("year", "quarter", "month", "date", "span")
    default: str = ALL
    span_start_month: int = 4


@dataclass(frozen=True)
class Release:
    """The published edition a loader reads.  ``param`` receives it; ``everything`` reads every edition."""

    param: str
    list: Callable[..., Any] | None = None
    kinds: tuple[str, ...] = ("year", "month")
    everything: Callable[..., Any] | None = None


@dataclass(frozen=True)
class Filter:
    """A column filter.  ``match`` is ``eq`` (case-insensitive), ``prefix`` or ``contains``."""

    option: str
    column: str
    match: str = "eq"
    help: str | None = None
    list: Callable[..., Any] | None = None


@dataclass(frozen=True)
class Param:
    """An option forwarded to a loader parameter of a different name (``--table`` -> ``table_number``)."""

    option: str
    param: str
    type: Any = None
    default: Any = None
    help: str | None = None


@dataclass(frozen=True)
class Dataset:
    """Everything the CLI needs to know about one dataset.

    ``arguments`` names loader parameters that are positional (``bolster translink find-stop QUERY``).
    ``notice`` is shown on stderr every time the command runs (safe-reporting guidance, provisional-data warnings).
    """

    name: str
    loader: Callable[..., Any] | None = None
    choices: tuple[Choice, ...] = ()
    time: Time | None = None
    release: Release | None = None
    filters: tuple[Filter, ...] = ()
    params: tuple[Param, ...] = ()
    arguments: tuple[str, ...] = ()
    lists: Mapping[str, Callable[..., Any]] = field(default_factory=dict)
    dispatch: Callable[[Mapping[str, str]], Callable[..., Any]] | None = None
    also: tuple[Callable[..., Any], ...] = ()
    post: Callable[[Any, Mapping[str, Any]], Any] | None = None
    help: str | None = None
    notes: str | None = None
    notice: str | None = None
    source: str | None = None
    options: tuple[click.Parameter, ...] = ()
    hidden: bool = False

    def functions(self) -> list[Callable[..., Any]]:
        """Every loader function this dataset can call, in a stable order."""
        found: list[Callable[..., Any]] = [self.loader] if self.loader else []
        for c in self.choices:
            found += list(c.functions.values())
        found += list(self.also)
        return list(dict.fromkeys(found))


# --------------------------------------------------------------------------------------------- introspection


def accessors(module: types.ModuleType, names: Mapping[str, str]) -> dict[str, Callable[..., Any]]:
    """Map selector values to the functions of ``module`` that serve them: ``{"by-sex": "get_suicides_by_sex"}``."""
    return {value: getattr(module, attr) for value, attr in names.items()}


def _hints(fn: Callable[..., Any]) -> dict[str, Any]:
    try:
        return typing.get_type_hints(fn)
    except Exception:  # noqa: BLE001 - unresolvable forward references: fall back to untyped
        return {}


def _unwrap(ann: Any) -> Any:
    if typing.get_origin(ann) in (typing.Union, types.UnionType):
        rest = [a for a in typing.get_args(ann) if a is not type(None)]
        if len(rest) == 1:
            return _unwrap(rest[0])
    return ann


def _click_type(ann: Any) -> tuple[Any, bool, bool]:
    """Return ``(click type, is_flag, multiple)`` for a loader annotation."""
    ann = _unwrap(ann)
    origin = typing.get_origin(ann)
    if origin in (typing.Union, types.UnionType):
        members = [a for a in typing.get_args(ann) if a is not type(None)]
        sequence = next((a for a in members if typing.get_origin(a) in (list, tuple, set, frozenset)), None)
        if sequence is not None:
            return _click_type(sequence)
    if origin is typing.Literal:
        literal = [str(a) for a in typing.get_args(ann)]
        return click.Choice(literal, case_sensitive=any(a != a.lower() for a in literal)), False, False
    if origin in (list, tuple, set, frozenset, collections.abc.Sequence):
        inner = typing.get_args(ann)
        return _click_type(inner[0] if inner else str)[0], False, True
    if ann is bool:
        return click.BOOL, True, False
    if ann is int:
        return click.INT, False, False
    if ann is float:
        return click.FLOAT, False, False
    if ann is Path:
        return click.Path(path_type=Path), False, False
    return click.STRING, False, False


_ARG = re.compile(r"^(\s*)(\w+)(?:\s*\([^)]*\))?:\s*(.*)$")


def _arg_help(fn: Callable[..., Any]) -> dict[str, str]:
    """Per-parameter help from a Google-style ``Args:`` section."""
    doc = inspect.getdoc(fn) or ""
    out: dict[str, str] = {}
    in_args, base, current = False, 0, None
    for line in doc.splitlines():
        if re.match(r"^(Args|Arguments|Parameters):\s*$", line):
            in_args, base, current = True, -1, None
            continue
        if not in_args:
            continue
        if line.strip() and not line.startswith((" ", "\t")):
            break
        m = _ARG.match(line)
        indent = len(line) - len(line.lstrip())
        if m and (base < 0 or indent <= base):
            base, current = indent, m.group(2)
            out[current] = m.group(3).strip()
        elif current and line.strip():
            out[current] = f"{out[current]} {line.strip()}".strip()
    return {k: re.sub(r"\s+", " ", v) for k, v in out.items() if v}


def _summary(fn: Callable[..., Any] | None) -> str:
    doc = inspect.getdoc(fn) if fn else None
    return (doc or "").split("\n\n")[0].replace("\n", " ").strip()


def _kebab(name: str) -> str:
    return "--" + name.replace("_", "-")


def _handled(ds: Dataset) -> set[str]:
    names = {"force_refresh", "self"}
    names |= {c.param for c in ds.choices if c.param}
    if ds.release:
        names.add(ds.release.param)
    if ds.time:
        names.add("year")  # the period options own the year; a loader's `year` parameter never becomes its own option
        if ds.time.param:
            names.add(ds.time.param)
    names |= {f.option.replace("-", "_") for f in ds.filters}
    names |= {q.param for q in ds.params}
    names |= {c.option.replace("-", "_") for c in ds.choices}
    return names


def _derived_options(ds: Dataset) -> tuple[list[click.Parameter], dict[str, set[str]]]:
    """Options taken from the loaders' signatures, plus which functions accept each."""
    handled = _handled(ds)
    fns = ds.functions()
    options: dict[str, click.Parameter] = {}
    accepts: dict[str, set[str]] = {}
    for fn in fns:
        hints, helps = _hints(fn), _arg_help(fn)
        for pname, p in inspect.signature(fn).parameters.items():
            if pname in handled or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                continue
            ann = hints.get(pname, str)
            if _unwrap(ann) is pd.DataFrame:
                continue
            accepts.setdefault(pname, set()).add(getattr(fn, "__name__", "loader"))
            if pname in options:
                continue
            ctype, is_flag, multiple = _click_type(ann)
            required = p.default is inspect.Parameter.empty
            if pname in ds.arguments:
                options[pname] = click.Argument([pname], type=ctype, required=required, nargs=-1 if multiple else 1)
                continue
            default = None if required or p.default is None else p.default
            kwargs: dict[str, Any] = {"help": helps.get(pname), "cls": ToolingOption, "role": None}
            if is_flag:
                options[pname] = _make_option([_kebab(pname), pname], is_flag=True, default=bool(default), **kwargs)
            else:
                options[pname] = _make_option(
                    [_kebab(pname), pname],
                    type=ctype,
                    default=tuple(default) if multiple and default else default,
                    multiple=multiple,
                    required=required and len(fns) == 1,
                    **kwargs,
                )
    return list(options.values()), accepts


def _make_option(decls: list[str], **kwargs: Any) -> click.Option:
    role = kwargs.pop("role", None)
    kwargs.pop("cls", None)
    if kwargs.get("default") is None:
        kwargs.pop("default", None)  # click 8.3: an explicit default=None would satisfy required=True
    return ToolingOption(decls, role=role, **kwargs)


# ------------------------------------------------------------------------------------------------- building


def _option_params(ds: Dataset) -> tuple[list[click.Parameter], dict[str, set[str]]]:
    params: list[click.Parameter] = []
    derived, accepts = _derived_options(ds)
    params += derived
    for c in ds.choices:
        names = c.names
        params.append(
            ToolingOption(
                [_kebab(c.option), c.option.replace("-", "_")],
                type=click.Choice(names, case_sensitive=any(n != n.lower() for n in names)),
                default=c.default if c.default is not None else (names[0] if names and c.functions else None),
                show_default=c.default is not None or bool(c.functions),
                help=c.help or _choice_help(ds, c, names),
                role=ROLE_SELECTOR,
            )
        )
    if ds.time and ds.time.param is None and ds.time.column:
        params += [
            ToolingOption(["--period", "period"], help=_period_help(ds.time), role=ROLE_PERIOD),
            ToolingOption(
                ["--from", "from_period"], help="First period to include (same forms as --period).", role=ROLE_PERIOD
            ),
            ToolingOption(
                ["--to", "to_period"], help="Last period to include (same forms as --period).", role=ROLE_PERIOD
            ),
        ]
    elif ds.time and ds.time.param:
        params.append(ToolingOption(["--period", "period"], help=_period_help(ds.time), role=ROLE_PERIOD))
    if ds.release:
        params.append(
            ToolingOption(
                ["--release", "release"],
                help="Which published edition to read: a year or YYYY-MM, 'latest' (default)"
                + (" or 'all'." if ds.release.everything else "."),
                role=ROLE_PERIOD,
            )
        )
    for q in ds.params:
        hints = {}
        for fn in ds.functions():
            hints = _hints(fn)
            if q.param in hints:
                break
        ctype = q.type or _click_type(hints.get(q.param, str))[0]
        doc = next((h for fn in ds.functions() if (h := _arg_help(fn).get(q.param))), None)
        params.append(
            _make_option(
                [_kebab(q.option), q.option.replace("-", "_")], type=ctype, default=q.default, help=q.help or doc
            )
        )
    for f in ds.filters:
        params.append(
            ToolingOption(
                [_kebab(f.option), f.option.replace("-", "_")],
                help=f.help
                or f"Keep rows whose {f.column} {'starts with' if f.match == 'prefix' else 'matches'} this value.",
                role=None,
            )
        )
    what = _list_targets(ds)
    if what:
        params.append(
            ToolingOption(
                ["--list", "list_what"],
                is_flag=False,
                flag_value=_DEFAULT_LIST,
                default=None,
                type=click.Choice([_DEFAULT_LIST, *what], case_sensitive=False),
                metavar=f"[{'|'.join(what)}]",
                help=f"List what is available instead of fetching data: {', '.join(what)}.",
                role=ROLE_OUTPUT,
            )
        )
    params.append(
        ToolingOption(
            ["--summary", "summary"], is_flag=True, help="Profile the columns of the result.", role=ROLE_OUTPUT
        )
    )
    params += list(ds.options)
    return params, accepts


def _choice_help(ds: Dataset, c: Choice, names: list[str]) -> str:
    for fn in ds.functions():
        text = _arg_help(fn).get(c.param or "")
        if text:
            return text
    return f"One of: {', '.join(names)}."


def _period_help(t: Time) -> str:
    forms = {"year": "2025", "quarter": "2025Q3", "month": "2026-10", "date": "2025-03-07", "span": "2023/24"}
    shown = ", ".join(forms[k] for k in t.kinds if k in forms)
    return f"Period to keep: {shown}, 'all' or 'latest' (default {t.default}). A coarser period selects the finer rows in it."


def _list_targets(ds: Dataset) -> dict[str, Callable[..., Any] | None]:
    what: dict[str, Callable[..., Any] | None] = {}
    for c in ds.choices:
        what[c.option] = None
    for name, fn in ds.lists.items():
        what[name] = fn
    if ds.release and ds.release.list:
        what["releases"] = ds.release.list
    for f in ds.filters:
        if f.list:
            what[f.option] = f.list
    if ds.time and ds.time.column:
        what["periods"] = None
    return what


def _time_column(df: pd.DataFrame, t: Time) -> str | None:
    """The column holding the period in ``df``: the declared one, or the first conventionally named one."""
    if t.column not in (None, AUTO):
        return t.column if t.column in df.columns else None
    lowered = {str(c).lower(): c for c in df.columns}
    for name in _TIME_NAMES:
        if name in lowered:
            return lowered[name]
    return next((c for c in df.columns if str(df[c].dtype).startswith("datetime")), None)


def _as_frame(value: Any) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value
    if isinstance(value, collections.abc.Mapping):
        return pd.DataFrame([{"name": k, "value": v} for k, v in value.items()])
    items = list(value)
    if items and isinstance(items[0], collections.abc.Mapping):
        return pd.DataFrame(items)
    return pd.DataFrame({"value": items})


def _profile(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for col in df.columns:
        s = df[col]
        try:
            lo, hi = s.min(), s.max()
        except TypeError:
            lo = hi = None
        rows.append(
            {
                "column": col,
                "dtype": str(s.dtype),
                "non_null": int(s.notna().sum()),
                "distinct": int(s.nunique()),
                "min": lo,
                "max": hi,
            }
        )
    return pd.DataFrame(rows)


def _frames(data: Any) -> dict[str, pd.DataFrame] | pd.DataFrame:
    if isinstance(data, pd.DataFrame | collections.abc.Mapping):
        return data  # type: ignore[return-value]
    return _as_frame(data)


def _map_frames(data: Any, fn: Callable[[pd.DataFrame], pd.DataFrame]) -> Any:
    if isinstance(data, collections.abc.Mapping):
        return {k: fn(v) for k, v in data.items()}
    return fn(data)


def _apply_filter(df: pd.DataFrame, f: Filter, value: str) -> pd.DataFrame:
    if f.column not in df.columns:
        return df
    col = df[f.column].astype(str)
    v = value.lower()
    if f.match == "prefix":
        mask = col.str.lower().str.startswith(v)
    elif f.match == "contains":
        mask = col.str.lower().str.contains(re.escape(v))
    else:
        mask = col.str.lower() == v
    out = df[mask]
    if out.empty and len(df):
        sample = ", ".join(sorted(map(str, df[f.column].dropna().unique()))[:8])
        raise click.UsageError(f"no rows where {f.column} {f.match} {value!r}; e.g. {sample}")
    return out


def _release_value(text: str, r: Release) -> Any:
    p = parse_period(text, kinds=r.kinds)
    return int(p.label) if p.kind == "year" else p.label


def _coerce(value: Any, ann: Any) -> Any:
    """Loaders that take ``year: int`` get an int when the user typed a plain year."""
    if isinstance(value, str) and value.isdigit():
        members = typing.get_args(ann) if typing.get_origin(ann) in (typing.Union, types.UnionType) else (ann,)
        if int in members or _unwrap(ann) is int:  # a plain year is an int; 'latest' and 'all' stay text
            return int(value)
    return value


def _live(fn: Callable[..., Any]) -> Callable[..., Any]:
    """The loader as it is now: a module attribute replaced after import (tests, plugins) is honoured."""
    module = sys.modules.get(getattr(fn, "__module__", ""))
    current = getattr(module, getattr(fn, "__name__", ""), None)
    return current if callable(current) else fn


def _call(fn: Callable[..., Any], values: Mapping[str, Any], force_refresh: bool) -> Any:
    accepted = inspect.signature(fn).parameters
    bound = set(getattr(fn, "keywords", None) or ())
    hints = _hints(fn)
    fn = _live(fn)
    args = {
        k: _coerce(v, hints.get(k))
        for k, v in values.items()
        if k in accepted and v is not None and v != () and k not in bound
    }
    if "force_refresh" in accepted:
        args["force_refresh"] = force_refresh
    return fn(**args)


def _resolve(ds: Dataset, chosen: Mapping[str, str]) -> tuple[Callable[..., Any] | None, str | None]:
    """The function to call for the chosen values, and the key of a function-valued choice (if any)."""
    if ds.dispatch:
        return ds.dispatch(chosen), None
    for c in ds.choices:
        funcs = c.functions
        if funcs:
            value = chosen[c.option.replace("-", "_")]
            if value == ALL and c.all:
                return None, ALL
            return funcs[value], value
    return ds.loader, None


def _fetch(ds: Dataset, kw: Mapping[str, Any], force_refresh: bool, ctx: click.Context) -> Any:
    chosen = {c.option.replace("-", "_"): kw[c.option.replace("-", "_")] for c in ds.choices}
    values: dict[str, Any] = {k: v for k, v in kw.items() if v is not None}
    for c in ds.choices:
        if c.param:
            values[c.param] = chosen[c.option.replace("-", "_")]
    for q in ds.params:
        values[q.param] = kw.get(q.option.replace("-", "_"))
    if ds.release and kw.get("release") not in (None, LATEST):
        if kw["release"] == ALL:
            if not ds.release.everything:
                raise click.UsageError("--release all is not available for this dataset")
            return _call(ds.release.everything, values, force_refresh)
        values[ds.release.param] = _release_value(kw["release"], ds.release)
    if ds.time and ds.time.param and kw.get("period") not in (None, ALL, LATEST):
        values[ds.time.param] = kw["period"]
    fn, key = _resolve(ds, chosen)
    if key == ALL:
        out: dict[str, Any] = {}
        for c in ds.choices:
            if c.functions:
                out = {name: _call(f, values, force_refresh) for name, f in c.functions.items()}
        return out
    if fn is None:
        raise click.UsageError("no loader is configured for these choices")
    accepted = set(inspect.signature(fn).parameters)
    for name in [n for n in _supplied(ctx) if n in _derived_names(ds) and n not in accepted]:
        raise click.UsageError(
            f"{_kebab(name)} does not apply to {getattr(fn, '__name__', 'this choice').removeprefix('get_').replace('_', '-')}"
        )
    return _call(fn, values, force_refresh)


def _supplied(ctx: click.Context) -> list[str]:
    return [n for n in ctx.params if ctx.get_parameter_source(n) == click.core.ParameterSource.COMMANDLINE]


def _derived_names(ds: Dataset) -> set[str]:
    _, accepts = _derived_options(ds)
    return set(accepts)


def _list(ds: Dataset, what: str, kw: Mapping[str, Any], force_refresh: bool, ctx: click.Context) -> pd.DataFrame:
    targets = _list_targets(ds)
    if what == _DEFAULT_LIST:
        what = next(iter(targets))
    if what == "periods":
        data = _fetch(ds, kw, force_refresh, ctx)
        frames = data.values() if isinstance(data, collections.abc.Mapping) else [data]
        labels: list[str] = []
        for df in frames:
            col = _time_column(df, ds.time) if ds.time and isinstance(df, pd.DataFrame) else None
            if col:
                labels += available_periods(df, col, span_start_month=ds.time.span_start_month if ds.time else 4)
        return pd.DataFrame({"period": sorted(set(labels))})
    fn = targets.get(what)
    if fn is not None:
        return _as_frame(_call(fn, {}, force_refresh))
    for c in ds.choices:
        if c.option == what:
            return pd.DataFrame({c.option: c.names})
    raise click.UsageError(f"cannot list {what!r}")


def build_command(ds: Dataset) -> click.Command:
    """Turn a :class:`Dataset` into a ``click`` command."""
    params, _ = _option_params(ds)
    fns = ds.functions()
    help_text = ds.help or _summary(fns[0] if fns else None) or f"{ds.name} data."
    parts = [help_text]
    if ds.notes:
        parts.append(ds.notes)
    if ds.source:
        parts.append(f"Source: {ds.source}")
    time = ds.time

    def callback(output_format: str, export: str | None, force_refresh: bool, **kw: Any) -> None:
        ctx = click.get_current_context()
        if ds.notice:
            note(escape(ds.notice))
        what = kw.pop("list_what", None)
        summary = kw.pop("summary", False)
        if what is not None:
            emit(_list(ds, what, kw, force_refresh, ctx), output_format, export)
            return
        try:
            data = _fetch(ds, kw, force_refresh, ctx)
            if time and time.column and (not time.param or (time.default == LATEST and kw.get("period") is None)):
                period, lo, hi = kw.get("period"), kw.get("from_period"), kw.get("to_period")

                def _keep(df: pd.DataFrame) -> pd.DataFrame:
                    col = _time_column(df, time)
                    if col is None:
                        return df
                    return select_rows(
                        df,
                        col,
                        period,
                        from_=lo,
                        to=hi,
                        kinds=time.kinds,
                        span_start_month=time.span_start_month,
                        default=time.default,
                    )

                data = _map_frames(_frames(data), _keep)
        except PeriodError as e:
            raise click.UsageError(str(e)) from e
        for f in ds.filters:
            value = kw.get(f.option.replace("-", "_"))
            if value is not None:
                frames = _frames(data)
                held = frames.values() if isinstance(frames, collections.abc.Mapping) else [frames]
                if not any(f.column in df.columns for df in held):
                    raise click.UsageError(f"{_kebab(f.option)} does not apply to this table (no {f.column!r} column)")
                data = _map_frames(frames, lambda df, f=f, value=value: _apply_filter(df, f, value))
        if ds.post:
            data = ds.post(data, kw)
        if not isinstance(data, pd.DataFrame | collections.abc.Mapping):
            data = _as_frame(data)
        if summary:
            data = _map_frames(data, _profile)
        emit(data, output_format, export)

    wrapped: Callable[..., Any] = output_options(refresh_option(callback))
    return click.Command(
        name=ds.name,
        callback=wrapped,
        params=params + list(getattr(wrapped, "__click_params__", [])[::-1]),
        help="\n\n".join(parts),
        hidden=ds.hidden,
    )


def register(group: click.Group, *datasets: Dataset) -> None:
    """Add a command for each dataset to ``group``."""
    for ds in datasets:
        group.add_command(build_command(ds))
