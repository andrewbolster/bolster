"""Shared pandas/Excel parsing helpers for data source modules.

Several data source modules locate a header/title row by scanning the first
few rows of a sheet's leading column for a marker value, each having
independently reimplemented the same bounded linear scan (see issue #2176).
This module centralises that scan; each module keeps its own predicate and
its own "not found" error, since those are module-specific. ``parse_sheet``
reads one named sheet with a DataFrame return type.
"""

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

import pandas as pd

from bolster.utils.text import clean_label

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0"
_ZIP_MAGIC = b"PK\x03\x04"
_SUFFIX_ENGINES = {".xlsx": "openpyxl", ".xlsm": "openpyxl", ".xls": "calamine", ".ods": "odf"}


def _zip_engine(buffer: Any) -> str:
    """Tell ODS from OOXML among zip-based workbooks (an ODS stores a ``mimetype`` entry)."""
    try:
        with zipfile.ZipFile(buffer) as archive:
            if "mimetype" in archive.namelist() and b"opendocument" in archive.read("mimetype"):
                return "odf"
    except zipfile.BadZipFile:
        pass
    return "openpyxl"


def _read_buffer(source: Any) -> bytes:
    """Return the bytes of ``source`` (bytes or a seekable binary file/buffer) without moving its position."""
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    position = source.tell()
    try:
        return source.read()
    finally:
        source.seek(position)


def excel_engine(source: Any) -> str | None:
    r"""Pick the pandas Excel engine for a workbook, so pandas never has to guess.

    pandas 3.1 warns whenever an ``.xlsx`` is read without naming an engine
    (the default is changing from ``openpyxl`` to ``calamine``), and the legacy
    ``xlrd`` engine is deprecated. Naming the engine centrally keeps readers
    quiet and their output unchanged: ``openpyxl`` for ``.xlsx``/``.xlsm``,
    ``calamine`` for legacy ``.xls`` and ``odf`` for ``.ods``. The file content
    decides (so a mislabelled extension still opens); the suffix is only the
    fallback when the content is unreadable or unrecognised.

    Args:
        source: A path, ``bytes``, or a seekable binary file/buffer (its position is left unchanged).

    Returns:
        The engine name, or ``None`` when it cannot be determined (pandas then
        chooses, as before).

    Example:
        >>> excel_engine(b"\xd0\xcf\x11\xe0rest-of-ole2")
        'calamine'
        >>> excel_engine("report.ods")
        'odf'
        >>> excel_engine("report.csv") is None
        True
    """
    head = b""
    if isinstance(source, (str, Path)):
        try:
            with open(source, "rb") as fh:
                head = fh.read(4)
                if head == _ZIP_MAGIC:
                    return _zip_engine(fh)
        except OSError:
            pass
    else:
        data = _read_buffer(source)
        head = data[:4]
        if head == _ZIP_MAGIC:
            return _zip_engine(io.BytesIO(data))
    if head == _OLE2_MAGIC:
        return "calamine"
    if isinstance(source, (str, Path)):
        return _SUFFIX_ENGINES.get(Path(source).suffix.lower())
    return None


def _with_engine(io_: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    named = isinstance(io_, (str, Path, bytes, bytearray)) or hasattr(io_, "read")
    if kwargs.get("engine") is None and named and not isinstance(io_, pd.ExcelFile):
        kwargs = {**kwargs, "engine": excel_engine(io_)}
    return kwargs


def read_excel(io_: Any, *args: Any, **kwargs: Any) -> Any:
    """``pandas.read_excel`` with the engine named by :func:`excel_engine`.

    Args:
        io_: Workbook path, bytes, in-memory buffer or an open ``ExcelFile``.
        *args: Forwarded to ``pandas.read_excel``.
        **kwargs: Forwarded to ``pandas.read_excel``; an explicit ``engine`` wins.

    Returns:
        Whatever ``pandas.read_excel`` returns for these arguments.
    """
    return pd.read_excel(io_, *args, **_with_engine(io_, kwargs))


def ExcelFile(io_: Any, **kwargs: Any) -> pd.ExcelFile:  # noqa: N802 - drop-in for pd.ExcelFile
    """``pandas.ExcelFile`` with the engine named by :func:`excel_engine`.

    Args:
        io_: Workbook path, bytes or in-memory buffer.
        **kwargs: Forwarded to ``pandas.ExcelFile``; an explicit ``engine`` wins.

    Returns:
        An open workbook.
    """
    return pd.ExcelFile(io_, **_with_engine(io_, kwargs))


def parse_sheet(workbook: pd.ExcelFile, sheet_name: str, **kwargs: Any) -> pd.DataFrame:
    """Parse one named sheet of ``workbook`` as a DataFrame.

    A single sheet name always yields a DataFrame (never a dict of them), which this wrapper states in its type.

    Args:
        workbook: An open workbook.
        sheet_name: The name of the sheet to parse.
        **kwargs: Passed to ``pandas.read_excel`` (``header``, ``skiprows``, ``nrows``...).

    Returns:
        The parsed sheet.
    """
    return read_excel(workbook, sheet_name=sheet_name, **kwargs)


def find_marker_row(sheet: pd.DataFrame, predicate: Callable[[object], bool], max_rows: int = 10) -> int | None:
    """Return the index of the first row whose leading-column value matches ``predicate``.

    Scans only the first ``max_rows`` rows of ``sheet``'s first column
    (``sheet.iat[index, 0]``) and returns as soon as ``predicate`` matches.
    Does not raise if nothing matches -- callers know their own "not found"
    error and message.

    Args:
        sheet: A sheet read with ``pandas.read_excel(..., header=None)``.
        predicate: Called with each raw cell value in turn (which may be a
            non-string, e.g. ``NaN`` or an ``int``); return ``True`` to
            select that row.
        max_rows: Number of leading rows to scan.

    Returns:
        The 0-indexed row number of the first match, or ``None`` if no row
        in the scanned range matches.

    Example:
        >>> import pandas as pd
        >>> sheet = pd.DataFrame([["Title"], ["Mode and Year"], ["Full-time"]])
        >>> find_marker_row(sheet, lambda v: str(v).strip() == "Mode and Year")
        1
        >>> find_marker_row(sheet, lambda v: str(v).strip() == "Nope") is None
        True
    """
    for index in range(min(max_rows, len(sheet))):
        if predicate(sheet.iat[index, 0]):
            return index
    return None


_DEFAULT_SUPPRESSED = frozenset({"-", "*", "[x]"})


def normalise_title(
    title: object,
    *,
    prefix_re: re.Pattern[str],
    notes_re: re.Pattern[str] | None = None,
    period_re: re.Pattern[str] | None = None,
) -> str:
    r"""A table title without its ``Table N:`` prefix, notes and period, lower case.

    The patterns are applied in that order (prefix, then notes, then period); each is publisher-specific, so the
    caller supplies them.

    Args:
        title: The raw title cell.
        prefix_re: Pattern for the leading ``Table N:`` reference.
        notes_re: Pattern for a trailing note reference, if the publisher adds one.
        period_re: Pattern for a trailing period or date range, if the publisher adds one.

    Returns:
        The lower-case title with the matched parts removed.

    Example:
        >>> normalise_title("Table 1: Starts by sex", prefix_re=re.compile(r"^Table \d+: "))
        'starts by sex'
    """
    text = prefix_re.sub("", clean_label(title))
    if notes_re is not None:
        text = notes_re.sub("", text)
    if period_re is not None:
        text = period_re.sub("", text)
    return text.lower()


def sheet_titles(workbook: pd.ExcelFile, *, title_re: re.Pattern[str]) -> dict[str, str]:
    """Sheet name to table title as published, for every sheet whose first cell matches ``title_re``.

    Args:
        workbook: An open workbook.
        title_re: Pattern a sheet's first cell must match (at its start) for the sheet to count as a table.

    Returns:
        Mapping of sheet name to the cleaned first-cell title, in sheet order.
    """
    titles = {}
    for sheet in workbook.sheet_names:
        first = parse_sheet(workbook, str(sheet), header=None, nrows=1, usecols=[0])
        text = clean_label(first.iat[0, 0]) if first.size else ""
        if title_re.match(text):
            titles[str(sheet)] = text
    return titles


def read_table_by_title(
    workbook: pd.ExcelFile,
    wanted: str,
    *,
    title_re: re.Pattern[str],
    normalise: Callable[[object], str],
    error_cls: type[Exception],
    workbook_name: str,
    **parse_kwargs: Any,
) -> tuple[str, pd.DataFrame]:
    """The published title and raw cells of the one sheet whose normalised title is ``wanted``.

    Args:
        workbook: An open workbook.
        wanted: The normalised title to find.
        title_re: Passed to :func:`sheet_titles`.
        normalise: Reduces a published title to the form ``wanted`` is written in.
        error_cls: Raised when no sheet, or more than one sheet, matches.
        workbook_name: How the workbook is named in the error messages.
        **parse_kwargs: Passed to :func:`parse_sheet`, e.g. ``keep_default_na=False`` for a table whose
            categories include ``None``.

    Returns:
        ``(published title, sheet read with header=None)``.

    Raises:
        Exception: ``error_cls`` if no sheet, or more than one sheet, has that title.
    """
    matches = {
        sheet: found for sheet, found in sheet_titles(workbook, title_re=title_re).items() if normalise(found) == wanted
    }
    if not matches:
        raise error_cls(f"No table titled {wanted!r} in the {workbook_name} workbook")
    if len(matches) > 1:
        raise error_cls(f"Table title {wanted!r} matches several sheets: {list(matches)}")
    sheet, found = next(iter(matches.items()))
    return found, parse_sheet(workbook, sheet, header=None, **parse_kwargs)


def parse_count(
    value: object,
    where: str,
    *,
    suppressed: frozenset[str] | set[str] = _DEFAULT_SUPPRESSED,
    error_cls: type[Exception] = ValueError,
) -> float:
    """A published number; the publisher's withheld markers and blank cells become NaN, never zero.

    Args:
        value: The raw cell.
        where: Where the cell is, for error messages.
        suppressed: The withheld markers (compared after stripping whitespace).
        error_cls: Raised for a non-numeric string or a negative number.

    Returns:
        The number as a float, or NaN for a withheld marker or blank cell.

    Raises:
        Exception: ``error_cls`` if the cell is neither a number nor a withheld marker, or is negative.

    Example:
        >>> parse_count(" - ", "row 3")
        nan
        >>> parse_count(12, "row 3")
        12.0
    """
    if isinstance(value, str):
        if value.strip() in suppressed:
            return float("nan")
        raise error_cls(f"Unexpected non-numeric value {value!r} in {where}")
    if pd.isna(value):
        return float("nan")
    number = float(cast("float", value))
    if number < 0:
        raise error_cls(f"Negative value {value!r} in {where}")
    return number


def header_row(
    sheet: pd.DataFrame, first_label: str, where: str, *, error_cls: type[Exception]
) -> tuple[int, dict[int, str]]:
    """Index of the header row whose first cell is ``first_label``, and its non-blank column labels by column index.

    Raises:
        Exception: ``error_cls`` if no row starts with ``first_label``.
    """
    for index in range(len(sheet)):
        if clean_label(sheet.iat[index, 0]) == first_label:
            labels = {col: clean_label(sheet.iat[index, col]) for col in range(1, sheet.shape[1])}
            return index, {col: label for col, label in labels.items() if label}
    raise error_cls(f"Could not find the {first_label!r} header row in {where}")


def body_rows(sheet: pd.DataFrame, header: int) -> Iterator[tuple[int, str]]:
    """Row index and first-cell label of each data row below the header, up to a blank row or a source line."""
    for index in range(header + 1, len(sheet)):
        label = clean_label(sheet.iat[index, 0])
        if not label or label.lower().startswith("source:"):
            return
        yield index, label
