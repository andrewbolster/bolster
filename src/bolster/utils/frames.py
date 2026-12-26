"""Small DataFrame helpers shared by the data source modules.

Many modules let a caller ask for one period, year or area of a long frame, and
raise a "not published" error that lists what the frame does hold. Each had its own
copy of that block (see issue #2567); :func:`require_value` is the shared one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pandas as pd


def require_value(
    df: pd.DataFrame,
    column: str,
    value: Any,
    *,
    what: str,
    error_cls: type[Exception],
    noun: str = "data",
    available_label: str = "published",
) -> pd.DataFrame:
    """Keep the rows where ``df[column] == value``, or raise listing the values the frame holds.

    ``value=None`` means "no filter": the frame is returned unchanged (the same object).
    Normalising the caller's value first (``"2025/26"`` to ``2025``, say) stays with the caller.

    Args:
        df: The frame to filter.
        column: The column to match.
        value: The value to keep, or ``None`` for no filter.
        what: What the frame is, for the message (``"GDHIPH"``, ``"Invest NI offers"``).
        error_cls: The exception class the caller's module raises for missing data.
        noun: The thing that is missing, in ``"{what} has no {noun} for {value!r}"``.
        available_label: Introduces the listed values, as in ``"published: [...]"``.

    Returns:
        The matching rows with a fresh index, or ``df`` itself when ``value`` is ``None``.

    Raises:
        error_cls: If ``value`` is not in the column. The message names every value that is.

    Example:
        >>> import pandas as pd
        >>> frame = pd.DataFrame({"year": [2024, 2025], "n": [1, 2]})
        >>> require_value(frame, "year", 2025, what="Demo", error_cls=ValueError)["n"].tolist()
        [2]
        >>> require_value(frame, "year", 2023, what="Demo", error_cls=ValueError)
        Traceback (most recent call last):
        ...
        ValueError: Demo has no data for 2023; published: [2024, 2025]
    """
    if value is None:
        return df
    available = sorted(df[column].unique().tolist())
    if value not in available:
        raise error_cls(f"{what} has no {noun} for {value!r}; {available_label}: {available}")
    return df[df[column] == value].reset_index(drop=True)
