"""NISRA Monthly Birth Registrations Data Source.

Published as: Monthly Births (Northern Ireland).

Provides access to monthly birth registration statistics for Northern Ireland with breakdowns by:
- Sex (Persons, Male, Female)
- Event type (Registration date vs Birth/Occurrence date)

The `sex` column mixes a total with its parts: "Persons" is the sum of "Male" and
"Female" for that month, not a third category. Summing `births` across all three
rows double-counts every month; filter to "Persons" alone for a total, or to
"Male"/"Female" for the breakdown. See `validate_births_totals` for the invariant
this relies on.

Births data are based on residence of mother at time of birth. Data includes both:
- Births by month of registration: When the birth was officially registered
- Births by month of occurrence: When the birth actually occurred

Most births are registered within 42 days in Northern Ireland, so registration data lags
occurrence data slightly.

Data Source:
    **Mother Page**: https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/births

    This page lists all births statistics publications in reverse chronological order
    (newest first). The module automatically scrapes this page to find the latest
    "Monthly Births" publication, then downloads the Excel file from that publication's
    detail page.

    The monthly files contain complete time series from 2006 to present, updated monthly.
    This ensures the module always retrieves the most recent data without hardcoding dates.

Update Frequency: Monthly (published 12th of following month at 9:30 AM)
Geographic Coverage: Northern Ireland (based on mother's residence)

Example:
    >>> from bolster.data_sources.nisra import births
    >>> # Get latest births by registration date
    >>> df = births.get_latest_births(event_type='registration')
    >>> sorted(df.columns.tolist())
    ['births', 'month', 'sex']
    >>> sorted(df['sex'].unique().tolist())
    ['Female', 'Male', 'Persons']

    >>> # Get latest births by occurrence date
    >>> df = births.get_latest_births(event_type='occurrence')
    >>> len(df) > 0
    True
"""

import logging
import warnings
from datetime import datetime
from pathlib import Path
from typing import Literal

import pandas as pd
from openpyxl import load_workbook

from ._base import (
    NISRAValidationError,
    download_file,
    find_publication_link,
    safe_int,
)

logger = logging.getLogger(__name__)

# Base URL for births statistics
BIRTHS_BASE_URL = "https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/births"


def get_latest_births_publication_url() -> str:
    """Scrape NISRA births mother page to find the latest monthly births file.

    Navigates the publication structure:
    1. Scrapes mother page for "Monthly Births" publication
    2. Follows link to publication detail page
    3. Finds latest Excel file

    Returns:
        URL of the latest monthly births Excel file

    Raises:
        NISRADataNotFoundError: If publication or file not found
    """
    return find_publication_link(
        hub_url=BIRTHS_BASE_URL,
        pub_text_contains="Monthly Births",
        pub_href_contains="publications",
        file_href_contains="Births",
    )


def parse_births_file(
    file_path: str | Path,
    event_type: Literal["registration", "occurrence", "both"] = "both",
) -> pd.DataFrame | dict[str, pd.DataFrame]:
    """Parse NISRA monthly births Excel file into long-format DataFrames.

    The births file contains two main sheets:
    - Births_Month of Registration: Births by when registered
    - Births_Month of Birth: Births by when occurred

    Each sheet has three stacked tables (Persons, Males, Females) in wide format
    (months as rows, years as columns). This function converts to long format.

    Args:
        file_path: Path to the births Excel file
        event_type: Which event type to parse:
            - "registration": Births by registration date only
            - "occurrence": Births by birth/occurrence date only
            - "both": Return dict with both types

    Returns:
        If event_type is "both": Dict with keys "registration" and "occurrence".
        Otherwise: Single DataFrame with columns:

        - month: datetime (first day of month)
        - sex: str (Persons, Male, Female — "Persons" is the total of the
          other two, not a third category; summing all three double-counts)
        - births: int (number of births)

    Raises:
        NISRAValidationError: If file structure is unexpected
    """
    file_path = Path(file_path)
    wb = load_workbook(file_path, data_only=True)

    results = {}

    # Sheet mapping
    sheet_mapping = {
        "registration": "Births_Month of Registration",
        "occurrence": "Births_Month of Birth",
    }

    for event_key, sheet_name in sheet_mapping.items():
        if event_type != "both" and event_type != event_key:
            continue

        if sheet_name not in wb.sheetnames:
            raise NISRAValidationError(f"Expected sheet '{sheet_name}' not found in file")

        sheet = wb[sheet_name]

        # Parse the three stacked tables
        dfs = []

        # Table positions (adjusted based on actual data)
        # Persons: rows 4-17
        # Males: rows 19-32
        # Females: rows 34-47
        sex_tables = [
            ("Persons", 4, 17),
            ("Male", 19, 32),
            ("Female", 34, 47),
        ]

        for sex, header_row, end_row in sex_tables:
            df = _parse_births_table(sheet, header_row, end_row, sex, event_key)
            dfs.append(df)

        # Combine all sex breakdowns
        combined = pd.concat(dfs, ignore_index=True)

        # Sort by month and sex
        combined = combined.sort_values(["month", "sex"])

        results[event_key] = combined

    # Return based on event_type
    if event_type == "both":
        return results
    return results[event_type]


def _parse_births_table(
    sheet,
    header_row: int,
    end_row: int,
    sex: str,
    event_type: str,
) -> pd.DataFrame:
    """Parse a single births table (one sex) from the Excel sheet.

    Args:
        sheet: openpyxl worksheet
        header_row: Row number with year headers (1-indexed)
        end_row: Last row of data (1-indexed)
        sex: Sex category (Persons, Male, Female)
        event_type: registration or occurrence

    Returns:
        Long-format DataFrame with columns: month, sex, births
    """
    # Read header row to get years
    header_cells = list(sheet.iter_rows(min_row=header_row, max_row=header_row, values_only=True))[0]

    # First column is "Month of Registration" or "Month of Birth"
    # Remaining columns are years
    years = []
    for cell in header_cells[1:]:  # Skip first column
        if cell is not None:
            # Clean year (might have notes like "2025\n[Note 1]")
            year_str = str(cell).split("\n")[0].strip()
            try:
                year = int(year_str)
                years.append(year)
            except ValueError:
                break  # Stop at first non-year column

    if not years:
        raise NISRAValidationError(f"Could not parse years from header row {header_row}")

    # Parse data rows (months)
    month_names = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]

    data_rows = []

    for row in sheet.iter_rows(min_row=header_row + 1, max_row=end_row, values_only=True):
        month_label = str(row[0]).strip() if row[0] else None

        # Skip "Total" row
        if month_label == "Total":
            continue

        # Match against expected month names
        if month_label not in month_names:
            continue

        month_index = month_names.index(month_label) + 1  # 1-12

        # Extract birth counts for each year
        for i, year in enumerate(years):
            value = row[i + 1]  # +1 to skip month label column

            # Handle missing data (dash or None)
            if value == "-" or value is None:
                continue

            births = safe_int(value)

            if births is None:
                continue

            # Create month datetime (first day of month)
            try:
                month_date = datetime(year, month_index, 1)
            except ValueError:
                continue

            data_rows.append(
                {
                    "month": month_date,
                    "sex": sex,
                    "births": births,
                }
            )

    return pd.DataFrame(data_rows)


class _Unset:
    """Sentinel type: ``event_type`` was not passed to :func:`get_latest_births`."""

    def __repr__(self) -> str:
        return "<default 'both'>"


_UNSET = _Unset()


def _download_latest(force_refresh: bool) -> Path:
    """Download (or reuse the cached copy of) the latest monthly births workbook."""
    excel_url = get_latest_births_publication_url()

    logger.info(f"Downloading latest births data from: {excel_url}")

    # Cache for 30 days (monthly data)
    cache_ttl_hours = 30 * 24
    return download_file(excel_url, cache_ttl_hours=cache_ttl_hours, force_refresh=force_refresh)


def get_latest_births(
    event_type: Literal["registration", "occurrence", "both"] | _Unset = _UNSET,
    force_refresh: bool = False,
) -> pd.DataFrame | dict[str, pd.DataFrame]:
    """Get the latest monthly births data.

    Automatically discovers and downloads the most recent monthly births publication
    from the NISRA website.

    Args:
        event_type: Which event type to retrieve:
            - "registration": Births by month registered
            - "occurrence": Births by month of birth (occurrence)
            - "both": Return dict with both types
            Omitting it behaves as ``"both"`` and emits a ``FutureWarning`` (see below).
        force_refresh: If True, bypass cache and download fresh data

    Returns:
        **The default (``event_type="both"``) returns a ``dict``, not a DataFrame**, so
        ``get_latest_births().columns`` raises ``AttributeError``; pass ``"registration"`` or
        ``"occurrence"`` for a DataFrame, or use :func:`get_latest_births_frame` for both
        event types in one DataFrame.

        If event_type is "both": Dict with keys "registration" and "occurrence".
        Otherwise: Single DataFrame with columns:

        - month: datetime (first day of month)
        - sex: str (Persons, Male, Female — "Persons" is the total of the
          other two, not a third category; summing all three double-counts)
        - births: int

    Raises:
        NISRADataNotFoundError: If latest publication cannot be found
        NISRAValidationError: If file structure is unexpected

    Warns:
        FutureWarning: If ``event_type`` is not passed. The default return type will change in a
            future release, not before 0.14.0. Pass ``event_type="both"`` to keep the dict, or call
            :func:`get_latest_births_frame`. An explicit ``event_type`` never warns.

    Example:
        >>> # Get births by registration date
        >>> df = get_latest_births(event_type='registration')
        >>> sorted(df.columns.tolist())
        ['births', 'month', 'sex']

        >>> # Get both types
        >>> data = get_latest_births(event_type='both')
        >>> sorted(data.keys())
        ['occurrence', 'registration']
    """
    if isinstance(event_type, _Unset):
        warnings.warn(
            "get_latest_births() called without event_type currently returns a dict of two DataFrames "
            "(event_type='both'); the default return type will change in a future release, not before "
            "0.14.0. Pass event_type='both' to keep the dict, or use get_latest_births_frame() for one "
            "DataFrame with an event_type column.",
            FutureWarning,
            stacklevel=2,
        )
        event_type = "both"

    return parse_births_file(_download_latest(force_refresh), event_type=event_type)


def _stack_event_types(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Stack the ``registration`` and ``occurrence`` frames into one with a trailing ``event_type`` column."""
    return pd.concat(
        [frame.assign(event_type=name) for name, frame in data.items()],
        ignore_index=True,
    )


def get_latest_births_frame(
    event_type: Literal["registration", "occurrence", "both"] = "both",
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Get the latest monthly births data as ONE DataFrame, whatever the event type.

    The replacement for the dict that :func:`get_latest_births` returns by default. The underlying
    data is identical: ``df[df.event_type == "registration"]`` equals ``get_latest_births(event_type=
    "registration")`` apart from the added column.

    Args:
        event_type: ``"both"`` (default) stacks both event types; ``"registration"`` or ``"occurrence"``
            returns just that one.
        force_refresh: If True, bypass cache and download fresh data

    Returns:
        DataFrame with columns ``month``, ``sex``, ``births`` (as in :func:`get_latest_births`) and a
        trailing ``event_type`` (``"registration"`` or ``"occurrence"``). With ``"both"`` the
        ``registration`` rows come first. Sum ``births`` over ``sex == "Persons"`` within one
        ``event_type`` only: the two event types count the same births on different dates, so adding
        across them double-counts.

    Example:
        >>> df = get_latest_births_frame()  # doctest: +SKIP
        >>> sorted(df["event_type"].unique())  # doctest: +SKIP
        ['occurrence', 'registration']
    """
    data = parse_births_file(_download_latest(force_refresh), event_type=event_type)
    if isinstance(data, dict):
        return _stack_event_types(data)
    return data.assign(event_type=event_type)


def validate_births_totals(df: pd.DataFrame) -> bool:
    """Validate that Male + Female births equal Persons births for each month.

    Args:
        df: DataFrame from parse_births_file or get_latest_births

    Returns:
        True if validation passes

    Raises:
        NISRAValidationError: If validation fails
    """
    months = df["month"].unique()

    for month in months:
        month_data = df[df["month"] == month]

        persons = month_data[month_data["sex"] == "Persons"]["births"].sum()
        male = month_data[month_data["sex"] == "Male"]["births"].sum()
        female = month_data[month_data["sex"] == "Female"]["births"].sum()

        if persons != male + female:
            raise NISRAValidationError(
                f"Month {month.date()}: Persons ({persons}) != Male ({male}) + Female ({female})"
            )

    logger.info(f"Validation passed: Male + Female = Persons for {len(months)} months")
    return True
