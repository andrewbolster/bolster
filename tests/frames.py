"""Shared helpers for building DataFrames in tests."""

import pandas as pd


def ragged_frame(rows: list[list]) -> pd.DataFrame:
    """Build a DataFrame from rows of differing lengths, padding short rows with NaN.

    ``pd.DataFrame(rows)`` pads ragged rows itself but deprecated that in pandas 3.1 (it will raise in pandas 4), so
    the padding is done here, producing the same frame.
    """
    width = max((len(row) for row in rows), default=0)
    return pd.DataFrame([[*row, *([float("nan")] * (width - len(row)))] for row in rows])
