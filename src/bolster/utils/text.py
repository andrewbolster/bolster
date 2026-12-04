"""Shared text-normalisation helpers for data source modules.

Several data source modules parse spreadsheet column headers into
snake_case for use as DataFrame column names, each having independently
reimplemented the same core normalisation (see issue #2176). This module
centralises it.

It also holds the financial-year label helpers (``2024`` <-> ``"2024/25"``)
and the whitespace-collapsing label cleaners shared by the data sources
(see issue #2309), and holds the month-name helpers for parsing publication slugs and
filenames, which publishers spell as full names (``november``), three-letter
abbreviations (``nov``) or ``sept``, in any letter case.
"""

import re

import pandas as pd

_NON_ALNUM_RE = re.compile(r"[^a-zA-Z0-9]+")
_FINANCIAL_YEAR_RE = re.compile(r"^(\d{4})[-/](\d{2})$")

# A month as it appears in a publication slug or filename: the full name, the
# three-letter abbreviation or ``sept``. A regex fragment with no capture group,
# for embedding in a larger pattern: compile it with ``re.IGNORECASE`` and put
# ``(?<![a-z])`` / ``(?![a-z])`` around it so a month inside another word
# (``mayhem``) cannot match.
MONTH_TOKEN_PATTERN = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)

_MONTH_NAMES = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)

_MONTH_NUMBERS = {
    **{name: number for number, name in enumerate(_MONTH_NAMES, start=1)},
    **{name[:3]: number for number, name in enumerate(_MONTH_NAMES, start=1)},
    "sept": 9,
}


def month_number(token: str) -> int:
    """Return the month number (1-12) for a month name as publishers spell it.

    Accepts the full name (``"November"``), the three-letter abbreviation
    (``"Nov"``) and ``"Sept"``, in any letter case, ignoring surrounding
    whitespace.

    Args:
        token: A single month token such as one captured by
            :data:`MONTH_TOKEN_PATTERN`.

    Returns:
        The month number, 1 for January to 12 for December.

    Raises:
        ValueError: If the token is not a month name, including prefixes such
            as ``"marc"`` and names with extra text such as ``"mayhem"``.

    Example:
        >>> month_number("Nov"), month_number("september"), month_number("SEPT")
        (11, 9, 9)
    """
    try:
        return _MONTH_NUMBERS[token.strip().lower()]
    except KeyError:
        raise ValueError(f"Not a month name: {token!r}") from None


def clean_column_name(name: object) -> str:
    """Normalise a spreadsheet column header into snake_case.

    Modules with extra header quirks (footnote markers, ``[note N]``
    references, ``(%)``/``(Number)`` suffixes) should strip those first,
    then pass the result through this function for the final
    lowercase-and-underscore step, rather than duplicating this regex.

    Args:
        name: Raw column header value (often not already a string, e.g.
            an ``int`` or ``float`` cell read from Excel).

    Returns:
        The header as snake_case, with leading/trailing underscores
        stripped.

    Example:
        >>> clean_column_name("First degree NI")
        'first_degree_ni'
        >>> clean_column_name("OU(1)")
        'ou_1'
        >>> clean_column_name("Postgraduate  Total")
        'postgraduate_total'
    """
    text = _NON_ALNUM_RE.sub("_", str(name).strip().lower())
    return text.strip("_")


def financial_year_label(start_year: int) -> str:
    """Format the financial year starting in ``start_year`` as ``YYYY/YY``.

    The end year is the last two digits of ``start_year + 1``, so the century
    rolls over as ``1999/00``.

    Args:
        start_year: Calendar year in which the financial year starts.

    Returns:
        The label, for example ``"2024/25"``.

    Example:
        >>> financial_year_label(2024)
        '2024/25'
        >>> financial_year_label(1999)
        '1999/00'
    """
    return f"{start_year}/{(start_year + 1) % 100:02d}"


def parse_financial_year(label: object) -> tuple[str, int]:
    """Parse a two-year financial year label written with ``-`` or ``/``.

    Surrounding whitespace is ignored. The label must be exactly four digits,
    a ``-`` or ``/``, then two digits, and the two years must be consecutive
    (``2025-27`` is rejected). The two-digit end year is returned as written,
    so ``"2024/25"`` and ``"2024-25"`` both give ``("2024/25", 2024)``.

    Args:
        label: The label to parse; non-strings are converted with ``str``.

    Returns:
        ``(canonical_label, start_year)`` where ``canonical_label`` uses ``/``.

    Raises:
        ValueError: If the label is not of that form, or the years are not
            consecutive.

    Example:
        >>> parse_financial_year("2025-26")
        ('2025/26', 2025)
        >>> parse_financial_year(" 1999/00 ")
        ('1999/00', 1999)
    """
    match = _FINANCIAL_YEAR_RE.match(str(label).strip())
    if match is None:
        raise ValueError(f"Unrecognised financial year label: {label!r}")
    start = int(match.group(1))
    if (start + 1) % 100 != int(match.group(2)):
        raise ValueError(f"Financial year label does not span consecutive years: {label!r}")
    return f"{start}/{match.group(2)}", start


def collapse_whitespace(value: object) -> str:
    r"""Collapse every run of whitespace in ``str(value)`` to one space and strip the ends.

    Whitespace is anything ``\s`` matches for ``str``: spaces, tabs, newlines
    and non-breaking spaces. Missing values are not special-cased (``None``
    becomes ``"None"``); use :func:`clean_label` for cells that may be blank.

    Args:
        value: The label; non-strings are converted with ``str``.

    Returns:
        The single-spaced label.

    Example:
        >>> collapse_whitespace("  Perm \n Sec\xa0 ")
        'Perm Sec'
    """
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_label(value: object) -> str:
    r"""Collapse whitespace in a cell value, giving ``""`` for a missing value.

    Missing means ``None``, ``float("nan")``, ``pandas.NA`` or ``pandas.NaT``.
    Anything else is passed through :func:`collapse_whitespace`.

    Args:
        value: A spreadsheet cell value.

    Returns:
        The single-spaced label, or ``""`` if the cell is missing.

    Example:
        >>> clean_label("Contact\xa0 early")
        'Contact early'
        >>> clean_label(None), clean_label(float("nan"))
        ('', '')
    """
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return ""
    return collapse_whitespace(value)
