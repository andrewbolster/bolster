"""School enrolments at primary schools, school by school (Department of Education, Northern Ireland).

The Department of Education (DE) publishes the October school census for every grant-aided primary school
(and for each preparatory department of a grammar school), one row per school, as Excel workbooks on one
publication page per school year. This module reads the **primary sector** only, for every edition from
2009/10 to the newest, and keys every row on the school's seven-digit DE reference (``school_ref``).

What is read:

- **School-level workbook** (one per edition, always ``.xlsx``): the ``reference data``, ``enrolments``,
  ``free school meals``, ``SEN`` and, in 2010/11 to 2015/16, ``unfilled places`` sheets. Sheets found by name
  with case and spaces ignored.
- **Available places workbook** (2016/17 onward, one per edition): the ``School level data`` sheet.

Not read: the ``sex``, ``religion``, ``newcomer`` and ``specialist provision`` sheets, the workbooks for other
sectors (post-primary, special, nursery, voluntary and private pre-school centres) and the legacy ``.XLS``
files, all outside this module's scope.

Loaders (every one takes ``year``, an academic year such as ``"2023/24"`` or its start year ``2023``, and
``force_refresh``):

- :func:`get_enrolments`: pupils by year group and the school total, with school type, management type,
  urban/rural marker and local government district from the same edition's reference sheet.
- :func:`get_free_school_meals`, :func:`get_special_educational_needs`: counts and shares per school.
- :func:`get_unfilled_places` (2010/11 to 2015/16): approved enrolment, approved admissions and unfilled places
  as published in the school-level workbook.
- :func:`get_available_places` (2016/17 onward): approved enrolment, actual enrolment, supernumerary pupils and
  available places as published in the separate Available places workbook.
- :func:`get_enrolment_history`: long format across years for chosen schools and measures.
- :func:`get_ni_totals`: the Northern Ireland sum of the school rows per year, for reconciliation.

Definitions (from the workbooks' own notes):

* Enrolment is a pupil **headcount** on the census date in October. ``total_enrolment`` counts nursery-class
  pupils, reception and years 1 to 7, and is **never suppressed**, even where it is very small.
* **Actual enrolment in the Available places workbook is not the school total.** The workbook's note says it
  counts all pupils enrolled on census day, but its figures equal the reception-to-year-7 sum of the same
  edition's school-level enrolments over the schools it lists: nursery-class pupils are not in it, and
  preparatory departments, which have no approved enrolment, are not listed. It is published as
  ``actual_enrolment_reception_to_year_7``.
* **Available places** is approved enrolment less (actual enrolment less supernumerary pupils), floored at zero
  for over-subscribed schools. The publisher says it "cannot be used to equate to the number of empty desks or
  spare capacity". Approved enrolment is set annually by DE and is not set for preparatory departments.
* **Unfilled places** (2010/11 to 2015/16) and **available places** (2016/17 onward) are different
  publications with their own definitions and are never joined into one series here. Approved admissions are
  published for 2015/16 only, and approved enrolment in the school-level workbook for 2010/11 to 2013/14 and
  2015/16 (2014/15 publishes unfilled places alone).

Suppression and disclosure (the publisher's own keys): ``*`` means fewer than five cases, where the data is
considered sensitive; ``#`` means a figure suppressed under the rules of disclosure (a complementary
suppression, so a ``*`` cannot be recovered by subtraction); ``!`` means available places suppressed to avoid
possible identification of individuals through calculations; ``N/A`` and ``-`` mean not available or not
applicable. All of them are read as ``NaN``, never zero. Counts of pupils with free school meal entitlement or
special educational needs in a small school are small numbers and must not be read as information about
individual pupils.

Geography: ``lgd`` is the local government district **of the school's location** (2014 boundaries) and exists
from 2014/15; the 2009/10 to 2013/14 workbooks give only the 26 pre-2015 councils, which are not mapped, so
``lgd`` and ``lgd_code`` are ``NaN`` there. It is not the pupils' district of residence, which is what the
PxStat ``DESC*`` matrices in :mod:`~bolster.data_sources.nisra.school_enrolments` hold.

Names: schools' names change spelling between editions, so join on ``school_ref`` only; the name carried is the
spelling in that edition's own sheet.

Data Source:
    **Publication hub**: https://www.education-ni.gov.uk/articles/school-enrolments-school-level-data

    The hub links one page per school year; each page links its workbooks, which are found from the page by link
    text and never constructed. Not in the NISRA PxStat API.

Update Frequency: Annual (one edition per school year; the 2023/24 edition was affected by industrial action).

Geographic Coverage: Northern Ireland, by school.

Reference Period: School years 2009/10 to the newest edition, census taken in October.

.. note::
    The 2023/24 edition says its data was affected by industrial action short of strike: for about a quarter of
    schools no electronic pupil-level return was received, so some sheets that are not read here (sex,
    religion) hold ``N/A`` for those schools. Enrolment, free school meal and SEN figures are published for all
    schools in every edition. Files are sometimes re-issued under a new name with revision notes, so a load
    reads whatever the edition page links when it is fetched.

Example:
    >>> from bolster.data_sources.nisra import school_level_enrolments as sl
    >>> df = sl.get_enrolments("2023/24")  # doctest: +SKIP
    >>> df[["school_ref", "total_enrolment"]].head(2)  # doctest: +SKIP
       school_ref  total_enrolment
    0     1010012              245
    1     1010063              171
"""

import contextlib
import logging
import numbers
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import cast
from urllib.parse import unquote, urljoin, urlsplit

import pandas as pd
from bs4 import Tag  # noqa: TC002 (used inside `cast(...)`, evaluated at runtime)

from bolster.utils.cache import CachedDownloader, bind_download_file
from bolster.utils.excel import ExcelFile, find_marker_row, parse_count, parse_sheet
from bolster.utils.geography import lgd_name, with_lgd_code
from bolster.utils.text import clean_label, financial_year_label, parse_financial_year
from bolster.utils.web import fetch_soup

from ._base import NISRADataNotFoundError, NISRAValidationError

logger = logging.getLogger(__name__)

HUB_URL = "https://www.education-ni.gov.uk/articles/school-enrolments-school-level-data"

_EDITION_HREF_RE = re.compile(r"/publications/school-enrolments?-school-level-dat[ae]-(\d{4})(\d{2}|\d{4})/?$", re.I)
_WORKBOOK_HREF_RE = re.compile(r"\.xlsx$", re.I)
_POST_PRIMARY_RE = re.compile(r"post[\s_-]*primary", re.I)
_PRIMARY_RE = re.compile(r"\bprimary\b", re.I)
_AVAILABLE_PLACES_RE = re.compile(r"available\s+places", re.I)

_MARKERS = frozenset({"*", "#", "!", "n/a", "n.a.", "na", "-", "–", ""})
_MAX_SCAN_ROWS = 40
_CACHE_TTL_HOURS = 24 * 7

# First and last school years of each part of the school-level workbook, as published.
UNFILLED_PLACES_YEARS = (2010, 2011, 2012, 2013, 2014, 2015)
APPROVED_ENROLMENT_YEARS = (2010, 2011, 2012, 2013, 2015)
APPROVED_ADMISSIONS_YEARS = (2015,)
AVAILABLE_PLACES_FIRST_YEAR = 2016

_downloader = CachedDownloader("nisra_school_level_enrolments", timeout=60)


class SchoolLevelNotFoundError(NISRADataNotFoundError):
    """Raised when an edition, workbook, sheet or table cannot be found, or a year is not published."""


class SchoolLevelValidationError(NISRAValidationError):
    """Raised when parsed school-level data fails validation."""


download_file = bind_download_file(_downloader, SchoolLevelNotFoundError, _CACHE_TTL_HOURS)

_ENROLMENT_COLUMNS = (
    "nursery_full_time",
    "nursery_part_time",
    "nursery",
    "pre_school_age_specialist_provision",
    "reception",
    "year_1",
    "year_2",
    "year_3",
    "year_4",
    "year_5",
    "year_6",
    "year_7",
    "total_enrolment",
)
_YEAR_GROUPS = ("reception", *(f"year_{n}" for n in range(1, 8)))
_ENROLMENT_PATTERNS = {
    "nursery_full_time": re.compile(r"nursery (?:full[- ]?time|ft)"),
    "nursery_part_time": re.compile(r"nursery (?:part[- ]?time|pt)"),
    "nursery": re.compile(r"nursery pupils"),
    "pre_school_age_specialist_provision": re.compile(r"pre-school age(?: spim)?"),
    "reception": re.compile(r"reception(?: pupils)?"),
    **{f"year_{n}": re.compile(rf"year {n}") for n in range(1, 8)},
    "total_enrolment": re.compile(r"total(?: enrolment)?"),
}
_UNFILLED_COLUMNS = (
    "approved_admissions",
    "approved_enrolment",
    "unfilled_places",
    "approved_nursery_enrolment",
    "unfilled_nursery_places",
)
_PLACES_COLUMNS = (
    "approved_enrolment",
    "actual_enrolment_reception_to_year_7",
    "supernumerary_pupils",
    "available_places",
)
_PLACES_PATTERNS = {
    "approved_enrolment": re.compile(r"approved enrolments?"),
    "actual_enrolment_reception_to_year_7": re.compile(r"actual enrolments?"),
    "supernumerary_pupils": re.compile(r"supernumerary(?: pupils)?"),
    "available_places": re.compile(r"available places"),
}

# Long-format measures: name -> (source sheet, column, school years published).
ENROLMENT_MEASURES = tuple(c for c in _ENROLMENT_COLUMNS)
PLACES_MEASURES = {
    "approved_admissions": ("unfilled", "approved_admissions", APPROVED_ADMISSIONS_YEARS),
    "approved_enrolment": ("unfilled", "approved_enrolment", APPROVED_ENROLMENT_YEARS),
    "unfilled_places": ("unfilled", "unfilled_places", UNFILLED_PLACES_YEARS),
    "places_approved_enrolment": ("places", "approved_enrolment", None),
    "places_actual_enrolment_reception_to_year_7": ("places", "actual_enrolment_reception_to_year_7", None),
    "places_supernumerary_pupils": ("places", "supernumerary_pupils", None),
    "available_places": ("places", "available_places", None),
}

# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def _label(start: int) -> str:
    return financial_year_label(start)


def list_editions(force_refresh: bool = False) -> list[dict]:
    """The school-level editions linked from the publication hub, oldest first.

    Args:
        force_refresh: Bypass the page cache.

    Returns:
        Dicts with ``academic_year`` (``"2023/24"``), ``year_start``, ``year_ending`` and ``url`` (the edition
        page, resolved against the hub address).

    Raises:
        SchoolLevelNotFoundError: If the hub cannot be fetched or links no edition.
    """
    try:
        soup = fetch_soup(HUB_URL, force_refresh=force_refresh)
    except Exception as e:
        raise SchoolLevelNotFoundError(f"Could not fetch {HUB_URL}: {e}") from e

    editions: dict[int, dict] = {}
    for anchor in cast("list[Tag]", soup.find_all("a", href=True)):
        href = cast("str", anchor["href"])
        match = _EDITION_HREF_RE.search(href)
        if not match:
            continue
        start = int(match.group(1))
        end = match.group(2)
        # The newest slugs write the second year in full ("20252026"), the others as two digits ("201415").
        if int(end[-2:]) != (start + 1) % 100:
            continue
        editions.setdefault(
            start,
            {
                "academic_year": _label(start),
                "year_start": start,
                "year_ending": start + 1,
                "url": urljoin(HUB_URL, href),
            },
        )
    if not editions:
        raise SchoolLevelNotFoundError(f"No school-level edition found on {HUB_URL}")
    return [editions[start] for start in sorted(editions)]


def _published(editions: Iterable[int]) -> str:
    return ", ".join(_label(start) for start in sorted(editions))


def _year_start(year: int | str) -> int:
    """The first calendar year of ``year``, given as ``2023``, ``"2023"``, ``"2023/24"`` or ``"2023-24"``."""
    if isinstance(year, int):
        return year
    text = year.strip()
    if text.isdigit():
        return int(text)
    try:
        return parse_financial_year(text)[1]
    except ValueError as e:
        raise SchoolLevelNotFoundError(f"{year!r} is not a school year; use 2023 or '2023/24'") from e


def _edition(year: int | str, force_refresh: bool) -> dict:
    start = _year_start(year)
    editions = list_editions(force_refresh=force_refresh)
    for edition in editions:
        if edition["year_start"] == start:
            return edition
    raise SchoolLevelNotFoundError(
        f"No school-level edition for {_label(start)}; published: {_published(e['year_start'] for e in editions)}"
    )


def _classify(links: list[tuple[str, str]]) -> dict[str, list[str]]:
    """Group the workbook links of an edition page by what they hold, keeping only the primary sector."""
    found: dict[str, list[str]] = {"school_level": [], "available_places": []}
    for url, text in links:
        words = f"{text} {unquote(urlsplit(url).path.rsplit('/', 1)[-1])}"
        if _POST_PRIMARY_RE.search(words) or not _PRIMARY_RE.search(words):
            continue
        kind = "available_places" if _AVAILABLE_PLACES_RE.search(words) else "school_level"
        if url not in found[kind]:
            found[kind].append(url)
    return found


def get_workbook_url(year: int | str, kind: str = "school_level", force_refresh: bool = False) -> str:
    """URL of one edition's primary-sector workbook, scraped from its publication page.

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        kind: ``"school_level"`` (the school-level workbook) or ``"available_places"``.
        force_refresh: Bypass the page cache.

    Returns:
        The absolute URL of the ``.xlsx`` file.

    Raises:
        SchoolLevelNotFoundError: If the year is not published, its page links no (or several) such workbooks,
            or ``kind`` is not one of the two. For ``available_places`` the message lists the editions that do
            link one.
    """
    if kind not in ("school_level", "available_places"):
        raise SchoolLevelNotFoundError(f"Unknown workbook kind {kind!r}; use 'school_level' or 'available_places'")
    edition = _edition(year, force_refresh)
    found = _page_workbooks(edition, force_refresh)[kind]
    if len(found) > 1:
        raise SchoolLevelNotFoundError(f"{edition['url']} links several primary {kind} workbooks: {found}")
    if found:
        return found[0]
    if kind == "available_places":
        with_places = [
            e["year_start"]
            for e in list_editions(force_refresh=force_refresh)
            if _page_workbooks(e, force_refresh)["available_places"]
        ]
        raise SchoolLevelNotFoundError(
            f"No primary Available places workbook for {edition['academic_year']} on {edition['url']}; "
            f"published for: {_published(with_places)}"
        )
    raise SchoolLevelNotFoundError(f"No primary school-level workbook linked on {edition['url']}")


def _page_workbooks(edition: dict, force_refresh: bool) -> dict[str, list[str]]:
    try:
        soup = fetch_soup(edition["url"], force_refresh=force_refresh)
    except Exception as e:
        raise SchoolLevelNotFoundError(f"Could not fetch {edition['url']}: {e}") from e
    links = [
        (urljoin(edition["url"], cast("str", a["href"])), a.get_text(" ", strip=True))
        for a in cast("list[Tag]", soup.find_all("a", href=True))
        if _WORKBOOK_HREF_RE.search(cast("str", a["href"]).split("?")[0])
    ]
    return _classify(links)


def _open(year: int | str, kind: str, force_refresh: bool) -> tuple[dict, pd.ExcelFile]:
    edition = _edition(year, force_refresh)
    path = download_file(get_workbook_url(edition["year_start"], kind, force_refresh), force_refresh=force_refresh)
    return edition, ExcelFile(path)


# ---------------------------------------------------------------------------
# Cells and tables
# ---------------------------------------------------------------------------


def _ref_of(value: object) -> int | None:
    """A seven-digit DE reference held as a number or as text, else ``None`` (a header, note or blank)."""
    if isinstance(value, bool):
        return None
    text = None
    if isinstance(value, numbers.Real) and not isinstance(value, str):
        number = float(cast("float", value))
        if number == number and number == int(number):
            text = str(int(number))
    elif isinstance(value, str):
        text = value.strip()
    if text is not None and re.fullmatch(r"\d{7}", text):
        return int(text)
    return None


def _figure(value: object, where: str) -> float:
    """A published number: the publisher's markers and blanks are NaN, numbers held as text are read."""
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in _MARKERS:
            return float("nan")
        with contextlib.suppress(ValueError):
            value = float(text)
    return parse_count(value, where, suppressed=frozenset(), error_cls=SchoolLevelValidationError)


def _count(value: object, where: str) -> float:
    """A published whole number; sub-integer noise in a stored float is removed, a real fraction is an error."""
    number = _figure(value, where)
    if number != number:
        return number
    rounded = float(round(number))
    if abs(number - rounded) > 1e-6:
        raise SchoolLevelValidationError(f"Expected a whole number in {where}, found {value!r}")
    return rounded


def _share(value: object, where: str) -> float:
    """A published share as a fraction; ``"5.4%"`` text and ``0.054`` numbers both give ``0.054``."""
    if isinstance(value, str) and value.strip().endswith("%"):
        try:
            return round(float(value.strip()[:-1]) / 100, 6)
        except ValueError as e:
            raise SchoolLevelValidationError(f"Unreadable percentage in {where}: {value!r}") from e
    number = _figure(value, where)
    return number if number != number else round(number, 6)


@dataclass(frozen=True)
class _Table:
    """One sheet's school rows: header labels, label text above the header, and ``(school_ref, cells)`` rows."""

    labels: list[str]
    context: list[str]
    rows: list[tuple[int, list[object]]]


def _read_table(sheet: pd.DataFrame, where: str) -> _Table:
    """Locate the table by its first school row (a seven-digit reference), never by a fixed offset."""
    first = find_marker_row(sheet, lambda v: _ref_of(v) is not None, max_rows=_MAX_SCAN_ROWS)
    if first is None:
        raise SchoolLevelNotFoundError(f"No school rows found in the first {_MAX_SCAN_ROWS} rows of {where}")
    header = first - 1
    while header >= 0 and sheet.iloc[header].isna().all():
        header -= 1
    if header < 0:
        raise SchoolLevelNotFoundError(f"No header row above the first school row in {where}")

    labels = [clean_label(sheet.iat[header, col]) for col in range(sheet.shape[1])]
    context = []
    for col in range(sheet.shape[1]):
        above = [clean_label(sheet.iat[row, col]) for row in range(max(0, header - 3), header + 1)]
        context.append(" ".join(part for part in above if part))

    rows: list[tuple[int, list[object]]] = []
    seen: set[int] = set()
    for index in range(first, len(sheet)):
        ref = _ref_of(sheet.iat[index, 0])
        if ref is None:
            continue
        if ref in seen:
            raise SchoolLevelValidationError(f"School reference {ref} appears twice in {where}")
        seen.add(ref)
        rows.append((ref, sheet.iloc[index].tolist()))
    return _Table(labels, context, rows)


def _base(label: str) -> str:
    """A header label lower-cased and without a ``Block name:`` prefix."""
    return re.sub(r"^[^:]*:\s*", "", label).strip().lower()


def _locate(
    labels: Sequence[str], patterns: dict[str, re.Pattern[str]], *, last: bool = False, transform: Callable = _base
) -> dict[str, int]:
    """Column index of each wanted column; the first matching column wins, or the last when ``last``."""
    found: dict[str, int] = {}
    for col, label in enumerate(labels):
        if col < 2:
            continue
        text = transform(label)
        for name, pattern in patterns.items():
            if pattern.fullmatch(text) and (last or name not in found):
                found[name] = col
    return found


def _sheet(workbook: pd.ExcelFile, wanted: set[str], what: str, academic_year: str) -> pd.DataFrame:
    """The sheet whose name, lower-cased with only letters kept, is in ``wanted``, read as raw cells."""
    for name in workbook.sheet_names:
        if re.sub(r"[^a-z]", "", str(name).lower()) in wanted:
            return parse_sheet(workbook, str(name), header=None)
    raise SchoolLevelNotFoundError(f"No {what} sheet in the {academic_year} workbook; sheets: {workbook.sheet_names}")


def _period(start: int) -> dict:
    return {"academic_year": _label(start), "year_start": start, "year_ending": start + 1}


def _frame(
    records: list[dict], start: int, columns: Sequence[str], counts: Sequence[str], shares: Sequence[str] = ()
) -> pd.DataFrame:
    """A frame with ``school_ref``, ``school_name``, the period columns, then ``columns`` in order."""
    base = ["school_ref", "school_name", "academic_year", "year_start", "year_ending"]
    frame = pd.DataFrame([{**r, **_period(start)} for r in records], columns=pd.Index([*base, *columns]))
    frame["school_ref"] = frame["school_ref"].astype("int64")
    for column in counts:
        frame[column] = frame[column].astype("Int64")
    for column in shares:
        frame[column] = frame[column].astype("float64")
    return frame


def _name(cells: list[object]) -> str:
    return clean_label(cells[1])


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

_MANAGEMENT = {"rc maintained": "Catholic Maintained", "gmi": "GMI"}
_REFERENCE_PATTERNS = {
    "school_type": re.compile(r"(?:school )?type"),
    "management_type": re.compile(r"management(?: type)?"),
    "urban_rural": re.compile(r"urban\s*/\s*rural(?: marker)?|rural"),
    "town": re.compile(r"town(?:_name)?"),
    "postcode": re.compile(r"postcode"),
}
_LGD_PATTERNS = (
    re.compile(r"council\s*['‘’`]14"),
    re.compile(r"district council \(2014\)"),
)


def _lgd_column(labels: Sequence[str], start: int) -> int | None:
    lowered = [_base(label) for label in labels]
    for pattern in _LGD_PATTERNS:
        for col, text in enumerate(lowered):
            if col >= 2 and pattern.fullmatch(text):
                return col
    if start >= 2015:
        for col, text in enumerate(lowered):
            if col >= 2 and text == "council":
                return col
    return None


def _reference(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(_sheet(workbook, {"referencedata"}, "reference data", _label(start)), "reference data")
    cols = _locate(table.labels, _REFERENCE_PATTERNS)
    lgd_col = _lgd_column(table.labels, start)
    records = []
    for ref, cells in table.rows:
        record: dict = {"school_ref": ref, "school_name": _name(cells)}
        for name, col in cols.items():
            record[name] = clean_label(cells[col])
        record["lgd"] = clean_label(cells[lgd_col]) if lgd_col is not None else ""
        records.append(record)
    frame = pd.DataFrame(records)
    for name in (*_REFERENCE_PATTERNS, "lgd"):
        if name not in frame:
            frame[name] = ""

    school_type = frame["school_type"].str.lower()
    frame["school_type"] = school_type.map(
        lambda t: "Preparatory department" if "prep" in t else ("Primary" if t else "")
    )
    frame["management_type"] = frame["management_type"].map(lambda m: _MANAGEMENT.get(m.lower(), m.title()))
    frame["urban_rural"] = frame["urban_rural"].str.title()
    for name in ("management_type", "urban_rural", "town", "postcode", "lgd"):
        frame[name] = frame[name].replace("", pd.NA)
    if frame["lgd"].notna().any():
        frame = with_lgd_code(frame, "lgd", non_districts=())
        frame["lgd"] = frame["lgd_code"].map(lambda code: lgd_name(code) if isinstance(code, str) else pd.NA)
    else:
        frame["lgd"] = pd.Series(pd.NA, index=frame.index, dtype="object")
        frame["lgd_code"] = pd.Series(pd.NA, index=frame.index, dtype="object")
    frame["school_ref"] = frame["school_ref"].astype("int64")
    return frame


def get_school_reference(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """The reference-data sheet of one edition: school type, management, urban/rural marker and location.

    ``lgd`` is the district of the school's location on 2014 boundaries, published from 2014/15; before that
    ``lgd`` and ``lgd_code`` are ``NaN`` (the workbooks hold only the 26 pre-2015 councils, which are not
    mapped). ``school_type`` is ``"Primary"`` or ``"Preparatory department"``. ``urban_rural`` is the
    publisher's marker (2005 settlement classification up to 2013/14, 2015 classification after).

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        force_refresh: Bypass the caches and download again.

    Returns:
        One row per school, ordered by ``school_ref``: ``school_ref``, ``school_name``, ``academic_year``,
        ``year_start``, ``year_ending``, ``school_type``, ``management_type``, ``urban_rural``, ``town``,
        ``postcode``, ``lgd`` and ``lgd_code``.

    Raises:
        SchoolLevelNotFoundError: If the year is not published or its workbook cannot be read.
    """
    edition, workbook = _open(year, "school_level", force_refresh)
    ref = _reference(workbook, edition["year_start"])
    columns = ["school_type", "management_type", "urban_rural", "town", "postcode", "lgd", "lgd_code"]
    out = ref[["school_ref", "school_name", *columns]].copy()
    return _with_period(out, edition["year_start"])


def _with_period(frame: pd.DataFrame, start: int) -> pd.DataFrame:
    for offset, (name, value) in enumerate(_period(start).items()):
        frame.insert(2 + offset, name, value)
    return frame


# ---------------------------------------------------------------------------
# Enrolments
# ---------------------------------------------------------------------------


def _enrolments(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(_sheet(workbook, {"enrolments"}, "enrolments", _label(start)), "enrolments")
    # In the 2024/25 and 2025/26 layouts the sheet holds a mainstream block, a specialist-provision block and a
    # total block with repeated labels; the last occurrence of each label is the all-pupils total.
    cols = _locate(table.labels, _ENROLMENT_PATTERNS, last=True)
    missing = [c for c in (*_YEAR_GROUPS, "total_enrolment") if c not in cols]
    if missing or not ("nursery" in cols or {"nursery_full_time", "nursery_part_time"} <= cols.keys()):
        raise SchoolLevelValidationError(f"Enrolments sheet for {_label(start)} lacks columns {missing or 'nursery'}")
    records = []
    for ref, cells in table.rows:
        record: dict = {"school_ref": ref, "school_name": _name(cells)}
        for name in _ENROLMENT_COLUMNS:
            record[name] = _count(cells[cols[name]], f"{name} for school {ref}") if name in cols else float("nan")
        if "nursery" not in cols:
            record["nursery"] = record["nursery_full_time"] + record["nursery_part_time"]
        records.append(record)
    return _frame(records, start, _ENROLMENT_COLUMNS, _ENROLMENT_COLUMNS)


def get_enrolments(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """Pupils at each primary school by year group, with the school's type, management and location.

    One row per school and preparatory department in that edition. Counts are pupil headcounts on the October
    census date. ``total_enrolment`` includes nursery-class pupils and is never suppressed; ``nursery_full_time``
    and ``nursery_part_time`` are published in 2015/16 and from 2022/23 (``NaN`` otherwise); ``nursery`` is the
    published nursery total, or their sum where only the split is published. From 2024/25 the workbook has
    separate blocks for mainstream classes and specialist provision in mainstream: the columns here are the
    all-pupils block, and ``pre_school_age_specialist_provision`` is the pre-school-age pupils in specialist
    provision that block adds (``NaN`` before then).

    ``lgd`` is the district of the school's **location** (2014 boundaries), from 2014/15 only: ``lgd`` and
    ``lgd_code`` are ``NaN`` before that. It is not the pupils' district of residence held by PxStat, so district
    totals differ from :mod:`~bolster.data_sources.nisra.school_enrolments` by design (the sum over all schools
    is the same).

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name``, ``academic_year``, ``year_start``, ``year_ending``, the enrolment
        columns (``nursery_full_time``, ``nursery_part_time``, ``nursery``,
        ``pre_school_age_specialist_provision``, ``reception``, ``year_1`` to ``year_7``, ``total_enrolment``;
        nullable integers), then ``school_type``, ``management_type``, ``urban_rural``, ``lgd`` and ``lgd_code``.

    Raises:
        SchoolLevelNotFoundError: If the year is not published (the message lists the published years).
        SchoolLevelValidationError: If the sheet has an unexpected layout or an unreadable figure.
    """
    edition, workbook = _open(year, "school_level", force_refresh)
    start = edition["year_start"]
    frame = _enrolments(workbook, start)
    ref = _reference(workbook, start)[
        ["school_ref", "school_type", "management_type", "urban_rural", "lgd", "lgd_code"]
    ]
    return frame.merge(ref, on="school_ref", how="left")


# ---------------------------------------------------------------------------
# Free school meals and special educational needs
# ---------------------------------------------------------------------------

_FSM_PATTERNS = {
    "total_enrolment": re.compile(r"total enrolment"),
    "fsme": re.compile(r"fsme"),
    "fsme_share": re.compile(r"free school meals|%\s*free school meals|%\s*fsme"),
}
_FSM_COLUMNS = ("total_enrolment", "fsme", "fsme_share")


def _require(cols: dict[str, int], names: Iterable[str], what: str, start: int) -> None:
    missing = [n for n in names if n not in cols]
    if missing:
        raise SchoolLevelValidationError(f"{what} sheet for {_label(start)} lacks columns {missing}")


def _free_school_meals(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(
        _sheet(workbook, {"freeschoolmeals", "fsm"}, "free school meals", _label(start)), "free school meals"
    )
    cols = _locate(table.labels, _FSM_PATTERNS)
    _require(cols, _FSM_COLUMNS, "Free school meals", start)
    records = []
    for ref, cells in table.rows:
        where = f"school {ref}"
        records.append(
            {
                "school_ref": ref,
                "school_name": _name(cells),
                "total_enrolment": _count(cells[cols["total_enrolment"]], f"total_enrolment for {where}"),
                "fsme": _count(cells[cols["fsme"]], f"fsme for {where}"),
                "fsme_share": _share(cells[cols["fsme_share"]], f"fsme_share for {where}"),
            }
        )
    return _frame(records, start, _FSM_COLUMNS, ("total_enrolment", "fsme"), ("fsme_share",))


def get_free_school_meals(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """Pupils entitled to free school meals (FSME) at each primary school.

    ``fsme`` is a count of pupils **entitled** to free school meals (not pupils who take them) and
    ``fsme_share`` the publisher's share of ``total_enrolment`` as a fraction (``0.054``). The publisher marks a
    count of fewer than five with ``*`` (the share is then also withheld): both are read as ``NaN``, never zero,
    and the entitlement rule has changed over time, so shares are not comparable across all editions without
    reading the publisher's notes. At a school with few pupils a share is a very noisy measure and says nothing
    about individual pupils.

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name``, ``academic_year``, ``year_start``, ``year_ending``,
        ``total_enrolment``, ``fsme`` (nullable integers) and ``fsme_share`` (float).

    Raises:
        SchoolLevelNotFoundError: If the year is not published or has no free school meals sheet.
        SchoolLevelValidationError: If the sheet has an unexpected layout or an unreadable figure.
    """
    edition, workbook = _open(year, "school_level", force_refresh)
    return _free_school_meals(workbook, edition["year_start"])


_SEN_CATEGORIES = (
    ("total_with_sen", re.compile(r"\btotal\b", re.I)),
    ("with_statement", re.compile(r"statement", re.I)),
    ("at_stages", re.compile(r"\bstages?\b", re.I)),
)
_SEN_STAGES_RE = re.compile(r"stages?\s*(\d)\s*-\s*(\d)", re.I)
_SEN_COLUMNS = ("stages_label", "total_label", "pupils_with_statement", "pupils_at_stages", "pupils_with_sen")


def _stages_label(text: str) -> str:
    """The Code of Practice stage range named in a header, such as ``"Stage 1-4"``, or ``""`` if it names none."""
    match = _SEN_STAGES_RE.search(text)
    return f"Stage {match.group(1)}-{match.group(2)}" if match else ""


def _special_educational_needs(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(_sheet(workbook, {"sen"}, "SEN", _label(start)), "SEN")
    cols: dict[str, int] = {}
    for col, text in enumerate(table.context):
        if col < 2:
            continue
        for name, pattern in _SEN_CATEGORIES:
            if pattern.search(text):
                cols.setdefault(name, col)
                break
    _require(cols, ("total_with_sen", "with_statement", "at_stages"), "SEN", start)
    stage_label = _stages_label(table.context[cols["at_stages"]])
    total_label = _stages_label(table.context[cols["total_with_sen"]])
    records = []
    for ref, cells in table.rows:
        where = f"school {ref}"
        records.append(
            {
                "school_ref": ref,
                "school_name": _name(cells),
                "stages_label": stage_label,
                "total_label": total_label,
                "pupils_with_statement": _count(cells[cols["with_statement"]], f"statement for {where}"),
                "pupils_at_stages": _count(cells[cols["at_stages"]], f"stages for {where}"),
                "pupils_with_sen": _count(cells[cols["total_with_sen"]], f"total SEN for {where}"),
            }
        )
    return _frame(records, start, _SEN_COLUMNS, ("pupils_with_statement", "pupils_at_stages", "pupils_with_sen"))


def get_special_educational_needs(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """Pupils with a statement of special educational needs (SEN), and pupils at the Code of Practice stages.

    ``pupils_with_statement`` counts pupils with a statement; ``pupils_at_stages`` counts pupils at the
    Code of Practice stages without one, and ``pupils_with_sen`` is the publisher's total. The stage ranges change
    with the Code of Practice, so ``stages_label`` and ``total_label`` carry the ranges the sheet's own headers
    give (for example ``"Stage 1-4"`` and ``"Stage 1-5"`` up to 2020/21, ``"Stage 1-2"`` and ``"Stage 1-3"``
    from 2021/22), and ``pupils_at_stages`` and ``pupils_with_sen`` must not be compared across editions whose
    labels differ. ``*`` (fewer than five) and ``#`` (a complementary suppression) are read as ``NaN``, never
    zero. A small school's figure is a small number and says nothing about individual pupils.

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name``, ``academic_year``, ``year_start``, ``year_ending``, ``stages_label``,
        ``total_label``, ``pupils_with_statement``, ``pupils_at_stages`` and ``pupils_with_sen`` (nullable integers).

    Raises:
        SchoolLevelNotFoundError: If the year is not published or has no SEN sheet.
        SchoolLevelValidationError: If the sheet has an unexpected layout or an unreadable figure.
    """
    edition, workbook = _open(year, "school_level", force_refresh)
    return _special_educational_needs(workbook, edition["year_start"])


# ---------------------------------------------------------------------------
# Unfilled places (2010/11 to 2015/16) and Available places (2016/17 onward)
# ---------------------------------------------------------------------------


def _unfilled_places(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(_sheet(workbook, {"unfilledplaces"}, "unfilled places", _label(start)), "unfilled places")
    cols: dict[str, int] = {}
    for col, label in enumerate(table.labels):
        text = _base(label)
        if col < 2:
            continue
        if "approved admissions" in text:
            cols.setdefault("approved_admissions", col)
        elif re.match(r"approved nursery enrolment", text):
            cols.setdefault("approved_nursery_enrolment", col)
        elif re.match(r"approved enrolments?", text):
            # A second "Approved enrolments" column is the nursery block's.
            cols.setdefault(
                "approved_enrolment" if "approved_enrolment" not in cols else "approved_nursery_enrolment", col
            )
        elif re.match(r"unfilled nursery places", text):
            cols.setdefault("unfilled_nursery_places", col)
        elif re.match(r"unfilled places", text):
            cols.setdefault("unfilled_places" if "unfilled_places" not in cols else "unfilled_nursery_places", col)
    _require(cols, ("unfilled_places",), "Unfilled places", start)
    records = []
    for ref, cells in table.rows:
        record: dict = {"school_ref": ref, "school_name": _name(cells)}
        for name in _UNFILLED_COLUMNS:
            record[name] = _count(cells[cols[name]], f"{name} for school {ref}") if name in cols else float("nan")
        records.append(record)
    return _frame(records, start, _UNFILLED_COLUMNS, _UNFILLED_COLUMNS)


def get_unfilled_places(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """Approved enrolment, approved admissions and unfilled places from the school-level workbook (2010/11 to 2015/16).

    The columns are those the sheet publishes: reception to year 7 (``approved_enrolment``, ``unfilled_places``)
    and nursery (``approved_nursery_enrolment``, ``unfilled_nursery_places``); ``approved_admissions`` is the
    admissions number, published in 2015/16 only. A column the edition does not publish is ``NaN`` (2014/15
    publishes no approved enrolment; nursery columns are ``-`` for schools with no nursery class), as is a figure
    the publisher withheld with ``*``. These are **not** the figures of :func:`get_available_places`, a
    differently defined publication from 2016/17.

    Args:
        year: The school year, such as ``"2012/13"`` or ``2012``.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name``, ``academic_year``, ``year_start``, ``year_ending`` and the five
        figure columns above (nullable integers).

    Raises:
        SchoolLevelNotFoundError: If the year is not published, or its workbook has no unfilled places sheet
            (the message lists the years that do).
    """
    start = _year_start(year)
    if start not in UNFILLED_PLACES_YEARS:
        raise SchoolLevelNotFoundError(
            f"The school-level workbook has an unfilled places sheet for {_published(UNFILLED_PLACES_YEARS)} only, "
            f"not {_label(start)}; from {_label(AVAILABLE_PLACES_FIRST_YEAR)} see get_available_places"
        )
    edition, workbook = _open(start, "school_level", force_refresh)
    return _unfilled_places(workbook, edition["year_start"])


def _available_places(workbook: pd.ExcelFile, start: int) -> pd.DataFrame:
    table = _read_table(_sheet(workbook, {"schoolleveldata"}, "School level data", _label(start)), "available places")
    cols = _locate(table.labels, _PLACES_PATTERNS)
    _require(cols, _PLACES_COLUMNS, "Available places", start)
    records = []
    for ref, cells in table.rows:
        record: dict = {"school_ref": ref, "school_name": _name(cells)}
        for name in _PLACES_COLUMNS:
            record[name] = _count(cells[cols[name]], f"{name} for school {ref}")
        records.append(record)
    return _frame(records, start, _PLACES_COLUMNS, _PLACES_COLUMNS)


def get_available_places(year: int | str, force_refresh: bool = False) -> pd.DataFrame:
    """Approved enrolment, actual enrolment, supernumerary pupils and available places (2016/17 onward).

    Read from the separate Available places workbook. **``actual_enrolment_reception_to_year_7`` covers reception
    to year 7 only**: it excludes nursery-class pupils and preparatory departments, so it is not the school total
    (use :func:`get_enrolments`). Available places is approved enrolment less (actual enrolment less supernumerary
    pupils), floored at zero for over-subscribed schools; it does not account for temporary variations and "cannot
    be used to equate to the number of empty desks or spare capacity". Approved enrolment is set annually by DE
    and not set for preparatory departments. ``*`` (supernumerary pupils fewer than five) and ``!`` (available
    places suppressed to prevent identification through calculation) are read as ``NaN``, never zero; they
    are withheld at a large share of schools every edition.

    Args:
        year: The school year, such as ``"2023/24"`` or ``2023``.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name``, ``academic_year``, ``year_start``, ``year_ending``,
        ``approved_enrolment``, ``actual_enrolment_reception_to_year_7``, ``supernumerary_pupils`` and
        ``available_places`` (nullable integers).

    Raises:
        SchoolLevelNotFoundError: If the year is not published or has no Available places workbook (the message
            lists the editions that have one).
    """
    edition, workbook = _open(year, "available_places", force_refresh)
    return _available_places(workbook, edition["year_start"])


# ---------------------------------------------------------------------------
# Totals, history and validation
# ---------------------------------------------------------------------------


def get_ni_totals(years: Iterable[int | str] | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """The Northern Ireland sum of the school rows for each edition, for reconciliation with other sources.

    Every school and preparatory department in the edition is summed, so the figure includes nursery-class pupils
    (and from 2024/25 pre-school-age pupils in specialist provision).

    Args:
        years: The school years to total (default: every edition).
        force_refresh: Bypass the caches and download again.

    Returns:
        One row per year: ``academic_year``, ``year_start``, ``year_ending``, ``schools``, ``total_enrolment``,
        ``reception_to_year_7`` and ``is_total`` (always ``True``).

    Raises:
        SchoolLevelNotFoundError: If a requested year is not published.
    """
    starts = _resolve_years(years, [e["year_start"] for e in list_editions(force_refresh)], "school-level edition")
    rows = []
    for start in starts:
        frame = get_enrolments(start, force_refresh=force_refresh)
        rows.append(
            {
                **_period(start),
                "schools": len(frame),
                "total_enrolment": int(frame["total_enrolment"].sum()),
                "reception_to_year_7": int(frame[list(_YEAR_GROUPS)].sum().sum()),
                "is_total": True,
            }
        )
    return pd.DataFrame(rows)


def _resolve_years(years: Iterable[int | str] | int | str | None, published: Iterable[int], what: str) -> list[int]:
    """The requested school years, or all ``published`` ones; a year that is not published is an error."""
    available = sorted(set(published))
    if years is None:
        return available
    wanted = sorted({_year_start(y) for y in (years if not isinstance(years, (int, str)) else [years])})
    missing = [y for y in wanted if y not in available]
    if missing:
        raise SchoolLevelNotFoundError(
            f"No {what} for {', '.join(_label(y) for y in missing)}; published: {_published(available)}"
        )
    return wanted


def get_enrolment_history(
    school_refs: Iterable[int | str] | None = None,
    years: Iterable[int | str] | int | str | None = None,
    measures: Iterable[str] = ("total_enrolment",),
    force_refresh: bool = False,
) -> pd.DataFrame:
    """One row per school, year and measure across editions, in long format.

    Measures are those of the per-year loaders and are never merged across definitions:

    - the enrolment columns of :func:`get_enrolments` (``total_enrolment``, ``reception``, ``year_1`` ...,
      ``nursery``) in every edition;
    - ``approved_admissions`` (2015/16), ``approved_enrolment`` (2010/11 to 2013/14 and 2015/16) and
      ``unfilled_places`` (2010/11 to 2015/16) from the school-level workbook (:func:`get_unfilled_places`);
    - ``places_approved_enrolment``, ``places_actual_enrolment_reception_to_year_7``,
      ``places_supernumerary_pupils`` and ``available_places`` from the Available places workbooks (2016/17
      onward, :func:`get_available_places`). The actual enrolment is reception to year 7 only.

    A school that is absent from an edition has no row for it (it had not opened or had closed); a figure the
    publisher withheld has a row with ``NaN``. A year a measure is not published for is an error naming the years
    it is, never a neighbouring year. With ``years=None`` each measure is read for all the years it is published.

    Args:
        school_refs: DE references to keep (default: every school).
        years: School years, such as ``["2009/10", 2010]``, or one (default: every year each measure is published).
        measures: The measures to return.
        force_refresh: Bypass the caches and download again.

    Returns:
        ``school_ref``, ``school_name`` (the school's most recent name in the rows returned), ``academic_year``,
        ``year_start``, ``year_ending``, ``measure``, ``value`` (nullable integer) and ``source`` (``"enrolments"``,
        ``"unfilled places"`` or ``"available places"``), ordered by school, measure and year.

    Raises:
        SchoolLevelNotFoundError: If a year is not published, a measure is unknown, or a measure is not published
            for a requested year (the message lists the years it is published for).

    Example:
        >>> from bolster.data_sources.nisra import school_level_enrolments as sl
        >>> sl.get_enrolment_history([3016447], years=["2009/10", "2010/11"])  # doctest: +SKIP
    """
    wanted_measures = list(dict.fromkeys(measures))
    unknown = [m for m in wanted_measures if m not in ENROLMENT_MEASURES and m not in PLACES_MEASURES]
    if unknown:
        raise SchoolLevelNotFoundError(
            f"Unknown measures {unknown}; choose from {[*ENROLMENT_MEASURES, *PLACES_MEASURES]}"
        )
    refs = None if school_refs is None else {_ref_or_error(r) for r in school_refs}
    editions = [e["year_start"] for e in list_editions(force_refresh)]
    requested = _resolve_years(years, editions, "school-level edition") if years is not None else None

    frames = []
    for measure in wanted_measures:
        source, column, published = _measure_source(measure, editions)
        starts = requested if requested is not None else sorted(published)
        missing = [y for y in starts if y not in published]
        if missing:
            raise SchoolLevelNotFoundError(
                f"{measure!r} is not published for {', '.join(_label(y) for y in missing)}; "
                f"published: {_published(published)}"
            )
        for start in starts:
            table = _history_table(source, start, force_refresh)
            part = table[["school_ref", "school_name", "academic_year", "year_start", "year_ending"]].copy()
            part["measure"] = measure
            part["value"] = table[column].astype("Int64")
            part["source"] = source
            frames.append(part)

    columns = ["school_ref", "school_name", "academic_year", "year_start", "year_ending", "measure", "value", "source"]
    if not frames:
        return pd.DataFrame(columns=pd.Index(columns))
    out = pd.concat(frames, ignore_index=True)
    if refs is not None:
        out = out[out["school_ref"].isin(refs)]
    latest = out.sort_values("year_start").groupby("school_ref")["school_name"].last()
    out["school_name"] = out["school_ref"].map(latest)
    out["value"] = out["value"].astype("Int64")
    order = {m: i for i, m in enumerate(wanted_measures)}
    out = out.assign(_order=out["measure"].map(order)).sort_values(["school_ref", "_order", "year_start"])
    return out.drop(columns="_order")[columns].reset_index(drop=True)


def _ref_or_error(value: int | str) -> int:
    ref = _ref_of(value)
    if ref is None:
        raise SchoolLevelNotFoundError(f"{value!r} is not a seven-digit DE school reference")
    return ref


def _measure_source(measure: str, editions: list[int]) -> tuple[str, str, list[int]]:
    if measure in ENROLMENT_MEASURES:
        return "enrolments", measure, editions
    sheet, column, years = PLACES_MEASURES[measure]
    if sheet == "unfilled":
        return "unfilled places", column, [y for y in years or () if y in editions]
    return "available places", column, [y for y in editions if y >= AVAILABLE_PLACES_FIRST_YEAR]


def _history_table(source: str, start: int, force_refresh: bool) -> pd.DataFrame:
    kind = "available_places" if source == "available places" else "school_level"
    edition, workbook = _open(start, kind, force_refresh)
    if source == "enrolments":
        return _enrolments(workbook, edition["year_start"])
    if source == "unfilled places":
        return _unfilled_places(workbook, edition["year_start"])
    return _available_places(workbook, edition["year_start"])


def validate_enrolments(df: pd.DataFrame) -> bool:
    """Check an enrolments frame: unique schools, no withheld totals, and year groups that add up.

    ``total_enrolment`` is never suppressed, so a missing total is a parse fault. The total must equal nursery
    (full-time and part-time, or the published nursery total), pre-school-age specialist provision where
    published, reception and years 1 to 7.

    Args:
        df: A frame from :func:`get_enrolments`.

    Returns:
        ``True`` if validation passes.

    Raises:
        SchoolLevelValidationError: If the frame is empty, has a repeated school, a missing or negative total,
            or a row whose parts do not add up to its total.
    """
    if df.empty:
        raise SchoolLevelValidationError("No school rows")
    if df["school_ref"].duplicated().any():
        raise SchoolLevelValidationError("A school reference appears more than once")
    total = df["total_enrolment"]
    if total.isna().any() or (total < 0).any():
        raise SchoolLevelValidationError("total_enrolment is missing or negative for some schools")
    parts = df["nursery"].fillna(0) + df["pre_school_age_specialist_provision"].fillna(0)
    parts = parts + df[list(_YEAR_GROUPS)].fillna(0).sum(axis=1)
    off = df.loc[parts != total, "school_ref"].tolist()
    if off:
        raise SchoolLevelValidationError(f"Year groups do not add up to total_enrolment for schools {off[:5]}")
    logger.info("Validation passed: %d schools", len(df))
    return True


def validate_available_places(df: pd.DataFrame) -> bool:
    """Check an available places frame: unique schools, approved and actual enrolment present, places bounded.

    Args:
        df: A frame from :func:`get_available_places`.

    Returns:
        ``True`` if validation passes.

    Raises:
        SchoolLevelValidationError: If the frame is empty, has a repeated school, a published figure is negative,
            or available places exceed approved enrolment.
    """
    if df.empty:
        raise SchoolLevelValidationError("No school rows")
    if df["school_ref"].duplicated().any():
        raise SchoolLevelValidationError("A school reference appears more than once")
    if df["actual_enrolment_reception_to_year_7"].isna().any():
        raise SchoolLevelValidationError("actual enrolment is missing for some schools")
    published = df["available_places"].notna() & df["approved_enrolment"].notna()
    if (df.loc[published, "available_places"] > df.loc[published, "approved_enrolment"]).any():
        raise SchoolLevelValidationError("Available places exceed approved enrolment for some schools")
    return True


__all__ = [
    "AVAILABLE_PLACES_FIRST_YEAR",
    "ENROLMENT_MEASURES",
    "HUB_URL",
    "PLACES_MEASURES",
    "SchoolLevelNotFoundError",
    "SchoolLevelValidationError",
    "download_file",
    "get_available_places",
    "get_enrolment_history",
    "get_enrolments",
    "get_free_school_meals",
    "get_ni_totals",
    "get_school_reference",
    "get_special_educational_needs",
    "get_unfilled_places",
    "get_workbook_url",
    "list_editions",
    "validate_available_places",
    "validate_enrolments",
]
