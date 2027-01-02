"""Reporting-period helpers shared by the PSNI workbook modules.

PSNI publishes rolling 12-month and financial-year-to-date tables whose columns are labelled like
``Apr '24 - Mar '25`` (some workbooks drop the apostrophe). Every module that reads them uses the same
reading of those labels and the same ``period_type`` vocabulary, so frames from different PSNI
datasets for the same period carry the same label and join on it (see issue #2549):

* ``financial_year``: twelve whole months, April to March;
* ``financial_year_to_date``: fewer than twelve months, starting in April;
* ``rolling_12_months``: any other twelve whole months (the last 12 months to the end of a month).

Anything else is not a period PSNI publishes, so :func:`period_type` raises instead of inventing a label.
"""

import calendar
import datetime as dt
import re

from bolster.utils.text import month_number

from ._base import PSNIValidationError

_COLUMN_PERIOD_RE = re.compile(r"^([A-Za-z]{3,9})\s*['’]?\s*(\d{2})\s*-\s*([A-Za-z]{3,9})\s*['’]?\s*(\d{2})$")

#: Every value :func:`period_type` can return.
PERIOD_TYPES = ("financial_year", "financial_year_to_date", "rolling_12_months")


def month_end(year: int, month: int) -> dt.date:
    """The last day of ``month`` in ``year``."""
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def months_between(start: dt.date, end: dt.date) -> int:
    """Whole months from the month of ``start`` to the month of ``end``, both included."""
    return (end.year - start.year) * 12 + end.month - start.month + 1


def parse_period_columns(label: str) -> tuple[dt.date, dt.date] | None:
    """Read a column label such as ``"Apr '24 - Mar '25"`` (apostrophes optional) into ``(first day, last day)``.

    Returns ``None`` when the label is not a period, so callers can use it to pick out the period columns.

    Example:
        >>> parse_period_columns("Mar '25 - Feb '26")
        (datetime.date(2025, 3, 1), datetime.date(2026, 2, 28))
        >>> parse_period_columns("Mar 25 - Feb 26") == parse_period_columns("Mar '25 - Feb '26")
        True
        >>> parse_period_columns("Policing district") is None
        True
    """
    match = _COLUMN_PERIOD_RE.match(label)
    if match is None:
        return None
    m1, y1, m2, y2 = match.groups()
    try:
        return dt.date(2000 + int(y1), month_number(m1), 1), month_end(2000 + int(y2), month_number(m2))
    except ValueError:
        return None


def period_type(start: dt.date, end: dt.date) -> str:
    """Label a run of whole months: one of :data:`PERIOD_TYPES`.

    Raises:
        PSNIValidationError: If the run is neither twelve months nor a financial year to date.

    Example:
        >>> period_type(dt.date(2025, 4, 1), dt.date(2026, 3, 31))
        'financial_year'
        >>> period_type(dt.date(2025, 3, 1), dt.date(2026, 2, 28))
        'rolling_12_months'
        >>> period_type(dt.date(2025, 4, 1), dt.date(2025, 11, 30))
        'financial_year_to_date'
    """
    months = months_between(start, end)
    if months == 12:
        return "financial_year" if start.month == 4 else "rolling_12_months"
    if start.month == 4 and months < 12:
        return "financial_year_to_date"
    raise PSNIValidationError(f"Unrecognised period {start} to {end}: not 12 months or a financial year to date")
