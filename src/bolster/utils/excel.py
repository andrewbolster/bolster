"""Shared pandas/Excel parsing helpers for data source modules.

Several data source modules locate a header/title row by scanning the first
few rows of a sheet's leading column for a marker value, each having
independently reimplemented the same bounded linear scan (see issue #2176).
This module centralises that scan; each module keeps its own predicate and
its own "not found" error, since those are module-specific. ``parse_sheet``
reads one named sheet with a DataFrame return type.
"""

import io
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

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
