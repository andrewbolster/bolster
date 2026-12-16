"""Offline tests for locating the workbook on a Child Maintenance Service publication page.

The publisher posts the tables as ``.xlsx`` and, from the September 2026 release, as ``.ods``.
"""

import pandas as pd
import pytest

from bolster.data_sources.dfc import child_maintenance as cm

PAGE = "https://example.org/publication"


def _links(by_extension):
    def fake(url, extension, **kwargs):
        return [{"url": u} for u in by_extension.get(extension, [])]

    return fake


def test_xlsx_is_preferred_when_both_formats_are_linked(monkeypatch):
    monkeypatch.setattr(
        cm,
        "scrape_file_links",
        _links({".xlsx": ["https://example.org/tables.xlsx"], ".ods": ["https://example.org/tables.ods"]}),
    )
    assert cm.find_publication_xlsx(PAGE) == "https://example.org/tables.xlsx"


def test_ods_is_used_on_the_same_page_when_there_is_no_xlsx(monkeypatch):
    monkeypatch.setattr(cm, "scrape_file_links", _links({".ods": ["https://example.org/tables.ods"]}))
    assert cm.find_publication_xlsx(PAGE) == "https://example.org/tables.ods"


def test_no_workbook_raises_naming_both_formats(monkeypatch):
    monkeypatch.setattr(cm, "scrape_file_links", _links({}))
    with pytest.raises(cm.CMSDataNotFoundError, match="No xlsx or ods workbook found"):
        cm.find_publication_xlsx(PAGE)


def test_fetch_errors_are_wrapped(monkeypatch):
    def boom(url, extension, **kwargs):
        raise OSError("connection reset")

    monkeypatch.setattr(cm, "scrape_file_links", boom)
    with pytest.raises(cm.CMSDataNotFoundError, match="Failed to fetch publication"):
        cm.find_publication_xlsx(PAGE)


def _characteristics_frame(heading):
    """A minimal Table 6 sheet: the quarter date, then bare group headings and value rows."""
    rows = [
        ["Table 6. Paying Parent Characteristics", None, None],
        [None, "Sep-26", None],
        [None, "Number", "Percentage"],
        ["Age bands", None, None],
        ["20-29", 50, 0.25],
        ["30-39", 150, 0.75],
        [heading, None, None],
        ["1 Qualifying Child", 80, 0.8],
        ["No Qualifying Children", 20, 0.2],
        ["Source: Child Maintenance Service", None, None],
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize("heading", ["Number of Qualifying Children", "Number of Qualifing Children"])
def test_both_spellings_of_the_qualifying_children_group_are_recognised(heading):
    records = [r for r in cm._parse_characteristics(_characteristics_frame(heading)) if r["measure"] == "proportion"]
    sums = {}
    for r in records:
        sums[r["category"]] = sums.get(r["category"], 0) + r["value"]
    assert set(sums) == {"Age bands", "Number of Qualifying Children"}
    assert all(abs(total - 1.0) < 1e-9 for total in sums.values())


def test_old_spelling_is_mapped_to_the_corrected_one_in_every_label():
    frame = _characteristics_frame("Number of Qualifing Children")
    frame.iloc[7, 0] = "1 Qualifing Child"
    labels = {(r["category"], r["subcategory"]) for r in cm._parse_characteristics(frame)}
    assert ("Number of Qualifying Children", "1 Qualifying Child") in labels
    assert not any("Qualifing" in text for pair in labels for text in pair)
