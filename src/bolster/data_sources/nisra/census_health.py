"""Census 2021 health and disability from the NISRA PxStat API.

Census day was 21 March 2021. The measures are self-reported and the headline
tables cover all usual residents of every age; use the by-age tables (or
``age_min`` in :func:`share_limited`) for an adult denominator.

Matrices (fetched from PxStat; the geography code is appended to the stem):

======  ========================================  ==================================
Stem    Measure                                   Levels
======  ========================================  ==================================
C21008  Long-term health problem or disability    ``ni``, ``hsct``, ``lgd``, ``dea``
C21007  General health (5 categories)             ``ni``, ``hsct``, ``lgd``, ``dea``
C21010  Disability by age (8 bands) and sex       ``ni``, ``hsct``, ``lgd``
C21009  General health by age (8 bands) and sex   ``ni``, ``hsct``, ``lgd``
======  ========================================  ==================================

No ``SOA`` or ward cube exists for these tables. Frames are tidy, with stable
snake_case columns, and area and category are identified by their published
codes (``LGD2014``, ``DEA2014``, ``HSCT``, ``DISABILITY``, ``GENERAL_HEALTH``),
not by labels, because label case differs between cubes (for example
``General health`` versus ``General Health`` in the column header).

Columns: ``area_code``, ``area_name``, ``level``, ``category_code``,
``category``, ``count`` plus, for the by-age tables, ``age_band_code``,
``age_band``, ``sex_code`` and ``sex``. District ``area_code`` values are the
``N09`` LGD codes, so they join to ``nisra.population``, ``nisra.deprivation``
and PSNI districts by code or by district name.

Counts are published after statistical disclosure control, so totals differ
by a few persons between cubes (for example 1,903,176 in C21008 and 1,903,190
in C21010 at district level).

Example:
    >>> from bolster.data_sources.nisra import census_health
    >>> sorted(census_health.LEVELS)
    ['dea', 'hsct', 'lgd', 'ni']
"""

import logging

import pandas as pd

from .pxstat import PxStatError, read_dataset

logger = logging.getLogger(__name__)

#: level -> (PxStat area-code column, matrix suffix)
LEVELS: dict[str, tuple[str, str]] = {
    "ni": ("NI", "NI"),
    "hsct": ("HSCT", "HSCT"),
    "lgd": ("LGD2014", "LGD"),
    "dea": ("DEA2014", "DEA"),
}

#: levels with a by-age-and-sex cube (no DEA cube is published)
AGE_SEX_LEVELS = ("ni", "hsct", "lgd")

#: lower bound of each of the eight published age bands, keyed by band code
AGE_BAND_MIN: dict[int, int] = {1: 0, 2: 16, 3: 25, 4: 35, 5: 45, 6: 55, 7: 65, 8: 75}

_DISABILITY_STEM = "C21008"
_DISABILITY_BY_AGE_STEM = "C21010"
_HEALTH_STEM = "C21007"
_HEALTH_BY_AGE_STEM = "C21009"

_LIMITED_A_LOT = 1
_LIMITED_A_LITTLE = 2


def _check_level(level: str, by_age_sex: bool) -> str:
    key = str(level).lower()
    if key not in LEVELS:
        raise ValueError(f"Unknown level {level!r}; expected one of {sorted(LEVELS)}")
    if by_age_sex and key not in AGE_SEX_LEVELS:
        raise ValueError(
            f"No by-age-and-sex Census 2021 health cube exists at level {level!r}; use one of {list(AGE_SEX_LEVELS)}"
        )
    return key


def tidy_cube(raw: pd.DataFrame, matrix: str, level: str, category_col: str, by_age_sex: bool) -> pd.DataFrame:
    """Convert a raw PxStat frame to the tidy schema, keyed on code columns.

    Args:
        raw: Frame from :func:`~bolster.data_sources.nisra.pxstat.read_dataset`.
        matrix: Matrix code, used in error messages.
        level: One of :data:`LEVELS`.
        category_col: ``"DISABILITY"`` or ``"GENERAL_HEALTH"``.
        by_age_sex: Whether the cube carries ``AGE_BAND_AGG8`` and ``UR_SEX``.

    Raises:
        PxStatError: If the frame is empty or lacks an expected column.
    """
    # Strip a BOM that survived parsing onto the first header.
    raw = raw.rename(columns=lambda c: str(c).lstrip("﻿"))
    if raw.empty:
        raise PxStatError(f"PxStat matrix {matrix!r} returned no rows")

    area_col = LEVELS[level][0]
    needed = [area_col, category_col, "VALUE"] + (["AGE_BAND_AGG8", "UR_SEX"] if by_age_sex else [])
    missing = [c for c in needed if c not in raw.columns]
    if missing:
        raise PxStatError(f"PxStat matrix {matrix!r} is missing expected columns {missing}; got {list(raw.columns)}")

    def label_of(code_col: str) -> str:
        return raw.columns[list(raw.columns).index(code_col) + 1]

    out = pd.DataFrame(
        {
            "area_code": raw[area_col].astype(str).str.strip(),
            "area_name": raw[label_of(area_col)].astype(str).str.strip(),
            "level": level,
        }
    )
    if by_age_sex:
        out["age_band_code"] = pd.to_numeric(raw["AGE_BAND_AGG8"]).astype(int)
        out["age_band"] = raw[label_of("AGE_BAND_AGG8")].astype(str).str.strip()
        out["sex_code"] = pd.to_numeric(raw["UR_SEX"]).astype(int)
        out["sex"] = raw[label_of("UR_SEX")].astype(str).str.strip()
    out["category_code"] = pd.to_numeric(raw[category_col]).astype(int)
    out["category"] = raw[label_of(category_col)].astype(str).str.strip()
    out["count"] = pd.to_numeric(raw["VALUE"]).astype(int)
    return out.reset_index(drop=True)


def _fetch(stem: str, level: str, category_col: str, by_age_sex: bool, force_refresh: bool = False) -> pd.DataFrame:
    key = _check_level(level, by_age_sex)
    matrix = f"{stem}{LEVELS[key][1]}"
    return tidy_cube(read_dataset(matrix, force_refresh=force_refresh), matrix, key, category_col, by_age_sex)


def get_disability(level: str = "lgd", by_age_sex: bool = False, force_refresh: bool = False) -> pd.DataFrame:
    """Long-term health problem or disability (C21008, or C21010 by age and sex).

    Category codes: 1 limited a lot, 2 limited a little, 3 not limited.

    Args:
        level: ``"ni"``, ``"hsct"``, ``"lgd"`` or ``"dea"`` (``"dea"`` only
            without ``by_age_sex``).
        by_age_sex: Use the age-by-sex cube (8 age bands).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Raises:
        ValueError: Unknown level, or ``by_age_sex`` at a level with no cube.
        PxStatError: The matrix is missing, empty or has unexpected columns.
    """
    stem = _DISABILITY_BY_AGE_STEM if by_age_sex else _DISABILITY_STEM
    return _fetch(stem, level, "DISABILITY", by_age_sex, force_refresh=force_refresh)


def get_general_health(level: str = "lgd", by_age_sex: bool = False, force_refresh: bool = False) -> pd.DataFrame:
    """General health, five categories from very good to very bad (C21007, or C21009 by age and sex).

    Args:
        level: ``"ni"``, ``"hsct"``, ``"lgd"`` or ``"dea"`` (``"dea"`` only
            without ``by_age_sex``).
        by_age_sex: Use the age-by-sex cube (8 age bands).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Raises:
        ValueError: Unknown level, or ``by_age_sex`` at a level with no cube.
        PxStatError: The matrix is missing, empty or has unexpected columns.
    """
    stem = _HEALTH_BY_AGE_STEM if by_age_sex else _HEALTH_STEM
    return _fetch(stem, level, "GENERAL_HEALTH", by_age_sex, force_refresh=force_refresh)


def compute_share_limited(df: pd.DataFrame, age_min: int | None = None) -> pd.DataFrame:
    """Share of residents limited a lot / a little, from a tidy disability frame.

    Args:
        df: Output of :func:`get_disability`. It must carry age bands when
            ``age_min`` is given.
        age_min: Keep only age bands starting at or above this age (a band
            lower bound: 0, 16, 25, 35, 45, 55, 65 or 75).

    Returns:
        One row per area with ``population``, ``limited_a_lot``,
        ``limited_a_little``, ``pct_limited_a_lot``, ``pct_limited_a_little``
        and ``pct_limited`` (the two summed), as percentages of all residents
        in the selected bands, sorted by ``pct_limited_a_lot`` descending.
    """
    if age_min is not None:
        if "age_band_code" not in df.columns:
            raise ValueError("age_min needs the by-age-and-sex frame (by_age_sex=True)")
        valid = sorted(AGE_BAND_MIN.values())
        if age_min not in valid:
            raise ValueError(f"age_min must be an age band lower bound {valid}, got {age_min!r}")
        df = df[df["age_band_code"].map(AGE_BAND_MIN) >= age_min]

    keys = ["area_code", "area_name", "level"]
    wide = df.pivot_table(index=keys, columns="category_code", values="count", aggfunc="sum").reset_index()
    wide.columns.name = None
    cat_cols = [c for c in wide.columns if isinstance(c, int)]
    wide["population"] = wide[cat_cols].sum(axis=1)
    wide = wide.rename(columns={_LIMITED_A_LOT: "limited_a_lot", _LIMITED_A_LITTLE: "limited_a_little"})
    wide = wide.drop(columns=[c for c in cat_cols if c not in (_LIMITED_A_LOT, _LIMITED_A_LITTLE)])
    wide["pct_limited_a_lot"] = 100 * wide["limited_a_lot"] / wide["population"]
    wide["pct_limited_a_little"] = 100 * wide["limited_a_little"] / wide["population"]
    wide["pct_limited"] = wide["pct_limited_a_lot"] + wide["pct_limited_a_little"]
    return wide.sort_values("pct_limited_a_lot", ascending=False).reset_index(drop=True)


def share_limited(level: str = "lgd", age_min: int | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Share of residents whose day-to-day activities are limited, per area.

    Args:
        level: ``"ni"``, ``"hsct"``, ``"lgd"`` or ``"dea"`` (``"dea"`` only
            when ``age_min`` is None, since no DEA by-age cube exists).
        age_min: ``None`` for all ages (C21008); otherwise restrict to age
            bands starting at or above this age, e.g. ``16`` for adults
            (C21010).
        force_refresh: Bypass the on-disk PxStat cache and re-download.

    Returns:
        See :func:`compute_share_limited`.
    """
    df = get_disability(level, by_age_sex=age_min is not None, force_refresh=force_refresh)
    return compute_share_limited(df, age_min)
