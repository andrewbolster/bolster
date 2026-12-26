#!/usr/bin/env python
"""Tests for CLI module."""

import os
from datetime import UTC
from unittest.mock import patch

import click
import pytest
from click.testing import CliRunner

from bolster.cli import cli


class TestCLIGroup:
    """Test the main CLI group and version information."""

    def test_cli_group_help(self):
        """Test that CLI group shows help information."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "Bolster - A comprehensive Python utility library" in result.output
        assert "get-precipitation" in result.output

    def test_cli_version(self):
        """Test that version command works."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert "bolster" in result.output.lower()


class TestGetPrecipitationCommand:
    """Test the get-precipitation CLI command."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_get_precipitation_help(self):
        """Test get-precipitation command help."""
        result = self.runner.invoke(cli, ["get-precipitation", "--help"])

        assert result.exit_code == 0
        assert "Download UK precipitation data" in result.output
        assert "--bounding-box" in result.output
        assert "--order-name" in result.output
        assert "--output" in result.output

    @patch.dict(os.environ, {}, clear=True)
    def test_get_precipitation_no_api_key(self):
        """Test handling when API key is missing."""
        result = self.runner.invoke(cli, ["get-precipitation", "--order-name", "test-order"])

        # Should handle gracefully with informative error message
        assert result.exit_code == 0
        # Check for helpful error message
        assert "MET_OFFICE_API_KEY environment variable is required" in result.output
        assert "Error:" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_get_precipitation_no_order_name(self):
        """Test behavior when no order name is provided."""
        result = self.runner.invoke(cli, ["get-precipitation"])

        assert result.exit_code == 0
        # Check for order name related error message (updated for new UX)
        assert "Order name required but not provided" in result.output
        assert "Error:" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_get_precipitation_invalid_bounding_box(self):
        """Test handling of invalid bounding box format."""
        result = self.runner.invoke(
            cli, ["get-precipitation", "--order-name", "test-order", "--bounding-box", "invalid-format"]
        )

        # Should exit cleanly with error message (the API call itself is not covered)
        assert "Invalid bounding box format" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_get_precipitation_insufficient_bounding_box_values(self):
        """Test handling of bounding box with insufficient values."""
        result = self.runner.invoke(
            cli,
            [
                "get-precipitation",
                "--order-name",
                "test-order",
                "--bounding-box",
                "1.0,2.0,3.0",  # Only 3 values instead of 4
            ],
        )

        # Should exit cleanly with error message (the API call itself is not covered)
        assert "Invalid bounding box format" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_get_precipitation_valid_bounding_box_parsing(self):
        """Test that valid bounding box is parsed correctly."""
        result = self.runner.invoke(
            cli, ["get-precipitation", "--order-name", "test-order", "--bounding-box", "-8.5,54.0,-5.0,55.5"]
        )

        # Should parse bounding box successfully (flexible matching)
        assert "bounding box" in result.output.lower() and "-8.5" in result.output and "55.5" in result.output


class TestEnvironmentVariableHandling:
    """Test environment variable handling in CLI commands."""

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-key", "MAP_IMAGES_ORDER_NAME": "env-order"})
    def test_order_name_from_environment(self):
        """Test that order name is read from environment variable."""
        runner = CliRunner()

        result = runner.invoke(cli, ["get-precipitation"])

        # Should use environment variable and not show "not provided" message
        assert "Order name not provided and MAP_IMAGES_ORDER_NAME not set" not in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-key"})
    def test_missing_optional_env_vars_handled_gracefully(self):
        """Test that missing optional environment variables are handled gracefully."""
        runner = CliRunner()

        # Test without MAP_IMAGES_ORDER_NAME - should show helpful message
        result = runner.invoke(cli, ["get-precipitation"])

        assert result.exit_code == 0
        # Check for order name related error message (updated for new UX)
        assert "Order name required but not provided" in result.output
        assert "Error:" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-key", "MAP_IMAGES_ORDER_NAME": "env-order"})
    def test_command_line_parameter_overrides_environment(self):
        """Test that command-line parameters override environment variables."""
        runner = CliRunner()

        result = runner.invoke(cli, ["get-precipitation", "--order-name", "param-order"])

        # Should use command-line parameter, not environment variable
        # (We can't verify the actual API call, but we can verify it doesn't show the env warning)
        assert "Order name not provided and MAP_IMAGES_ORDER_NAME not set" not in result.output


class TestParameterValidation:
    """Test parameter validation logic."""

    def test_invalid_command(self):
        """Test handling of invalid commands."""
        runner = CliRunner()
        result = runner.invoke(cli, ["invalid-command"])

        assert result.exit_code != 0
        assert "No such command" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_empty_order_name_parameter(self):
        """Test handling of empty order name parameter."""
        runner = CliRunner()
        result = runner.invoke(cli, ["get-precipitation", "--order-name", ""])

        # Empty string should be accepted as a parameter value
        # The API call itself is excluded from coverage
        assert "Order name not provided and MAP_IMAGES_ORDER_NAME not set" not in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_bounding_box_with_non_numeric_values(self):
        """Test bounding box with non-numeric values."""
        runner = CliRunner()
        result = runner.invoke(cli, ["get-precipitation", "--order-name", "test-order", "--bounding-box", "a,b,c,d"])

        assert "Invalid bounding box format" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_bounding_box_with_extra_values(self):
        """Test bounding box with too many values."""
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "get-precipitation",
                "--order-name",
                "test-order",
                "--bounding-box",
                "1.0,2.0,3.0,4.0,5.0",  # 5 values instead of 4
            ],
        )

        assert "Invalid bounding box format" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-api-key"})
    def test_bounding_box_mixed_valid_invalid_values(self):
        """Test bounding box with mix of valid and invalid numeric values."""
        runner = CliRunner()
        result = runner.invoke(
            cli, ["get-precipitation", "--order-name", "test-order", "--bounding-box", "1.0,invalid,3.0,4.0"]
        )

        assert "Invalid bounding box format" in result.output


class TestCLICommandStructure:
    """Test CLI command structure and configuration."""

    def test_get_precipitation_command_exists(self):
        """Test that get-precipitation command is registered."""
        runner = CliRunner()
        result = runner.invoke(cli, ["--help"])

        assert "get-precipitation" in result.output

    def test_get_precipitation_has_required_options(self):
        """Test that get-precipitation has all expected options."""
        runner = CliRunner()
        result = runner.invoke(cli, ["get-precipitation", "--help"])

        expected_options = ["--bounding-box", "--order-name", "--output"]

        for option in expected_options:
            assert option in result.output

    def test_default_output_filename_in_help(self):
        """Test that default output filename is shown in help."""
        runner = CliRunner()
        result = runner.invoke(cli, ["get-precipitation", "--help"])

        assert "precipitation.png" in result.output


class TestErrorHandling:
    """Test error handling and edge cases."""

    def test_get_precipitation_api_key_assertion(self):
        """Test that missing API key is properly handled."""
        runner = CliRunner()

        # Clear environment to ensure no API key
        with patch.dict(os.environ, {}, clear=True):
            result = runner.invoke(cli, ["get-precipitation", "--order-name", "test"])

            # Should handle missing API key error gracefully with helpful message
            assert result.exit_code == 0
            # Check for helpful error message about missing API key
            assert "MET_OFFICE_API_KEY environment variable is required" in result.output

    @patch.dict(os.environ, {"MET_OFFICE_API_KEY": "test-key"})
    def test_no_arguments_provided(self):
        """Test behavior when no arguments are provided to get-precipitation."""
        runner = CliRunner()
        result = runner.invoke(cli, ["get-precipitation"])

        # Should handle gracefully and show appropriate message
        assert result.exit_code == 0
        # Check for order name related error message (updated for new UX)
        assert "Order name required but not provided" in result.output
        assert "Error:" in result.output

    def test_help_available_for_all_commands(self):
        """Test that help is available for all commands."""
        runner = CliRunner()

        # Main CLI help
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0

        # get-precipitation help
        result = runner.invoke(cli, ["get-precipitation", "--help"])
        assert result.exit_code == 0


class TestNisraDimensionFlag:
    """Test that --dimension flag is registered on affected nisra commands."""

    def test_labour_market_dimension_flag(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "labour-market", "--help"])
        assert result.exit_code == 0
        assert "--dimension" in result.output

    def test_composite_index_dimension_flag(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "composite-index", "--help"])
        assert result.exit_code == 0
        assert "--dimension" in result.output

    def test_wellbeing_dimension_flag(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "wellbeing", "--help"])
        assert result.exit_code == 0
        assert "--dimension" in result.output

    def test_registrar_general_dimension_flag(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "registrar-general", "--help"])
        assert result.exit_code == 0
        assert "--dimension" in result.output

    def test_labour_market_table_flag_hidden(self):
        """--table should be hidden (not appear in --help)."""
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "labour-market", "--help"])
        assert "--table" not in result.output

    def test_wellbeing_metric_flag_hidden(self):
        """--metric should be hidden (not appear in --help)."""
        runner = CliRunner()
        result = runner.invoke(cli, ["nisra", "wellbeing", "--help"])
        assert "--metric" not in result.output


class TestDeprecatedDimensionAliases:
    """Test that deprecated --table/--metric aliases warn and forward to --dimension."""

    def test_labour_market_deprecated_table_warns(self):
        """--table on nisra labour-market emits deprecation warning."""
        runner = CliRunner()
        with patch("bolster.data_sources.nisra.labour_market.get_latest_employment") as mock:
            import pandas as pd

            mock.return_value = pd.DataFrame(
                {"quarter_period": ["2024Q4"], "age_group": ["All"], "sex": ["All"], "percentage": [70.0]}
            )
            result = runner.invoke(cli, ["nisra", "labour-market", "--table", "employment"])
        assert "deprecated" in result.output.lower()
        assert "--dimension" in result.output

    def test_composite_index_deprecated_table_warns(self):
        """--table on nisra composite-index emits deprecation warning."""
        runner = CliRunner()
        with patch("bolster.data_sources.nisra.composite_index.get_latest_nicei") as mock:
            import pandas as pd

            mock.return_value = pd.DataFrame({"date": ["2024-01-01"], "ni_index": [100.0]})
            result = runner.invoke(cli, ["nisra", "composite-index", "--table", "indices"])
        assert "deprecated" in result.output.lower()
        assert "--dimension" in result.output

    def test_wellbeing_deprecated_metric_warns(self):
        """--metric on nisra wellbeing emits deprecation warning."""
        runner = CliRunner()
        with patch("bolster.data_sources.nisra.wellbeing.get_latest_personal_wellbeing") as mock:
            import pandas as pd

            mock.return_value = pd.DataFrame({"year": ["2024/25"], "measure": ["Life satisfaction"], "mean": [7.5]})
            result = runner.invoke(cli, ["nisra", "wellbeing", "--metric", "personal"])
        assert "deprecated" in result.output.lower()
        assert "--dimension" in result.output

    def test_registrar_general_deprecated_table_warns(self):
        """--table on nisra registrar-general emits deprecation warning."""
        runner = CliRunner()
        with patch("bolster.data_sources.nisra.registrar_general.get_quarterly_births") as mock:
            import pandas as pd

            mock.return_value = pd.DataFrame({"year": [2024], "quarter": [1], "births": [5000]})
            result = runner.invoke(cli, ["nisra", "registrar-general", "--latest", "--table", "births"])
        assert "deprecated" in result.output.lower()
        assert "--dimension" in result.output


class TestNisraFeedDays:
    """`bolster nisra feed --days` against timezone-aware feed dates."""

    def test_days_filters_aware_entries(self):
        from datetime import datetime, timedelta

        from bolster.utils.rss import Feed, FeedEntry

        now = datetime.now(UTC)
        feed = Feed(
            title="NISRA",
            link="https://example.com",
            entries=[
                FeedEntry(
                    title="Recent Widgets Statistics", link="https://example.com/1", published=now - timedelta(days=1)
                ),
                FeedEntry(
                    title="Ancient Gadgets Statistics", link="https://example.com/2", published=now - timedelta(days=30)
                ),
            ],
        )

        with patch("bolster.utils.rss.get_nisra_statistics_feed", return_value=feed):
            result = CliRunner().invoke(cli, ["nisra", "feed", "--days", "7"])

        assert result.exit_code == 0, result.output
        assert "Recent Widgets" in result.output
        assert "Ancient Gadgets" not in result.output


class TestNisraFeedCoverage:
    """`bolster nisra feed --check-coverage` matches titles against the real module catalogue."""

    @staticmethod
    def _feed(*titles: str):
        from datetime import datetime

        from bolster.utils.rss import Feed, FeedEntry

        now = datetime.now(UTC)
        return Feed(
            title="NISRA",
            link="https://example.com",
            entries=[
                FeedEntry(title=title, link=f"https://example.com/{i}", published=now) for i, title in enumerate(titles)
            ],
        )

    def _run(self, *titles: str) -> str:
        with patch("bolster.utils.rss.get_nisra_statistics_feed", return_value=self._feed(*titles)):
            result = CliRunner().invoke(cli, ["nisra", "feed", "--check-coverage"], env={"COLUMNS": "200"})
        assert result.exit_code == 0, result.output
        return result.output

    def test_labels_covered_overlap_and_uncovered_titles(self):
        output = self._run(
            "NI Labour Market statistics: November 2026",
            "Time Taken To Register a Death in NI, 2025",
            "Widget Fabrication Output Report 2026",
        )
        assert "✓ nisra/labour_market" in output
        assert "Covered: 1 " in output
        assert "Possible overlap: " in output and "Not covered: " in output

    def test_a_title_sharing_only_a_generic_word_is_not_marked_covered_by_that_module(self):
        """The old keyword map matched the substring 'death' and called this covered."""
        output = self._run("Time Taken To Register a Death in NI, 2025")
        assert "✓ nisra/deaths" not in output
        assert "Covered: 0 " in output

    def test_without_the_flag_the_coverage_columns_are_absent(self):
        with patch(
            "bolster.utils.rss.get_nisra_statistics_feed",
            return_value=self._feed("NI Labour Market statistics: November 2026"),
        ):
            result = CliRunner().invoke(cli, ["nisra", "feed"], env={"COLUMNS": "200"})
        assert result.exit_code == 0, result.output
        assert "Coverage" not in result.output and "Covered:" not in result.output


class TestListSources:
    def test_uncategorised_commands_fall_through_to_other(self):
        """A command missing from the category map must still be listed, not dropped."""

        @click.command("zzz-throwaway")
        def throwaway():
            """Throwaway summary."""

        cli.add_command(throwaway)
        try:
            result = CliRunner().invoke(cli, ["list-sources"])
        finally:
            del cli.commands["zzz-throwaway"]

        assert result.exit_code == 0
        assert "OTHER" in result.output
        assert "zzz-throwaway" in result.output
        assert "Throwaway summary." in result.output


class TestEveryCommandIsCategorised:
    def test_no_real_command_falls_through_to_other(self):
        """list-sources groups commands by _SOURCE_CATEGORIES; a new command must be added there."""
        result = CliRunner().invoke(cli, ["list-sources"])

        assert result.exit_code == 0
        uncategorised = (
            result.output.split("\nOTHER\n", 1)[1].split("\n\n", 1)[0] if "\nOTHER\n" in result.output else ""
        )
        assert not uncategorised, f"Add these commands to _SOURCE_CATEGORIES in cli.py:\n{uncategorised}"


class TestNisraCommandsMatchTheirModules:
    """CLI commands call functions and offer options that their modules actually provide."""

    def test_drug_related_deaths_offers_the_module_dimensions(self):
        import pandas as pd

        frames = {"hsct": pd.DataFrame({"year": [2023], "deaths": [1]}), "lgd": pd.DataFrame({"year": [2023]})}
        with patch("bolster.cli.nisra_drug_related_deaths.get_latest_drug_related_deaths", return_value=frames) as get:
            result = CliRunner().invoke(cli, ["nisra", "drug-related-deaths", "--dimension", "all"])

        assert result.exit_code == 0, result.output
        get.assert_called_once()
        assert "year,deaths" in result.output

    def test_drug_related_deaths_rejects_the_old_dimensions(self):
        result = CliRunner().invoke(cli, ["nisra", "drug-related-deaths", "--dimension", "summary"])
        assert result.exit_code != 0

    def test_population_projections_has_no_lgd_option(self):
        result = CliRunner().invoke(cli, ["nisra", "population-projections", "--lgd"])
        assert result.exit_code != 0
        assert "No such option" in result.output


class TestNisraPopulationCommand:
    """The population command offers only the area groupings the published file contains."""

    def test_help_lists_only_the_groupings_in_the_file(self):
        result = CliRunner().invoke(cli, ["nisra", "population", "--help"])

        assert result.exit_code == 0
        assert "Local Government Districts" in result.output
        assert "Parliamentary Constituenc" not in result.output
        assert "Health and Social Care Trusts" not in result.output

    def test_rejects_areas_the_file_does_not_hold(self):
        for area in ("Health and Social Care Trusts", "Parliamentary Constituencies (2024)"):
            result = CliRunner().invoke(cli, ["nisra", "population", "--area", area])

            assert result.exit_code == 2, result.output
            # click lists the choices lower-cased when the option is case-insensitive
            assert "northern ireland" in result.output.lower()
            assert "local government districts" in result.output.lower()

    def test_passes_the_district_grouping_through(self):
        import pandas as pd

        frame = pd.DataFrame({"year": [2025], "population": [100], "area_name": ["Belfast"]})
        with patch("bolster.cli.nisra_population.get_latest_population", return_value=frame) as get:
            result = CliRunner().invoke(cli, ["nisra", "population", "--area", "Local Government Districts"])

        assert result.exit_code == 0, result.output
        assert get.call_args.kwargs["area"] == "Local Government Districts"


class TestAllowFallbackFlag:
    """Commands backed by a pinned fallback release expose ``--allow-fallback``, off by default."""

    # (command, function to patch, frame the fake returns)
    CASES = [
        (
            ["psni", "stop-search", "--format", "csv"],
            "bolster.data_sources.psni.stop_and_search.get_latest_stop_and_search",
            {"financial_year": ["2024/25"], "legislation": ["PACE"]},
        ),
        (
            ["nisra", "housing-stock"],
            "bolster.cli.nisra_housing_stock.get_latest_housing_stock",
            {"year": [2026], "total": [1]},
        ),
        (["nisra", "homelessness"], "bolster.cli.nisra_homelessness.get_latest_data", {"year": ["2025/26"]}),
        (["nisra", "housing-bulletin"], "bolster.cli.nisra_housing_bulletin.get_latest_data", {"lgd": ["Belfast"]}),
        (["nisra", "work-quality"], "bolster.cli.nisra_work_quality.get_latest_work_quality", {"year": [2025]}),
    ]

    @pytest.mark.parametrize(("command", "target", "frame"), CASES)
    def test_help_documents_the_flag(self, command, target, frame):
        result = CliRunner().invoke(cli, [*command[:2], "--help"])

        assert result.exit_code == 0
        assert "--allow-fallback" in result.output

    @pytest.mark.parametrize(("command", "target", "frame"), CASES)
    @pytest.mark.parametrize("flag", [[], ["--allow-fallback"]])
    def test_flag_reaches_the_data_function(self, command, target, frame, flag):
        import pandas as pd

        with patch(target, return_value=pd.DataFrame(frame)) as get:
            result = CliRunner().invoke(cli, [*command, *flag])

        assert result.exit_code == 0, result.output
        assert get.call_args.kwargs["allow_fallback"] is bool(flag)
