"""Typing helper for pandas timestamps.

pandas-stubs types ``pd.Timestamp(...)`` (and arithmetic on it) as
``Timestamp | NaTType`` because a ``NaT`` can come out of string parsing. Calls
built from explicit integer components, or from an already-valid timestamp,
never produce ``NaT``; :func:`as_timestamp` tells the type checker so.
"""

from typing import cast

import pandas as pd


def as_timestamp(value: object) -> pd.Timestamp:
    """Return ``value`` unchanged, typed as a :class:`pandas.Timestamp`.

    This is a pure typing narrowing with no runtime check: a ``NaT`` passed in
    is returned as-is, exactly as if the call site had not wrapped it.

    Args:
        value: A ``pd.Timestamp(...)`` expression (or arithmetic on one).

    Returns:
        ``value``, typed as ``pd.Timestamp``.
    """
    return cast("pd.Timestamp", value)
