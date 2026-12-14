"""Attitudes towards electric vehicles in Northern Ireland (Department for Infrastructure).

The Department for Infrastructure publishes an annual Excel workbook of results from the
Continuous Household Survey (CHS) questions on electric vehicles (EVs). The 2025/26 workbook
holds seven worksheets of survey estimates, each a stack of sub-tables
(``Table 2.1a`` ... ``Table 2.1h``) separated by blank rows, one per respondent grouping.
Sub-tables are located by their ``Table N.Na:`` title row and the question wording in it,
never by worksheet number or position (the 2024/25 workbook numbered its worksheets
differently).

``get_car_access``
    Own or have access to a car or van (worksheet 1.1).
``get_ev_ownership``
    Currently, previously or never owned an electric vehicle (worksheet 1.2).
``get_purchase_likelihood``
    Likelihood of buying an electric vehicle as the next vehicle (worksheet 2.1).
``get_purchase_timing``
    When an electric vehicle purchase is likely, asked only of those who would definitely
    or strongly consider one (worksheet 2.2).
``get_encouragers``
    Options that would encourage an electric vehicle purchase, multiple answers allowed (3.1).
``get_discouragers``
    Options that would discourage an electric vehicle purchase, multiple answers allowed (3.2).
``get_charge_point_distance``
    Furthest respondents think they would ever have to travel to reach a public charge point (4.1).

Every function returns one long-format frame with a row per respondent group and response.

Data Source:
    **Publication Page**:
    https://www.infrastructure-ni.gov.uk/publications/attitudes-towards-electric-vehicles-northern-ireland-202526

    The ``.xlsx`` link is resolved by scraping the publication page. Pass ``publication_url``
    to read another edition's page.

Update Frequency: Annual
Geographic Coverage: Northern Ireland, with a Local Government District breakdown
Reference Period: Survey year April to March (2025/26 fieldwork: 1 April 2025 to 31 March 2026)

Notes:
    - Values are percentages of respondents (``pct``); ``base`` is the published unweighted
      "Total Respondents" for the row. The workbook publishes no confidence intervals, so none
      are given here, and differences between groups cannot be tested from it.
    - Breakdowns are by ``all`` respondents, ``age``, ``sex``, ``settlement`` (rural/urban),
      ``lgd`` (Local Government District, with ``lgd_code``), ``deprivation`` (quintile),
      ``disability`` and ``year``. The publisher gives breakdowns in condensed form (some
      response categories combined) because of small samples, so the ``response`` labels of the
      ``all`` rows differ from the other breakdowns. Not every worksheet has every breakdown, and
      the year breakdown exists only for worksheets 1.2 and 2.1.
    - Estimates are weighted by sex and age. 'Don't know' and refused answers are outside the base.
      The questions were included in even-numbered questionnaire versions only (a split sample).
    - Disclosure control: results based on fewer than 3 responses are suppressed in the workbook
      (``[Suppressed]``); such cells are NaN with ``suppressed`` True, never zero.
    - Year rows marked ``*`` (2020/21) carry ``caution`` True: that year's interviews were by telephone
      because of COVID-19 and the publisher advises caution comparing it with other years. The
      2025/26 interviews were face to face with telephone as an option.
    - ``survey_year`` is the edition's survey year (e.g. ``"2025/26"``) for every non-year
      breakdown, so on those rows it is the workbook's edition and not a per-row survey date; only for
      the ``year`` breakdown (worksheets 1.2 and 2.1) is it the row's own year. Do not join or sort
      other breakdowns on it as if it varied by row.
    - The workbook's cover sheet says "Respondents that answered 'Don't know' or refused to answer the
      question have not been included in the base number." Which respondents are in each question's base
      is otherwise stated only in worksheet notes: worksheet 1.2 says "The 'Never owned' and 'Don't
      currently own' categories also include those respondents who stated that they did not own a driving
      license", worksheet 2.1 says "This question was not asked of those who indicated they do not have a
      driving licence", and worksheet 2.2 says it was asked only of those who would definitely or strongly
      consider an electric vehicle. The workbook does not say whether respondents without access to a car
      or van, who hold a licence, are in the ownership base. As an observation only, in the 2025/26
      workbook the ``all`` base is 1,994 for car access and 1,995 for EV ownership, although the
      car-access answers show about one in five respondents with no car or van to drive.
    - Table titles say "Local Goverment District" (sic); the label is normalised.
    - The title of Table 2.2b says "by Age" while its header cell says "Sex" (and 1.2h/2.1h headers
      name the year column "Disability"); the title decides the breakdown here.

Example:
    >>> from bolster.data_sources.dfi import ev_attitudes
    >>> df = ev_attitudes.get_ev_ownership()  # doctest: +SKIP
    >>> {"pct", "base", "suppressed"} <= set(df.columns)  # doctest: +SKIP
    True
"""

import logging
import re
from typing import Any

import pandas as pd

from bolster.utils.cache import CachedDownloader, bind_download_file, load_workbook
from bolster.utils.excel import read_excel
from bolster.utils.geography import UnknownLGDError, lgd_code
from bolster.utils.text import collapse_whitespace
from bolster.utils.web import scrape_file_links

logger = logging.getLogger(__name__)

BASE_URL = "https://www.infrastructure-ni.gov.uk"
PUBLICATION_URL = f"{BASE_URL}/publications/attitudes-towards-electric-vehicles-northern-ireland-202526"

_NON_DATA_SHEETS = {"cover_sheet", "table_of_contents"}
_BASE_COLUMN = "total respondents"
_TITLE_RE = re.compile(r"^Table\s+(\d+\.\d+[a-z]):\s*(.*)$", re.IGNORECASE)
_SPLIT_RE = re.compile(r"\"\s*(?:for|by)\s+(.+?)\s*$", re.IGNORECASE)
_EDITION_RE = re.compile(r"\b(\d{4}/\d{2})\b")
_YEAR_RE = re.compile(r"^(\d{4}/\d{2})(\*?)$")
_SUPPRESSED = {"[suppressed]", "suppressed", "*", "[c]", "c", "x", "[x]", ":", "-", "n/a"}

# Question wording (regex on the sub-table title) for each worksheet's topic
_QUESTIONS = {
    "car_access": r"own or have access to a car or van",
    "ev_ownership": r"currently or have you previously owned an electric vehicle",
    "purchase_likelihood": r"how likely are you to buy an electric vehicle",
    "purchase_timing": r"when do you think you would be likely to purchase",
    "encouragers": r"would encourage you to buy an electric vehicle",
    "discouragers": r"would discourage you from buying an electric vehicle",
    "charge_point_distance": r"furthest you would ever have to travel to reach a public charge point",
}

_BREAKDOWNS = {
    "all respondents": "all",
    "age": "age",
    "age category": "age",
    "age group": "age",
    "sex": "sex",
    "settlement type": "settlement",
    "local goverment district": "lgd",
    "local government district": "lgd",
    "deprivation quintile": "deprivation",
    "disability": "disability",
    "year": "year",
}

#: Columns of every returned frame.
COLUMNS = [
    "survey_year",
    "table_id",
    "breakdown",
    "group",
    "lgd_code",
    "response",
    "pct",
    "suppressed",
    "base",
    "caution",
]

# Annual publication: a long cache is safe
_CACHE_TTL_HOURS = 24 * 30

_downloader = CachedDownloader("dfi_ev_attitudes", timeout=60)


class EVAttitudesError(Exception):
    """Base exception for EV attitudes data errors."""


class EVAttitudesNotFoundError(EVAttitudesError):
    """Raised when a publication, workbook, table or survey year cannot be located."""


class EVAttitudesValidationError(EVAttitudesError):
    """Raised when parsed data fails validation."""


download_file = bind_download_file(_downloader, EVAttitudesNotFoundError, _CACHE_TTL_HOURS)


def get_data_file_url(publication_url: str = PUBLICATION_URL, force_refresh: bool = False) -> str:
    """Find the ``.xlsx`` tables attached to a publication page.

    Args:
        publication_url: Publication page URL.
        force_refresh: Bypass the cached copy of the page.

    Returns:
        Absolute URL of the Excel tables workbook.

    Raises:
        EVAttitudesNotFoundError: If the page cannot be fetched or has no single tables workbook.
    """
    try:
        links = scrape_file_links(publication_url, ".xlsx", base_url=BASE_URL, force_refresh=force_refresh)
    except Exception as e:
        raise EVAttitudesNotFoundError(f"Failed to fetch publication page {publication_url}: {e}") from e

    urls = [link["url"] for link in links]
    tables = [url for url in urls if "excel-tables" in url.lower()]
    if len(tables) == 1:
        return tables[0]
    if not tables and len(urls) == 1:
        return urls[0]
    raise EVAttitudesNotFoundError(
        f"Expected exactly one Excel tables workbook on {publication_url}, found {len(tables) or len(urls)}"
    )


def _load(publication_url: str, force_refresh: bool) -> pd.ExcelFile:
    url = get_data_file_url(publication_url, force_refresh=force_refresh)
    try:
        return load_workbook(url, download_file, force_refresh=force_refresh)
    except EVAttitudesNotFoundError:
        raise
    except Exception as e:
        raise EVAttitudesNotFoundError(f"Could not open workbook {url}: {e}") from e


def _text(value: Any) -> str:
    """Cell as clean text, ``""`` for a blank."""
    return "" if pd.isna(value) else collapse_whitespace(value)


def _edition(xl: pd.ExcelFile) -> str:
    """Survey year of the edition, read from the cover sheet title (e.g. ``2025/26``)."""
    cover = next((n for n in xl.sheet_names if n.lower() == "cover_sheet"), None)
    if cover is None:
        raise EVAttitudesNotFoundError("Workbook has no Cover_sheet worksheet")
    for value in read_excel(xl, sheet_name=cover, header=None, dtype=object).iloc[:, 0]:
        text = _text(value)
        if text.lower().startswith("attitudes towards electric vehicles") and (m := _EDITION_RE.search(text)):
            return m.group(1)
    raise EVAttitudesValidationError("Cover_sheet carries no 'Attitudes towards electric vehicles <year>' title")


def _pct(value: Any) -> tuple[float, bool]:
    """Percentage cell as ``(value, suppressed)``; a suppression marker is NaN, never zero."""
    if isinstance(value, bool):
        raise EVAttitudesValidationError(f"Unexpected boolean cell {value!r}")
    if isinstance(value, int | float):
        return float(value), False
    text = _text(value)
    if text.lower() in _SUPPRESSED:
        return float("nan"), True
    raise EVAttitudesValidationError(f"Unrecognised percentage cell {value!r}")


def _clean_response(label: str) -> str:
    return re.sub(r"\s*\(\s*%\s*\)\s*$", "", _text(label))


def _breakdown(title: str) -> str:
    match = _SPLIT_RE.search(title)
    if match is None:
        raise EVAttitudesValidationError(f"Table title has no 'for ...'/'by ...' grouping: {title!r}")
    return _BREAKDOWNS.get(match.group(1).lower(), re.sub(r"[^a-z0-9]+", "_", match.group(1).lower()).strip("_"))


def _parse_subtable(rows: list[list[Any]], start: int, table_id: str, title: str, edition: str) -> pd.DataFrame:
    """Parse the sub-table whose title row is ``rows[start]`` into long format."""
    breakdown = _breakdown(title)
    header_at = next(
        (i for i in range(start + 1, min(start + 4, len(rows))) if _BASE_COLUMN in [_text(c).lower() for c in rows[i]]),
        None,
    )
    if header_at is None:
        raise EVAttitudesValidationError(f"Table {table_id} has no header row with a 'Total Respondents' column")
    header = [_text(c) for c in rows[header_at]]
    base_col = [h.lower() for h in header].index(_BASE_COLUMN)
    response_cols = [(i, _clean_response(h)) for i, h in enumerate(header) if i not in (0, base_col) and h]

    records = []
    for row in rows[header_at + 1 :]:
        label = _text(row[0])
        if not label or _TITLE_RE.match(label):
            break
        year = _YEAR_RE.match(label)
        caution = bool(year and year.group(2))
        group = year.group(1) if year else ("All respondents" if breakdown == "all" else label)
        survey_year = year.group(1) if year else edition
        code = pd.NA
        if breakdown == "lgd":
            try:
                code = lgd_code(group)
            except UnknownLGDError:
                code = pd.NA
        base = pd.to_numeric(row[base_col], errors="coerce")
        for col, response in response_cols:
            pct, suppressed = _pct(row[col])
            records.append(
                {
                    "survey_year": survey_year,
                    "table_id": table_id,
                    "breakdown": breakdown,
                    "group": group,
                    "lgd_code": code,
                    "response": response,
                    "pct": pct,
                    "suppressed": suppressed,
                    "base": base,
                    "caution": caution,
                }
            )
    if not records:
        raise EVAttitudesValidationError(f"Table {table_id} has no data rows")
    return pd.DataFrame.from_records(records)


def _parse_question(xl: pd.ExcelFile, key: str) -> pd.DataFrame:
    """Parse every sub-table whose title matches the question, across all data worksheets."""
    pattern = re.compile(_QUESTIONS[key], re.IGNORECASE)
    edition = _edition(xl)
    frames = []
    for sheet in xl.sheet_names:
        if sheet.strip().lower() in _NON_DATA_SHEETS:
            continue
        rows = read_excel(xl, sheet_name=sheet, header=None, dtype=object).values.tolist()
        for i, row in enumerate(rows):
            match = _TITLE_RE.match(_text(row[0]))
            if match and pattern.search(match.group(2)):
                frames.append(_parse_subtable(rows, i, match.group(1).lower(), match.group(2), edition))
    if not frames:
        raise EVAttitudesNotFoundError(f"No table titled with the question '{_QUESTIONS[key]}' in the workbook")
    df = pd.concat(frames, ignore_index=True)
    df["lgd_code"] = df["lgd_code"].astype("string")
    df["base"] = df["base"].astype("Int64")
    return df[COLUMNS]


def _get(key: str, survey_year: str | None, publication_url: str, force_refresh: bool) -> pd.DataFrame:
    df = _parse_question(_load(publication_url, force_refresh), key)
    if survey_year is not None:
        subset = df[df["survey_year"] == survey_year].reset_index(drop=True)
        if subset.empty:
            raise EVAttitudesNotFoundError(
                f"Survey year {survey_year} is not published for this table; available: "
                f"{sorted(df['survey_year'].unique())}"
            )
        return subset
    return df


def get_car_access(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Own or have access to a car or van (Tables 1.1a-g).

    Args:
        survey_year: Keep one survey year such as ``"2025/26"``; ``None`` keeps all published.
        publication_url: Publication page URL.
        force_refresh: Bypass cached pages and downloads.

    Returns:
        Long-format frame with :data:`COLUMNS`.

    Raises:
        EVAttitudesNotFoundError: If the workbook, table or requested survey year is not published.
    """
    return _get("car_access", survey_year, publication_url, force_refresh)


def get_ev_ownership(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Currently, previously or never owned an electric vehicle (Tables 1.2a-h, incl. year comparison).

    Same arguments, columns and errors as :func:`get_car_access`. ``pct`` is a share of the published base
    (all respondents in the ``all`` breakdown), which includes respondents without a driving licence; see
    the module notes for what the workbook does and does not say about the base. ``survey_year`` is the
    edition's survey year on every row except the ``year`` breakdown, where it is the row's year.
    """
    return _get("ev_ownership", survey_year, publication_url, force_refresh)


def get_purchase_likelihood(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Likelihood of buying an electric vehicle next (Tables 2.1a-h, incl. year series from 2019/20).

    Not asked of respondents without a driving licence. Same arguments, columns and errors as
    :func:`get_car_access`.
    """
    return _get("purchase_likelihood", survey_year, publication_url, force_refresh)


def get_purchase_timing(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """When an electric vehicle purchase is likely (Tables 2.2a-e).

    Asked only of those who would definitely or strongly consider an electric vehicle, so bases are
    small; age bands are largely suppressed. Same arguments, columns and errors as :func:`get_car_access`.
    """
    return _get("purchase_timing", survey_year, publication_url, force_refresh)


def get_encouragers(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Options that would encourage buying an electric vehicle (Tables 3.1a-g).

    Multiple answers allowed, so ``pct`` over responses does not sum to 100. Same arguments, columns
    and errors as :func:`get_car_access`.
    """
    return _get("encouragers", survey_year, publication_url, force_refresh)


def get_discouragers(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Options that would discourage buying an electric vehicle (Tables 3.2a-g).

    Multiple answers allowed, so ``pct`` over responses does not sum to 100. Same arguments, columns
    and errors as :func:`get_car_access`.
    """
    return _get("discouragers", survey_year, publication_url, force_refresh)


def get_charge_point_distance(
    survey_year: str | None = None, publication_url: str = PUBLICATION_URL, force_refresh: bool = False
) -> pd.DataFrame:
    """Furthest respondents would ever travel to reach a public charge point (Tables 4.1a-g).

    'Don't know' answers (6% in 2025/26) are excluded from the base. Same arguments, columns and errors
    as :func:`get_car_access`.
    """
    return _get("charge_point_distance", survey_year, publication_url, force_refresh)


def validate_data(df: pd.DataFrame) -> bool:
    """Check a frame returned by this module.

    Raises:
        EVAttitudesValidationError: If columns are missing, the frame is empty, a percentage is
            outside 0-100, a base is not positive, or a suppressed cell is not NaN.
    """
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise EVAttitudesValidationError(f"Missing columns: {sorted(missing)}")
    if df.empty:
        raise EVAttitudesValidationError("No data rows")
    if not df["pct"].dropna().between(0, 100).all():
        raise EVAttitudesValidationError("Percentages outside 0-100")
    if df["base"].isna().any() or (df["base"] <= 0).any():
        raise EVAttitudesValidationError("Bases must be positive")
    if df.loc[df["suppressed"], "pct"].notna().any():
        raise EVAttitudesValidationError("Suppressed cells must be NaN")
    return True
