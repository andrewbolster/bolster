"""One grammar for time periods, shared by every data source and the CLI.

A period is an **interval** of dates (inclusive at both ends), so any period can be compared with any other and a
coarser period selects the finer rows inside it: ``2025-03`` selects the weeks ending in March 2025.

Grammar accepted by :func:`parse_period`:

============  ==========  ===========================================================
Text          Kind        Interval
============  ==========  ===========================================================
``2025``      ``year``    1 Jan to 31 Dec 2025
``2025Q3``    ``quarter`` 1 Jul to 30 Sep 2025 (``2025-Q3`` is accepted too)
``2026-10``   ``month``   1 to 31 Oct 2026
``2025-03-07`` ``date``   that day
``2023/24``   ``span``    a year that does not start in January (default April to
                          March; pass ``span_start_month=9`` for an academic year)
============  ==========  ===========================================================

Whether a span is a financial or an academic year is the dataset's knowledge, so the caller passes
``span_start_month``.  ``all`` and ``latest`` are keywords handled by :func:`select_rows`, not periods.

:func:`select_rows` filters a DataFrame on a period column.  An unpublished period is an error that lists what is
published, never a silent empty frame or another period's data.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Iterable

KINDS = ("year", "quarter", "month", "date", "span")
ALL = "all"
LATEST = "latest"


class PeriodError(ValueError):
    """A period string is malformed, of a kind the dataset does not take, or combined with a conflicting option."""


class PeriodNotPublished(PeriodError):
    """A well-formed period for which the dataset has no rows."""


@dataclass(frozen=True)
class Period:
    """An inclusive interval of dates with a kind and a canonical label."""

    start: dt.date
    end: dt.date
    kind: str
    label: str

    def contains(self, other: Period) -> bool:
        """True when ``other`` lies wholly inside this period."""
        return self.start <= other.start and other.end <= self.end


def _month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def _span(start_year: int, start_month: int) -> tuple[dt.date, dt.date]:
    end_month = start_month - 1
    return dt.date(start_year, start_month, 1), _month_end(start_year + 1, end_month)


def parse_period(text: object, *, kinds: Iterable[str] | None = None, span_start_month: int = 4) -> Period:
    """Parse one period string; raise :class:`PeriodError` when it is malformed or of a kind not in ``kinds``."""
    if not 2 <= span_start_month <= 12:
        raise ValueError("span_start_month must be 2..12")
    s = str(text).strip()
    period: Period | None = None
    if m := re.fullmatch(r"(\d{4})", s):
        y = int(m[1])
        period = Period(dt.date(y, 1, 1), dt.date(y, 12, 31), "year", s)
    elif m := re.fullmatch(r"(\d{4})-?[Qq]([1-4])", s):
        y, q = int(m[1]), int(m[2])
        period = Period(dt.date(y, 3 * q - 2, 1), _month_end(y, 3 * q), "quarter", f"{y}Q{q}")
    elif m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
        try:
            d = dt.date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError as e:
            raise PeriodError(f"{s!r} is not a valid date") from e
        period = Period(d, d, "date", d.isoformat())
    elif m := re.fullmatch(r"(\d{4})-(\d{2})", s):
        y, mo = int(m[1]), int(m[2])
        if not 1 <= mo <= 12:
            raise PeriodError(f"{s!r} is not a month; for a year span write {m[1]}/{m[2]}")
        period = Period(dt.date(y, mo, 1), _month_end(y, mo), "month", f"{y}-{mo:02d}")
    elif m := re.fullmatch(r"(\d{4})/(\d{2}|\d{4})", s):
        y, tail = int(m[1]), m[2]
        consecutive = int(tail) == (y + 1 if len(tail) == 4 else (y + 1) % 100)
        if not consecutive:
            raise PeriodError(f"{s!r} is not consecutive years; write it like {y}/{str(y + 1)[2:]}")
        start, end = _span(y, span_start_month)
        period = Period(start, end, "span", f"{y}/{str(y + 1)[2:]}")
    if period is None:
        raise PeriodError(f"{s!r} is not a period; use 2025, 2025Q3, 2026-10, 2025-03-07 or 2023/24")
    if kinds is not None and period.kind not in set(kinds):
        raise PeriodError(f"{period.label} is a {period.kind}; this dataset takes {', '.join(kinds)}")
    return period


def _cell_period(value: object, span_start_month: int) -> Period | None:
    """The interval a cell of a period column stands for, or ``None`` when it is not a period."""
    if isinstance(value, pd.Timestamp | dt.datetime):
        d = value.date()
        return Period(d, d, "date", d.isoformat())
    if isinstance(value, dt.date):
        return Period(value, value, "date", value.isoformat())
    if isinstance(value, int | float) and not isinstance(value, bool) and value == value and float(value).is_integer():
        return parse_period(int(value), span_start_month=span_start_month)
    try:
        return parse_period(value, span_start_month=span_start_month)
    except PeriodError:
        return None


def _row_periods(df: pd.DataFrame, column: str, span_start_month: int) -> dict[object, Period]:
    found: dict[object, Period] = {}
    for value in df[column].drop_duplicates():
        p = _cell_period(value, span_start_month)
        if p is None:
            raise PeriodError(f"column {column!r} holds {value!r}, which is not a recognisable period")
        found[value] = p
    return found


def available_periods(df: pd.DataFrame, column: str, *, span_start_month: int = 4) -> list[str]:
    """Canonical labels of the distinct periods in ``df[column]``, oldest first."""
    periods = _row_periods(df, column, span_start_month).values()
    return [p.label for p in sorted(set(periods), key=lambda p: (p.start, p.end))]


def select_rows(
    df: pd.DataFrame,
    column: str,
    period: str | None = None,
    *,
    from_: str | None = None,
    to: str | None = None,
    kinds: Iterable[str] | None = None,
    span_start_month: int = 4,
    default: str = ALL,
) -> pd.DataFrame:
    """Keep the rows of ``df`` whose ``column`` falls in the requested period.

    ``period`` is a period string, ``"all"`` or ``"latest"``; ``None`` means ``default``.  ``from_``/``to`` give an
    inclusive range of periods instead and cannot be combined with ``period``.  A row is kept when its own
    interval lies wholly inside the request.
    """
    if period is not None and (from_ is not None or to is not None):
        raise PeriodError("use either --period or --from/--to, not both")
    if period is None and from_ is None and to is None and default.strip().lower() == ALL:
        return df
    rows = _row_periods(df, column, span_start_month)
    kinds = tuple(kinds) if kinds is not None else None
    if from_ is not None or to is not None:
        lo = parse_period(from_, kinds=kinds, span_start_month=span_start_month).start if from_ is not None else None
        hi = parse_period(to, kinds=kinds, span_start_month=span_start_month).end if to is not None else None
        if lo is not None and hi is not None and lo > hi:
            raise PeriodError(f"--from {from_} is after --to {to}")
        keep = {v for v, p in rows.items() if (lo is None or p.start >= lo) and (hi is None or p.end <= hi)}
        wanted = f"{from_ or '...'} to {to or '...'}"
    else:
        text = (period if period is not None else default).strip()
        if text.lower() == ALL:
            return df
        if text.lower() == LATEST:
            newest = max(rows.values(), key=lambda p: (p.end, p.start), default=None)
            keep = {v for v, p in rows.items() if p == newest}
            wanted = LATEST
        else:
            target = parse_period(text, kinds=kinds, span_start_month=span_start_month)
            keep = {v for v, p in rows.items() if target.contains(p)}
            wanted = target.label
    result = df[df[column].isin(keep)]
    if result.empty and len(df):
        published = available_periods(df, column, span_start_month=span_start_month)
        shown = ", ".join(published[:3] + ["..."] + published[-3:]) if len(published) > 8 else ", ".join(published)
        raise PeriodNotPublished(f"{wanted} is not published; available: {shown}")
    return result
