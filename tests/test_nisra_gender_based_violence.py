"""Tests for the NISRA gender-based violence module.

Everything runs offline on frames built in code, except one light live smoke
test at the end that reads a single small PxStat cube.
"""

import itertools

import numpy as np
import pandas as pd
import pytest

from bolster.data_sources.nisra import gender_based_violence as gbv
from bolster.data_sources.nisra._base import NISRADataNotFoundError, NISRAValidationError

_PERIODS = {"financial": ["2023/24", "2024/25"], "calendar": ["2023", "2024"]}
_LABEL_COLUMN = {"financial": "Financial year", "calendar": "Year"}
# Cubes whose period label column differs from their theme's usual one.
_BASIS = {"EXPGBVAG": "calendar", "EXPVLADEQ": "calendar", "EXPVLYTHEQ": "calendar"}
_PERCENT_CUBES = {"EXPGBVAG", "EXPVLADEQ", "EXPVLYTHEQ", "EXPDA", "DARPV", "LDARPG"}


def raw_cube(name: str, *, codes: int = 2) -> pd.DataFrame:
    """Build a raw PxStat-shaped frame for a series: a small cartesian product of its dimensions."""
    spec = gbv.SERIES[name]
    basis = _BASIS.get(spec.cube, "financial")
    dims = list(spec.dims.values())
    ranges = [[f"c{i}" for i in range(codes)] for _ in dims]
    rows = []
    for number, combo in enumerate(itertools.product(_PERIODS[basis], *ranges)):
        row = {
            "STATISTIC": "S1",
            "Statistic Label": "  A  measure ",
            "TLIST(A1)": combo[0],
            _LABEL_COLUMN[basis]: combo[0],
            "UNIT": "%" if spec.cube in _PERCENT_CUBES else "Number",
            "VALUE": float(number + 1),
        }
        for (code_col, label_col), code in zip(dims, combo[1:], strict=True):
            row[code_col] = code
            row[label_col] = f"Label  {code}"
        rows.append(row)
    return pd.DataFrame(rows)


@pytest.fixture
def fake_pxstat(monkeypatch):
    """Serve ``raw_cube`` frames from the module's ``read_dataset``, recording the cubes requested."""
    requested = []
    by_cube = {spec.cube: name for name, spec in gbv.SERIES.items()}

    def read(cube, **_):
        requested.append(cube)
        return raw_cube(by_cube[cube])

    monkeypatch.setattr(gbv, "read_dataset", read)
    return requested


class TestCatalogue:
    def test_fourteen_cubes_in_five_themes(self):
        assert len(gbv.SERIES) == 14
        assert {spec.cube for spec in gbv.SERIES.values()} == {
            "PRCVCTM",
            "PRCHOM",
            "DOMACVG",
            "DOMACVAC",
            "DAHVAG",
            "DAHVGR",
            "EXPGBVAG",
            "EXPVLADEQ",
            "EXPVLYTHEQ",
            "EXPDA",
            "DARPV",
            "LDARPG",
            "CPTALCRM",
            "CPTDAC",
        }
        assert {spec.theme for spec in gbv.SERIES.values()} == set(gbv.THEME_FIELDS)

    def test_dims_only_use_theme_fields(self):
        for spec in gbv.SERIES.values():
            assert set(spec.dims) <= set(gbv.THEME_FIELDS[spec.theme])

    def test_list_series(self):
        listing = gbv.list_series()
        assert list(listing.columns) == ["theme", "series", "cube", "title"]
        assert len(listing) == 14

    def test_output_columns(self):
        columns = gbv.output_columns("case_processing_times")
        assert columns[:3] == ["theme", "series", "cube"]
        assert columns[-4:] == ["case_type_code", "case_type", "unit", "value"]

    def test_output_columns_unknown_theme(self):
        with pytest.raises(ValueError, match="theme must be one of"):
            gbv.output_columns("nope")


class TestTidyCube:
    @pytest.mark.parametrize("name", list(gbv.SERIES))
    def test_every_series_tidies(self, name):
        spec = gbv.SERIES[name]
        tidy = gbv.tidy_cube(name, raw_cube(name))
        assert list(tidy.columns) == gbv.output_columns(spec.theme)
        assert set(tidy["series"]) == {name}
        assert set(tidy["cube"]) == {spec.cube}
        assert set(tidy["measure"]) == {"A measure"}
        assert tidy["value"].notna().all()

    def test_labels_cleaned_and_codes_kept(self):
        tidy = gbv.tidy_cube("domestic_abuse_cases", raw_cube("domestic_abuse_cases"))
        assert set(tidy["case_type_code"]) == {"c0", "c1"}
        assert set(tidy["case_type"]) == {"Label c0", "Label c1"}

    def test_financial_basis_and_start_year(self):
        tidy = gbv.tidy_cube("domestic_abuse_cases", raw_cube("domestic_abuse_cases"))
        assert set(tidy["period_basis"]) == {"financial"}
        assert sorted(tidy["year"].unique()) == [2023, 2024]
        assert tidy["year"].dtype == "Int64"

    def test_calendar_basis(self):
        tidy = gbv.tidy_cube("adults_by_group", raw_cube("adults_by_group"))
        assert set(tidy["period_basis"]) == {"calendar"}
        assert set(tidy["period"]) == {"2023", "2024"}
        assert set(tidy["unit"]) == {"%"}

    def test_fields_a_series_lacks_are_missing(self):
        tidy = gbv.tidy_cube("victims_of_homicide", raw_cube("victims_of_homicide"))
        assert tidy["crime_type_code"].isna().all()
        assert tidy["crime_type"].isna().all()
        assert tidy["age_code"].notna().all()

    def test_missing_value_stays_nan_never_zero(self):
        raw = raw_cube("adults_by_group")
        raw["VALUE"] = raw["VALUE"].astype(object)
        raw.loc[0, "VALUE"] = None
        raw.loc[1, "VALUE"] = ".."
        tidy = gbv.tidy_cube("adults_by_group", raw)
        assert tidy["value"].iloc[:2].isna().all()
        assert (tidy["value"].dropna() > 0).all()

    def test_alternative_statistic_label_column(self):
        raw = raw_cube("adults_by_age_sex").rename(columns={"Statistic Label": "STATISTIC Label"})
        assert set(gbv.tidy_cube("adults_by_age_sex", raw)["measure"]) == {"A measure"}

    def test_unknown_series(self):
        with pytest.raises(ValueError, match="series must be one of"):
            gbv.tidy_cube("nope", pd.DataFrame())

    def test_missing_required_column(self):
        raw = raw_cube("domestic_abuse_cases").drop(columns=["UNIT"])
        with pytest.raises(NISRADataNotFoundError, match="CPTDAC"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_missing_measure_column(self):
        raw = raw_cube("domestic_abuse_cases").drop(columns=["Statistic Label"])
        with pytest.raises(NISRADataNotFoundError, match="lacks expected column"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_missing_dimension_column(self):
        raw = raw_cube("domestic_abuse_cases").drop(columns=["Case type"])
        with pytest.raises(NISRADataNotFoundError, match="no column"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_unexpected_unit(self):
        raw = raw_cube("domestic_abuse_cases")
        raw["UNIT"] = "Days"
        with pytest.raises(NISRADataNotFoundError, match="unexpected units"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_missing_period_label_column(self):
        raw = raw_cube("domestic_abuse_cases").drop(columns=["Financial year"])
        with pytest.raises(NISRADataNotFoundError, match="no period column"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_missing_period_column(self):
        raw = raw_cube("domestic_abuse_cases").drop(columns=["TLIST(A1)"])
        with pytest.raises(NISRADataNotFoundError, match="no period column"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    @pytest.mark.parametrize("bad", ["2023", "FY24", "2023/2024"])
    def test_financial_period_in_wrong_format(self, bad):
        raw = raw_cube("domestic_abuse_cases")
        raw["TLIST(A1)"] = bad
        with pytest.raises(NISRADataNotFoundError, match="unexpected format"):
            gbv.tidy_cube("domestic_abuse_cases", raw)

    def test_calendar_period_in_wrong_format(self):
        raw = raw_cube("adults_by_group")
        raw["TLIST(A1)"] = "2023/24"
        with pytest.raises(NISRADataNotFoundError, match="unexpected format"):
            gbv.tidy_cube("adults_by_group", raw)


class TestAccessors:
    @pytest.mark.parametrize(
        ("getter", "theme", "cubes"),
        [
            (gbv.get_police_recorded_victims, "police_recorded_victims", ["PRCVCTM", "PRCHOM"]),
            (gbv.get_domestic_abuse_recorded, "domestic_abuse_recorded", ["DOMACVG", "DOMACVAC", "DAHVAG", "DAHVGR"]),
            (gbv.get_survey_experience, "survey_experience", ["EXPGBVAG", "EXPVLADEQ", "EXPVLYTHEQ"]),
            (gbv.get_domestic_abuse_survey, "domestic_abuse_survey", ["EXPDA", "DARPV", "LDARPG"]),
            (gbv.get_case_processing_times, "case_processing_times", ["CPTALCRM", "CPTDAC"]),
        ],
    )
    def test_theme_reads_all_its_cubes(self, fake_pxstat, getter, theme, cubes):
        df = getter()
        assert fake_pxstat == cubes
        assert set(df["theme"]) == {theme}
        assert list(df.columns) == gbv.output_columns(theme)
        assert gbv.validate_data(df) is True

    def test_single_series_reads_one_cube(self, fake_pxstat):
        df = gbv.get_case_processing_times("domestic_abuse_cases")
        assert fake_pxstat == ["CPTDAC"]
        assert set(df["series"]) == {"domestic_abuse_cases"}

    def test_series_of_another_theme_rejected_before_any_request(self, fake_pxstat):
        with pytest.raises(ValueError, match="series must be one of"):
            gbv.get_case_processing_times("victims_of_crime")
        assert fake_pxstat == []

    def test_get_all_reads_every_cube(self, fake_pxstat):
        df = gbv.get_all()
        assert len(fake_pxstat) == 14
        assert set(df["series"]) == set(gbv.SERIES)
        assert set(df["theme"]) == set(gbv.THEME_FIELDS)
        assert gbv.validate_data(df) is True


def _frame(**overrides) -> pd.DataFrame:
    base = gbv.tidy_cube("domestic_abuse_cases", raw_cube("domestic_abuse_cases"))
    for column, value in overrides.items():
        base[column] = value
    return base


class TestValidateData:
    def test_valid(self):
        assert gbv.validate_data(_frame()) is True

    def test_missing_columns(self):
        with pytest.raises(NISRAValidationError, match="Missing required columns"):
            gbv.validate_data(_frame().drop(columns=["unit"]))

    def test_empty(self):
        with pytest.raises(NISRAValidationError, match="empty"):
            gbv.validate_data(_frame().iloc[0:0])

    def test_negative(self):
        with pytest.raises(NISRAValidationError, match="Negative"):
            gbv.validate_data(_frame(value=-1.0))

    def test_percentage_over_100(self):
        with pytest.raises(NISRAValidationError, match="above 100"):
            gbv.validate_data(_frame(unit="%", value=101.0))

    def test_counts_may_exceed_100(self):
        assert gbv.validate_data(_frame(value=5000.0)) is True

    def test_missing_values_are_allowed(self):
        assert gbv.validate_data(_frame(value=np.nan)) is True

    def test_duplicates(self):
        frame = _frame()
        with pytest.raises(NISRAValidationError, match="Duplicate"):
            gbv.validate_data(pd.concat([frame, frame.iloc[[0]]], ignore_index=True))

    def test_short_breakdown_cell(self):
        frame = _frame()
        with pytest.raises(NISRAValidationError, match="lack observations"):
            gbv.validate_data(frame.drop(index=frame.index[0]))

    def test_years_not_consecutive(self):
        frame = _frame()
        frame["year"] = frame["year"].where(frame["period"] == "2023/24", 2030).astype("Int64")
        with pytest.raises(NISRAValidationError, match="not consecutive"):
            gbv.validate_data(frame)

    def test_all_missing_years_pass_the_consecutive_check(self):
        frame = _frame()
        frame["year"] = pd.array([pd.NA] * len(frame), dtype="Int64")
        assert gbv.validate_data(frame) is True


def _parts(series, field, total, parts, values, period="2024/25", **extra):
    """A tidy-like frame of one total and its parts, for the additivity rules."""
    codes = [total, *parts]
    return pd.DataFrame(
        {
            "series": series,
            "statistic": "S1",
            "period": period,
            f"{field}_code": codes,
            "value": values,
            **extra,
        }
    )


class TestValidateAdditivity:
    def test_parts_add_up(self):
        frame = _parts("victims_of_crime", "gender", "All", ["1", "2", "Unknown"], [10.0, 4.0, 5.0, 1.0])
        assert gbv.validate_additivity(frame) is True

    def test_parts_do_not_add_up(self):
        frame = _parts("victims_of_crime", "gender", "All", ["1", "2", "Unknown"], [10.0, 4.0, 5.0, 2.0])
        with pytest.raises(NISRAValidationError, match="do not add up"):
            gbv.validate_additivity(frame)

    def test_missing_part_is_skipped_not_zero(self):
        frame = _parts("homicide_relationship", "gender", "All", ["1", "2"], [10.0, 4.0, np.nan])
        assert gbv.validate_additivity(frame) is True

    def test_missing_total_is_skipped(self):
        frame = _parts("homicide_relationship", "gender", "All", ["1", "2"], [np.nan, 4.0, 5.0])
        assert gbv.validate_additivity(frame) is True

    def test_other_breakdown_is_held_fixed(self):
        frame = pd.concat(
            [
                _parts(
                    "crimes_by_offence_18plus", "category", "ALL", list("123456"), [6.0, *[1.0] * 6], gender_code="1"
                ),
                _parts(
                    "crimes_by_offence_18plus", "category", "ALL", list("123456"), [5.0, *[1.0] * 6], gender_code="2"
                ),
            ],
            ignore_index=True,
        )
        with pytest.raises(NISRAValidationError, match="do not add up"):
            gbv.validate_additivity(frame)

    def test_unrelated_series_ignored(self):
        assert gbv.validate_additivity(_frame()) is True

    def test_missing_columns(self):
        with pytest.raises(NISRAValidationError, match="Missing required columns"):
            gbv.validate_additivity(pd.DataFrame({"series": ["homicides"]}))

    def test_series_without_breakdown_column(self):
        frame = pd.DataFrame({"series": ["crimes_all_ages"], "statistic": "S", "period": "2024/25", "value": 1.0})
        with pytest.raises(NISRAValidationError, match="no column 'gender_code'"):
            gbv.validate_additivity(frame)

    def test_series_missing_a_code(self):
        frame = _parts("crimes_all_ages", "gender", "All", ["1", "2"], [10.0, 4.0, 6.0])
        with pytest.raises(NISRAValidationError, match="no gender code"):
            gbv.validate_additivity(frame)


class TestLiveSmoke:
    """One light live read: a small cube, checked end to end."""

    def test_domestic_abuse_crimes_all_ages(self):
        df = gbv.get_domestic_abuse_recorded("crimes_all_ages")
        assert gbv.validate_data(df) is True
        assert gbv.validate_additivity(df) is True
        assert set(df["period_basis"]) == {"financial"}
        assert set(df["gender_code"]) == {"1", "2", "3", "All"}
        assert df["year"].min() == 2004
        assert df["year"].max() >= 2025
        assert df["value"].notna().all()
