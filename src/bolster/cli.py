"""Console script for bolster."""

import os
import sys
import time
from datetime import UTC, date
from pathlib import Path
from typing import Any

import click
import pandas as pd
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.text import Text

from . import __version__
from .data_sources import cso_property_market as cso_property_market_module
from .data_sources import daera_agricultural_census as agri_census
from .data_sources import daera_air_quality as aq
from .data_sources import daera_greenhouse_gas as ghg
from .data_sources import dva, education_suspensions, gender_pay_gap
from .data_sources import eurostat_housing as eurostat_housing_module
from .data_sources import invest_ni as invest_ni_module
from .data_sources.boe_base_rate import get_latest_data as get_boe_base_rate
from .data_sources.boe_base_rate import get_rate_changes as get_boe_rate_changes
from .data_sources.boe_mortgage_market import get_mortgage_approvals as get_boe_mortgage_approvals
from .data_sources.boe_mortgage_market import get_quoted_mortgage_rates as get_boe_quoted_mortgage_rates
from .data_sources.cineworld import get_cinema_listings
from .data_sources.companies_house import get_companies_house_records_that_might_be_in_farset, query_basic_company_data
from .data_sources.daera_waste import get_latest_waste_statistics, validate_waste_data
from .data_sources.dfc import child_maintenance as dfc_child_maintenance
from .data_sources.dfe import higher_education_enrolments as dfe_higher_education_enrolments
from .data_sources.dfe import higher_education_qualifications as dfe_higher_education_qualifications
from .data_sources.dfe import higher_level_apprenticeships as dfe_higher_level_apprenticeships
from .data_sources.dfi import ev_attitudes as dfi_ev_attitudes
from .data_sources.dfi import mais3_road_casualties as dfi_mais3
from .data_sources.dfi import planning_statistics as dfi_planning_statistics
from .data_sources.dfi import school_travel as dfi_school_travel
from .data_sources.ecb_interest_rates import get_latest_data as get_ecb_interest_rates
from .data_sources.ecb_interest_rates import get_rate_changes as get_ecb_rate_changes
from .data_sources.ecb_mortgage_rates import AREAS as ECB_MORTGAGE_AREAS
from .data_sources.ecb_mortgage_rates import get_house_purchase_rates as get_ecb_house_purchase_rates
from .data_sources.ecb_mortgage_rates import get_house_purchase_volumes as get_ecb_house_purchase_volumes
from .data_sources.electricity_renewables import get_latest_data as get_electricity_data
from .data_sources.eoni import get_results as get_ni_election_results
from .data_sources.health_ni import cancer_waiting_times as nisra_cancer
from .data_sources.health_ni import dental_services as nisra_dental
from .data_sources.health_ni import diagnostic_waiting_times as nisra_diagnostic
from .data_sources.health_ni import disease_prevalence as nisra_disease_prevalence
from .data_sources.health_ni import emergency_care_waiting_times as nisra_emergency
from .data_sources.health_ni import gms as nisra_gms
from .data_sources.health_ni import hsc_recruitment as nisra_hsc_recruitment
from .data_sources.health_ni import hsc_workforce as nisra_hsc_workforce
from .data_sources.health_ni import ophthalmic_services as nisra_ophthalmic
from .data_sources.hmrc_property_transactions import SHEETS as HMRC_PROPERTY_TYPES
from .data_sources.hmrc_property_transactions import get_property_transactions as get_hmrc_property_transactions
from .data_sources.justice import first_time_entrants as justice_first_time_entrants
from .data_sources.justice import legal_aid as justice_legal_aid
from .data_sources.justice import mortgages as justice_mortgages
from .data_sources.justice import nicts_quarterly as justice_nicts_quarterly
from .data_sources.justice import pbni_caseload as justice_pbni
from .data_sources.justice import pps_statistical_bulletin as justice_pps_statistical_bulletin
from .data_sources.justice import pps_thematic_bulletins as justice_pps_thematic_bulletins
from .data_sources.justice import prosecutions_convictions as justice_prosecutions
from .data_sources.justice import reoffending as justice_reoffending
from .data_sources.justice import safe_community_survey as justice_safe_community_survey
from .data_sources.justice import yja_workload as justice_yja_workload
from .data_sources.metoffice import get_uk_precipitation
from .data_sources.ni_house_price_index import build as get_ni_house_prices
from .data_sources.ni_water import get_postcode_to_water_supply_zone, get_water_quality_by_zone
from .data_sources.niassembly import members as niassembly_members
from .data_sources.niassembly import questions as niassembly_questions
from .data_sources.niassembly import votes as niassembly_votes
from .data_sources.nisra import annual_business_inquiry as nisra_annual_business_inquiry
from .data_sources.nisra import armed_forces_veterans as nisra_armed_forces_veterans
from .data_sources.nisra import ashe as nisra_ashe
from .data_sources.nisra import baby_names as nisra_baby_names
from .data_sources.nisra import births as nisra_births
from .data_sources.nisra import business_register as nisra_business_register
from .data_sources.nisra import census_health as nisra_census_health
from .data_sources.nisra import census_tenure as nisra_census_tenure
from .data_sources.nisra import composite_index as nisra_composite
from .data_sources.nisra import construction_output as nisra_construction
from .data_sources.nisra import deaths as nisra_deaths
from .data_sources.nisra import deprivation as nisra_deprivation
from .data_sources.nisra import drug_related_deaths as nisra_drug_related_deaths
from .data_sources.nisra import gender_based_violence as nisra_gbv
from .data_sources.nisra import highest_qualification as nisra_highest_qualification
from .data_sources.nisra import homelessness as nisra_homelessness
from .data_sources.nisra import household_income as nisra_household_income
from .data_sources.nisra import housing_bulletin as nisra_housing_bulletin
from .data_sources.nisra import housing_indicators as nisra_housing_indicators
from .data_sources.nisra import housing_statistics as nisra_housing_statistics
from .data_sources.nisra import housing_stock as nisra_housing_stock
from .data_sources.nisra import index_of_production as nisra_iop
from .data_sources.nisra import index_of_services as nisra_ios
from .data_sources.nisra import labour_market as nisra_labour_market
from .data_sources.nisra import life_expectancy as nisra_life_expectancy
from .data_sources.nisra import marriages as nisra_marriages
from .data_sources.nisra import material_footprint as nisra_material_footprint
from .data_sources.nisra import migration as nisra_migration
from .data_sources.nisra import mortgage_cases as nisra_mortgage_cases
from .data_sources.nisra import neet as nisra_neet
from .data_sources.nisra import new_dwellings as nisra_new_dwellings
from .data_sources.nisra import planning_statistics as nisra_planning
from .data_sources.nisra import population as nisra_population
from .data_sources.nisra import population_projections as nisra_projections
from .data_sources.nisra import property_sales as nisra_property_sales
from .data_sources.nisra import property_vacancy as nisra_property_vacancy
from .data_sources.nisra import public_confidence as nisra_public_confidence
from .data_sources.nisra import pxstat as nisra_pxstat
from .data_sources.nisra import racial_equality_indicators as nisra_racial_equality
from .data_sources.nisra import registrar_general as nisra_registrar_general
from .data_sources.nisra import respect_index as nisra_respect_index
from .data_sources.nisra import school_enrolments as nisra_school_enrolments
from .data_sources.nisra import school_leavers as nisra_school_leavers
from .data_sources.nisra import school_level_enrolments as nisra_school_level_enrolments
from .data_sources.nisra import suicide_statistics as nisra_suicide_statistics
from .data_sources.nisra import teacher_workforce as nisra_teacher_workforce
from .data_sources.nisra import wellbeing as nisra_wellbeing
from .data_sources.nisra import work_quality as nisra_work_quality
from .data_sources.nisra import workless_households as nisra_workless_households
from .data_sources.nisra.tourism import occupancy as nisra_occupancy
from .data_sources.nisra.tourism import visitor_statistics as nisra_visitors
from .data_sources.ons_cpi import SERIES as ONS_CPI_SERIES
from .data_sources.ons_cpi import get_latest_data as get_ons_cpi_latest
from .data_sources.ons_cpi import get_series as get_ons_cpi_series
from .data_sources.ons_private_rents import BREAKDOWNS as ONS_RENT_BREAKDOWNS
from .data_sources.ons_private_rents import get_historical_rents as get_ons_historical_rents
from .data_sources.ons_private_rents import get_long_run_rents as get_ons_long_run_rents
from .data_sources.ons_private_rents import get_private_rents as get_ons_private_rents
from .data_sources.translink.departures import get_departures_by_name, get_departures_with_vehicles, get_direct_journeys
from .data_sources.translink.lateness import default_db_path as translink_default_db_path
from .data_sources.translink.lateness import lateness_by_journey, lateness_by_line, lateness_by_stop
from .data_sources.translink.lateness import poll_once as translink_poll_once
from .data_sources.translink.lateness import read_snapshots as read_translink_snapshots
from .data_sources.translink.stops import find_stop_fuzzy
from .data_sources.translink.vehicles import get_live_vehicles
from .data_sources.uk_house_price_index import get_house_price_index as get_uk_house_price_index
from .data_sources.uk_house_price_index import get_ni_district_prices as get_uk_hpi_ni_districts
from .data_sources.wikipedia import get_ni_executive_basic_table
from .utils.rss import filter_entries, get_nisra_statistics_feed, parse_rss_feed

allow_fallback_option = click.option(
    "--allow-fallback",
    is_flag=True,
    default=False,
    help=(
        "If the latest release cannot be found, serve the module's pinned earlier release instead of failing. "
        "The output then has fallback_used, requested_period and served_period columns."
    ),
)


@click.group()
@click.version_option(version=__version__, prog_name="bolster")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def cli(verbose, args=None):
    """Bolster - A comprehensive Python utility library for Northern Ireland and UK data sources.

    DATA SOURCES
    ============

    Weather & Environment:
        * get-precipitation    UK precipitation maps from Met Office
        * water-quality        NI water quality by postcode/zone

    Government & Politics:
        * ni-executive         NI Executive historical data
        * ni-elections         NI Assembly election results (2016-2022)
        * nisra                NISRA statistics (deaths, births, population, economic indicators)
        * psni                 PSNI statistics (road traffic collisions)
        * daera                DAERA statistics (municipal waste, greenhouse gas inventory)
        * dfe                  DfE statistics (electricity and renewables)

    Business & Property:
        * companies-house      UK Companies House data queries
        * ni-house-prices      NI house price index data

    Transport:
        * dva                  DVA monthly test statistics (vehicle, driver, theory)

    Employment & Pay:
        * gender-pay-gap       UK Gender Pay Gap reporting data (2017–present)

    Entertainment & Lifestyle:
        * cinema-listings      Cineworld movie showtimes

    Utilities:
        * rss                  RSS/Atom feed reader with NISRA integration
        * list-sources         Show all available data sources
        * --version            Show version information
        * --help               Show this help message

    QUICK EXAMPLES
    ==============

        bolster water-quality BT1 5GS         # Water quality for postcode
        bolster nisra deaths --latest         # Latest NISRA deaths statistics
        bolster dva --latest --summary        # DVA test statistics summary
        bolster rss nisra-statistics          # Browse NISRA publications
        bolster ni-executive                  # NI Executive history
        bolster companies-house farset        # Companies at Farset Labs
        bolster list-sources                  # Show all data sources
        bolster --version                     # Show version information

    Note:
        Use 'bolster <command> --help' for detailed command options
    """
    if verbose:
        click.echo("Verbose mode enabled")
    pass


@cli.command()
@click.option(
    "--bounding-box",
    default=None,
    help="Geographic bounding box as 'min_lon,min_lat,max_lon,max_lat' (e.g., '-10.0,49.0,2.0,61.0' for UK)",
)
@click.option(
    "--order-name",
    default=os.getenv("MAP_IMAGES_ORDER_NAME"),
    help="Met Office API order name for precipitation data (or set MAP_IMAGES_ORDER_NAME env var)",
)
@click.option(
    "--output",
    default="precipitation.png",
    help="Output filename for the precipitation map image (default: precipitation.png)",
)
def get_precipitation(bounding_box, order_name, output):
    """Download UK precipitation data from the Met Office and save as an image.

    This command retrieves precipitation map data from the UK Met Office API and saves
    it as a PNG image. Requires a Met Office API key and valid order name.

    Environment Variables:
        MET_OFFICE_API_KEY: Your Met Office API key (required)
        MAP_IMAGES_ORDER_NAME: Default order name for precipitation data (optional)

    Examples:
        # Download precipitation map for entire UK
        bolster get-precipitation --order-name "your-order-name"

        # Download for specific region (Northern Ireland)
        bolster get-precipitation --bounding-box "-8.5,54.0,-5.0,55.5" --order-name "your-order-name"

        # Save to custom filename
        bolster get-precipitation --output "ni_rain.png" --order-name "your-order-name"
    """
    # Check for required Met Office API key
    if os.getenv("MET_OFFICE_API_KEY") is None:
        click.echo("❌ Error: MET_OFFICE_API_KEY environment variable is required")
        click.echo("💡 Get your API key from: https://www.metoffice.gov.uk/services/data/datapoint")
        click.echo("   Then set it with: export MET_OFFICE_API_KEY=your_key_here")
        return

    # Validate bounding box format if provided
    if bounding_box is not None:
        try:
            coords = bounding_box.split(",")
            if len(coords) != 4:
                raise ValueError("Must have exactly 4 coordinates")
            min_lon, min_lat, max_lon, max_lat = map(float, coords)
            bounding_box = (min_lon, min_lat, max_lon, max_lat)
            click.echo(f"📍 Using bounding box: {bounding_box}")
        except ValueError as e:
            click.echo(f"❌ Error: Invalid bounding box format: {e}")
            click.echo("💡 Expected format: 'min_lon,min_lat,max_lon,max_lat'")
            click.echo("   Example: '-8.5,54.0,-5.0,55.5' for Northern Ireland")
            return

    # Check for order name
    if order_name is None:
        order_name = os.getenv("MAP_IMAGES_ORDER_NAME")
        if order_name is None:
            click.echo("❌ Error: Order name required but not provided")
            click.echo("💡 Provide it with --order-name or set MAP_IMAGES_ORDER_NAME environment variable")
            click.echo("   Contact Met Office for your specific order name")
            return

    # TODO: API integration testing - requires valid Met Office credentials
    img = get_uk_precipitation(  # pragma: no cover
        order_name=order_name,
        bounding_box=bounding_box,  # ty: ignore[invalid-argument-type]  # lon/lat floats; parameter is a pixel box
    )
    img.save(output)  # pragma: no cover
    click.echo(f"Precipitation image saved as '{output}'")


@cli.command()
@click.argument("postcode", required=False)
@click.option("--zone-code", help="Water supply zone code (alternative to postcode lookup)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv", "table"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
def water_quality(postcode, zone_code, output_format):
    """Get water quality information for a Northern Ireland postcode or zone.

    Provides water quality data including hardness classification, chemical parameters,
    and compliance information from Northern Ireland Water.

    Examples:
        bolster water-quality BT1 5GS     # Lookup by postcode
        bolster water-quality --zone-code ZS0107  # Lookup by zone code
        bolster water-quality BT7 --format json  # JSON output
    """
    # Prompt for postcode if neither postcode nor zone code provided
    if not postcode and not zone_code:
        postcode = click.prompt("📍 Enter a Northern Ireland postcode")

    try:
        if postcode and not zone_code:
            # Validate and normalize postcode format
            postcode = postcode.upper().strip()
            if not postcode:
                click.echo("❌ Error: Empty postcode provided")
                return

            # Look up zone code from postcode
            click.echo("🔍 Looking up water supply zone...")
            zone_mapping = get_postcode_to_water_supply_zone()
            zone_code = zone_mapping.get(postcode, "UNKNOWN")

            if zone_code == "UNKNOWN":
                click.echo(f"❌ Error: Could not find water supply zone for postcode: {postcode}")
                click.echo("💡 Please check the postcode format (e.g., 'BT1 5GS') or try a different postcode")
                click.echo("   Only Northern Ireland postcodes are supported")
                return

            click.echo(f"✅ Postcode {postcode} maps to water supply zone: {zone_code}")

        # Get water quality data
        click.echo("💧 Retrieving water quality data...")
        quality_data = get_water_quality_by_zone(zone_code, strict=False)

        if quality_data.empty:
            click.echo(f"❌ Error: No water quality data available for zone: {zone_code}")
            click.echo("💡 This may be a temporary issue. Please try again later or contact NI Water")
            return

        click.echo("✅ Water quality data retrieved successfully")

        # Output in requested format
        if output_format == "json":
            click.echo(quality_data.to_json(indent=2))
        elif output_format == "csv":
            click.echo(quality_data.to_csv())
        else:  # table format
            click.echo(f"\n💧 Water Quality Data for Zone: {zone_code}")
            click.echo("=" * 50)
            for param, value in quality_data.items():
                click.echo(f"  {param}: {value}")
            click.echo("\n💡 Use --format json or csv for machine-readable output")

    except ConnectionError:
        click.echo("❌ Error: Could not connect to NI Water services")
        click.echo("💡 Please check your internet connection and try again")
    except TimeoutError:
        click.echo("❌ Error: Request timed out")
        click.echo("💡 NI Water services may be temporarily unavailable. Please try again later")
    except Exception as e:
        click.echo(f"❌ Error retrieving water quality data: {e}")
        click.echo("💡 If this error persists, please report it as a bug")


@cli.command()
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv", "table"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
def ni_executive(output_format, save):
    """Get Northern Ireland Executive composition and dissolution data.

    Retrieves historical data about NI Executive periods including establishment
    dates, dissolution dates, duration, and interregnum periods.

    Examples:
        bolster ni-executive                    # Display as table
        bolster ni-executive --format json     # JSON output
        bolster ni-executive --save executive.csv  # Save to CSV file
    """
    try:
        executive_data = get_ni_executive_basic_table()

        if save:
            if save.endswith(".json"):
                executive_data.to_json(save, indent=2, date_format="iso")
            elif save.endswith(".csv"):
                executive_data.to_csv(save)
            else:
                # Default to CSV if no extension specified
                executive_data.to_csv(save)
            click.echo(f"Executive data saved to: {save}")
            return

        # Output in requested format
        if output_format == "json":
            click.echo(executive_data.to_json(indent=2, date_format="iso"))
        elif output_format == "csv":
            click.echo(executive_data.to_csv())
        else:  # table format
            click.echo("\nNorthern Ireland Executive History")
            click.echo("=" * 60)
            click.echo(executive_data.to_string())

    except Exception as e:
        click.echo(f"Error retrieving NI Executive data: {e}")


@cli.command()
@click.option("--site-code", type=int, default=117, help="Cineworld site code (default: 117 for Belfast)")
@click.option("--date", "screening_date", help="Screening date in YYYY-MM-DD format (default: today)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "table"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
def cinema_listings(site_code, screening_date, output_format):
    """Get current movie listings from Cineworld cinema.

    Retrieves movie showtimes and information for a specific Cineworld location.
    Default location is Belfast (site code 117).

    Examples:
        bolster cinema-listings                     # Belfast, today
        bolster cinema-listings --site-code 105    # Different location
        bolster cinema-listings --date 2024-03-20  # Specific date
    """
    try:
        # Validate and parse screening date
        if screening_date:
            try:
                screening_date = pd.to_datetime(screening_date).date()
                click.echo(f"🎬 Getting listings for {screening_date}")
            except ValueError:
                click.echo("❌ Error: Invalid date format")
                click.echo("💡 Please use YYYY-MM-DD format (e.g., '2024-03-20')")
                return
        else:
            screening_date = date.today()
            click.echo(f"🎬 Getting today's listings ({screening_date})")

        # Validate site code
        if not isinstance(site_code, int) or site_code <= 0:
            click.echo("❌ Error: Invalid site code")
            click.echo("💡 Site code must be a positive integer (default: 117 for Belfast)")
            return

        click.echo(f"🎭 Connecting to Cineworld site {site_code}...")
        listings = get_cinema_listings(site_code=site_code, screening_date=screening_date)

        if not listings:
            click.echo(f"❌ No movie listings found for site {site_code} on {screening_date}")
            click.echo("💡 Possible causes:")
            click.echo("   - Invalid site code (try default 117 for Belfast)")
            click.echo("   - No screenings scheduled for this date")
            click.echo("   - Cineworld API temporarily unavailable")
            return

        click.echo(f"✅ Found {len(listings)} movie listings")

        # Output in requested format
        if output_format == "json":
            import json

            click.echo(json.dumps(listings, indent=2, default=str))
        else:  # table format
            click.echo(f"\n🎬 Cineworld Listings - Site {site_code} - {screening_date}")
            click.echo("=" * 60)
            for i, movie in enumerate(listings, 1):
                click.echo(f"[{i}] {movie.get('title', 'Unknown Title')}")
                if "showtimes" in movie and movie["showtimes"]:
                    showtimes = ", ".join(movie["showtimes"])
                    click.echo(f"    🕐 Showtimes: {showtimes}")
                else:
                    click.echo("    🕐 No showtimes available")

                if "genre" in movie:
                    click.echo(f"    🎭 Genre: {movie['genre']}")

                click.echo("-" * 40)

            click.echo("\n💡 Use --format json for machine-readable output")

    except ConnectionError:
        click.echo("❌ Error: Could not connect to Cineworld services")
        click.echo("💡 Please check your internet connection and try again")
    except TimeoutError:
        click.echo("❌ Error: Request timed out")
        click.echo("💡 Cineworld services may be temporarily unavailable. Please try again later")
    except Exception as e:
        click.echo(f"❌ Error retrieving cinema listings: {e}")
        click.echo("💡 If this error persists, please report it as a bug")


@cli.command()
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
def ni_house_prices(output_format, save):
    """Get Northern Ireland house price index data.

    Downloads and processes the latest NI house price statistics from official sources,
    including price trends by property type, region, and time period.

    Examples:
        bolster ni-house-prices                     # Display as CSV
        bolster ni-house-prices --format json      # JSON output
        bolster ni-house-prices --save prices.csv  # Save to file
    """
    try:
        click.echo("Downloading NI house price data... (this may take a moment)")
        house_data = get_ni_house_prices()

        if not house_data:
            click.echo("No house price data available")
            return

        if save:
            if output_format == "json" or save.endswith(".json"):
                import json

                with open(save, "w") as f:
                    json.dump({k: v.to_dict() for k, v in house_data.items()}, f, indent=2, default=str)
            else:
                # Save all tables as separate CSV files
                for table_name, df in house_data.items():
                    filename = f"{save.rsplit('.', 1)[0]}_{table_name}.csv"
                    df.to_csv(filename)
                    click.echo(f"Saved {table_name} to: {filename}")
            return

        # Output summary information
        click.echo(f"\nNI House Price Data - {len(house_data)} tables available:")
        click.echo("=" * 60)
        for table_name, df in house_data.items():
            click.echo(f"{table_name}: {len(df)} rows, {len(df.columns)} columns")
            if not df.empty:
                click.echo(f"  Sample data: {list(df.columns[:3])}")

        click.echo("\nUse --save option to export full data to files")

    except Exception as e:
        click.echo(f"Error retrieving house price data: {e}")


@cli.command(name="dva")
@click.option("--latest", is_flag=True, default=True, help="Get the most recent DVA data available")
@click.option(
    "--test-type",
    type=click.Choice(["vehicle", "driver", "theory", "all"], case_sensitive=False),
    default="all",
    help="Type of test statistics to retrieve (default: all)",
)
@click.option("--year", type=int, help="Filter data by year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary dashboard only")
def dva_cmd(latest, test_type, year, output_format, force_refresh, save, summary):
    """DVA (Driver & Vehicle Agency) Monthly Test Statistics.

    Retrieves monthly test statistics from the NI Driver & Vehicle Agency including:

    - Vehicle tests (MOT-style tests)
    - Driver tests (practical driving tests)
    - Theory tests

    Data available from April 2014 to present.

    Examples:
        bolster dva --latest                          # All test types
        bolster dva --latest --test-type vehicle      # Just vehicle tests
        bolster dva --latest --year 2024              # Filter by year
        bolster dva --latest --summary                # Quick summary dashboard
        bolster dva --latest --format json --save tests.json

    Source:
        https://www.infrastructure-ni.gov.uk/publications/type/statistics
    """
    console = Console()

    try:
        if summary:
            # Show summary dashboard
            console.print("\n[bold]DVA Test Statistics Summary[/bold]")
            console.print("━" * 50)

            all_data = dva.get_latest_all_tests(force_refresh=force_refresh)

            # Get latest month info
            vehicle_df = all_data["vehicle"]
            driver_df = all_data["driver"]
            theory_df = all_data["theory"]

            latest_row = vehicle_df.iloc[-1]
            latest_month = f"{latest_row['month']} {latest_row['year']}"

            console.print(f"\n[cyan]Latest Data: {latest_month}[/cyan]\n")

            # Calculate stats for each test type
            console.print(f"{'Test Type':<10} {'This Month':>12} {'MoM':>8} {'QoQ':>8} {'YoY':>8}")
            console.print("─" * 50)

            for label, df in [("Vehicle", vehicle_df), ("Driver", driver_df), ("Theory", theory_df)]:
                current = df.iloc[-1]["tests_conducted"]

                # Month-on-month change
                if len(df) >= 2:
                    prev_month = df.iloc[-2]["tests_conducted"]
                    mom_change = ((current - prev_month) / prev_month) * 100
                    mom_str = f"{mom_change:+.1f}%"
                else:
                    mom_str = "N/A"

                # Quarter-on-quarter change (3 months ago)
                if len(df) >= 4:
                    prev_quarter = df.iloc[-4]["tests_conducted"]
                    qoq_change = ((current - prev_quarter) / prev_quarter) * 100
                    qoq_str = f"{qoq_change:+.1f}%"
                else:
                    qoq_str = "N/A"

                # YoY change (same month last year)
                last_year = df[(df["year"] == latest_row["year"] - 1) & (df["month"] == latest_row["month"])]
                if not last_year.empty:
                    yoy_change = (
                        (current - last_year.iloc[0]["tests_conducted"]) / last_year.iloc[0]["tests_conducted"]
                    ) * 100
                    yoy_str = f"{yoy_change:+.1f}%"
                else:
                    yoy_str = "N/A"

                console.print(f"{label:<10} {current:>12,} {mom_str:>8} {qoq_str:>8} {yoy_str:>8}")

            # YTD total
            current_year = latest_row["year"]
            ytd_total = sum(df[df["year"] == current_year]["tests_conducted"].sum() for df in all_data.values())
            console.print(f"\n[dim]{current_year} YTD Total: {ytd_total:,} tests[/dim]")

            return

        # Regular data retrieval
        console.print(f"[cyan]Fetching DVA {test_type} test statistics...[/cyan]")

        if test_type == "all":
            data = dva.get_latest_all_tests(force_refresh=force_refresh)
            if year:
                data = {k: dva.get_tests_by_year(v, year) for k, v in data.items()}
        else:
            if test_type == "vehicle":
                data = dva.get_latest_vehicle_tests(force_refresh=force_refresh)
            elif test_type == "driver":
                data = dva.get_latest_driver_tests(force_refresh=force_refresh)
            else:  # theory
                data = dva.get_latest_theory_tests(force_refresh=force_refresh)

            if year:
                data = dva.get_tests_by_year(data, year)

        # Check for empty data
        if isinstance(data, dict):
            if all(df.empty for df in data.values()):
                console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
                return
        else:
            if data.empty:
                console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
                return

        # Display success
        if isinstance(data, dict):
            total_records = sum(len(df) for df in data.values())
            console.print(f"[green]✅ Retrieved {total_records} records[/green]")
            for name, df in data.items():
                console.print(f"   • {name}: {len(df)} months")
        else:
            console.print(f"[green]✅ Retrieved {len(data)} months of {test_type} test data[/green]")

        # Save to file
        if save:
            try:
                if isinstance(data, dict):
                    for name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", date_format="iso", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {name} to: {filename}[/green]")
                else:
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", date_format="iso", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if isinstance(data, dict):
            for name, df in data.items():
                console.print(f"\n[bold]{name.upper()} TESTS:[/bold]")
                if output_format == "json":
                    click.echo(df.to_json(orient="records", date_format="iso", indent=2))
                else:
                    click.echo(df.to_csv(index=False), nl=False)
        else:
            if output_format == "json":
                click.echo(data.to_json(orient="records", date_format="iso", indent=2))
            else:
                click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.command(name="gender-pay-gap")
@click.option(
    "--year",
    type=int,
    default=None,
    help="Reporting year (e.g. 2024). Defaults to most recent available.",
)
@click.option(
    "--all-years",
    "all_years",
    is_flag=True,
    help="Fetch and combine all available years (2017–present).",
)
@click.option(
    "--postcode-prefix",
    "postcode_prefix",
    default=None,
    help="Filter to employers whose postcode starts with this prefix (e.g. 'BT' for NI, 'EH' for Edinburgh). Returns all UK employers if omitted.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
def gender_pay_gap_cmd(year, all_years, postcode_prefix, output_format, save, summary):  # pragma: no cover
    """UK Gender Pay Gap Reporting Data.

    All UK employers with 250+ employees are required to report their gender
    pay gap annually. Data is available from 2017 to present.

    Filter by postcode prefix to focus on a specific region — e.g. 'BT' for
    Northern Ireland, 'EH' for Edinburgh, 'M' for Manchester.

    Examples:
        bolster gender-pay-gap --postcode-prefix BT           # NI employers, latest year
        bolster gender-pay-gap --year 2024                    # All UK employers, 2024
        bolster gender-pay-gap --all-years --postcode-prefix BT  # NI trend data
        bolster gender-pay-gap --postcode-prefix BT --summary    # NI summary stats
        bolster gender-pay-gap --year 2024 --format json --save gpg_2024.json

    Source:
        https://gender-pay-gap.service.gov.uk/viewing/download
    """
    console = Console()

    try:
        available_years = gender_pay_gap.get_available_years()

        if all_years:
            console.print(
                f"[cyan]Fetching GPG data for all years ({min(available_years)}–{max(available_years)})...[/cyan]"
            )
            df = gender_pay_gap.get_all_years(postcode_prefix=postcode_prefix)
        else:
            target_year = year or max(available_years)
            scope = f"postcode prefix '{postcode_prefix}'" if postcode_prefix else "all UK employers"
            console.print(f"[cyan]Fetching GPG data for {target_year} ({scope})...[/cyan]")
            df = gender_pay_gap.get_data(year=target_year, postcode_prefix=postcode_prefix)

        if df.empty:
            console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
            return

        if summary:
            console.print("\n[bold]Gender Pay Gap Summary[/bold]")
            console.print("━" * 56)

            years_in_data = sorted(df["reporting_year"].unique())
            scope_label = f"Postcode prefix '{postcode_prefix}'" if postcode_prefix else "All UK employers"
            console.print(f"[cyan]Scope: {scope_label}[/cyan]")
            console.print(f"[cyan]Years: {', '.join(str(y) for y in years_in_data)}[/cyan]\n")

            # Per-year summary
            console.print(f"{'Year':>6} {'Employers':>10} {'Mean gap %':>11} {'Median gap %':>13}")
            console.print("─" * 46)
            for yr in years_in_data:
                yr_df = df[df["reporting_year"] == yr]
                mean_gap = yr_df["diff_mean_hourly_percent"].median()
                med_gap = yr_df["diff_median_hourly_percent"].median()
                console.print(f"{yr:>6} {len(yr_df):>10,} {mean_gap:>11.1f} {med_gap:>13.1f}")

            # Size breakdown for latest year
            latest_yr = max(years_in_data)
            latest = df[df["reporting_year"] == latest_yr]
            console.print(f"\n[bold]Employer sizes ({latest_yr}):[/bold]")
            size_counts = latest["employer_size"].value_counts()
            for size, count in size_counts.items():
                console.print(f"  {size:<22} {count:>5,}")

            return

        console.print(f"[green]✅ Retrieved {len(df):,} employer records[/green]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
            return

        if output_format == "json":
            click.echo(df.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(df.to_csv(index=False), nl=False)

    except gender_pay_gap.GenderPayGapDataNotFoundError as e:
        console.print(f"[bold red]❌ Year not available:[/bold red] {e}")
        available = gender_pay_gap.get_available_years()
        console.print(f"[yellow]Available years: {min(available)}–{max(available)}[/yellow]")
        raise click.Abort() from e
    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try --year with a specific year (e.g. --year 2023)")
        raise click.Abort() from e


@cli.command()
@click.argument("query", required=False)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv", "table"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
def companies_house(query, output_format, save):
    """Query UK Companies House data for company information.

    Search for companies by name or get information about companies that might be
    associated with Farset Labs (Belfast hackerspace).

    Examples:
        bolster companies-house "farset"            # Search for companies with 'farset'
        bolster companies-house farset              # Search without quotes
        bolster companies-house --format json      # JSON output
        bolster companies-house --save companies.csv  # Save results
    """
    try:
        if not query:
            # If no query provided, get Farset Labs related companies
            click.echo("🏢 No query provided, retrieving Farset Labs related companies...")
            companies_data = pd.DataFrame(list(get_companies_house_records_that_might_be_in_farset()))
            query_description = "Farset Labs related companies"
        else:
            # Validate and clean query
            query = query.strip()
            if len(query) < 2:
                click.echo("❌ Error: Query too short")
                click.echo("💡 Please provide at least 2 characters for company search")
                return

            # Query for specific company — build a name-match filter callable
            click.echo(f"🔍 Searching Companies House for: '{query}'...")
            q_lower = query.lower()
            companies_data = pd.DataFrame(
                list(query_basic_company_data(lambda r: q_lower in str(r.get("company_name", "")).lower()))
            )
            query_description = f"Companies matching '{query}'"

        if companies_data is None or companies_data.empty:
            search_term = query or "Farset Labs"
            click.echo(f"❌ No companies found for query: {search_term}")
            click.echo("💡 Suggestions:")
            click.echo("   - Try different search terms")
            click.echo("   - Check spelling and try partial company names")
            click.echo("   - Use 'bolster companies-house' without arguments for Farset Labs companies")
            return

        click.echo(f"✅ Found {len(companies_data)} companies")

        if save:
            if output_format == "json" or save.endswith(".json"):
                companies_data.to_json(save, indent=2, date_format="iso")
            elif output_format == "csv" or save.endswith(".csv"):
                companies_data.to_csv(save, index=False)
            else:
                # Default to CSV if no extension specified
                companies_data.to_csv(save, index=False)
            click.echo(f"Companies data saved to: {save}")
            return

        # Output in requested format
        if output_format == "json":
            click.echo(companies_data.to_json(indent=2, date_format="iso"))
        elif output_format == "csv":
            click.echo(companies_data.to_csv(index=False))
        else:  # table format
            click.echo(f"\n{query_description}")
            click.echo("=" * 60)
            if len(companies_data) > 10:
                click.echo(f"Showing first 10 of {len(companies_data)} companies:")
                click.echo(companies_data.head(10).to_string(index=False))
                click.echo(f"\nUse --save option to export all {len(companies_data)} results")
            else:
                click.echo(companies_data.to_string(index=False))

    except ConnectionError:
        click.echo("❌ Error: Could not connect to Companies House API")
        click.echo("💡 Please check your internet connection and try again")
    except TimeoutError:
        click.echo("❌ Error: Request timed out")
        click.echo("💡 Companies House API may be temporarily unavailable. Please try again later")
    except Exception as e:
        error_msg = str(e).lower()
        if "api key" in error_msg or "authentication" in error_msg:
            click.echo("❌ Error: Companies House API authentication failed")
            click.echo("💡 Please check your API credentials or try again later")
        elif "rate limit" in error_msg:
            click.echo("❌ Error: API rate limit exceeded")
            click.echo("💡 Please wait a few minutes before making another request")
        else:
            click.echo(f"❌ Error querying Companies House data: {e}")
            click.echo("💡 If this error persists, please report it as a bug")


@cli.command()
@click.option(
    "--election-year",
    type=click.Choice(["2022", "all"], case_sensitive=False),
    default="all",
    help="Filter by election year (default: all). Note: only 2022 data is currently available.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["json", "csv", "table"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
def ni_elections(election_year, output_format, save):
    """Get Northern Ireland Assembly election results (2016-2022).

    Retrieve detailed election results including candidates, parties, constituencies,
    and vote counts for NI Assembly elections.

    Examples:
        bolster ni-elections                        # All election results
        bolster ni-elections --election-year 2022  # 2022 results only
        bolster ni-elections --format json         # JSON output
        bolster ni-elections --save elections.csv  # Save to file
    """
    try:
        click.echo("🗳️ Retrieving NI Assembly election results...")

        years_to_fetch = [2022] if election_year == "all" else [int(election_year)]
        election_data = {}
        for year in years_to_fetch:
            click.echo(f"📊 Fetching {year} results...")
            election_data[year] = get_ni_election_results(year)

        if not election_data:
            click.echo("❌ No election data available")
            click.echo("💡 This may be a temporary issue. Please try again later")
            return

        click.echo("✅ Election data retrieved successfully")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    if isinstance(election_data, dict):
                        import json

                        with open(save, "w") as f:
                            json.dump(election_data, f, indent=2, default=str)
                    elif isinstance(election_data, pd.DataFrame):
                        election_data.to_json(save, indent=2, date_format="iso")
                    else:
                        click.echo("❌ Error: Cannot convert election data to JSON format")
                        click.echo("💡 Try using CSV format instead")
                        return
                else:
                    if isinstance(election_data, pd.DataFrame):
                        election_data.to_csv(save, index=False)
                    else:
                        # If it's a dict of DataFrames, save each separately
                        if isinstance(election_data, dict):
                            for key, df in election_data.items():
                                if isinstance(df, pd.DataFrame):
                                    filename = f"{save.rsplit('.', 1)[0]}_{key}.csv"
                                    df.to_csv(filename, index=False)
                                    click.echo(f"💾 Saved {key} to: {filename}")
                            return
                click.echo(f"💾 Election data saved to: {save}")
                return
            except PermissionError:
                click.echo(f"❌ Error: Permission denied writing to {save}")
                click.echo("💡 Check file permissions or choose a different location")
                return
            except Exception as e:
                click.echo(f"❌ Error saving file: {e}")
                click.echo("💡 Try a different filename or location")
                return

        # Output in requested format
        if output_format == "json":
            import json

            if isinstance(election_data, dict):
                click.echo(json.dumps(election_data, indent=2, default=str))
            elif isinstance(election_data, pd.DataFrame):
                click.echo(election_data.to_json(indent=2, date_format="iso"))
            else:
                click.echo("Warning: Cannot display election data in JSON format")
        elif output_format == "csv":
            if isinstance(election_data, pd.DataFrame):
                click.echo(election_data.to_csv(index=False))
            else:
                click.echo("Warning: Cannot display election data in CSV format")
        else:  # table format
            click.echo("\nNI Assembly Election Results")
            if election_year != "all":
                click.echo(f"Year: {election_year}")
            click.echo("=" * 60)

            if isinstance(election_data, pd.DataFrame):
                # If it's a DataFrame
                if len(election_data) > 20:
                    click.echo(f"Showing first 20 of {len(election_data)} records:")
                    click.echo(election_data.head(20).to_string(index=False))
                    click.echo(f"\nUse --save option to export all {len(election_data)} results")
                else:
                    click.echo(election_data.to_string(index=False))
            elif isinstance(election_data, dict):
                # If it's a dict of DataFrames or other data
                for key, value in election_data.items():
                    click.echo(f"\n{key}:")
                    click.echo("-" * 40)
                    if isinstance(value, pd.DataFrame):
                        if len(value) > 10:
                            click.echo(f"First 10 of {len(value)} records:")
                            click.echo(value.head(10).to_string(index=False))
                        else:
                            click.echo(value.to_string(index=False))
                    else:
                        click.echo(str(value))
            else:
                click.echo(str(election_data))

    except Exception as e:
        click.echo(f"Error retrieving election data: {e}")


@cli.group()
def daera():
    """DAERA (Department of Agriculture, Environment and Rural Affairs) statistics.

    Commands for accessing Northern Ireland environmental and agricultural
    statistics published by DAERA.
    """
    pass


@daera.command(name="waste")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--council", help="Filter by council area name (partial match)")
@click.option("--financial-year", help="Filter by financial year (e.g. 2024/25)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format",
)
def daera_waste_cmd(force_refresh, council, financial_year, summary, save, output_format):
    r"""DAERA NI LAC Municipal Waste statistics.

    Downloads the latest quarterly waste management time-series from DAERA,
    covering all NI council areas from 2006/07 onwards.

    Examples:
    
        bolster daera waste                               # All waste statistics
        bolster daera waste --council Belfast             # Filter by council
        bolster daera waste --financial-year 2024/25     # Latest year
        bolster daera waste --summary                     # Summary only
        bolster daera waste --save waste.csv              # Save to CSV
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading DAERA waste statistics..."):
            df = get_latest_waste_statistics(force_refresh=force_refresh)
            validate_waste_data(df)

        if council:
            df = df[df["council_area"].str.contains(council, case=False, na=False)]
            if df.empty:
                console.print(f"[yellow]No data found for council matching '{council}'[/yellow]")
                return

        if financial_year:
            df = df[df["financial_year"] == financial_year]
            if df.empty:
                console.print(f"[yellow]No data found for financial year '{financial_year}'[/yellow]")
                return

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
            return

        if summary:
            console.print(
                Panel(
                    f"[bold cyan]DAERA NI LAC Municipal Waste Statistics[/bold cyan]\n"
                    f"[green]Rows:[/green] {len(df):,}\n"
                    f"[green]Financial years:[/green] {df['financial_year'].nunique()} "
                    f"({df['financial_year'].min()} \u2013 {df['financial_year'].max()})\n"
                    f"[green]Council areas:[/green] {df['council_area'].nunique()}\n"
                    f"[green]Data status:[/green] {', '.join(sorted(df['data_status'].dropna().unique()))}",
                    title="Summary",
                    border_style="cyan",
                )
            )
            ni_latest = df[
                (df["council_area"] == "Northern Ireland") & (df["financial_year"] == df["financial_year"].max())
            ]
            if not ni_latest.empty:
                arisings = ni_latest["lac_waste_arisings_tonnes"].sum()
                recycling_rate = ni_latest["lac_dry_recycling_composting_rate_pct"].mean()
                console.print(f"\n[bold]Latest year NI totals ({df['financial_year'].max()}):[/bold]")
                console.print(f"  LAC waste arisings: {arisings:,.0f} tonnes")
                if pd.notna(recycling_rate):
                    console.print(f"  Dry recycling & composting rate: {recycling_rate:.1f}%")
            return

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            display_cols = [
                "financial_year",
                "quarter_code",
                "council_area",
                "data_status",
                "lac_waste_arisings_tonnes",
                "lac_dry_recycling_composting_rate_pct",
                "lac_landfill_rate_pct",
                "hh_waste_arisings_tonnes",
            ]
            available_cols = [c for c in display_cols if c in df.columns]
            out = df[available_cols].copy()
            if len(out) > 50:
                console.print(f"[dim]Showing first 50 of {len(out):,} rows[/dim]")
                out = out.head(50)
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@daera.command(name="greenhouse-gas")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "by-sector",
            "totals",
            "sector-changes",
            "gas-changes",
            "by-gas-and-sector",
            "revisions",
            "pfg",
            "uk-by-sector",
            "uk-by-gas-and-sector",
            "national-communication",
            "tes",
        ]
    ),
    default="by-sector",
    help="Which table to display (default: by-sector)",
)
@click.option("--inventory-year", type=int, help="Inventory edition to read (default: latest)")
@click.option("--year", type=int, help="Filter to a single reporting year")
@click.option("--sector", help="Filter by sector name (partial match)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format",
)
def daera_greenhouse_gas_cmd(force_refresh, dataset, inventory_year, year, sector, summary, save, output_format):
    """NI Greenhouse Gas Inventory statistics.

    Downloads the latest DAERA greenhouse gas inventory workbook, covering NI
    emissions from 1990 onwards by sector, by gas, and under two alternative
    sector classifications, with UK figures for comparison.

    Examples:
        bolster daera greenhouse-gas                          # Emissions by sector
        bolster daera greenhouse-gas --dataset totals         # Headline time series
        bolster daera greenhouse-gas --sector Agriculture     # Filter by sector
        bolster daera greenhouse-gas --year 2024              # Single year
        bolster daera greenhouse-gas --summary                # Summary only
        bolster daera greenhouse-gas --save ghg.csv           # Save to CSV
    """
    console = Console()

    accessors = {
        "by-sector": ghg.get_emissions_by_sector,
        "totals": ghg.get_annual_totals,
        "sector-changes": ghg.get_sector_changes,
        "gas-changes": ghg.get_gas_changes,
        "by-gas-and-sector": ghg.get_emissions_by_gas_and_sector,
        "revisions": ghg.get_inventory_revisions,
        "pfg": ghg.get_pfg_progress,
        "uk-by-sector": ghg.get_uk_emissions_by_sector,
        "uk-by-gas-and-sector": ghg.get_uk_emissions_by_gas_and_sector,
        "national-communication": ghg.get_national_communication_sectors,
        "tes": ghg.get_tes_categories,
    }

    try:
        with console.status("[bold green]Downloading DAERA greenhouse gas inventory..."):
            df = accessors[dataset](year=inventory_year, force_refresh=force_refresh)

        if sector and "sector" in df.columns:
            df = df[df["sector"].str.contains(sector, case=False, na=False)]
            if df.empty:
                console.print(f"[yellow]No data found for sector matching '{sector}'[/yellow]")
                return

        if year is not None and "year" in df.columns:
            df = df[df["year"] == year]
            if df.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
            return

        if summary:
            totals = ghg.get_annual_totals(year=inventory_year)
            latest = totals.iloc[-1]
            baseline = totals.iloc[0]
            change = (latest["emissions_ktco2e"] - baseline["emissions_ktco2e"]) / baseline["emissions_ktco2e"]
            console.print(
                Panel(
                    f"[bold cyan]NI Greenhouse Gas Inventory[/bold cyan]\n"
                    f"[green]Rows in '{dataset}':[/green] {len(df):,}\n"
                    f"[green]Reporting years:[/green] {int(baseline['year'])} – {int(latest['year'])}\n"
                    f"[green]{int(latest['year'])} total:[/green] "
                    f"{latest['emissions_ktco2e'] / 1000:,.2f} MtCO2e\n"
                    f"[green]Change since {int(baseline['year'])}:[/green] {change:+.1%}",
                    title="Summary",
                    border_style="cyan",
                )
            )
            return

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            out = df
            if len(out) > 50:
                console.print(f"[dim]Showing first 50 of {len(out):,} rows[/dim]")
                out = out.head(50)
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@daera.command(name="agricultural-census")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option(
    "--geography",
    type=click.Choice(sorted(agri_census.GEOGRAPHIES)),
    default="lgd",
    help="PxStat geography (default: lgd)",
)
@click.option("--statistic", multiple=True, help="Statistic code, repeatable (e.g. F, C, S); default all")
@click.option("--year", type=int, help="Census year (1 June); default all years")
@click.option(
    "--detailed",
    type=click.Choice(sorted(agri_census.DETAILED_TABLES)),
    help="Show a DAERA workbook detail table (NI level) instead of the PxStat series",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format",
)
def daera_agricultural_census_cmd(force_refresh, geography, statistic, year, detailed, save, output_format):
    """June Agricultural and Horticultural Census (farms, land, livestock, labour).

    Reads the NISRA PxStat "Farm Census" matrices (FCLGD, FCWARD, FCDEA, FCAA) or, with
    --detailed, an NI-level detail table from the DAERA data-tables workbook.

    Examples:
        bolster daera agricultural-census --year 2026 --statistic F --statistic C
        bolster daera agricultural-census --geography ward --year 2026
        bolster daera agricultural-census --detailed crops --year 2026
    """
    console = Console()
    try:
        if detailed:
            df = agri_census.get_detailed_table(detailed, year=year, force_refresh=force_refresh)
        else:
            df = agri_census.get_census(
                geography, statistic=list(statistic) or None, year=year, force_refresh=force_refresh
            )

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
        elif output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            if len(df) > 50:
                console.print(f"[dim]Showing first 50 of {len(df):,} rows[/dim]")
            click.echo(df.head(50).to_string(index=False))
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@daera.command(name="air-quality")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option(
    "--pollutant",
    type=click.Choice(["no2", "pm10", "pm25", "all"]),
    default="all",
    help="Which pollutant to display (default: all)",
)
@click.option("--report-year", type=int, help="Report edition to read (default: latest)")
@click.option("--year", type=int, help="Filter to a single reporting year")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format",
)
def daera_air_quality_cmd(force_refresh, pollutant, report_year, year, summary, save, output_format):
    """NI Air Quality statistics.

    Downloads the latest DAERA environmental statistics report workbook and
    returns annual mean pollutant concentrations (NO2, PM10, PM2.5) by
    monitoring site type (urban background, urban traffic, rural).

    Examples:
        bolster daera air-quality                       # All pollutants
        bolster daera air-quality --pollutant no2        # Nitrogen dioxide only
        bolster daera air-quality --year 2024            # Single year
        bolster daera air-quality --summary              # Summary only
        bolster daera air-quality --save air-quality.csv # Save to CSV
    """
    console = Console()

    accessors = {
        "no2": aq.get_no2,
        "pm10": aq.get_pm10,
        "pm25": aq.get_pm25,
        "all": aq.get_all_pollutants,
    }

    try:
        with console.status("[bold green]Downloading DAERA air quality statistics..."):
            df = accessors[pollutant](year=report_year, force_refresh=force_refresh)

        if year is not None:
            df = df[df["year"] == year]
            if df.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
            return

        if summary:
            value_column = "value_ugm3" if pollutant == "all" else next(c for c in df.columns if c.endswith("_ugm3"))
            latest_year = int(df["year"].max())
            console.print(
                Panel(
                    f"[bold cyan]NI Air Quality Statistics[/bold cyan]\n"
                    f"[green]Pollutant:[/green] {pollutant}\n"
                    f"[green]Rows:[/green] {len(df):,}\n"
                    f"[green]Reporting years:[/green] {int(df['year'].min())} - {latest_year}\n"
                    f"[green]Site types:[/green] {', '.join(sorted(df['site_type'].unique()))}\n"
                    f"[green]Latest mean concentration:[/green] "
                    f"{df[df['year'] == latest_year][value_column].mean():.2f} µg/m3",
                    title="Summary",
                    border_style="cyan",
                )
            )
            return

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            out = df
            if len(out) > 50:
                console.print(f"[dim]Showing first 50 of {len(out):,} rows[/dim]")
                out = out.head(50)
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@cli.group()
def dfc():
    """NI Department for Communities statistics.

    Access official statistics published by the Department for Communities,
    including Child Maintenance Service caseload and enforcement figures and
    the Family Resources Survey.
    """
    pass


_FRS_DATASETS = {
    "food-security-region": ("get_food_security_by_region", "Food security by UK country and English region"),
    "food-security-composition": ("get_food_security_by_composition", "Food security by household composition"),
    "food-security-disability": ("get_food_security_by_disability", "Food security by household disability status"),
    "food-security-state-support": ("get_food_security_by_state_support", "Food security by state support receipt"),
    "food-security-tenure": ("get_food_security_by_tenure", "Food security by housing tenure"),
    "income-sources": ("get_income_sources", "Household income by source, NI vs UK"),
    "state-support-country": ("get_state_support_by_country", "State support receipt by UK country"),
    "state-support-trend": ("get_state_support_trend", "State support receipt over time"),
    "tenure-trend": ("get_tenure_trend", "Housing tenure over time"),
    "tenure-district": ("get_tenure_by_district", "Housing tenure by local government district"),
    "housing-cost-burden": ("get_housing_cost_burden", "Households spending 30%+ of income on housing"),
    "carers": ("get_carer_prevalence", "Informal carer prevalence by age group"),
    "disability": ("get_disability_prevalence", "Disability prevalence by age group"),
    "disability-district": ("get_disability_by_district", "Disability prevalence by local government district"),
}


@dfc.command(name="frs")
@click.option(
    "--dataset",
    type=click.Choice(sorted(_FRS_DATASETS), case_sensitive=False),
    default="food-security-region",
    help="Which table to retrieve (default: food-security-region)",
)
@click.option("--list-datasets", is_flag=True, help="List available datasets and exit")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
def dfc_frs_cmd(dataset, list_datasets, summary, save, force_refresh, output_format):
    """Family Resources Survey Report for Northern Ireland.

    Annual DfC survey of household income, state support, tenure, caring
    responsibilities, disability, and household food security. Northern
    Ireland figures are published alongside UK comparators.

    Examples:
        List every available table::

            bolster dfc frs --list-datasets

        Food security by UK country and English region::

            bolster dfc frs --dataset food-security-region

        Housing tenure by local government district::

            bolster dfc frs --dataset tenure-district --summary

        Export the income breakdown::

            bolster dfc frs --dataset income-sources --format csv --save income.csv

    Data Notes:
        - Machine-readable tables are published from the 2024/25 edition onwards
        - ".." marks values suppressed for small sample sizes (returned as NaN)
        - "-" marks negligible values (returned as 0.0)
    """
    from bolster.data_sources.dfc import family_resources_survey as frs

    console = Console()

    if list_datasets:
        from rich.table import Table

        table = Table(title="Family Resources Survey datasets")
        table.add_column("Dataset", style="cyan")
        table.add_column("Description")
        for name, (_, description) in sorted(_FRS_DATASETS.items()):
            table.add_row(name, description)
        console.print(table)
        return

    accessor, description = _FRS_DATASETS[dataset.lower()]

    try:
        with console.status(f"[bold green]Downloading FRS {dataset}..."):
            edition, _ = frs.find_latest_edition()
            df = getattr(frs, accessor)(force_refresh=force_refresh)

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
            return

        if summary:
            console.print(
                Panel(
                    f"[bold cyan]{description}[/bold cyan]\n"
                    f"[green]Edition:[/green] {edition}\n"
                    f"[green]Rows:[/green] {len(df):,}\n"
                    f"[green]Columns:[/green] {', '.join(df.columns)}",
                    title="Summary",
                    border_style="cyan",
                )
            )
            return

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            console.print(f"[bold blue]{description}[/bold blue] [dim](FRS {edition})[/dim]\n")
            click.echo(df.to_string(index=False))

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@cli.group()
def dfe():
    """DfE (Department for the Economy) statistics.

    Commands for accessing Northern Ireland energy and economy statistics
    published by the Department for the Economy.
    """
    pass


@dfe.command(name="electricity")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option(
    "--dataset",
    type=click.Choice(["renewable-pct", "consumption", "generation-by-technology", "generation-monthly", "all"]),
    default="renewable-pct",
    help="Which dataset to display (default: renewable-pct)",
)
@click.option("--year", type=int, help="Filter by year")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json", "table"]),
    default="csv",
    help="Output format",
)
def dfe_electricity_cmd(force_refresh, dataset, year, summary, save, output_format):
    r"""NI Electricity Consumption and Renewable Generation statistics.

    Downloads the latest quarterly electricity report from DfE/NISRA covering
    NI's progress toward the 80% renewable electricity target by 2030.

    Four datasets are available:

    \b
    renewable-pct          Rolling 12-month and monthly renewable % of consumption
    consumption            Total consumption, renewable/non-renewable, net imports (GWh)
    generation-by-technology  Breakdown by wind, hydro, bioenergy, landfill gas, solar PV
    generation-monthly     Monthly renewable and non-renewable generation (GWh, Feb 2018+)

    Examples:
    \b
        bolster dfe electricity                                  # Latest renewable %
        bolster dfe electricity --dataset consumption            # Consumption data
        bolster dfe electricity --dataset all --format csv       # All datasets
        bolster dfe electricity --dataset renewable-pct --year 2024  # Filter by year
        bolster dfe electricity --summary                        # Summary statistics
        bolster dfe electricity --save electricity.csv           # Save to CSV
    """
    console = Console()

    dataset_map = {
        "renewable-pct": "renewable_pct",
        "consumption": "consumption",
        "generation-by-technology": "generation_by_technology",
        "generation-monthly": "generation_monthly",
    }

    try:
        with console.status("[bold green]Downloading DfE electricity statistics..."):
            data = get_electricity_data(force_refresh=force_refresh)

        keys = list(dataset_map.values()) if dataset == "all" else [dataset_map[dataset]]

        for key in keys:
            df = data[key]

            if year is not None:
                df = df[df["year"] == year]

            if summary:
                console.print(f"\n[bold]{key}[/bold]")
                console.print(f"  Rows: {len(df)}")
                console.print(f"  Date range: {df['date'].min().date()} – {df['date'].max().date()}")
                numeric_cols = [c for c in df.columns if c not in ("date", "year", "month")]
                for col in numeric_cols:
                    vals = df[col].dropna()
                    if len(vals):
                        console.print(
                            f"  {col}: latest={vals.iloc[-1]:.1f}, min={vals.min():.1f}, max={vals.max():.1f}"
                        )
                continue

            out = df.drop(columns=["year", "month"], errors="ignore")

            if save:
                fname = save if len(keys) == 1 else f"{key}_{save}"
                if output_format == "json":
                    out.to_json(fname, orient="records", date_format="iso", indent=2)
                else:
                    out.to_csv(fname, index=False)
                console.print(f"[green]Saved {key} to {fname}[/green]")
                continue

            if output_format == "json":
                click.echo(out.to_json(orient="records", date_format="iso", indent=2))
            elif output_format == "table":
                if len(keys) > 1:
                    console.print(f"\n[bold]{key}[/bold]")
                click.echo(out.to_string(index=False))
            else:
                click.echo(out.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from e


@cli.group()
def rss():
    """RSS/Atom feed reading commands.

    Tools for reading and parsing RSS/Atom feeds with beautiful terminal formatting.
    Includes generic feed reader and specialized commands for NISRA statistics.
    """
    pass


@rss.command(name="read")
@click.argument("feed_url")
@click.option("--limit", "-l", default=20, help="Maximum number of entries to display")
@click.option("--title-filter", "-t", help="Filter entries by title (case-insensitive)")
@click.option("--after-date", "-a", help="Show entries published after this date (YYYY-MM-DD)")
@click.option("--before-date", "-b", help="Show entries published before this date (YYYY-MM-DD)")
@click.option("--format", "-f", type=click.Choice(["rich", "json", "csv"]), default="rich", help="Output format")
def rss_read(feed_url, limit, title_filter, after_date, before_date, format):
    """Read and display RSS/Atom feeds with beautiful formatting.

    Fetches and parses RSS or Atom feeds from any URL, displaying entries
    with rich formatting in the terminal. Supports filtering by title and date range.

    Args:
        feed_url: URL of the RSS or Atom feed to read
        limit: Maximum number of entries to display
        title_filter: Filter entries by title keyword
        after_date: Show only entries after this date
        before_date: Show only entries before this date
        format: Output format (rich, json, csv)

    Examples:
        # Display NISRA statistics feed
        bolster rss-feed "https://www.gov.uk/search/research-and-statistics.atom"

        # Filter by title keyword
        bolster rss-feed URL --title-filter "health"

        # Limit to recent entries
        bolster rss-feed URL --limit 10 --after-date 2024-01-01

    Note:
        Output formats:
        - rich: Beautiful terminal output with colors and formatting (default)
        - json: Machine-readable JSON output
        - csv: Comma-separated values for spreadsheet import
    """
    console = Console()

    try:
        with console.status(f"[bold green]Fetching feed from {feed_url}..."):
            feed = parse_rss_feed(feed_url)

        # Apply filters
        entries = feed.entries
        if title_filter or after_date or before_date:
            entries = filter_entries(
                entries,
                title_contains=title_filter,
                after_date=after_date,
                before_date=before_date,
            )

        # Limit entries
        if limit and limit > 0:
            entries = entries[:limit]

        if format == "rich":
            # Display feed header
            console.print(
                Panel(
                    f"[bold cyan]{feed.title}[/bold cyan]\n"
                    f"[dim]{feed.description or 'No description'}[/dim]\n"
                    f"[yellow]Showing {len(entries)} of {len(feed.entries)} entries[/yellow]",
                    title="📰 Feed Information",
                    border_style="cyan",
                )
            )

            # Display entries
            for idx, entry in enumerate(entries, 1):
                # Create entry panel
                date_str = entry.published.strftime("%Y-%m-%d %H:%M") if entry.published else "No date"

                # Build content
                content_lines = [f"[bold]{entry.title}[/bold]"]
                content_lines.append(f"[dim]{date_str}[/dim]")

                if entry.author:
                    content_lines.append(f"[green]Author:[/green] {entry.author}")

                if entry.categories:
                    categories_str = ", ".join(entry.categories[:5])
                    content_lines.append(f"[blue]Categories:[/blue] {categories_str}")

                if entry.summary:
                    # Truncate long summaries
                    summary = entry.summary[:300] + "..." if len(entry.summary) > 300 else entry.summary
                    content_lines.append(f"\n{summary}")

                content_lines.append(f"\n[cyan]🔗 {entry.link}[/cyan]")

                console.print(
                    Panel(
                        "\n".join(content_lines),
                        title=f"Entry {idx}/{len(entries)}",
                        border_style="green" if idx % 2 == 0 else "yellow",
                    )
                )

        elif format == "json":
            import json

            output = {
                "feed": {
                    "title": feed.title,
                    "link": feed.link,
                    "description": feed.description,
                    "entry_count": len(entries),
                },
                "entries": [entry.to_dict() for entry in entries],
            }
            click.echo(json.dumps(output, indent=2, default=str))

        elif format == "csv":
            df = pd.DataFrame(
                [
                    {
                        "title": entry.title,
                        "link": entry.link,
                        "published": entry.published.isoformat() if entry.published else None,
                        "author": entry.author,
                        "summary": entry.summary[:100] if entry.summary else None,
                    }
                    for entry in entries
                ]
            )
            click.echo(df.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@rss.command(name="nisra-statistics")
@click.option("--limit", "-l", default=20, help="Maximum number of entries to display")
@click.option("--title-filter", "-t", help="Filter entries by title (case-insensitive)")
@click.option("--after-date", "-a", help="Show entries published after this date (YYYY-MM-DD)")
@click.option(
    "--order", "-o", type=click.Choice(["recent", "oldest"]), default="recent", help="Sort order by release date"
)
@click.option("--format", "-f", type=click.Choice(["rich", "json", "csv"]), default="rich", help="Output format")
def rss_nisra_statistics(limit, title_filter, after_date, order, format):
    """Browse NISRA (Northern Ireland Statistics and Research Agency) publications.

    Fetches and displays recent research and statistics publications from NISRA
    via the GOV.UK website. Includes reports on demographics, health, economy,
    labour market, crime, and lifestyle surveys.

    Args:
        limit: Maximum number of entries to display
        title_filter: Filter entries by title keyword
        after_date: Show only entries after this date
        order: Sort order for entries (newest, oldest)
        format: Output format (rich, json, csv)

    Examples:
        # Show recent NISRA publications
        bolster nisra-statistics

        # Find health-related statistics
        bolster nisra-statistics --title-filter "health"

        # Get oldest publications first
        bolster nisra-statistics --order oldest --limit 10

        # Export to CSV
        bolster nisra-statistics --format csv > nisra.csv

    Note:
        Publication types include:
        - Labour Market Statistics
        - Population & Demographics
        - Health & Social Care
        - Crime & Justice Statistics
        - Economic Statistics
        - Lifestyle & Wellbeing Surveys

        Output formats:
        - rich: Beautiful terminal output with colors (default)
        - json: Machine-readable JSON format
        - csv: Spreadsheet-compatible CSV format
    """
    console = Console()

    try:
        with console.status("[bold green]Fetching NISRA statistics feed from GOV.UK..."):
            feed = get_nisra_statistics_feed(order=order)

        # Apply filters
        entries = feed.entries
        if title_filter or after_date:
            entries = filter_entries(
                entries,
                title_contains=title_filter,
                after_date=after_date,
            )

        # Limit entries
        if limit and limit > 0:
            entries = entries[:limit]

        if format == "rich":
            # Display header
            console.print(
                Panel(
                    f"[bold cyan]NISRA Research & Statistics[/bold cyan]\n"
                    f"[dim]Northern Ireland Statistics and Research Agency[/dim]\n"
                    f"[yellow]Showing {len(entries)} publications[/yellow]",
                    title="📊 NISRA Publications",
                    border_style="cyan",
                )
            )

            # Group entries by month if we have dates
            from collections import defaultdict

            by_month = defaultdict(list)

            for entry in entries:
                if entry.published:
                    month_key = entry.published.strftime("%Y-%m")
                    by_month[month_key].append(entry)
                else:
                    by_month["unknown"].append(entry)

            # Display by month
            for month_key in sorted(by_month.keys(), reverse=(order == "recent")):
                month_entries = by_month[month_key]

                if month_key != "unknown":
                    console.print(f"\n[bold magenta]📅 {month_key}[/bold magenta]")

                for entry in month_entries:
                    date_str = entry.published.strftime("%Y-%m-%d") if entry.published else "No date"

                    # Create compact entry display
                    text = Text()
                    text.append("  • ", style="dim")
                    text.append(entry.title, style="bold")
                    text.append(f" [{date_str}]", style="dim cyan")

                    console.print(text)

                    if entry.summary:
                        summary = entry.summary[:150] + "..." if len(entry.summary) > 150 else entry.summary
                        console.print(f"    [dim]{summary}[/dim]")

                    console.print(f"    [cyan]🔗 {entry.link}[/cyan]")
                    console.print()

        elif format == "json":
            import json

            output = {
                "feed": {
                    "title": "NISRA Research & Statistics",
                    "organization": "Northern Ireland Statistics and Research Agency",
                    "source": "GOV.UK",
                    "entry_count": len(entries),
                },
                "entries": [entry.to_dict() for entry in entries],
            }
            click.echo(json.dumps(output, indent=2, default=str))

        elif format == "csv":
            df = pd.DataFrame(
                [
                    {
                        "title": entry.title,
                        "link": entry.link,
                        "published": entry.published.isoformat() if entry.published else None,
                        "summary": entry.summary[:200] if entry.summary else None,
                    }
                    for entry in entries
                ]
            )
            click.echo(df.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@cli.group()
def nisra():
    """NISRA (Northern Ireland Statistics and Research Agency) data sources.

    Access official statistics and research publications from NISRA including:
    - Weekly death registrations with demographic breakdowns
    - Labour market statistics (employment, economic inactivity)
    - Economic indicators (Index of Production, Index of Services, Construction Output, Composite Index)
    - Population estimates, births, marriages, migration
    - Tourism (accommodation occupancy, visitor statistics)
    - Cancer and emergency care waiting times

    All data is sourced directly from NISRA publications and cached locally
    for performance. Use --force-refresh to bypass cache and download fresh data.
    """
    pass


@nisra.command(name="feed")
@click.option("--limit", "-n", default=20, help="Number of entries to show (default: 20)")
@click.option("--filter", "-f", "title_filter", help="Filter entries by title (case-insensitive)")
@click.option("--days", "-d", type=int, help="Show entries from last N days")
@click.option(
    "--check-coverage",
    is_flag=True,
    help="Show which publications an implemented module already covers (matched against the real module catalogue)",
)
def nisra_feed(limit: int, title_filter: str, days: int, check_coverage: bool):
    """Show recent NISRA publications from RSS feed.

    Useful for discovering new datasets and checking for updates.

    Examples:
        bolster nisra feed                    # Recent 20 publications

        bolster nisra feed -n 50              # More entries

        bolster nisra feed -f tourism         # Filter by title

        bolster nisra feed --days 7           # Last week only

        bolster nisra feed --check-coverage   # Match each title against the implemented modules

    With ``--check-coverage`` each publication is labelled ``covered`` (a module serves it),
    ``possible overlap`` (a module looks related; check the one named) or ``not covered``,
    by matching its title against the module names, docstrings and CLI commands.
    """
    from datetime import datetime, timedelta

    from rich.console import Console
    from rich.table import Table

    from bolster.utils.coverage import COVERED, NOT_COVERED, POSSIBLE_OVERLAP, build_catalogue, match_title
    from bolster.utils.rss import filter_entries, get_nisra_statistics_feed

    console = Console()

    with console.status("Fetching NISRA RSS feed..."):
        feed = get_nisra_statistics_feed(limit=limit)

    entries = feed.entries

    # Apply date filter
    if days:
        entries = filter_entries(entries, after_date=datetime.now(UTC) - timedelta(days=days))

    # Apply title filter
    if title_filter:
        entries = filter_entries(entries, title_contains=title_filter)

    # Limit entries
    entries = entries[:limit]

    if not entries:
        console.print("[yellow]No entries found matching criteria[/yellow]")
        return

    # Build table
    table = Table(title=f"NISRA Publications ({len(entries)} shown)")
    table.add_column("Date", style="cyan", width=10)
    table.add_column("Title", style="white")

    catalogue = None
    if check_coverage:
        table.add_column("Coverage", width=34)
        table.add_column("Score", justify="right", width=5)
        catalogue = build_catalogue(cli)
    tally = {COVERED: 0, POSSIBLE_OVERLAP: 0, NOT_COVERED: 0}

    for entry in entries:
        date_str = entry.published.strftime("%Y-%m-%d") if entry.published else "N/A"
        title = entry.title[:75] + "..." if len(entry.title) > 75 else entry.title

        if catalogue is not None:
            match = match_title(entry.title, catalogue)
            tally[match.label] += 1
            name = match.entry.name if match.entry else ""
            if match.label == COVERED:
                coverage_cell = f"[green]✓ {name}[/green]"
            elif match.label == POSSIBLE_OVERLAP:
                coverage_cell = f"[yellow]? {name}[/yellow]"
            else:
                coverage_cell = "[dim]-[/dim]"
            table.add_row(date_str, title, coverage_cell, f"{match.score:.2f}" if match.entry else "")
        else:
            table.add_row(date_str, title)

    console.print(table)

    if check_coverage:
        console.print(
            f"\n[green]Covered: {tally[COVERED]}[/green] | "
            f"[yellow]Possible overlap: {tally[POSSIBLE_OVERLAP]}[/yellow] | "
            f"Not covered: {tally[NOT_COVERED]}"
        )


@nisra.command(name="deaths")
@click.option(
    "--dimension",
    type=click.Choice(["totals", "demographics", "geography", "place", "all"], case_sensitive=False),
    default="all",
    help="Which dimension to retrieve (default: all)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_deaths_cmd(dimension, output_format, force_refresh, save):
    """NISRA Weekly Deaths Statistics.

    Retrieves weekly death registrations in Northern Ireland with breakdowns by:
    - Totals (COVID-19 deaths, flu/pneumonia deaths, excess deaths)
    - Demographics (age, sex)
    - Geography (Local Government Districts)
    - Place of death (hospital, home, care home, etc.)

    Examples:
    ---------
    Get COVID-19 and flu/pneumonia deaths::

        bolster nisra deaths --dimension totals

    Get latest demographics breakdown as CSV::

        bolster nisra deaths --dimension demographics

    Get all dimensions as JSON::

        bolster nisra deaths --dimension all --format json

    Save totals data to analyze COVID trends::

        bolster nisra deaths --dimension totals --save deaths_totals.csv

    Force refresh cached data::

        bolster nisra deaths --force-refresh

    Notes:
    ------
    - Based on registration date, not death occurrence date
    - Most deaths registered within 5 days in Northern Ireland
    - Weekly files are provisional and subject to revision
    - Dimensions are NOT cross-tabulated in source data
    - COVID-19/flu deaths are NOT broken down by age/sex in source
    - Excess deaths calculated using multiple methodologies

    Dimensions
    ----------
    totals
        Weekly totals with COVID-19, flu/pneumonia, excess deaths
    demographics
        Age and sex breakdown (Total/Male/Female × age ranges)
    geography
        Local Government Districts (11 LGDs)
    place
        Place of death (Hospital, Home, Care Home, Hospice, Other)
    all
        All dimensions (returns separate tables)

    Source
    ------
    https://www.nisra.gov.uk/statistics/death-statistics/weekly-death-registrations-northern-ireland
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA deaths data..."):
            data = nisra_deaths.get_latest_deaths(dimension=dimension, force_refresh=force_refresh)

        # Handle the result based on whether it's a single DataFrame or dict of DataFrames
        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")

            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
                if not df.empty:
                    week_range = f"{df['week_ending'].min().date()} to {df['week_ending'].max().date()}"
                    console.print(f"     [dim]Weeks: {week_range}[/dim]")
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")
            if not data.empty:
                week_range = f"{data['week_ending'].min().date()} to {data['week_ending'].max().date()}"
                console.print(f"[dim]Weeks: {week_range}[/dim]")

        # Handle file saving
        if save:
            try:
                if isinstance(data, dict):
                    # Save each dimension to a separate file
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", date_format="iso", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    # Save single dimension
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", date_format="iso", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            import json

            if isinstance(data, dict):
                # Convert DataFrames to JSON-serializable format
                output = {dim_name: df.to_dict(orient="records") for dim_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:  # csv format
            if isinstance(data, dict):
                console.print("\n[yellow]💡 Tip: For 'all' dimensions, use --save to export to files[/yellow]")
                console.print("[yellow]   Displaying demographics dimension only:[/yellow]\n")
                click.echo(data["demographics"].to_csv(index=False))
            else:
                click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="drug-related-deaths")
@click.option(
    "--dimension",
    type=click.Choice(["hsct", "lgd", "all"], case_sensitive=False),
    default="all",
    help="Geographic breakdown to retrieve (default: all)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_drug_related_deaths_cmd(dimension, output_format, force_refresh, save):
    """NISRA Drug-Related and Drug Misuse Deaths Statistics.

    Annual accredited official statistics on drug-related deaths and deaths due to
    drug misuse in Northern Ireland, by registration year.

    Examples:
    ---------
    Health and Social Care Trust breakdown::

        bolster nisra drug-related-deaths --dimension hsct

    Local Government District breakdown::

        bolster nisra drug-related-deaths --dimension lgd

    Both breakdowns saved to files::

        bolster nisra drug-related-deaths --dimension all --save drug_deaths.csv

    Dimensions
    ----------
    hsct
        Drug-related and drug misuse deaths by Health and Social Care Trust and year
    lgd
        Drug-related and drug misuse deaths by Local Government District and year
    all
        Both breakdowns (returns separate tables)

    Source
    ------
    https://www.nisra.gov.uk/statistics/cause-death/drug-related-deaths
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA drug deaths data..."):
            data = nisra_drug_related_deaths.get_latest_drug_related_deaths(
                dimension=dimension, force_refresh=force_refresh
            )

        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")
            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if save:
            try:
                if isinstance(data, dict):
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        if output_format == "json":
            import json

            if isinstance(data, dict):
                output = {dim_name: df.to_dict(orient="records") for dim_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", indent=2))
        else:  # csv
            if isinstance(data, dict):
                console.print("\n[yellow]💡 Tip: For 'all' dimensions, use --save to export to files[/yellow]")
                console.print("[yellow]   Displaying hsct dimension only:[/yellow]\n")
                click.echo(data["hsct"].to_csv(index=False))
            else:
                click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="economic-trade-statistics")
@click.option(
    "--table",
    type=click.Choice(["partner", "industry", "sic2", "size-band", "lgd"], case_sensitive=False),
    default="industry",
    show_default=True,
    help="Which cut to retrieve (see below).",
)
@click.option("--year", default="latest", show_default=True, help="A year, 'latest' (newest year), or 'all'.")
@click.option(
    "--flow",
    type=click.Choice(["sales", "purchases"], case_sensitive=False),
    default=None,
    help="Sales or purchases (default: both).",
)
@click.option(
    "--destination",
    default=None,
    help="Trade partner code: ALL, NI, GB, IE, REU, ROW, EXTERN, EXPORT (sales only) or IMPORT (purchases only). "
    "Default: all codes. Not available for --table partner.",
)
@click.option(
    "--transaction",
    type=click.Choice(["goods", "services", "all"], case_sensitive=False),
    default=None,
    help="Goods, services or all transactions (default: all three). Only for --table industry and size-band.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    show_default=True,
    help="Output format.",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_economic_trade_statistics_cmd(table, year, flow, destination, transaction, output_format, save):
    r"""NISRA Northern Ireland Economic Trade Statistics (NIETS).

    \b
    Annual estimates of sales by, and purchases of, Northern Ireland businesses
    by trade partner, in GBP millions, with 95% confidence intervals and
    coefficients of variation. Formerly the Broad Economy Sales and Exports
    Statistics (BESES). Suppressed cells are empty, never imputed.

    \b
    Tables:
        partner     Country of the trade partner outside the UK (NIETS01)
        industry    Destination, goods/services and 17 industry sections (NIETS02, 15 MB)
        sic2        Destination and SIC 2007 two-digit divisions (NIETS03, 19 MB)
        size-band   Destination, goods/services and employment size band (NIETS04)
        lgd         Destination and Local Government District (NIETS05)

    The 11 districts in the lgd table do not add up to the NI total.

    Examples:
        Latest year of all-industry sales by destination::

            bolster nisra economic-trade-statistics --flow sales --format csv

        Exports by industry section::

            bolster nisra economic-trade-statistics --flow sales --destination EXPORT --transaction all

        Sales by district across all years, saved to a file::

            bolster nisra economic-trade-statistics --table lgd --year all --flow sales --destination ALL --save lgd.csv

    Source:
        https://www.nisra.gov.uk/statistics/business-statistics/broad-economy-sales-and-exports-statistics
    """
    from rich.table import Table

    from bolster.data_sources.nisra import economic_trade_statistics as niets

    key = table.lower().replace("-", "_")
    getters = {
        "partner": niets.get_by_partner,
        "industry": niets.get_by_industry,
        "sic2": niets.get_by_sic2,
        "size_band": niets.get_by_size_band,
        "lgd": niets.get_by_lgd,
    }
    year_arg: int | str | None
    if year.lower() == "latest":
        year_arg = "latest"
    elif year.lower() == "all":
        year_arg = None
    else:
        try:
            year_arg = int(year)
        except ValueError as e:
            raise click.BadParameter("must be a year, 'latest' or 'all'", param_hint="--year") from e

    kwargs: dict[str, Any] = {"year": year_arg, "flow": flow}
    if destination is not None:
        if key == "partner":
            raise click.UsageError("--destination is not available for --table partner (it has no destination code)")
        kwargs["destination"] = destination
    if transaction is not None:
        if key not in ("industry", "size_band"):
            raise click.UsageError("--transaction is only available for --table industry and size-band")
        kwargs["transaction"] = transaction

    console = Console()
    try:
        with console.status(f"[bold green]Downloading NISRA economic trade statistics ({table})..."):
            data = getters[key](**kwargs)
    except ValueError as e:
        raise click.UsageError(str(e)) from e
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Visit the NISRA website to verify data availability")
        raise click.Abort() from e

    console.print(f"[green]Economic trade statistics ({table}) retrieved successfully[/green]")
    console.print(f"[cyan]Rows: {len(data)}[/cyan]")
    if not data.empty:
        years = sorted(data["year"].unique())
        console.print(f"[dim]Years: {years[0]}" + (f" - {years[-1]}" if len(years) > 1 else "") + "[/dim]")
        suppressed = int(data["value_gbp_m"].isna().sum())
        console.print(f"[dim]Suppressed (empty) values: {suppressed} of {len(data)}[/dim]")

    if save:
        try:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
        except PermissionError:
            console.print(f"[red]Error: Permission denied writing to {save}[/red]")
        except Exception as e:
            console.print(f"[red]Error saving file: {e}[/red]")
        return

    if output_format == "table":
        # The table is a summary that fits a terminal; csv and json carry every column.
        summary_columns = {
            "partner": ["year", "flow", "country", "value_gbp_m", "cv_pct"],
            "industry": ["year", "flow", "transaction", "destination", "industry_code", "value_gbp_m", "cv_pct"],
            "sic2": ["year", "flow", "destination", "sic2_code", "value_gbp_m", "cv_pct"],
            "size_band": ["year", "flow", "transaction", "destination", "size_band", "value_gbp_m", "cv_pct"],
            "lgd": ["year", "flow", "destination", "lgd", "value_gbp_m", "cv_pct"],
        }[key]
        shown = data[[c for c in summary_columns if c in data.columns]]
        rich_table = Table(title=f"Economic trade statistics - {table}", show_header=True, header_style="bold cyan")
        for col in shown.columns:
            rich_table.add_column(str(col), justify="right" if col in ("value_gbp_m", "cv_pct") else "left")
        for _, row in shown.head(50).iterrows():
            rich_table.add_row(
                *["" if pd.isna(v) else (f"{v:,.2f}" if isinstance(v, float) else str(v)) for v in row.values]
            )
        console.print(rich_table)
        if len(data) > 50:
            console.print(f"\n[yellow]Showing first 50 of {len(data)} rows; narrow with --flow/--destination[/yellow]")
        console.print(
            "[dim]Summary view: use --format csv or json for confidence intervals, labels and business counts.[/dim]"
        )
    elif output_format == "csv":
        click.echo(data.to_csv(index=False))
    else:
        click.echo(data.to_json(orient="records", indent=2))


@nisra.command(name="research-development")
@click.option(
    "--table",
    type=click.Choice(["gerd", "sector", "lgd", "employment", "indicator"], case_sensitive=False),
    default="gerd",
    show_default=True,
    help="Which cut to retrieve (see below).",
)
@click.option("--year", default="latest", show_default=True, help="A year, 'latest' (newest year), or 'all'.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    show_default=True,
    help="Output format.",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_research_development_cmd(table, year, output_format, save):
    r"""NISRA Northern Ireland Research and Development (R&D) Survey.

    \b
    Annual expenditure on R&D performed in Northern Ireland, in GBP millions at
    current prices (not adjusted for inflation), and the staff doing business R&D.
    Suppressed cells are empty, never imputed.

    \b
    Tables:
        gerd        GERD split into BERD, HERD and GovERD (2011 onwards)
        sector      BERD by manufacturing, services and other subsections (2011 onwards)
        lgd         BERD by Local Government District (2022 onwards)
        employment  Business R&D staff, FTE and headcount (2022 onwards)
        indicator   Programme for Government GERD indicator (pre-revision before the latest year)

    Examples:
        Latest year of R&D spend by sector::

            bolster nisra research-development

        Business R&D spend by district, every year, as CSV::

            bolster nisra research-development --table lgd --year all --format csv

    Source:
        https://www.nisra.gov.uk/statistics/business-statistics/research-and-development
    """
    from rich.table import Table

    from bolster.data_sources.nisra import research_development as rd

    getters = {
        "gerd": rd.get_gerd,
        "sector": rd.get_berd_by_sector,
        "lgd": rd.get_berd_by_lgd,
        "employment": rd.get_berd_employment,
        "indicator": rd.get_gerd_indicator,
    }
    year_arg: int | str | None
    if year.lower() == "latest":
        year_arg = "latest"
    elif year.lower() == "all":
        year_arg = None
    else:
        try:
            year_arg = int(year)
        except ValueError as e:
            raise click.BadParameter("must be a year, 'latest' or 'all'", param_hint="--year") from e

    console = Console()
    try:
        with console.status(f"[bold green]Downloading NISRA R&D statistics ({table})..."):
            data = getters[table.lower()](year=year_arg)
    except ValueError as e:
        raise click.UsageError(str(e)) from e
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e

    console.print(f"[green]R&D statistics ({table}) retrieved successfully[/green]")
    console.print(f"[cyan]Rows: {len(data)}[/cyan]")
    value_column = "value" if "value" in data.columns else "value_gbp_m"
    console.print(f"[dim]Suppressed (empty) values: {int(data[value_column].isna().sum())} of {len(data)}[/dim]")

    if save:
        if output_format == "json" or save.endswith(".json"):
            data.to_json(save, orient="records", indent=2)
        else:
            data.to_csv(save, index=False)
        console.print(f"[green]Saved to: {save}[/green]")
        return

    if output_format == "table":
        rich_table = Table(title=f"R&D statistics - {table}", show_header=True, header_style="bold cyan")
        for col in data.columns:
            rich_table.add_column(str(col), justify="right" if col in ("value", "value_gbp_m") else "left")
        for _, row in data.head(50).iterrows():
            rich_table.add_row(
                *["" if pd.isna(v) else (f"{v:,.1f}" if isinstance(v, float) else str(v)) for v in row.values]
            )
        console.print(rich_table)
        if len(data) > 50:
            console.print(f"\n[yellow]Showing first 50 of {len(data)} rows; use --format csv for all[/yellow]")
    elif output_format == "csv":
        click.echo(data.to_csv(index=False))
    else:
        click.echo(data.to_json(orient="records", indent=2))


@nisra.command(name="school-leavers")
@click.option(
    "--dimension",
    type=click.Choice(["attainment", "destination", "equality", "all"], case_sensitive=False),
    default="attainment",
    help="Which dimension to retrieve (default: attainment)",
)
@click.option(
    "--geography",
    type=click.Choice(["settlement", "lgd", "hsct", "aa", "dea"], case_sensitive=False),
    default="settlement",
    help="Geographic breakdown (default: settlement). Ignored for the equality dimension.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_school_leavers_cmd(dimension, geography, output_format, force_refresh, save):
    """NISRA School Leavers Survey — attainment and destinations.

    Annual survey of every pupil leaving a grant-aided post-primary school in
    Northern Ireland, covering qualifications achieved and what leavers went on
    to do. Broken down by free school meal entitlement and five geographies.

    Examples:
    ---------
    Attainment by urban/rural settlement::

        bolster nisra school-leavers --dimension attainment

    Destinations by local government district::

        bolster nisra school-leavers --dimension destination --geography lgd

    Attainment by sex, religion, and ethnic group::

        bolster nisra school-leavers --dimension equality

    All dimensions saved to files::

        bolster nisra school-leavers --dimension all --save leavers.csv

    Dimensions
    ----------
    attainment
        Qualifications achieved (GCSEs, A-levels) by geography and FSM entitlement
    destination
        Where leavers went (higher/further education, employment, training, unknown)
    equality
        Attainment by sex, religion, and ethnic group (Northern Ireland level)
    all
        All dimensions (returns separate tables)

    Geographies
    -----------
    settlement (urban/rural), lgd (11 councils), hsct (5 trusts),
    aa (18 assembly areas), dea (80 district electoral areas)

    Source
    ------
    https://data.nisra.gov.uk/ (School Leavers Survey matrices)
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA school leavers data..."):
            data = nisra_school_leavers.get_latest_data(
                dimension=dimension, geography=geography, force_refresh=force_refresh
            )

        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")
            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if save:
            try:
                if isinstance(data, dict):
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        if output_format == "json":
            import json

            if isinstance(data, dict):
                output = {dim_name: df.to_dict(orient="records") for dim_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", indent=2))
        else:  # csv
            if isinstance(data, dict):
                console.print("\n[yellow]💡 Tip: For 'all' dimensions, use --save to export to files[/yellow]")
                console.print("[yellow]   Displaying attainment dimension only:[/yellow]\n")
                click.echo(data["attainment"].to_csv(index=False))
            else:
                click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="school-enrolments")
@click.option(
    "--dataset",
    type=click.Choice(["enrolments", "equality", "provisional"], case_sensitive=False),
    default="enrolments",
    show_default=True,
    help="enrolments: pupils by sector and geography (PxStat). equality: Northern Ireland equality-group "
    "profile (PxStat). provisional: newest-year headline from the bulletin (labelled provisional, not PxStat).",
)
@click.option(
    "--sector",
    type=click.Choice(["primary", "post_primary", "special", "all"], case_sensitive=False),
    default="primary",
    show_default=True,
    help="School sector (enrolments dataset only)",
)
@click.option(
    "--geography",
    type=click.Choice(["lgd", "assembly_area", "dea", "hsct"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="Geography of the school (enrolments dataset only)",
)
@click.option(
    "--measure",
    type=click.Choice(["count", "percent"], case_sensitive=False),
    default="count",
    show_default=True,
    help="Pupil numbers or percentages (equality dataset only)",
)
@click.option("--academic-year", help="Keep one school year such as 2024/25; an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download of the bulletin page (provisional dataset)")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_school_enrolments_cmd(dataset, sector, geography, measure, academic_year, output_format, force_refresh, save):
    r"""Annual enrolments at grant-aided schools (NI school census).

    \b
    Department of Education school census pupils at primary, post-primary and
    special schools. Counts are pupil headcounts in October, by school
    location. The provisional dataset is the newest bulletin year only and
    is not part of the PxStat series.

    Examples:
        Primary pupils by Local Government District::

            bolster nisra school-enrolments

        Post-primary pupils in 2024/25 by Assembly Area::

            bolster nisra school-enrolments --sector post_primary --geography assembly_area --academic-year 2024/25

        Equality-group percentages::

            bolster nisra school-enrolments --dataset equality --measure percent

    Source:
        https://www.education-ni.gov.uk/articles/school-enrolments
    """
    console = Console()

    try:
        with console.status(f"[bold green]Downloading school enrolments ({dataset})..."):
            if dataset == "equality":
                data = nisra_school_enrolments.get_equality_profile(measure=measure, academic_year=academic_year)
            elif dataset == "provisional":
                data = nisra_school_enrolments.get_provisional_headlines(force_refresh=force_refresh)
            else:
                data = nisra_school_enrolments.get_enrolments(
                    sector=sector, geography=geography, academic_year=academic_year
                )

        console.print("[green]School enrolments retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - A year the source does not publish is an error, not a fallback")
        raise click.Abort() from e


_SCHOOL_LEVEL_DATASETS = {
    "enrolments": "get_enrolments",
    "free-school-meals": "get_free_school_meals",
    "sen": "get_special_educational_needs",
    "unfilled-places": "get_unfilled_places",
    "available-places": "get_available_places",
    "reference": "get_school_reference",
}


@nisra.command(name="school-level-enrolments")
@click.option(
    "--dataset",
    type=click.Choice([*_SCHOOL_LEVEL_DATASETS, "history", "totals", "editions"], case_sensitive=False),
    default="enrolments",
    show_default=True,
    help="enrolments, free-school-meals, sen, unfilled-places (2010/11-2015/16), available-places (2016/17 on) and "
    "reference: one row per primary school for one --year. history: long format across years. totals: Northern "
    "Ireland sums per year. editions: the published school years",
)
@click.option("--year", multiple=True, help="School year such as 2023/24 or 2023 (repeat for history/totals)")
@click.option("--school-ref", "school_refs", multiple=True, type=int, help="DE school reference (history; repeatable)")
@click.option(
    "--measure",
    "measures",
    multiple=True,
    type=click.Choice(
        [*nisra_school_level_enrolments.ENROLMENT_MEASURES, *nisra_school_level_enrolments.PLACES_MEASURES],
        case_sensitive=False,
    ),
    help="History measure (repeatable; default total_enrolment)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_school_level_enrolments_cmd(dataset, year, school_refs, measures, output_format, force_refresh, save):
    r"""Primary school enrolments, school by school (Department of Education school census).

    \b
    One row per primary school (and grammar preparatory department), keyed on
    the seven-digit DE reference, from 2009/10. Withheld figures are blank,
    never zero. lgd is the district of the school's location, not of the
    pupils' residence, and is blank before 2014/15.

    Examples:
        Pupils by year group in 2023/24::

            bolster nisra school-level-enrolments --year 2023/24

        Total enrolment of one school over time::

            bolster nisra school-level-enrolments --dataset history --school-ref 3016447

        Available places (reception to year 7 actual enrolment, not the school total)::

            bolster nisra school-level-enrolments --dataset available-places --year 2023/24

    Source:
        https://www.education-ni.gov.uk/articles/school-enrolments-school-level-data
    """
    console = Console()
    sl = nisra_school_level_enrolments

    try:
        dataset = dataset.lower()
        with console.status("[bold green]Downloading school-level enrolments..."):
            if dataset == "editions":
                data = pd.DataFrame(sl.list_editions(force_refresh=force_refresh))
            elif dataset == "totals":
                data = sl.get_ni_totals(list(year) or None, force_refresh=force_refresh)
            elif dataset == "history":
                data = sl.get_enrolment_history(
                    list(school_refs) or None,
                    list(year) or None,
                    list(measures) or ("total_enrolment",),
                    force_refresh=force_refresh,
                )
            else:
                if len(year) > 1:
                    raise click.UsageError("Give one --year for this dataset")
                wanted = year[0] if year else sl.list_editions(force_refresh=force_refresh)[-1]["year_start"]
                data = getattr(sl, _SCHOOL_LEVEL_DATASETS[dataset])(wanted, force_refresh=force_refresh)

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to: {save}[/green]")
        elif output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except click.UsageError:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A year or measure the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@nisra.command(name="teacher-workforce")
@click.option(
    "--dimension",
    type=click.Choice(["headcount", "fte", "ptr", "all"], case_sensitive=False),
    default="headcount",
    help="Which view to retrieve (default: headcount)",
)
@click.option("--summary", is_flag=True, help="Show the Northern Ireland headline series across all three views")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_teacher_workforce_cmd(dimension, summary, output_format, force_refresh, save):
    """Teacher Workforce Statistics in Grant-Aided Schools (NI).

    Department of Education teacher statistics by Local Government District,
    covering headcount, full-time equivalent staffing and pupil:teacher ratios.

    Examples:
    ---------
    Teachers by age band, sex and working pattern::

        bolster nisra teacher-workforce

    Full-time equivalent teachers by school type::

        bolster nisra teacher-workforce --dimension fte

    Pupil:teacher ratios by school type::

        bolster nisra teacher-workforce --dimension ptr

    Northern Ireland headline series across all three views::

        bolster nisra teacher-workforce --summary

    All dimensions saved to files::

        bolster nisra teacher-workforce --dimension all --save teachers.csv

    Dimensions
    ----------
    headcount
        Teachers by age band, sex and full-time/part-time working pattern
    fte
        Full-time equivalent teachers by school type
    ptr
        Pupils per FTE teacher by school type
    all
        All three views (returns separate tables)

    Source
    ------
    https://www.education-ni.gov.uk/articles/education-workforce
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest teacher workforce data..."):
            if summary:
                data = nisra_teacher_workforce.get_ni_summary()
                dimension = "summary"
            else:
                data = nisra_teacher_workforce.get_latest_data(dimension=dimension, force_refresh=force_refresh)

        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")
            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if save:
            try:
                if isinstance(data, dict):
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        if output_format == "json":
            import json

            if isinstance(data, dict):
                output = {dim_name: df.to_dict(orient="records") for dim_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", indent=2))
        else:  # csv
            if isinstance(data, dict):
                console.print("\n[yellow]💡 Tip: For 'all' dimensions, use --save to export to files[/yellow]")
                console.print("[yellow]   Displaying headcount dimension only:[/yellow]\n")
                click.echo(data["headcount"].to_csv(index=False))
            else:
                click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="labour-market")
@click.option(
    "--dimension",
    type=click.Choice(["employment", "economic_inactivity", "lgd", "overview", "all"], case_sensitive=False),
    default="all",
    help="Which dimension to retrieve (default: all)",
)
@click.option("--table", "table_deprecated", hidden=True, default=None)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_labour_market_cmd(dimension, table_deprecated, output_format, force_refresh, save):
    """NISRA Labour Force Survey Statistics.

    Retrieves Labour Force Survey (LFS) data for Northern Ireland including:
    - Employment by age band and sex (quarterly)
    - Economic inactivity rates and numbers with historical time series (quarterly)
    - Employment by Local Government District (annual)

    The LFS is a sample survey of households providing labour force statistics using
    internationally agreed concepts and definitions.

    Examples:
    ---------
    Get latest employment data by age and sex::

        bolster nisra labour-market --dimension employment

    Get economic inactivity time series (2012-2025)::

        bolster nisra labour-market --dimension economic_inactivity

    Get employment by Local Government District (annual)::

        bolster nisra labour-market --dimension lgd

    Get all dimensions as JSON::

        bolster nisra labour-market --dimension all --format json

    Save employment data to analyze age distribution::

        bolster nisra labour-market --dimension employment --save employment.csv

    Force refresh cached data::

        bolster nisra labour-market --force-refresh

    Notes:
    ------
    - Survey data with sampling variability (see NISRA notes on confidence intervals)
    - Quarterly publications covering 3-month rolling periods
    - Some estimates based on small samples (indicated by shading in source)
    - Estimates <3 suppressed for disclosure control
    - Not seasonally adjusted
    - Working age: 16-64 for both males and females

    Tables
    ------
    overview
        Monthly Labour Market Report summary (Table 2.1a)
        • Rolling 3-month population/employment/unemployment/inactivity totals
        • Seasonally adjusted, published monthly
        • Most current data — typically 2-3 months ahead of quarterly tables
    employment
        Employment by age band and sex (Table 2.15)
        • Percentage distribution across age groups
        • Total employment numbers by sex
        • Quarterly snapshot data
    economic_inactivity
        Economic inactivity by sex (Table 2.21)
        • Numbers economically inactive by sex
        • Economic inactivity rates (percentages)
        • Historical time series (2012-2025 for same quarter)
        • Allows year-over-year comparisons
    lgd
        Employment by Local Government District (Table 1.16a)
        • Employment statistics for all 11 NI LGDs
        • Population 16+, employment rates, economic activity
        • Annual data only (published separately)
    all
        All quarterly tables plus monthly overview

    Definitions
    -----------
    Employed
        Did ≥1 hour paid work in reference week, or has job temporarily away from
    Unemployed
        Not employed, actively seeking work, available to start within 2 weeks
    Economically Inactive
        Not employed and not seeking work (students, retired, caring for
        family, long-term sick/disabled, discouraged workers, etc.)

    Source
    ------
    https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare
    """
    console = Console()

    if table_deprecated is not None:
        click.echo("Warning: --table is deprecated, use --dimension instead", err=True)
        dimension = table_deprecated

    try:
        with console.status("[bold green]Downloading latest NISRA labour market data..."):
            if dimension == "all":
                data = {
                    "overview": nisra_labour_market.get_latest_labour_market_overview(force_refresh=force_refresh),
                    "employment": nisra_labour_market.get_latest_employment(force_refresh=force_refresh),
                    "economic_inactivity": nisra_labour_market.get_latest_economic_inactivity(
                        force_refresh=force_refresh
                    ),
                }
            elif dimension == "overview":
                data = nisra_labour_market.get_latest_labour_market_overview(force_refresh=force_refresh)
            elif dimension == "employment":
                data = nisra_labour_market.get_latest_employment(force_refresh=force_refresh)
            elif dimension == "economic_inactivity":
                data = nisra_labour_market.get_latest_economic_inactivity(force_refresh=force_refresh)
            elif dimension == "lgd":
                data = nisra_labour_market.get_latest_employment_by_lgd(force_refresh=force_refresh)

        # Handle the result based on whether it's a single DataFrame or dict of DataFrames
        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")

            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
                if not df.empty and "rolling_quarter" in df.columns:
                    periods = df["rolling_quarter"].tolist()
                    console.print(
                        f"     [dim]Time series: {len(periods)} rolling quarters ({periods[0]} to {periods[-1]})[/dim]"
                    )
                elif not df.empty and "quarter_period" in df.columns:
                    periods = df["quarter_period"].unique()
                    console.print(f"     [dim]Period: {periods[0]}[/dim]")
                elif not df.empty and "time_period" in df.columns:
                    periods = df["time_period"].unique()
                    console.print(
                        f"     [dim]Time series: {len(periods)} periods ({periods[0]} to {periods[-1]})[/dim]"
                    )
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")
            if not data.empty:
                if "rolling_quarter" in data.columns:
                    periods = data["rolling_quarter"].tolist()
                    console.print(
                        f"[dim]Time series: {len(periods)} rolling quarters ({periods[0]} to {periods[-1]})[/dim]"
                    )
                elif "quarter_period" in data.columns:
                    periods = data["quarter_period"].unique()
                    console.print(f"[dim]Period: {periods[0]}[/dim]")
                elif "time_period" in data.columns:
                    periods = data["time_period"].unique()
                    console.print(f"[dim]Time series: {len(periods)} periods ({periods[0]} to {periods[-1]})[/dim]")

        # Handle file saving
        if save:
            try:
                if isinstance(data, dict):
                    # Save each dimension to a separate file
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", date_format="iso", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    # Save single dimension
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", date_format="iso", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            import json

            if isinstance(data, dict):
                # Convert DataFrames to JSON-serializable format
                output = {dim_name: df.to_dict(orient="records") for dim_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:  # csv format
            if isinstance(data, dict):
                console.print("\n[yellow]💡 Tip: For 'all' dimensions, use --save to export to files[/yellow]")
                console.print("[yellow]   Displaying employment dimension only:[/yellow]\n")
                click.echo(data["employment"].to_csv(index=False))
            else:
                click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="lgd-boundaries")
@click.option(
    "--output", "-o", type=click.Path(dir_okay=False, writable=True), help="Write GeoJSON to FILE (default: stdout)"
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def nisra_lgd_boundaries_cmd(output, force_refresh):
    """NI local government district boundaries as GeoJSON.

    Eleven features with properties ``code`` (N09000001..N09000011) and ``name``,
    in WGS84, from the ONS Open Geography December 2024 boundaries (BUC).

    Examples:
        Print GeoJSON::

            bolster nisra lgd-boundaries

        Save to file::

            bolster nisra lgd-boundaries --output lgd.geojson
    """
    import json

    from .utils.geography import LGDBoundaryError, get_lgd_boundaries

    try:
        geojson = get_lgd_boundaries(force_refresh=force_refresh)
    except LGDBoundaryError as e:
        raise click.ClickException(str(e)) from e

    text = json.dumps(geojson)
    if output:
        Path(output).write_text(text)
        click.echo(f"Saved {len(geojson['features'])} districts to {output}", err=True)
    else:
        click.echo(text)


@nisra.command(name="business-register")
@click.option(
    "--level",
    type=click.Choice(["industry", "legal_status", "lgd"], case_sensitive=False),
    default="industry",
    show_default=True,
    help="Breakdown level: industry group, legal status, or Local Government District",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_business_register_cmd(level, output_format, force_refresh, save):
    """NI Business Register (IDBR) - annual VAT/PAYE registered business counts.

    Annual count of VAT and/or PAYE registered businesses operating in
    Northern Ireland, broken down by broad industry group, legal status,
    or Local Government District.

    Examples:
        Get business counts by industry group::

            bolster nisra business-register

        Get business counts by Local Government District::

            bolster nisra business-register --level lgd

        Save to file::

            bolster nisra business-register --level legal_status --save businesses.csv

    Data Notes:
        - Source: NISRA / Inter-Departmental Business Register (IDBR)
        - Industry and legal status coverage: 2010-present
        - LGD coverage: 2013-present
        - Published annually in June

    Returns:
        DataFrame with columns depending on --level: year, businesses, plus
        industry_group / (legal_status, sector) / lgd.

    Note:
        Source: https://www.nisra.gov.uk/publications/northern-ireland-business-activity-size-location-and-ownership
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading NI Business Register data..."):
            data = nisra_business_register.get_latest_data(force_refresh=force_refresh, level=level.lower())

        if data.empty:
            console.print("[yellow]No data found[/yellow]")
            return

        console.print("[green]NI Business Register data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            from rich.table import Table

            rich_table = Table(title=f"NI Business Register — {level}")
            for col in data.columns:
                rich_table.add_column(col, style="white")
            for _, row in data.head(20).iterrows():
                rich_table.add_row(*[str(v) for v in row])
            console.print(rich_table)
            if len(data) > 20:
                console.print(f"[dim]... and {len(data) - 20} more rows (use --format csv to see all)[/dim]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="annual-business-inquiry")
@click.option(
    "--level",
    type=click.Choice(["sector", "sic2"], case_sensitive=False),
    default="sector",
    show_default=True,
    help="Industry breakdown: SIC section (sector) or two-digit SIC division (sic2)",
)
@click.option(
    "--measure",
    type=click.Choice(["turnover", "purchases", "gva"], case_sensitive=False),
    default=None,
    help="Measure to show (default: all three)",
)
@click.option("--year", type=int, default=None, help="Reference year (default: the latest year)")
@click.option("--all-years", is_flag=True, help="Return every year instead of one")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_annual_business_inquiry_cmd(level, measure, year, all_years, output_format, save):
    """NI Annual Business Inquiry (ABI) - turnover, purchases and approximate GVA by industry.

    A sample survey of the financial performance of Northern Ireland businesses, with a 95%
    confidence interval and coefficient of variation for each estimate. Money is in pounds
    sterling, millions, as published (no inflation adjustment is applied). Suppressed estimates
    are blank.

    Examples:
        Latest year by industry section::

            bolster nisra annual-business-inquiry

        Latest year by two-digit SIC division, GVA only::

            bolster nisra annual-business-inquiry --level sic2 --measure gva

        A specific year::

            bolster nisra annual-business-inquiry --year 2019

        Every year, saved to file::

            bolster nisra annual-business-inquiry --all-years --save abi.csv

    Data Notes:
        - Source: NISRA PxStat matrices ABI01 (sector) and ABI02 (sic2)
        - Reference years: 2008-present
        - Join on the code columns (sector_code, sic2_code), not the labels

    Source:
        https://www.nisra.gov.uk/statistics/business-statistics/annual-business-inquiry
    """
    if all_years and year is not None:
        raise click.UsageError("--year and --all-years cannot be used together")

    console = Console()
    level = level.lower()
    measure = measure.lower() if measure else None

    try:
        with console.status("[bold green]Downloading Annual Business Inquiry data..."):
            if all_years or year is not None:
                getters = {
                    "sector": nisra_annual_business_inquiry.get_by_sector,
                    "sic2": nisra_annual_business_inquiry.get_by_sic2,
                }
                data = getters[level](year=year, measure=measure)
            else:
                data = nisra_annual_business_inquiry.get_latest_data(level=level)
                if measure:
                    data = data[data["measure"] == measure].reset_index(drop=True)

        if data.empty:
            console.print("[yellow]No data found[/yellow]")
            return

        years = sorted(data["year"].unique())
        console.print("[green]Annual Business Inquiry data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        console.print(f"[dim]Reference year: {years[0]}" + (f" to {years[-1]}[/dim]" if len(years) > 1 else "[/dim]"))

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            from rich.table import Table

            rich_table = Table(title=f"NI Annual Business Inquiry — {level}")
            for col in data.columns:
                rich_table.add_column(col, style="white")
            for _, row in data.head(20).iterrows():
                rich_table.add_row(
                    *["" if pd.isna(v) else (f"{v:,.1f}" if isinstance(v, float) else str(v)) for v in row]
                )
            console.print(rich_table)
            if len(data) > 20:
                console.print(f"[dim]... and {len(data) - 20} more rows (use --format csv to see all)[/dim]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - The data comes from the NISRA PxStat API (ws-data.nisra.gov.uk)")
        raise click.Abort() from e


@nisra.command(name="births")
@click.option(
    "--event-type",
    type=click.Choice(["registration", "occurrence", "both"], case_sensitive=False),
    default="both",
    help="Event type: registration (when registered), occurrence (when born), or both (default: both)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_births_cmd(event_type, output_format, force_refresh, save):
    """NISRA Monthly Birth Registrations Statistics.

    Retrieves monthly birth registration data for Northern Ireland including:
    - Births by month of registration (when officially registered)
    - Births by month of occurrence (when actually born)
    - Breakdown by sex (Persons, Male, Female)

    Birth registration data are based on mother's residence at time of birth.
    Most births are registered within 42 days in Northern Ireland.

    Examples:
    ---------
    Get latest births by registration date::

        bolster nisra births --event-type registration

    Get latest births by occurrence (actual birth date)::

        bolster nisra births --event-type occurrence

    Get both registration and occurrence data::

        bolster nisra births --event-type both

    Save registration data to file::

        bolster nisra births --event-type registration --save births_reg.csv

    Get data as JSON::

        bolster nisra births --event-type both --format json

    Force refresh cached data::

        bolster nisra births --force-refresh

    Notes:
    ------
    - Monthly time series from 2006 to present
    - Final data for years up to and including 2024
    - Provisional and subject to change for current year
    - Registration data lags occurrence data by ~1-2 months
    - COVID-19 Note: April-May 2020 registration data disrupted by lockdown
      (registration offices closed), but occurrence data remains normal

    Event Types
    -----------
    registration
        Births by month they were officially registered
        • Reflects administrative processing dates
        • Can be affected by office closures (e.g., COVID-19)
        • Latest data may be 1-2 months more recent than occurrence
    occurrence
        Births by month they actually occurred
        • Reflects actual birth dates
        • More stable measure of birth patterns
        • Limited to births already registered
    both
        Returns both registration and occurrence data
        • Useful for comparing registration patterns vs birth patterns
        • Helps identify registration delays/backlogs

    Returns:
    --------
    DataFrame
        - month: First day of month (datetime)
        - sex: Persons (total), Male, or Female
        - births: Number of births

    Source
    ------
    https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/births
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA births data..."):
            data = nisra_births.get_latest_births(event_type=event_type, force_refresh=force_refresh)

        # Handle the result based on whether it's a single DataFrame or dict of DataFrames
        if isinstance(data, dict):
            console.print("[green]✅ Retrieved both event types successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")

            for event_name, df in data.items():
                console.print(f"   • {event_name}: {len(df)} records")
                if not df.empty:
                    latest_month = df["month"].max()
                    earliest_month = df["month"].min()
                    console.print(
                        f"     [dim]Period: {earliest_month.strftime('%b %Y')} to {latest_month.strftime('%b %Y')}[/dim]"
                    )
        else:
            console.print(f"[green]✅ Retrieved {event_type} data successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")
            if not data.empty:
                latest_month = data["month"].max()
                earliest_month = data["month"].min()
                console.print(
                    f"[dim]Period: {earliest_month.strftime('%b %Y')} to {latest_month.strftime('%b %Y')}[/dim]"
                )

        # Handle file saving
        if save:
            try:
                if isinstance(data, dict):
                    # Save each event type to a separate file
                    for event_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{event_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", date_format="iso", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {event_name} to: {filename}[/green]")
                else:
                    # Save single event type
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", date_format="iso", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            import json

            if isinstance(data, dict):
                # Convert DataFrames to JSON-serializable format
                output = {event_name: df.to_dict(orient="records") for event_name, df in data.items()}
                click.echo(json.dumps(output, indent=2, default=str))
            else:
                click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            # CSV output
            if isinstance(data, dict):
                for event_name, df in data.items():
                    console.print(f"\n[bold]{event_name.upper()}:[/bold]")
                    click.echo(df.to_csv(index=False), nl=False)
            else:
                click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="population")
@click.option(
    "--area",
    type=click.Choice(
        ["all", "Northern Ireland", "Local Government Districts"],
        case_sensitive=False,
    ),
    default="Northern Ireland",
    help="Geographic area (default: Northern Ireland)",
)
@click.option(
    "--year",
    type=int,
    help="Specific year to retrieve (leave blank for all years)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_population_cmd(area, year, output_format, force_refresh, save):
    """NISRA Mid-Year Population Estimates.

    Retrieves annual mid-year population estimates for Northern Ireland with breakdowns by:
    - Geography (NI overall, Local Government Districts)
    - Sex (All persons, Males, Females)
    - Age (5-year age bands: 00-04, 05-09, ..., 90+)
    - Year (1971-present for NI overall, 2001-present for Local Government Districts)

    Mid-year estimates are referenced to June 30th of each year.

    Examples:
    ---------
    Get latest NI overall population::

        bolster nisra population

    Get all geographic areas::

        bolster nisra population --area all

    Get specific year::

        bolster nisra population --year 2024

    Get the 11 Local Government Districts::

        bolster nisra population --area "Local Government Districts"

    Save to file::

        bolster nisra population --save population.csv

    Get as JSON::

        bolster nisra population --format json

    Notes:
    ------
    - Published annually ~6 months after reference date
    - Reference date: June 30th of each year
    - Historical data for NI overall from 1971
    - Local Government District data from 2001 onwards
    - The published file holds no Health and Social Care Trust or constituency estimates
    - Age bands: 5-year groups (00-04, 05-09, ..., 85-89, 90+)
    - Also includes custom age bands and broad age groups

    Geographic Areas
    ----------------
    Northern Ireland
        NI overall (1971-present)
    Local Government Districts
        The 11 Local Government Districts (2001-present)
    all
        Every geographic breakdown in the file

    Returns:
    --------
    DataFrame
        - area, area_code, area_name: Geographic identifiers
        - year: Reference year (mid-year estimate as of June 30th)
        - sex: All persons, Males, or Females
        - age_5: 5-year age band
        - age_band, age_broad: Alternative age groupings
        - population: Mid-year estimate

    Source
    ------
    https://www.nisra.gov.uk/statistics/people-and-communities/population
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA population estimates..."):
            data = nisra_population.get_latest_population(area=area, force_refresh=force_refresh)

        # Filter by year if specified
        if year:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[red]❌ No data found for year {year}[/red]")
                return

        console.print("[green]✅ Retrieved population estimates successfully[/green]")
        console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not data.empty:
            years = sorted(data["year"].unique())
            console.print(f"[dim]Years: {years[0]} to {years[-1]} ({len(years)} years)[/dim]")

            # Show total population for latest year if NI overall
            if area == "Northern Ireland":
                latest_year = data["year"].max()
                total_pop = data[(data["year"] == latest_year) & (data["sex"] == "All persons")]["population"].sum()
                console.print(f"[dim]{latest_year} NI population: {total_pop:,}[/dim]")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            # CSV output
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="population-projections")
@click.option("--start-year", type=int, default=None, help="Filter projections from this year (inclusive)")
@click.option("--end-year", type=int, default=None, help="Filter projections to this year (inclusive)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, default=False, help="Bypass cache and download fresh data")
@click.option("--save", type=click.Path(), default=None, help="Save output to file")
def nisra_population_projections_cmd(start_year, end_year, output_format, force_refresh, save):
    r"""NISRA Population Projections for Northern Ireland.

    Returns NI-level principal projections (2024-based, to 2074). Sub-area (LGD)
    projections are not available through PxStat and are not offered here.

    \b
    Examples:
        bolster nisra population-projections
        bolster nisra population-projections --start-year 2025 --end-year 2035
    """
    from rich.console import Console

    console = Console()
    try:
        data = nisra_projections.get_latest_projections(
            start_year=start_year,
            end_year=end_year,
            force_refresh=force_refresh,
        )
        base = data["base_year"].iloc[0] if not data.empty else "?"
        console.print(
            f"[bold]NI Population Projections ({base}-based)[/bold] — {data['year'].min()}–{data['year'].max()}"
        )

        if save:
            try:
                if output_format == "json":
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]✓ Saved to {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@nisra.command(name="marriages")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_marriages_cmd(year, output_format, force_refresh, save):
    """NISRA Monthly Marriage Registrations Statistics.

    Retrieves monthly marriage registration data for Northern Ireland.

    Marriage registrations represent when the marriage was registered, not when the
    ceremony occurred. The data is published monthly with provisional figures for the
    current year and final figures for previous years.

    Examples:
    ---------
    Get latest marriages data::

        bolster nisra marriages

    Filter for a specific year::

        bolster nisra marriages --year 2024

    Save to file::

        bolster nisra marriages --save marriages.csv

    Get data as JSON::

        bolster nisra marriages --format json

    Force refresh cached data::

        bolster nisra marriages --force-refresh

    Notes:
    ------
    - Monthly time series from 2006 to present
    - Final data for years up to and including 2024
    - Provisional and subject to change for current year
    - COVID-19 Note: 2020 shows dramatic impact on marriages
      (April: 14, May: 4 marriages during strict lockdown)

    Seasonal Patterns
    -----------------
    Summer months (June-September) are peak wedding season:
    • August typically has the highest number of marriages
    • June-September account for ~40% of annual marriages
    • January-February typically have the lowest numbers

    Returns:
    --------
    DataFrame
        - date: First day of month (datetime)
        - year: Year of registration
        - month: Month name
        - marriages: Number of marriage registrations

    Source
    ------
    https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/marriages
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA marriages data..."):
            data = nisra_marriages.get_latest_marriages(force_refresh=force_refresh)

        # Filter by year if specified
        if year:
            data = nisra_marriages.get_marriages_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]⚠️  No data found for year {year}[/yellow]")
                return

        console.print("[green]✅ Retrieved marriages data successfully[/green]")
        console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not data.empty:
            earliest_date = data["date"].min()
            latest_date = data["date"].max()
            console.print(f"[dim]Period: {earliest_date.strftime('%b %Y')} to {latest_date.strftime('%b %Y')}[/dim]")

            # Show summary statistics
            total_marriages = data["marriages"].sum()
            avg_per_month = data["marriages"].mean()

            console.print("\n[bold]Summary:[/bold]")
            if year:
                console.print(f"   Total marriages in {year}: {total_marriages:,.0f}")
                console.print(f"   Average per month: {avg_per_month:,.0f}")
            else:
                years_available = data["year"].nunique()
                console.print(f"   Years available: {years_available}")
                console.print(f"   Total marriages (all years): {total_marriages:,.0f}")
                console.print(f"   Average per month: {avg_per_month:,.0f}")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            # CSV output
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="civil-partnerships")
@click.option("--latest", is_flag=True, help="Get the most recent civil partnerships data")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
def nisra_civil_partnerships_cmd(latest, year, output_format, force_refresh, save, summary):
    """NISRA Monthly Civil Partnership Registrations Statistics.

    Retrieves monthly civil partnership registration data for Northern Ireland.

    Civil partnerships became legal in Northern Ireland in December 2005.
    The data is published monthly with provisional figures for the current year
    and final figures for previous years.

    Examples:
        Get latest civil partnerships data::

            bolster nisra civil-partnerships --latest

        Filter for a specific year::

            bolster nisra civil-partnerships --latest --year 2024

        Show annual summary::

            bolster nisra civil-partnerships --latest --summary

        Save to file::

            bolster nisra civil-partnerships --latest --save civil_partnerships.csv

    Data Notes:
        - Monthly time series from 2006 to present
        - Typically 80-120 civil partnerships per year
        - Numbers generally lower than marriages (5-10 per month average)
        - COVID-19 Note: 2020-2021 shows reduced registrations

    Returns:
        DataFrame with columns:
            - date: First day of month (datetime)
            - year: Year of registration
            - month: Month name
            - civil_partnerships: Number of civil partnership registrations

    Note:
        Source: https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/civil-partnerships
    """
    console = Console()

    if not latest and not summary:
        console.print("[yellow]Use --latest to retrieve data or --summary for statistics[/yellow]")
        return

    try:
        with console.status("[bold green]Downloading latest NISRA civil partnerships data..."):
            data = nisra_marriages.get_latest_civil_partnerships(force_refresh=force_refresh)

        # Filter by year if specified
        if year:
            data = nisra_marriages.get_civil_partnerships_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        # Summary mode
        if summary:
            console.print("\n[bold cyan]Civil Partnerships Summary[/bold cyan]")
            console.print("=" * 45)

            yearly_summary = nisra_marriages.get_civil_partnerships_summary_by_year(data)
            console.print(f"\n{'Year':<8} {'Total':>8} {'Avg/Month':>10} {'Months':>8}")
            console.print("-" * 38)

            for _, row in yearly_summary.tail(10).iterrows():
                console.print(
                    f"{int(row['year']):<8} {int(row['total_civil_partnerships']):>8} "
                    f"{row['avg_per_month']:>10.1f} {int(row['months_reported']):>8}"
                )
            return

        console.print("[green]Retrieved civil partnerships data successfully[/green]")
        console.print(f"[cyan]Total records: {len(data)}[/cyan]")

        if not data.empty:
            earliest_date = data["date"].min()
            latest_date = data["date"].max()
            console.print(f"[dim]Period: {earliest_date.strftime('%b %Y')} to {latest_date.strftime('%b %Y')}[/dim]")

            total = data["civil_partnerships"].sum()
            avg_per_month = data["civil_partnerships"].mean()

            console.print("\n[bold]Summary:[/bold]")
            if year:
                console.print(f"   Total civil partnerships in {year}: {total}")
            else:
                years_available = data["year"].nunique()
                console.print(f"   Years available: {years_available}")
                console.print(f"   Total civil partnerships: {total}")
            console.print(f"   Average per month: {avg_per_month:.1f}")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="occupancy")
@click.option("--latest", is_flag=True, help="Get the most recent occupancy data")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option(
    "--accommodation",
    type=click.Choice(["hotel", "ssa", "combined"], case_sensitive=False),
    default="hotel",
    help="Accommodation type: hotel, ssa (B&Bs/guest houses), or combined",
)
@click.option(
    "--data-type",
    type=click.Choice(["rates", "sold"], case_sensitive=False),
    default="rates",
    help="Data type: rates (occupancy rates) or sold (rooms/beds sold)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--compare", is_flag=True, help="Compare hotel vs SSA occupancy by year")
def nisra_occupancy_cmd(latest, year, accommodation, data_type, output_format, force_refresh, save, summary, compare):
    """NISRA Monthly Accommodation Occupancy Statistics.

    Retrieves monthly occupancy data for Northern Ireland from the Tourism
    Statistics Branch. Supports both hotel and SSA (Small Service Accommodation
    - B&Bs, guest houses) data.

    Parameters
    ----------
    accommodation : str
        Type of accommodation: ``hotel`` (Hotels, 2011-present, ~65% avg occupancy),
        ``ssa`` (Small Service Accommodation: B&Bs/guest houses, 2013-present, ~33% avg),
        or ``combined`` (both types with accommodation_type column).
    data_type : str
        Data to retrieve: ``rates`` (room and bed occupancy rates, 0-1 scale)
        or ``sold`` (number of rooms and beds sold monthly).

    .. rubric:: Examples

    Get latest hotel occupancy rates (default)::

        bolster nisra occupancy --latest

    Get SSA (B&B/guest house) occupancy::

        bolster nisra occupancy --latest --accommodation ssa

    Get combined data with accommodation type::

        bolster nisra occupancy --latest --accommodation combined

    Compare hotel vs SSA by year::

        bolster nisra occupancy --compare

    Get rooms/beds sold data::

        bolster nisra occupancy --latest --data-type sold

    Filter for a specific year::

        bolster nisra occupancy --latest --year 2024

    Show summary by year::

        bolster nisra occupancy --latest --summary

    Save to file::

        bolster nisra occupancy --latest --save occupancy.csv

    .. rubric:: Notes

    - Hotel data: 2011-present (~65% average room occupancy)
    - SSA data: 2013-present (~33% average room occupancy)
    - Room occupancy is typically higher than bed occupancy
    - COVID-19 Note: 2020-2021 shows dramatic impact on tourism
      (all accommodation closed March-July 2020, Oct-Dec 2020, Jan-May 2021)

    .. rubric:: Seasonal Patterns

    Summer months (June-September) are peak tourism season:

    - August typically has the highest occupancy (~80% hotel, ~55% SSA)
    - July-September are consistently strong
    - January-February typically have the lowest occupancy

    .. rubric:: Returns

    DataFrame (rates):

    - date: First day of month (datetime)
    - year: Year
    - month: Month name
    - room_occupancy: Room occupancy rate (0-1)
    - bed_occupancy: Bed occupancy rate (0-1)
    - accommodation_type: (combined only) 'hotel' or 'ssa'

    DataFrame (sold):

    - date: First day of month (datetime)
    - year: Year
    - month: Month name
    - rooms_sold: Number of rooms sold
    - beds_sold: Number of beds sold

    .. rubric:: Source

    https://www.nisra.gov.uk/statistics/tourism/occupancy-surveys
    """
    console = Console()

    if not latest and not summary and not compare:
        console.print("[yellow]Use --latest to retrieve data, --summary for statistics, or --compare[/yellow]")
        return

    try:
        # Handle comparison mode
        if compare:
            with console.status("[bold green]Downloading hotel and SSA occupancy data..."):
                combined = nisra_occupancy.get_combined_occupancy(force_refresh=force_refresh)

            console.print("\n[bold cyan]Hotel vs SSA Occupancy Comparison[/bold cyan]")
            console.print("=" * 60)

            comparison = nisra_occupancy.compare_accommodation_types(combined)

            # Exclude COVID years from summary
            non_covid = comparison[~comparison["year"].isin([2020, 2021])]

            console.print(f"\n{'Year':<8} {'Hotel':>12} {'SSA':>12} {'Difference':>12}")
            console.print("-" * 48)

            for _, row in comparison.tail(10).iterrows():
                hotel_pct = f"{row['hotel_room_occupancy']:.1%}" if row["hotel_room_occupancy"] else "N/A"
                ssa_pct = f"{row['ssa_room_occupancy']:.1%}" if row["ssa_room_occupancy"] else "N/A"
                diff = row["difference"]
                diff_str = f"{diff:+.1%}" if diff else "N/A"
                console.print(f"{int(row['year']):<8} {hotel_pct:>12} {ssa_pct:>12} {diff_str:>12}")

            # Average summary
            avg_hotel = non_covid["hotel_room_occupancy"].mean()
            avg_ssa = non_covid["ssa_room_occupancy"].mean()
            avg_diff = non_covid["difference"].mean()

            console.print("\n[bold]Average (excl. COVID years):[/bold]")
            console.print(f"   Hotel: {avg_hotel:.1%}")
            console.print(f"   SSA: {avg_ssa:.1%}")
            console.print(f"   Difference: {avg_diff:+.1%}")
            return

        # Determine accommodation type and status message
        acc_label = {
            "hotel": "hotel",
            "ssa": "SSA (B&B/guest house)",
            "combined": "combined hotel and SSA",
        }[accommodation]

        with console.status(f"[bold green]Downloading latest NISRA {acc_label} occupancy data..."):
            if accommodation == "combined":
                if data_type == "sold":
                    console.print("[yellow]Note: Combined mode only supports rates, not sold data[/yellow]")
                data = nisra_occupancy.get_combined_occupancy(force_refresh=force_refresh)
            elif accommodation == "ssa":
                if data_type == "sold":
                    data = nisra_occupancy.get_latest_ssa_rooms_beds_sold(force_refresh=force_refresh)
                else:
                    data = nisra_occupancy.get_latest_ssa_occupancy(force_refresh=force_refresh)
            else:  # hotel (default)
                if data_type == "sold":
                    data = nisra_occupancy.get_latest_rooms_beds_sold(force_refresh=force_refresh)
                else:
                    data = nisra_occupancy.get_latest_hotel_occupancy(force_refresh=force_refresh)

        # Filter by year if specified
        if year:
            data = nisra_occupancy.get_occupancy_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        # Summary mode
        if summary:
            console.print(f"\n[bold cyan]{acc_label.title()} Occupancy Summary[/bold cyan]")
            console.print("=" * 50)

            if data_type == "rates":
                yearly_summary = nisra_occupancy.get_occupancy_summary_by_year(data)
                console.print(f"\n{'Year':<8} {'Room Occ':>10} {'Bed Occ':>10} {'Months':>8}")
                console.print("-" * 40)

                for _, row in yearly_summary.tail(10).iterrows():
                    room_pct = f"{row['avg_room_occupancy']:.1%}" if row["avg_room_occupancy"] else "N/A"
                    bed_pct = f"{row['avg_bed_occupancy']:.1%}" if row["avg_bed_occupancy"] else "N/A"
                    console.print(
                        f"{int(row['year']):<8} {room_pct:>10} {bed_pct:>10} {int(row['months_reported']):>8}"
                    )

                # Seasonal patterns
                console.print("\n[bold]Seasonal Patterns (All Years):[/bold]")
                seasonal = nisra_occupancy.get_seasonal_patterns(data)
                peak = seasonal.loc[seasonal["avg_room_occupancy"].idxmax()]
                low = seasonal.loc[seasonal["avg_room_occupancy"].idxmin()]
                console.print(f"   Peak month: {peak['month']} ({peak['avg_room_occupancy']:.1%})")
                console.print(f"   Low month: {low['month']} ({low['avg_room_occupancy']:.1%})")
            else:
                # Rooms/beds sold summary
                yearly = (
                    data.groupby("year")
                    .agg(
                        total_rooms=("rooms_sold", "sum"),
                        total_beds=("beds_sold", "sum"),
                        months=("rooms_sold", lambda x: x.notna().sum()),
                    )
                    .reset_index()
                )

                console.print(f"\n{'Year':<8} {'Rooms Sold':>14} {'Beds Sold':>14} {'Months':>8}")
                console.print("-" * 48)

                for _, row in yearly.tail(10).iterrows():
                    console.print(
                        f"{int(row['year']):<8} {row['total_rooms']:>14,.0f} "
                        f"{row['total_beds']:>14,.0f} {int(row['months']):>8}"
                    )
            return

        console.print(f"[green]Retrieved {acc_label} occupancy data successfully[/green]")
        console.print(f"[cyan]Total records: {len(data)}[/cyan]")

        if not data.empty:
            earliest_date = data["date"].min()
            latest_date = data["date"].max()
            console.print(f"[dim]Period: {earliest_date.strftime('%b %Y')} to {latest_date.strftime('%b %Y')}[/dim]")

            # Show quick stats
            if data_type == "rates":
                avg_room = data["room_occupancy"].mean()
                avg_bed = data["bed_occupancy"].mean()
                console.print("\n[bold]Average Occupancy:[/bold]")
                console.print(f"   Room: {avg_room:.1%}")
                console.print(f"   Bed: {avg_bed:.1%}")
            else:
                total_rooms = data["rooms_sold"].sum()
                total_beds = data["beds_sold"].sum()
                console.print("\n[bold]Totals:[/bold]")
                console.print(f"   Rooms sold: {total_rooms:,.0f}")
                console.print(f"   Beds sold: {total_beds:,.0f}")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="visitors")
@click.option("--latest", is_flag=True, help="Get the most recent visitor statistics")
@click.option(
    "--market",
    type=click.Choice(
        ["all", "gb", "europe", "north-america", "overseas", "roi", "ni", "total"],
        case_sensitive=False,
    ),
    default="all",
    help="Filter by visitor origin market",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show market summary with derived metrics")
@click.option("--compare", is_flag=True, help="Compare domestic vs external visitors")
def nisra_visitors_cmd(latest, market, output_format, force_refresh, save, summary, compare):
    """NISRA Quarterly Visitor Statistics (Trips, Nights, Expenditure).

    Retrieves quarterly visitor statistics for Northern Ireland from NISRA,
    showing overnight trips, nights spent, and visitor expenditure by market origin.

    Args:
        latest: Get the most recent visitor statistics data
        market: Filter by visitor market (gb, europe, north-america, overseas, roi, ni, total, all)
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        summary: Show summary statistics only
        compare: Compare domestic vs external visitors

    Markets:
        * gb - Great Britain (largest external market)
        * europe - Other Europe (excluding GB and ROI)
        * north-america - North America (USA and Canada)
        * overseas - Other overseas (Asia, Oceania, etc.)
        * roi - Republic of Ireland
        * ni - NI Residents (domestic tourism)
        * total - All markets combined
        * all - Show all markets (default)

    Examples:
        Get latest visitor statistics::

            bolster nisra visitors --latest

        Show market summary with per-trip metrics::

            bolster nisra visitors --latest --summary

        Compare domestic vs external visitors::

            bolster nisra visitors --latest --compare

        Get Great Britain visitors only::

            bolster nisra visitors --latest --market gb

        Save to file::

            bolster nisra visitors --latest --save visitors.csv

    Data Insights:
        - GB is typically the largest external market (~30% of trips, ~38% of spend)
        - ROI visitors growing rapidly (up 32% trips, 68% spend YoY in 2025)
        - NI residents account for ~31% of trips but only ~17% of expenditure
        - External visitors spend 2-4x more per trip than NI residents
        - "Other Overseas" (long-haul) has highest spend per trip (~£540)

    Note:
        Source: https://www.nisra.gov.uk/publications/quarterly-tourism-statistics-publications
    """
    from rich.console import Console
    from rich.table import Table

    console = Console()

    try:
        if not latest and not save:
            console.print("[yellow]Hint: Use --latest to fetch data, or --save to save to file[/yellow]")
            return

        with console.status("[bold green]Downloading NISRA visitor statistics..."):
            data = nisra_visitors.get_latest_visitor_statistics(force_refresh=force_refresh)

        # Market name mapping for filter
        market_map = {
            "gb": "Great Britain",
            "europe": "Other Europe",
            "north-america": "North America",
            "overseas": "Other Overseas",
            "roi": "Republic of Ireland",
            "ni": "NI Residents",
            "total": "Total",
        }

        if compare:
            # Show domestic vs external comparison
            comparison = nisra_visitors.get_domestic_vs_external(data)
            console.print("\n[bold cyan]Domestic vs External Visitors[/bold cyan]\n")

            table = Table(show_header=True, header_style="bold")
            table.add_column("Category")
            table.add_column("Trips", justify="right")
            table.add_column("% Trips", justify="right")
            table.add_column("Expenditure", justify="right")
            table.add_column("% Spend", justify="right")

            for _, row in comparison.iterrows():
                table.add_row(
                    row["category"],
                    f"{row['trips']:,.0f}",
                    f"{row['trips_pct']:.1f}%",
                    f"£{row['expenditure']:.1f}M",
                    f"{row['expenditure_pct']:.1f}%",
                )

            console.print(table)

            # Additional insights
            ni_row = comparison[comparison["category"] == "Domestic (NI)"].iloc[0]
            ext_row = comparison[comparison["category"] == "External"].iloc[0]

            if ni_row["trips"] > 0 and ext_row["trips"] > 0:
                ni_spend_per = ni_row["expenditure"] * 1_000_000 / ni_row["trips"]
                ext_spend_per = ext_row["expenditure"] * 1_000_000 / ext_row["trips"]
                console.print(
                    f"\n[dim]Spend per trip: Domestic £{ni_spend_per:.0f} vs External £{ext_spend_per:.0f}[/dim]"
                )

            return

        if summary:
            # Show market summary with derived metrics
            market_summary = nisra_visitors.get_market_summary(data)
            console.print("\n[bold cyan]Visitor Statistics by Market[/bold cyan]\n")

            table = Table(show_header=True, header_style="bold")
            table.add_column("Market")
            table.add_column("Trips", justify="right")
            table.add_column("% Share", justify="right")
            table.add_column("Expenditure", justify="right")
            table.add_column("£/Trip", justify="right")
            table.add_column("Nights/Trip", justify="right")

            for _, row in market_summary.iterrows():
                table.add_row(
                    row["market"],
                    f"{row['trips']:,.0f}",
                    f"{row['trips_pct']:.1f}%",
                    f"£{row['expenditure']:.1f}M",
                    f"£{row['expenditure_per_trip']:.0f}",
                    f"{row['nights_per_trip']:.1f}",
                )

            console.print(table)

            # Total stats
            total = nisra_visitors.get_total_visitor_statistics(data)
            if total is not None:
                console.print("\n[bold]Totals:[/bold]")
                console.print(f"   Trips: {total['trips']:,.0f}")
                console.print(f"   Nights: {total['nights']:,.0f}")
                console.print(f"   Expenditure: £{total['expenditure']:.1f}M")

            return

        # Filter by market if specified
        if market != "all":
            market_name = market_map.get(market.lower())
            if market_name:
                data = data[data["market"] == market_name]

        console.print("[green]Retrieved visitor statistics successfully[/green]")
        console.print(f"[dim]Period: {data['period'].iloc[0]} to {data['year'].iloc[0]}[/dim]")

        # Show quick stats
        total = data[data["market"] == "Total"]
        if not total.empty:
            t = total.iloc[0]
            console.print("\n[bold]Total Visitors:[/bold]")
            console.print(f"   Trips: {t['trips']:,.0f}")
            console.print(f"   Nights: {t['nights']:,.0f}")
            console.print(f"   Expenditure: £{t['expenditure']:.1f}M")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="migration")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--start-year", type=int, help="Start year for summary statistics")
@click.option("--end-year", type=int, help="End year for summary statistics")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
def nisra_migration_cmd(year, start_year, end_year, output_format, force_refresh, save, summary):
    """NISRA Migration Estimates (Derived from Demographic Components).

    Calculates net migration using the demographic accounting equation:
        Net Migration = Population Change - Natural Change
        Net Migration = ΔPopulation - (Births - Deaths)

    This combines data from:
    - Mid-year population estimates
    - Monthly birth registrations (occurrence data)
    - Historical death registrations

    The demographic equation must hold: Pop(t+1) = Pop(t) + Births - Deaths + Migration

    Args:
        year: Filter data for specific year
        start_year: Start year for data range
        end_year: End year for data range
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        summary: Show summary statistics only

    Examples:
        Get all migration data::

            bolster nisra migration

        Filter for specific year::

            bolster nisra migration --year 2024

        Show summary statistics for 2010-2024::

            bolster nisra migration --start-year 2010 --summary

        Save to file::

            bolster nisra migration --save migration.csv

        Get data as JSON::

            bolster nisra migration --format json

        Force refresh all source data::

            bolster nisra migration --force-refresh

    Data Notes:
        - Coverage: 2011-2024 (limited by historical deaths data)
        - Derived migration includes net effect of international and internal migration
        - Also captures measurement error and timing differences between sources
        - Demographic equation validated for all years (ΔPop = Births - Deaths + Migration)

    Key Findings:
        - 2023: Highest net immigration (+7,225)
        - 2024: Strong immigration continues (+6,107)
        - 2013: Highest net emigration (-2,124)
        - Average 2011-2024: +2,082 per year
        - 9 years with net immigration, 5 with net emigration

    Returns:
        DataFrame with columns:
            - year: Year
            - population_start, population_end: Mid-year population estimates
            - births, deaths: Annual totals
            - natural_change: Births - Deaths
            - population_change: Year-over-year change
            - net_migration: Derived migration estimate
            - migration_rate: Per 1,000 population

    Note:
        Combines three NISRA data sources:
            - Population: https://www.nisra.gov.uk/statistics/people-and-communities/population
            - Births: https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/births
            - Deaths: https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/deaths
    """
    console = Console()

    try:
        with console.status("[bold green]Calculating migration estimates from demographic components..."):
            data = nisra_migration.get_latest_migration(force_refresh=force_refresh)

        # Filter by year if specified
        if year:
            data = nisra_migration.get_migration_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]⚠️  No data found for year {year}[/yellow]")
                return

        console.print("[green]✅ Migration estimates calculated successfully[/green]")
        console.print(f"[cyan]📊 Total years: {len(data)}[/cyan]")

        if not data.empty:
            earliest_year = data["year"].min()
            latest_year = data["year"].max()
            console.print(f"[dim]Period: {earliest_year} to {latest_year}[/dim]")

            # Show validation
            console.print("\n[bold]Validation:[/bold]")
            try:
                nisra_migration.validate_demographic_equation(data)
                console.print("   ✓ Demographic equation validated (ΔPop = Births - Deaths + Migration)")
            except Exception as e:
                console.print(f"   [red]✗ Validation failed: {e}[/red]")

        # Show summary statistics if requested
        if summary:
            stats = nisra_migration.get_migration_summary_statistics(data, start_year=start_year, end_year=end_year)

            period = f"{start_year or data['year'].min()}-{end_year or data['year'].max()}"
            console.print(f"\n[bold]Summary Statistics ({period}):[/bold]")
            console.print(f"   Total years: {stats['total_years']}")
            console.print(f"   Average net migration: {stats['avg_net_migration']:+,.0f}")
            console.print(f"   Average migration rate: {stats['avg_migration_rate']:+.2f} per 1,000")
            console.print(f"   Years with net immigration: {stats['positive_years']}")
            console.print(f"   Years with net emigration: {stats['negative_years']}")
            console.print(f"\n   Peak immigration: {stats['max_immigration_year']} ({stats['max_immigration']:+,})")
            console.print(f"   Peak emigration: {stats['max_emigration_year']} ({stats['max_emigration']:+,})")

            if not save:
                return  # Don't output data if only showing summary

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]❌ Error: Permission denied writing to {save}[/red]")
                console.print("[yellow]💡 Check file permissions or choose a different location[/yellow]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console in requested format
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            # CSV output
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Ensure births, deaths, and population data are available")
        raise click.Abort() from e


@nisra.command(name="index-of-services")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--quarter", help="Filter data for specific quarter (e.g., 'Q1', 'Q2')")
@click.option("--start-year", type=int, help="Start year for summary statistics")
@click.option("--end-year", type=int, help="End year for summary statistics")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--growth", is_flag=True, help="Include year-on-year growth rates")
def nisra_index_of_services_cmd(
    year, quarter, start_year, end_year, output_format, force_refresh, save, summary, growth
):
    """NISRA Index of Services (IOS) - Quarterly Economic Indicator.

    Measures output in Northern Ireland's services sector, including business services,
    wholesale/retail trade, transport, and other services. Seasonally adjusted quarterly
    data from Q1 2005 to present.

    Args:
        year: Filter by specific year
        quarter: Filter by specific quarter (Q1, Q2, Q3, Q4)
        start_year: Start year for filtering
        end_year: End year for filtering
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        summary: Show summary statistics only
        growth: Include year-on-year growth rates

    Examples:
        Get all Index of Services data::

            bolster nisra index-of-services

        Filter for specific year::

            bolster nisra index-of-services --year 2024

        Get specific quarter::

            bolster nisra index-of-services --year 2025 --quarter Q3

        Show summary statistics for 2020-2025::

            bolster nisra index-of-services --start-year 2020 --summary

        Include year-on-year growth rates::

            bolster nisra index-of-services --growth

        Save to file::

            bolster nisra index-of-services --save ios.csv

    Data Notes:
        - Coverage: Q1 2005 - Q3 2025 (quarterly)
        - Seasonally adjusted values
        - Index values (100 = base period)
        - Includes NI and UK comparator data
        - Published ~3 months after quarter end

    Returns:
        DataFrame with columns:
            - date: First day of quarter
            - quarter: Quarter code (Q1, Q2, Q3, Q4)
            - year: Year
            - ni_index: Northern Ireland services index value
            - uk_index: UK services index value
            - ni_growth_rate: YoY % change (if --growth specified)
            - uk_growth_rate: YoY % change (if --growth specified)

    Note:
        Source: NISRA Economic & Labour Market Statistics Branch
        https://www.nisra.gov.uk/statistics/economic-output/index-services
    """
    console = Console()

    try:
        with console.status("[bold green]Fetching Index of Services data..."):
            data = nisra_ios.get_latest_ios(force_refresh=force_refresh)

        # Add growth rates if requested
        if growth:
            data = nisra_ios.get_ios_growth(data)

        # Filter by year and/or quarter if specified
        if year:
            data = nisra_ios.get_ios_by_year(data, year)
            if quarter:
                quarter_num = int(quarter.lstrip("Qq"))
                data = nisra_ios.get_ios_by_quarter(data, quarter_num, year)

        if data.empty:
            console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
            return

        console.print("[green]✅ Index of Services data fetched successfully[/green]")
        console.print(f"[cyan]📊 Total quarters: {len(data)}[/cyan]")

        if not data.empty:
            earliest = data.iloc[0]["quarter_label"]
            latest_q = data.iloc[-1]["quarter_label"]
            console.print(f"[dim]Period: {earliest} to {latest_q}[/dim]")

        # Show summary statistics if requested
        if summary:
            stats = nisra_ios.get_ios_summary_statistics(data, start_year=start_year, end_year=end_year)

            console.print(f"\n[bold]Summary Statistics ({stats['period']}):[/bold]")
            console.print(f"   Total quarters: {stats['quarters_count']}")
            console.print("\n   NI Services Index:")
            console.print(f"     Mean: {stats['ni_mean']:.1f}")
            console.print(f"     Range: {stats['ni_min']:.1f} - {stats['ni_max']:.1f}")
            console.print("\n   UK Services Index:")
            console.print(f"     Mean: {stats['uk_mean']:.1f}")
            console.print(f"     Range: {stats['uk_min']:.1f} - {stats['uk_max']:.1f}")

            if not save:
                return

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="index-of-production")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--quarter", help="Filter data for specific quarter (e.g., 'Q1', 'Q2')")
@click.option("--start-year", type=int, help="Start year for summary statistics")
@click.option("--end-year", type=int, help="End year for summary statistics")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--growth", is_flag=True, help="Include year-on-year growth rates")
def nisra_index_of_production_cmd(
    year, quarter, start_year, end_year, output_format, force_refresh, save, summary, growth
):
    """NISRA Index of Production (IOP) - Quarterly Economic Indicator.

    Measures output in Northern Ireland's production industries, including manufacturing,
    mining, and utilities. Seasonally adjusted quarterly data from Q1 2005 to present.

    Args:
        year: Filter data for specific year
        quarter: Filter data for specific quarter (e.g., 'Q1', 'Q2')
        start_year: Start year for summary statistics
        end_year: End year for summary statistics
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        summary: Show summary statistics only
        growth: Include year-on-year growth rates

    Examples:
        Get all Index of Production data::

            bolster nisra index-of-production

        Filter for specific year::

            bolster nisra index-of-production --year 2024

        Get specific quarter::

            bolster nisra index-of-production --year 2025 --quarter Q3

        Show summary statistics::

            bolster nisra index-of-production --start-year 2020 --summary

        Include growth rates::

            bolster nisra index-of-production --growth

        Save as JSON::

            bolster nisra index-of-production --format json --save iop.json

    Data Notes:
        - Coverage: Q1 2005 - Q3 2025 (quarterly)
        - Seasonally adjusted values
        - Index values (100 = base period)
        - Includes NI and UK comparator data
        - Production industries have faced long-term challenges

    Returns:
        DataFrame with columns:
            - date: First day of quarter
            - quarter: Quarter code (Q1, Q2, Q3, Q4)
            - year: Year
            - ni_index: Northern Ireland production index value
            - uk_index: UK production index value
            - ni_growth_rate: YoY % change (if --growth specified)
            - uk_growth_rate: YoY % change (if --growth specified)

    Note:
        Source: NISRA Economic & Labour Market Statistics Branch
        https://www.nisra.gov.uk/statistics/economic-output/index-production
    """
    console = Console()

    try:
        with console.status("[bold green]Fetching Index of Production data..."):
            data = nisra_iop.get_latest_iop(force_refresh=force_refresh)

        # Add growth rates if requested
        if growth:
            data = nisra_iop.get_iop_growth(data)

        # Filter by year and/or quarter if specified
        if year:
            data = nisra_iop.get_iop_by_year(data, year)
            if quarter:
                quarter_num = int(quarter.lstrip("Qq"))
                data = nisra_iop.get_iop_by_quarter(data, quarter_num, year)

        if data.empty:
            console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
            return

        console.print("[green]✅ Index of Production data fetched successfully[/green]")
        console.print(f"[cyan]📊 Total quarters: {len(data)}[/cyan]")

        if not data.empty:
            earliest = data.iloc[0]["quarter_label"]
            latest_q = data.iloc[-1]["quarter_label"]
            console.print(f"[dim]Period: {earliest} to {latest_q}[/dim]")

        # Show summary statistics if requested
        if summary:
            stats = nisra_iop.get_iop_summary_statistics(data, start_year=start_year, end_year=end_year)

            console.print(f"\n[bold]Summary Statistics ({stats['period']}):[/bold]")
            console.print(f"   Total quarters: {stats['quarters_count']}")
            console.print("\n   NI Production Index:")
            console.print(f"     Mean: {stats['ni_mean']:.1f}")
            console.print(f"     Range: {stats['ni_min']:.1f} - {stats['ni_max']:.1f}")
            console.print("\n   UK Production Index:")
            console.print(f"     Mean: {stats['uk_mean']:.1f}")
            console.print(f"     Range: {stats['uk_min']:.1f} - {stats['uk_max']:.1f}")

            if not save:
                return

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="construction-output")
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--quarter", help="Filter data for specific quarter (e.g., 'Q1', 'Q2')")
@click.option("--start-year", type=int, help="Start year for summary statistics")
@click.option("--end-year", type=int, help="End year for summary statistics")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics only")
@click.option("--growth", is_flag=True, help="Include year-on-year growth rates")
def nisra_construction_output_cmd(
    year, quarter, start_year, end_year, output_format, force_refresh, save, summary, growth
):
    r"""NISRA Construction Output Statistics - Quarterly Economic Indicator.

    Measures volume and value of construction output in Northern Ireland across
    all work, new work, and repair & maintenance. Chained volume measure data
    (base year 2022=100) from Q2 2000 to present.

    Args:
        year: Filter data for specific year
        quarter: Filter data for specific quarter (e.g., 'Q1', 'Q2')
        start_year: Start year for summary statistics
        end_year: End year for summary statistics
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        summary: Show summary statistics only
        growth: Include year-on-year growth rates

    Examples:
        Get all Construction Output data::

            bolster nisra construction-output

        Filter for specific year::

            bolster nisra construction-output --year 2024

        Get specific quarter::

            bolster nisra construction-output --year 2025 --quarter Q2

        Show summary statistics for 2020-2025::

            bolster nisra construction-output --start-year 2020 --summary

        Include year-on-year growth rates::

            bolster nisra construction-output --growth

        Save to file::

            bolster nisra construction-output --save construction.csv

    Data Notes:
        - Coverage: Q2 2000 - Q2 2025 (quarterly)
        - Base year: 2022 = 100 (chained volume measure)
        - All Work: Non-seasonally adjusted (NSA)
        - New Work: Non-seasonally adjusted (NSA)
        - Repair & Maintenance: Seasonally adjusted (SA)
        - Published ~3 months after quarter end

    Returns:
        DataFrame with columns:
            - date: First day of quarter
            - quarter: Quarter code (Q1, Q2, Q3, Q4)
            - year: Year
            - all_work_index: Total construction output index (NSA)
            - new_work_index: New construction work index (NSA)
            - repair_maintenance_index: Repair & maintenance index (SA)
            - \*_yoy_growth: YoY % change (if --growth specified)

    Note:
        Source: NISRA Economic & Labour Market Statistics Branch
        https://www.nisra.gov.uk/statistics/economic-output/construction-output-statistics
    """
    console = Console()

    try:
        with console.status("[bold green]Fetching Construction Output data..."):
            data = nisra_construction.get_latest_construction_output(force_refresh=force_refresh)

        # Add growth rates if requested
        if growth:
            data = nisra_construction.calculate_growth_rates(data)

        # Filter by year and/or quarter if specified
        if year:
            data = nisra_construction.get_construction_by_year(data, year)
            if quarter:
                data = nisra_construction.get_construction_by_quarter(data, quarter, year)

        if data.empty:
            console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
            return

        console.print("[green]✅ Construction Output data fetched successfully[/green]")
        console.print(f"[cyan]📊 Total quarters: {len(data)}[/cyan]")

        if not data.empty:
            earliest = f"{data.iloc[0]['quarter']} {data.iloc[0]['year']}"
            latest_q = f"{data.iloc[-1]['quarter']} {data.iloc[-1]['year']}"
            console.print(f"[dim]Period: {earliest} to {latest_q}[/dim]")

        # Show summary statistics if requested
        if summary:
            stats = nisra_construction.get_summary_statistics(data, start_year=start_year, end_year=end_year)

            console.print(f"\n[bold]Summary Statistics ({stats['period']}):[/bold]")
            console.print(f"   Total quarters: {stats['quarters_count']}")
            console.print("\n   All Work Index:")
            console.print(f"     Mean: {stats['all_work_mean']:.1f}")
            console.print(f"     Range: {stats['all_work_min']:.1f} - {stats['all_work_max']:.1f}")
            console.print("\n   New Work Index:")
            console.print(f"     Mean: {stats['new_work_mean']:.1f}")
            console.print(f"     Range: {stats['new_work_min']:.1f} - {stats['new_work_max']:.1f}")
            console.print("\n   Repair & Maintenance Index:")
            console.print(f"     Mean: {stats['repair_maintenance_mean']:.1f}")
            console.print(f"     Range: {stats['repair_maintenance_min']:.1f} - {stats['repair_maintenance_max']:.1f}")

            if not save:
                return

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="ashe")
@click.option(
    "--metric",
    type=click.Choice(["weekly", "hourly", "annual"], case_sensitive=False),
    default="weekly",
    help="Type of earnings metric (default: weekly)",
)
@click.option(
    "--dimension",
    type=click.Choice(
        [
            "timeseries",
            "geography",
            "sector",
            "real-earnings",
            "real-earnings-change",
            "real-earnings-index",
            "occupation-change",
            "industry-change",
            "pay-distribution",
            "pay-distribution-by-classification",
            "headline",
            "lgd",
            "sector-table",
        ],
        case_sensitive=False,
    ),
    help="Data dimension to retrieve",
)
@click.option(
    "--basis",
    type=click.Choice(["workplace", "residence"], case_sensitive=False),
    default="workplace",
    help="Geographic basis (for geography and lgd dimensions only)",
)
@click.option("--year", type=int, help="Filter data for specific year")
@click.option(
    "--release-year",
    type=int,
    help="Release to read (default: latest). Raises if that release's file is not published; never substitutes another",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--growth", is_flag=True, help="Include year-on-year growth rates (timeseries only)")
def nisra_ashe_cmd(metric, dimension, basis, year, release_year, output_format, force_refresh, save, growth):
    """NISRA Annual Survey of Hours and Earnings (ASHE) - Employee Earnings Statistics.

    Annual survey measuring employee earnings in Northern Ireland across multiple dimensions
    including employment type, sector, geography, occupation, and industry. Data from April
    of each year, published in October.

    Args:
        metric: Type of earnings metric (weekly, hourly, or annual)
        dimension: Data dimension (timeseries, geography, sector, real-earnings, real-earnings-change, real-earnings-index, occupation-change, industry-change, pay-distribution, pay-distribution-by-classification, headline, lgd, sector-table)
        basis: Geographic basis (workplace or residence, for geography and lgd dimensions only)
        year: Filter data for specific year
        release_year: Release to read for every dimension but timeseries (default: latest)
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)
        growth: Include year-on-year growth rates (timeseries only)

    Examples:
        Get weekly earnings timeseries (1997-2025)::

            bolster nisra ashe

        Get hourly earnings timeseries::

            bolster nisra ashe --metric hourly

        Get annual earnings timeseries::

            bolster nisra ashe --metric annual

        Get geographic earnings by workplace::

            bolster nisra ashe --dimension geography

        Get geographic earnings by residence::

            bolster nisra ashe --dimension geography --basis residence

        Get public vs private sector comparison::

            bolster nisra ashe --dimension sector

        Mean and median pay by sex and work pattern, with CVs (headline results)::

            bolster nisra ashe --dimension headline

        Earnings by Local Government District for every sex and work pattern (ODS Table 7/8)::

            bolster nisra ashe --dimension lgd --basis residence

        Public vs private sector in NI for every sex and work pattern (ODS Table 13)::

            bolster nisra ashe --dimension sector-table

        Read an earlier release (the figure-workbook dimensions have no 2026 file)::

            bolster nisra ashe --dimension geography --release-year 2025

        Include year-on-year growth rates::

            bolster nisra ashe --growth

        Filter for specific year::

            bolster nisra ashe --year 2025

        Save to file::

            bolster nisra ashe --save earnings.csv --format csv

    Data Notes:
        - Coverage: April 1997 - latest release (annual, timeseries)
        - Annual earnings: 1999 - latest release
        - Sector breakdown (Figure 5): 2005 - 2025; headline, lgd and sector-table: 2021/2022 onwards
        - The figure-workbook dimensions (geography, sector, real-earnings*, *-change, pay-distribution*)
          read ASHE-<year>-linked.xlsx, which NISRA did not publish for 2026: they fail with an error
          naming the year rather than returning another year; use --release-year 2025 for those
        - Reference period: April of each year
        - Published: October each year
        - Base: Employee jobs in Northern Ireland (not self-employed)

    Metrics:
        - weekly: Median gross weekly earnings (£)
        - hourly: Median hourly earnings excluding overtime (£)
        - annual: Median annual earnings (£)

    Dimensions:
        - timeseries: Historical trends by work pattern (Full-time/Part-time/All)
        - geography: Earnings by 11 Local Government Districts
        - sector: Public vs Private sector comparison (NI & UK, full-time median, Figure 5)
        - headline: Mean, median, percentiles and CVs by sex and work pattern for 11 measures
        - lgd: Earnings by Local Government District, every sex and work pattern (ODS Table 7/8)
        - sector-table: Public vs Private sector in NI, every sex and work pattern (ODS Table 13)

    Returns:
        DataFrame with different columns depending on dimension:

        Timeseries:
            - year: Year
            - work_pattern: Full-time, Part-time, or All
            - median_*_earnings: Median earnings (£)
            - earnings_yoy_growth: YoY % change (if --growth specified)

        Geography:
            - year: Year
            - lgd: Local Government District name
            - basis: workplace or residence
            - work_pattern: Full-time
            - median_weekly_earnings: Median weekly earnings (£)

        Sector:
            - year: Year
            - location: Northern Ireland or United Kingdom
            - sector: Public or Private
            - work_pattern: Full-time
            - median_weekly_earnings: Median weekly earnings (£)

        Headline / lgd / sector-table:
            - year, measure, sex, work_pattern (plus basis, lgd_code, lgd or sector)
            - jobs_thousands, median, mean, annual % changes, p10-p90
            - jobs_cv, median_cv, mean_cv: coefficients of variation

    Note:
        Source: NISRA Economic & Labour Market Statistics Branch
        https://www.nisra.gov.uk/statistics/work-pay-and-benefits/annual-survey-hours-and-earnings
    """
    console = Console()

    try:
        # Determine what data to fetch
        if dimension == "geography":
            with console.status(f"[bold green]Fetching ASHE geographic earnings ({basis})..."):
                data = nisra_ashe.get_latest_ashe_geography(basis=basis, force_refresh=force_refresh, year=release_year)
        elif dimension == "sector":
            with console.status("[bold green]Fetching ASHE sector earnings..."):
                data = nisra_ashe.get_latest_ashe_sector(force_refresh=force_refresh, year=release_year)
        elif dimension == "real-earnings":
            with console.status("[bold green]Fetching ASHE real earnings (Figure 2)..."):
                data = nisra_ashe.get_real_earnings(force_refresh=force_refresh, year=release_year)
        elif dimension == "real-earnings-change":
            with console.status("[bold green]Fetching ASHE real earnings change by pattern (Figure 3)..."):
                data = nisra_ashe.get_real_earnings_change_by_pattern(force_refresh=force_refresh, year=release_year)
        elif dimension == "real-earnings-index":
            with console.status("[bold green]Fetching ASHE real earnings index by sector (Figure 6)..."):
                data = nisra_ashe.get_real_earnings_index_by_sector(force_refresh=force_refresh, year=release_year)
        elif dimension == "occupation-change":
            with console.status("[bold green]Fetching ASHE earnings change by occupation (Figure 7)..."):
                data = nisra_ashe.get_annual_change_by_occupation(force_refresh=force_refresh, year=release_year)
        elif dimension == "industry-change":
            with console.status("[bold green]Fetching ASHE earnings change by industry (Figure 8)..."):
                data = nisra_ashe.get_annual_change_by_industry(force_refresh=force_refresh, year=release_year)
        elif dimension == "pay-distribution":
            with console.status("[bold green]Fetching ASHE pay distribution timeseries (Figure 11)..."):
                data = nisra_ashe.get_pay_distribution_timeseries(force_refresh=force_refresh, year=release_year)
        elif dimension == "pay-distribution-by-classification":
            with console.status("[bold green]Fetching ASHE pay distribution by classification (Figure 12)..."):
                data = nisra_ashe.get_pay_distribution_by_classification(force_refresh=force_refresh, year=release_year)
        elif dimension == "headline":
            with console.status("[bold green]Fetching ASHE headline results..."):
                data = nisra_ashe.get_ashe_headline_results(year=release_year, force_refresh=force_refresh)
        elif dimension == "lgd":
            with console.status(f"[bold green]Fetching ASHE earnings by LGD ({basis})..."):
                data = nisra_ashe.get_ashe_lgd_earnings(year=release_year, basis=basis, force_refresh=force_refresh)
        elif dimension == "sector-table":
            with console.status("[bold green]Fetching ASHE public/private sector earnings..."):
                data = nisra_ashe.get_ashe_sector_earnings(year=release_year, force_refresh=force_refresh)
        else:
            # Default to timeseries
            with console.status(f"[bold green]Fetching ASHE {metric} earnings..."):
                data = nisra_ashe.get_latest_ashe_timeseries(metric=metric, force_refresh=force_refresh)

            # Add growth rates if requested (only for timeseries)
            if growth:
                data = nisra_ashe.calculate_growth_rates(data)

        # Filter by year if specified
        if year:
            data = nisra_ashe.get_earnings_by_year(data, year)

        if data.empty:
            console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
            return

        console.print("[green]✅ ASHE data fetched successfully[/green]")
        console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not data.empty and "year" in data.columns:
            years = data["year"].unique()
            console.print(f"[dim]Years: {min(years)} - {max(years)}[/dim]")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="composite-index")
@click.option(
    "--dimension",
    type=click.Choice(["indices", "contributions", "all"], case_sensitive=False),
    default="indices",
    help="Which dimension to retrieve (default: indices)",
)
@click.option("--table", "table_deprecated", hidden=True, default=None)
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--quarter", type=int, help="Filter data for specific quarter (1-4)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_composite_index_cmd(dimension, table_deprecated, year, quarter, output_format, force_refresh, save):
    """NISRA Northern Ireland Composite Economic Index (NICEI) - Experimental Economic Indicator.

    Quarterly measure of NI economic performance tracking five key sectors:
    Services, Production, Construction, Agriculture, and Public Sector.
    Base period 2022=100, quarterly data from Q1 2006 to present.

    Args:
        dimension: Which dimension to retrieve (indices, contributions, or all)
        table_deprecated: Deprecated alias for --dimension (use --dimension instead)
        year: Filter data for specific year
        quarter: Filter data for specific quarter (1-4)
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)

    Examples:
        Get latest NICEI indices::

            bolster nisra composite-index

        Get sector contributions to quarterly change::

            bolster nisra composite-index --dimension contributions

        Get all dimensions::

            bolster nisra composite-index --dimension all

        Filter for specific year::

            bolster nisra composite-index --year 2024

        Get specific quarter::

            bolster nisra composite-index --year 2025 --quarter 2

        Save to file::

            bolster nisra composite-index --save nicei.csv

    Data Notes:
        - Coverage: Q1 2006 - Q2 2025 (quarterly)
        - Base period: 2022 = 100
        - Experimental statistic subject to revision
        - Published ~3 months after quarter end
        - Not seasonally adjusted

    Tables:
        indices: NICEI and component indices by quarter (Table 1)
            • Overall NICEI, private/public sector breakdowns
            • Sectoral indices: Services, Production, Construction, Agriculture
            • Quarterly time series from Q1 2006

        contributions: Sector contributions to quarterly change (Table 11)
            • How much each sector contributed to NICEI quarterly change
            • Percentage point contributions
            • Identifies main drivers of economic growth/decline

        all: All available tables

    Returns:
        DataFrame with columns varying by table type:
            - date: Quarter start date
            - quarter: Quarter (Q1-Q4)
            - year: Year
            - Various index/contribution columns depending on table

    Note:
        Source: NISRA Economic & Labour Market Statistics Branch
        https://www.nisra.gov.uk/statistics/economic-output-statistics/ni-composite-economic-index
    """
    console = Console()

    if table_deprecated is not None:
        click.echo("Warning: --table is deprecated, use --dimension instead", err=True)
        dimension = table_deprecated

    try:
        with console.status("[bold green]Fetching NICEI data..."):
            if dimension in ("indices", "all"):
                indices_data = nisra_composite.get_latest_nicei(force_refresh=force_refresh)
            if dimension in ("contributions", "all"):
                contrib_data = nisra_composite.get_latest_nicei_contributions(force_refresh=force_refresh)

        # Apply filters
        if dimension == "indices":
            data = indices_data
            if year:
                data = nisra_composite.get_nicei_by_year(data, year)
                if quarter:
                    data = nisra_composite.get_nicei_by_quarter(data, year, quarter)
        elif dimension == "contributions":
            data = contrib_data
            if year:
                data = data[data["year"] == year]
                if quarter:
                    data = data[data["quarter"] == quarter]
        else:  # all
            # For 'all', we'll use a dict like labour_market does
            data = {"indices": indices_data, "contributions": contrib_data}
            if year:
                data["indices"] = nisra_composite.get_nicei_by_year(data["indices"], year)
                data["contributions"] = data["contributions"][data["contributions"]["year"] == year]
                if quarter:
                    data["indices"] = nisra_composite.get_nicei_by_quarter(data["indices"], year, quarter)
                    data["contributions"] = data["contributions"][data["contributions"]["quarter"] == quarter]

        # Check for empty results
        if not isinstance(data, dict):
            if data.empty:
                console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
                return
        else:
            if all(df.empty for df in data.values()):
                console.print("[yellow]⚠️  No data found for the specified filters[/yellow]")
                return

        # Display success message
        if isinstance(data, dict):
            console.print("[green]✅ Retrieved all dimensions successfully[/green]")
            total_records = sum(len(df) for df in data.values())
            console.print(f"[cyan]📊 Total records: {total_records}[/cyan]")
            for dim_name, df in data.items():
                console.print(f"   • {dim_name}: {len(df)} records")
        else:
            console.print(f"[green]✅ Retrieved {dimension} dimension successfully[/green]")
            console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not isinstance(data, dict) and not data.empty:
            years = data["year"].unique()
            console.print(f"[dim]Years: {min(years)} - {max(years)}[/dim]")

        # Handle file saving
        if save:
            try:
                if isinstance(data, dict):
                    # Save each dimension to a separate file
                    for dim_name, df in data.items():
                        filename = (
                            f"{save.rsplit('.', 1)[0]}_{dim_name}.{save.rsplit('.', 1)[-1] if '.' in save else 'csv'}"
                        )
                        if output_format == "json" or filename.endswith(".json"):
                            df.to_json(filename, orient="records", date_format="iso", indent=2)
                        else:
                            df.to_csv(filename, index=False)
                        console.print(f"[green]💾 Saved {dim_name} to: {filename}[/green]")
                else:
                    # Save single dimension
                    if output_format == "json" or save.endswith(".json"):
                        data.to_json(save, orient="records", date_format="iso", indent=2)
                    else:
                        data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if isinstance(data, dict):
            for dim_name, df in data.items():
                console.print(f"\n[bold]{dim_name.upper()}:[/bold]")
                if output_format == "json":
                    click.echo(df.to_json(orient="records", date_format="iso", indent=2))
                else:
                    click.echo(df.to_csv(index=False), nl=False)
        else:
            if output_format == "json":
                click.echo(data.to_json(orient="records", date_format="iso", indent=2))
            else:
                click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="wellbeing")
@click.option(
    "--dimension",
    type=click.Choice(["personal", "loneliness", "self-efficacy", "summary"], case_sensitive=False),
    default="personal",
    help="Which dimension to retrieve (default: personal)",
)
@click.option("--metric", "metric_deprecated", hidden=True, default=None)
@click.option("--year", type=str, help="Filter data for specific year (format: 2024/25)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_wellbeing_cmd(dimension, metric_deprecated, year, output_format, force_refresh, save):
    """NISRA Individual Wellbeing Statistics.

    Retrieves individual wellbeing statistics for Northern Ireland, measuring
    subjective wellbeing across the population aged 16 and over.

    Args:
        dimension: Which dimension to retrieve (personal, loneliness, self-efficacy, or summary)
        metric_deprecated: Deprecated alias for --dimension (use --dimension instead)
        year: Filter data for specific year (format: 2024/25)
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)

    Dimensions (personal, loneliness, self-efficacy, summary):
        personal - ONS4 measures (Life Satisfaction, Worthwhile, Happiness, Anxiety);
        scores 0-10 (higher is better, except Anxiety).
        loneliness - Proportion feeling lonely at least some of the time.
        self-efficacy - Mean self-efficacy scores (range 5-25).
        summary - Combined latest values for all measures.

    Examples:
        Get personal wellbeing (ONS4 measures)::

            bolster nisra wellbeing

        Get loneliness statistics::

            bolster nisra wellbeing --dimension loneliness

        Get summary of all dimensions for latest year::

            bolster nisra wellbeing --dimension summary

        Filter for a specific year::

            bolster nisra wellbeing --year "2023/24"

        Save to file::

            bolster nisra wellbeing --save wellbeing.csv

    Data Notes:
        - Personal wellbeing: Annual from 2014/15 to present
        - Loneliness: Annual from 2017/18 to present
        - Self-efficacy: Annual from 2014/15 to present
        - COVID-19 Note: 2020/21 shows increased anxiety and loneliness

    Returns:
        DataFrame with columns (for personal metric):
            - year: Financial year (e.g., "2024/25")
            - life_satisfaction: Mean score 0-10 (higher is better)
            - worthwhile: Mean score 0-10 (higher is better)
            - happiness: Mean score 0-10 (higher is better)
            - anxiety: Mean score 0-10 (lower is better)

    Note:
        Source: https://www.nisra.gov.uk/statistics/wellbeing/individual-wellbeing-northern-ireland
    """
    console = Console()

    if metric_deprecated is not None:
        click.echo("Warning: --metric is deprecated, use --dimension instead", err=True)
        dimension = metric_deprecated

    try:
        with console.status("[bold green]Downloading latest NISRA wellbeing data..."):
            if dimension == "personal":
                data = nisra_wellbeing.get_latest_personal_wellbeing(force_refresh=force_refresh)
            elif dimension == "loneliness":
                data = nisra_wellbeing.get_latest_loneliness(force_refresh=force_refresh)
            elif dimension == "self-efficacy":
                data = nisra_wellbeing.get_latest_self_efficacy(force_refresh=force_refresh)
            elif dimension == "summary":
                data = nisra_wellbeing.get_wellbeing_summary(force_refresh=force_refresh)

        # Filter by year if specified
        if year and dimension == "personal":
            data = nisra_wellbeing.get_personal_wellbeing_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]⚠️  No data found for year {year}[/yellow]")
                return
        elif year and dimension != "summary":
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]⚠️  No data found for year {year}[/yellow]")
                return

        console.print(f"[green]✅ Retrieved {dimension} wellbeing data successfully[/green]")
        console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not data.empty:
            years = data["year"].unique()
            if len(years) > 1:
                console.print(f"[dim]Years: {years[0]} - {years[-1]}[/dim]")
            else:
                console.print(f"[dim]Year: {years[0]}[/dim]")

            # Show summary based on dimension type
            if dimension == "personal":
                latest_row = data.iloc[-1]
                console.print("\n[bold]Latest Values:[/bold]")
                console.print(f"   Life Satisfaction: {latest_row['life_satisfaction']:.1f}/10")
                console.print(f"   Worthwhile: {latest_row['worthwhile']:.1f}/10")
                console.print(f"   Happiness: {latest_row['happiness']:.1f}/10")
                console.print(f"   Anxiety: {latest_row['anxiety']:.1f}/10 (lower is better)")
            elif dimension == "loneliness":
                latest_row = data.iloc[-1]
                console.print("\n[bold]Latest Values:[/bold]")
                console.print(f"   Lonely (some of time): {latest_row['lonely_some_of_time']:.1%}")
            elif dimension == "self-efficacy":
                latest_row = data.iloc[-1]
                console.print("\n[bold]Latest Values:[/bold]")
                console.print(f"   Self-efficacy mean: {latest_row['self_efficacy_mean']:.1f}/25")
            elif dimension == "summary":
                row = data.iloc[0]
                console.print("\n[bold]Wellbeing Summary:[/bold]")
                console.print(f"   Life Satisfaction: {row['life_satisfaction']:.1f}/10")
                console.print(f"   Worthwhile: {row['worthwhile']:.1f}/10")
                console.print(f"   Happiness: {row['happiness']:.1f}/10")
                console.print(f"   Anxiety: {row['anxiety']:.1f}/10")
                console.print(f"   Lonely (some of time): {row['lonely_some_of_time']:.1%}")
                console.print(f"   Self-efficacy: {row['self_efficacy_mean']:.1f}/25")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            console.print("\n[bold]Data:[/bold]")
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="cancer-waiting-times")
@click.option(
    "--target",
    type=click.Choice(["14-day", "31-day", "62-day", "referrals"], case_sensitive=False),
    default="31-day",
    help="Waiting time target to retrieve (default: 31-day)",
)
@click.option(
    "--dimension",
    type=click.Choice(["trust", "tumour"], case_sensitive=False),
    default="trust",
    help="Data dimension: by HSC Trust or by Tumour Site (default: trust)",
)
@click.option("--year", type=int, help="Filter data for specific year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show NI-wide summary instead of raw data")
def nisra_cancer_cmd(target, dimension, year, output_format, force_refresh, save, summary):
    """NISRA Cancer Waiting Times Statistics.

    Retrieves cancer waiting times performance data for Northern Ireland from the
    Department of Health, tracking progress against ministerial targets.

    Targets: 14-day (urgent breast referrals), 31-day (decision to treat),
    62-day (urgent GP referral), referrals (monthly breast volumes).
    Dimensions: trust (HSC Trust breakdown) or tumour (tumour site breakdown).

    Examples::

        bolster nisra cancer-waiting-times
        bolster nisra cancer-waiting-times --target 62-day --dimension tumour
        bolster nisra cancer-waiting-times --target 14-day
        bolster nisra cancer-waiting-times --year 2024 --summary
        bolster nisra cancer-waiting-times --save cancer.csv

    Key insights (as of 2025): 31-day target NI at ~90%; 62-day collapsed to ~32%;
    14-day breast dropped from 77% (2020) to 17% (2025). Data from Q1 2008 to present.

    Source: https://www.health-ni.gov.uk/articles/cancer-waiting-times
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA cancer waiting times data..."):
            # Select appropriate data source based on target and dimension
            if target == "14-day":
                data = nisra_cancer.get_latest_14_day_breast(force_refresh=force_refresh)
                target_label = "14-day Breast"
            elif target == "referrals":
                data = nisra_cancer.get_latest_breast_referrals(force_refresh=force_refresh)
                target_label = "Breast Referrals"
            elif target == "31-day":
                if dimension == "tumour":
                    data = nisra_cancer.get_latest_31_day_by_tumour(force_refresh=force_refresh)
                    target_label = "31-day by Tumour Site"
                else:
                    data = nisra_cancer.get_latest_31_day_by_trust(force_refresh=force_refresh)
                    target_label = "31-day by HSC Trust"
            elif target == "62-day":
                if dimension == "tumour":
                    data = nisra_cancer.get_latest_62_day_by_tumour(force_refresh=force_refresh)
                    target_label = "62-day by Tumour Site"
                else:
                    data = nisra_cancer.get_latest_62_day_by_trust(force_refresh=force_refresh)
                    target_label = "62-day by HSC Trust"

        # Filter by year if specified
        if year:
            data = nisra_cancer.get_data_by_year(data, year)
            if data.empty:
                console.print(f"[yellow]⚠️  No data found for year {year}[/yellow]")
                return

        # Get NI-wide summary if requested (not for referrals)
        if summary and target != "referrals":
            data = nisra_cancer.get_ni_wide_performance(data)

        console.print(f"[green]✅ Retrieved {target_label} data successfully[/green]")
        console.print(f"[cyan]📊 Total records: {len(data)}[/cyan]")

        if not data.empty:
            years = sorted(data["year"].unique())
            if len(years) > 1:
                console.print(f"[dim]Years: {years[0]} - {years[-1]}[/dim]")
            else:
                console.print(f"[dim]Year: {years[0]}[/dim]")

            # Show summary statistics
            if target == "referrals":
                latest_year = data["year"].max()
                latest_data = data[data["year"] == latest_year]
                total_referrals = latest_data["total_referrals"].sum()
                urgent_referrals = latest_data["urgent_referrals"].sum()
                console.print(f"\n[bold]Latest Year ({latest_year}) Summary:[/bold]")
                console.print(f"   Total Referrals: {total_referrals:,.0f}")
                console.print(f"   Urgent Referrals: {urgent_referrals:,.0f}")
                console.print(f"   Urgent Rate: {urgent_referrals / total_referrals:.1%}")
            else:
                # Performance summary
                valid_data = data.dropna(subset=["performance_rate"])
                valid_data = valid_data[valid_data["total"] > 0]
                if not valid_data.empty:
                    latest_year = valid_data["year"].max()
                    latest_data = valid_data[valid_data["year"] == latest_year]
                    total_patients = latest_data["total"].sum()
                    within_target = latest_data["within_target"].sum()
                    overall_rate = within_target / total_patients if total_patients > 0 else 0

                    console.print(f"\n[bold]Latest Year ({latest_year}) Summary:[/bold]")
                    console.print(f"   Total Patients: {total_patients:,.0f}")
                    console.print(f"   Within Target: {within_target:,.0f}")
                    console.print(f"   Performance Rate: {overall_rate:.1%}")

                    # Show target status
                    target_threshold = 0.95
                    if overall_rate >= target_threshold:
                        console.print("   [green]✅ Meeting 95% target[/green]")
                    else:
                        gap = (target_threshold - overall_rate) * 100
                        console.print(f"   [red]❌ {gap:.1f}pp below 95% target[/red]")

        # Handle file saving
        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        # Output to console
        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            console.print("\n[bold]Data:[/bold]")
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="diagnostic-waiting-times")
@click.option("--trust", help="Filter by HSC Trust name (e.g. Belfast)")
@click.option("--year", type=int, help="Filter data for a specific calendar year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save output to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Bypass the on-disk PxStat cache and re-download")
def nisra_diagnostic_waiting_times_cmd(trust, year, output_format, save, force_refresh):  # pragma: no cover
    """NISRA Diagnostic Waiting Times Statistics.

    Quarterly diagnostic waiting times for Northern Ireland, by HSC Trust and
    category of test (Imaging, Endoscopy, Physiological measurements).

    Waiting bands: total, 0–9 weeks, >9 weeks, >26 weeks.
    Data coverage: Q4 2007/08 to present.

    Examples::

        bolster nisra diagnostic-waiting-times
        bolster nisra diagnostic-waiting-times --trust Belfast
        bolster nisra diagnostic-waiting-times --year 2023
        bolster nisra diagnostic-waiting-times --format json
        bolster nisra diagnostic-waiting-times --save dwt.csv

    Source: https://www.health-ni.gov.uk/articles/diagnostic-waiting-times
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading latest NISRA diagnostic waiting times data..."):
            data = nisra_diagnostic.get_latest_diagnostic_waiting_times(
                trust=trust,
                year=year,
                force_refresh=force_refresh,
            )

        console.print(f"[green]✅ Retrieved {len(data):,} records[/green]")

        if not data.empty:
            years = sorted(data["year"].unique())
            if len(years) > 1:
                console.print(f"[dim]Years: {years[0]} – {years[-1]}[/dim]")
            else:
                console.print(f"[dim]Year: {years[0]}[/dim]")

            # Show latest quarter summary
            latest_quarter = data["quarter"].max()
            latest = data[data["quarter"] == latest_quarter]
            total = latest["total_waiting"].sum()
            over_9 = latest["over_9_weeks"].sum()
            over_26 = latest["over_26_weeks"].sum()
            console.print(f"\n[bold]Latest Quarter ({latest_quarter}) — NI total:[/bold]")
            console.print(f"   Total waiting: {total:,.0f}")
            if total > 0:
                console.print(f"   Over 9 weeks:  {over_9:,.0f} ({over_9 / total:.1%})")
                console.print(f"   Over 26 weeks: {over_26:,.0f} ({over_26 / total:.1%})")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]💾 Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]❌ Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            console.print("\n[bold]Data:[/bold]")
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try with --trust to limit the data volume")
        raise click.Abort() from e


@nisra.command(name="emergency-care")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--trust", help="Filter by HSC Trust name (e.g. Belfast)")
@click.option(
    "--type",
    "attendance_type",
    type=click.Choice(["1", "2", "3"], case_sensitive=False),
    help="Filter by attendance type (1=major A&E, 2=single specialty, 3=MIU/UTC)",
)
@click.option("--year", type=int, help="Filter data for a specific calendar year")
@click.option("--save", help="Save output to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def nisra_emergency_care_cmd(output_format, trust, attendance_type, year, save, force_refresh):
    """NISRA Emergency Care Waiting Times Statistics.

    Monthly A&E performance data for Northern Ireland measuring the 4-hour
    target (95% of attendances seen, treated, admitted or discharged within
    4 hours). Data by hospital department and HSC Trust, April 2008 to present.

    Attendance Types:
        Type 1 - Major A&E departments (full A&E)
        Type 2 - Single specialty emergency departments
        Type 3 - Minor injury units and urgent treatment centres

    HSC Trusts:
        Belfast, Northern, South Eastern, Southern, Western

    Examples:
    ---------
    Get all data as CSV::

        bolster nisra emergency-care

    Get Type 1 performance for Belfast Trust::

        bolster nisra emergency-care --type 1 --trust Belfast

    Get 2024 data as JSON::

        bolster nisra emergency-care --year 2024 --format json

    Save to file::

        bolster nisra emergency-care --save emergency.csv

    Key Insights (as of 2026)
    -------------------------
    - 4-hour target (95%): NI performance has declined significantly since 2008
    - Type 1 performance well below target; Type 3 minor injury units perform best
    - Belfast RVH and Altnagelvin consistently the busiest Type 1 sites

    Source
    ------
    https://www.health-ni.gov.uk/articles/emergency-care-waiting-times
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading emergency care waiting times data..."):
            data = nisra_emergency.get_latest_data(force_refresh=force_refresh)

        if trust:
            trust_filter = trust.strip()
            filtered = data[data["trust"].str.contains(trust_filter, case=False, na=False)]
            if filtered.empty:
                console.print(f"[yellow]No data found for trust matching '{trust_filter}'[/yellow]")
                available = sorted(data["trust"].unique())
                console.print(f"[dim]Available trusts: {', '.join(available)}[/dim]")
                return
            data = filtered

        if attendance_type:
            type_label = f"Type {attendance_type}"
            data = data[data["attendance_type"] == type_label]
            if data.empty:
                console.print(f"[yellow]No data found for {type_label}[/yellow]")
                return

        if year:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[green]Retrieved {len(data):,} records[/green]")

        if not data.empty:
            min_year = int(data["year"].min())
            max_year = int(data["year"].max())
            console.print(f"[dim]Years: {min_year} - {max_year}[/dim]")
            avg_pct = data["pct_within_4hrs"].mean()
            console.print(f"[dim]Average pct within 4hrs: {avg_pct:.1%}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        elif output_format == "table":
            from rich.table import Table

            table = Table(title="Emergency Care Waiting Times")
            for col in data.columns:
                table.add_column(col)
            for _, row in data.head(50).iterrows():
                table.add_row(*[str(v) for v in row])
            console.print(table)
            if len(data) > 50:
                console.print(f"[dim]... and {len(data) - 50:,} more rows (use --save to get all)[/dim]")
        else:
            console.print("\n[bold]Data:[/bold]")
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        raise click.Abort() from e


@nisra.command(name="elective-waiting-times")
@click.option(
    "--type",
    "waiting_type",
    type=click.Choice(["all", "inpatient_day_case", "outpatient"], case_sensitive=False),
    default="all",
    help="Series to retrieve: all (default), inpatient_day_case, or outpatient",
)
@click.option("--trust", help="Filter by HSC Trust name (e.g. Belfast)")
@click.option("--year", type=int, help="Filter data for a specific calendar year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save output to file (specify filename)")
def nisra_elective_waiting_times_cmd(waiting_type, trust, year, output_format, force_refresh, save):
    r"""NISRA Elective/Outpatient Waiting Times Statistics.

    \b
    Two quarterly series from the Department of Health NI:

      inpatient_day_case  Patients waiting for inpatient/day case admission,
                          by weeks-waited band, specialty, and HSC Trust.
                          Data from Q1 2007-08 (June 2007) to present.

      outpatient          Referrals waiting for an outpatient appointment,
                          by weeks-waited band, specialty, and HSC Trust.
                          Data from Q1 2008-09 (June 2008) to present.

    \b
    HSC Trusts: Belfast, Northern, South Eastern, Southern, Western

    \b
    Examples::

        bolster nisra elective-waiting-times
        bolster nisra elective-waiting-times --type outpatient
        bolster nisra elective-waiting-times --trust Belfast --year 2024
        bolster nisra elective-waiting-times --type inpatient_day_case --save inpatient.csv
        bolster nisra elective-waiting-times --format json

    \b
    Key insights (as of 2025): over 400,000 outpatient referrals waiting;
    median outpatient wait exceeding 43 weeks; inpatient waits exceeding
    104 weeks visible across multiple specialties and trusts.

    \b
    Sources:
        https://www.health-ni.gov.uk/articles/inpatient-waiting-times
        https://www.health-ni.gov.uk/articles/outpatient-waiting-times
    """
    from rich.console import Console

    from bolster.data_sources.health_ni import elective_waiting_times as ewt

    console = Console()

    try:
        with console.status("[bold green]Downloading latest elective waiting times data..."):
            data = ewt.get_latest_elective_waiting_times(force_refresh=force_refresh)

        # Filter by waiting_type
        if waiting_type != "all":
            data = data[data["waiting_type"] == waiting_type]
            if data.empty:
                console.print(f"[yellow]No data found for waiting_type='{waiting_type}'[/yellow]")
                return

        # Filter by trust
        if trust:
            data = data[data["trust"].str.contains(trust, case=False, na=False)]
            if data.empty:
                console.print(f"[yellow]No data found for trust matching '{trust}'[/yellow]")
                return

        # Filter by year
        if year:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[green]Retrieved {len(data):,} records[/green]")

        if not data.empty:
            min_year = int(data["year"].min())
            max_year = int(data["year"].max())
            console.print(f"[dim]Years: {min_year} - {max_year}[/dim]")
            total_waiting = data["patients_waiting"].sum()
            console.print(f"[dim]Total patient-band records: {total_waiting:,.0f}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Data saved to: {save}[/green]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            console.print("\n[bold]Data:[/bold]")
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="hospital-activity")
@click.option(
    "--dataset",
    type=click.Choice(["specialty", "treatment-function", "independent", "theatres"], case_sensitive=False),
    default="specialty",
    show_default=True,
    help="specialty: long-run bed activity by legacy specialty. treatment-function: encompass-era bed "
    "activity by Treatment Function Code. independent: independent-sector activity. "
    "theatres: operating theatre case throughput.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_hospital_activity_cmd(dataset, output_format, force_refresh, save):
    r"""Inpatient and Day Case Activity in Northern Ireland.

    \b
    Annual Department of Health (DoH) / NISRA Hospital Activity Information
    Branch (HAIB) publication covering hospital bed activity, independent-
    sector activity and theatre usage -- distinct from elective-waiting-times,
    which covers patients queued for treatment rather than activity once
    admitted. Published as separate workbooks per breakdown, 2016/17 to
    present (2023/24 to present for treatment-function).

    Examples:
        Long-run bed activity by specialty::

            bolster nisra hospital-activity

        Encompass-era bed activity by Treatment Function Code::

            bolster nisra hospital-activity --dataset treatment-function

        Operating theatre throughput, saved as JSON::

            bolster nisra hospital-activity --dataset theatres --format json --save theatres.json

    Source:
        https://www.health-ni.gov.uk/articles/inpatient-and-day-case-activity
    """
    from bolster.data_sources.health_ni import hospital_activity as ha

    console = Console()

    getters = {
        "specialty": ha.get_bed_activity_by_specialty,
        "treatment-function": ha.get_bed_activity_by_treatment_function,
        "independent": ha.get_independent_sector_activity,
        "theatres": ha.get_theatre_usage,
    }

    try:
        with console.status(f"[bold green]Downloading hospital activity data ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]Hospital activity data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="health-visiting-reviews")
@click.option(
    "--dataset",
    type=click.Choice(["outcomes", "quarterly", "outcomes-series", "quarterly-series"], case_sensitive=False),
    default="outcomes",
    show_default=True,
    help="outcomes: reviews by outcome for NI and each Trust in one release year. quarterly: NI proportion "
    "of reviews on time by quarter in one release. outcomes-series / quarterly-series: every release stitched.",
)
@click.option(
    "--year",
    type=int,
    default=None,
    help="Year the financial year starts (2025 for 2025/26); outcomes and quarterly only. Default: newest release.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_health_visiting_reviews_cmd(dataset, year, output_format, force_refresh, save):
    r"""Pre-school health visitor reviews in Northern Ireland.

    \b
    Healthy Child, Healthy Future: how many of the six health visitor reviews
    (new baby, 6-8 weeks, 14-16 weeks, 6-9 months, 1 year, 2-2.5 years) were
    delivered early, on time or late, or not at all, for Northern Ireland and
    each HSC Trust. Annual Department of Health release, 2018/19 to present.
    A year with no release is an error; no other year is substituted.

    Examples:
        Newest release, by review and Trust::

            bolster nisra health-visiting-reviews

        The 2022/23 release::

            bolster nisra health-visiting-reviews --year 2022

        Quarterly on-time proportions since 2017/18, saved as JSON::

            bolster nisra health-visiting-reviews --dataset quarterly-series --format json --save quarterly.json

    Source:
        https://www.health-ni.gov.uk/articles/health-review-statistics-pre-school-children
    """
    from bolster.data_sources.health_ni import health_visiting_reviews as hvr

    console = Console()

    if year is not None and dataset.endswith("series"):
        raise click.UsageError("--year applies to the outcomes and quarterly datasets, not to the stitched series")

    getters = {
        "outcomes": lambda: hvr.get_health_review_outcomes(year=year, force_refresh=force_refresh),
        "quarterly": lambda: hvr.get_quarterly_on_time(year=year, force_refresh=force_refresh),
        "outcomes-series": lambda: hvr.get_health_review_outcomes_series(force_refresh=force_refresh),
        "quarterly-series": lambda: hvr.get_quarterly_on_time_series(force_refresh=force_refresh),
    }

    try:
        with console.status(f"[bold green]Downloading health visiting review data ({dataset})..."):
            data = getters[dataset]()

        console.print("[green]Health visiting review data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="direct-payments")
@click.option(
    "--dataset",
    type=click.Choice(["trust", "client-group"], case_sensitive=False),
    default="trust",
    show_default=True,
    help="trust: payments and amount paid by HSC Trust. client-group: the same by client group.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Re-download the CSV instead of using the cache")
def nisra_direct_payments_cmd(dataset, output_format, save, force_refresh):
    r"""Quarterly Direct Payment statistics from the Department of Health.

    \b
    Number of direct payments paid and amount paid each quarter, by HSC Trust
    or client group, from the quarter ending December 2016.

    Examples:
        By HSC Trust::

            bolster nisra direct-payments

        By client group::

            bolster nisra direct-payments --dataset client-group

    Source:
        https://www.health-ni.gov.uk/articles/direct-payments
    """
    from bolster.data_sources.health_ni import direct_payments as dp

    console = Console()
    getters = {"trust": dp.get_by_trust, "client-group": dp.get_by_client_group}

    try:
        with console.status(f"[bold green]Fetching Direct Payment data ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]Direct Payment data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="smoking-cessation")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "national",
            "trust",
            "provider",
            "deprivation",
            "age-sex",
            "trust-sex",
            "trust-age",
            "month",
            "maternity-trust",
            "maternity-deprivation",
            "weekday",
            "weekend",
            "deprivation-52w",
            "bulletin-national",
            "bulletin-trust",
            "bulletin-52w-trust",
            "bulletin-52w-deprivation",
        ],
        case_sensitive=False,
    ),
    default="national",
    show_default=True,
    help="national: NI series by year. trust: 4 and 52 week outcomes by HSC Trust. provider: 4 week quit % by "
    "provider type. deprivation: share of adult quit dates by quintile. age-sex: latest year by sex and age band. "
    "trust-sex / trust-age: quit dates by Trust and sex / age band. month: quit dates by month. "
    "maternity-trust / maternity-deprivation: pregnant women by Trust / quintile. "
    "weekday / weekend: outcomes by average cigarettes smoked. deprivation-52w: 4 and 52 week outcomes by quintile. "
    "bulletin-*: tables of the 2025/26 Excel bulletin, read separately from PxStat (national series 2011/12-2025/26; "
    "2025/26 outcomes by Trust; 2024/25 52 week outcomes by Trust / quintile).",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Bypass the page and download caches (bulletin-* datasets only)")
def nisra_smoking_cessation_cmd(dataset, output_format, save, force_refresh):
    r"""Stop smoking service statistics from NISRA PxStat.

    \b
    People setting a quit date with an HSC stop smoking service and the
    self-reported outcome at 4 weeks (and 52 weeks by HSC Trust). The latest
    year is whatever PxStat holds; see the financial_year column. The
    bulletin-* datasets read the 2025/26 Excel bulletin instead, which PxStat
    does not yet carry; they have a source column and are not merged with the
    PxStat series.

    Examples:
        Northern Ireland series::

            bolster nisra smoking-cessation

        2025/26 outcomes by HSC Trust from the bulletin::

            bolster nisra smoking-cessation --dataset bulletin-trust

        Outcomes by HSC Trust::

            bolster nisra smoking-cessation --dataset trust

    Source:
        https://www.health-ni.gov.uk/publications/statistics-smoking-cessation-services-northern-ireland-202526
    """
    from bolster.data_sources.health_ni import smoking_cessation as sc

    console = Console()

    getters = {
        "national": sc.get_national_series,
        "trust": sc.get_by_trust,
        "provider": sc.get_by_provider_type,
        "deprivation": sc.get_by_deprivation,
        "age-sex": sc.get_by_age_sex,
        "trust-sex": sc.get_by_trust_and_sex,
        "trust-age": sc.get_by_trust_and_age,
        "month": sc.get_by_month,
        "maternity-trust": sc.get_maternity_by_trust,
        "maternity-deprivation": sc.get_maternity_by_deprivation,
        "weekday": lambda: sc.get_by_cigarettes_smoked("weekday"),
        "weekend": lambda: sc.get_by_cigarettes_smoked("weekend"),
        "deprivation-52w": sc.get_52w_by_deprivation,
        "bulletin-national": lambda: sc.get_bulletin_national_series(force_refresh=force_refresh),
        "bulletin-trust": lambda: sc.get_bulletin_by_trust(force_refresh=force_refresh),
        "bulletin-52w-trust": lambda: sc.get_bulletin_52w_by_trust(force_refresh=force_refresh),
        "bulletin-52w-deprivation": lambda: sc.get_bulletin_52w_by_deprivation(force_refresh=force_refresh),
    }

    try:
        with console.status(f"[bold green]Fetching stop smoking service data ({dataset})..."):
            data = getters[dataset]()

        console.print("[green]Stop smoking service data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        raise click.Abort() from e


def _emit_ypbas_frame(data, output_format, save, label, console):
    """Print or save a YPBAS frame (shared by the two ``ypbas-*`` commands)."""
    console.print(f"[green]{label} retrieved successfully[/green]")
    console.print(f"[cyan]Rows: {len(data)}[/cyan]")
    if save:
        if output_format == "json" or save.endswith(".json"):
            data.to_json(save, orient="records", date_format="iso", indent=2)
        else:
            data.to_csv(save, index=False)
        console.print(f"[green]Saved to: {save}[/green]")
        return
    if output_format == "json":
        click.echo(data.to_json(orient="records", date_format="iso", indent=2))
    else:
        click.echo(data.to_csv(index=False), nl=False)


@nisra.command(name="ypbas-gambling")
@click.option(
    "--table",
    "tables",
    multiple=True,
    help="Table id to read, repeatable (e.g. 2, 3, '1 comparison'). Default: participation tables 1-4.",
)
@click.option("--all-tables", is_flag=True, help="Read all 15 tables, including the 2022 vs 2025 comparison sheets.")
@click.option("--list-tables", "list_only", is_flag=True, help="List the workbook's tables and titles and exit.")
@click.option("--survey-year", type=int, default=None, help="Survey year; only 2025 is published (others raise).")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Bypass the page and download caches")
def nisra_ypbas_gambling_cmd(tables, all_tables, list_only, survey_year, output_format, save, force_refresh):
    r"""Young Persons' Behaviour and Attitudes Survey 2025: gambling module (Department of Health).

    \b
    Survey estimates (percent of pupils in school years 8-12, self-reported) with
    the publisher's weighted base and 95% confidence interval on every row; use
    them as published, do not rank groups beyond what the intervals support. A
    disclosure-masked cell would be blank (never zero). The workbook and its
    page contain no helpline or safeguarding guidance and none is added here.

    Examples:
        Participation (types, sex, school year, deprivation)::

            bolster nisra ypbas-gambling

        One table, 2022 vs 2025::

            bolster nisra ypbas-gambling --table "1 comparison"

    Source:
        https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-gambling-data-tables
    """
    from bolster.data_sources.health_ni import ypbas_gambling as yg

    console = Console()
    try:
        with console.status("[bold green]Fetching YPBAS gambling tables..."):
            if list_only:
                data = yg.list_tables(force_refresh=force_refresh)
            elif all_tables:
                data = yg.get_tables(None, survey_year, force_refresh)
            elif tables:
                data = yg.get_tables(list(tables), survey_year, force_refresh)
            else:
                data = yg.get_participation(survey_year, force_refresh)
        _emit_ypbas_frame(data, output_format, save, "YPBAS gambling data", console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="ypbas-substance-use")
@click.option(
    "--theme",
    type=click.Choice(["smoking", "e-cigarettes", "alcohol", "drugs", "trends"], case_sensitive=False),
    default="trends",
    show_default=True,
    help="Topic tables to read; trends = the four trend tables (percentages only, no intervals).",
)
@click.option("--table", "tables", multiple=True, help="Table id to read, repeatable (overrides --theme; not 29).")
@click.option("--list-tables", "list_only", is_flag=True, help="List the workbook's tables and titles and exit.")
@click.option("--survey-year", type=int, default=None, help="Survey year; only 2025 is published (others raise).")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Bypass the page and download caches")
def nisra_ypbas_substance_use_cmd(theme, tables, list_only, survey_year, output_format, save, force_refresh):
    r"""Young Persons' Behaviour and Attitudes Survey 2025: smoking, e-cigarettes, alcohol, drugs (Dept of Health).

    \b
    Survey estimates (percent of pupils in school years 8-12, self-reported) with
    the publisher's weighted base and 95% confidence interval; low-base follow-up
    questions carry low_base_caution, masked cells are blank (never zero) with
    suppressed set, and very young first ages are flagged probable_respondent_error
    as the workbook's notes say. Use as published; no causal reading. The
    workbook and its page contain no helpline or safeguarding guidance and none
    is added here. Table 29 is not read (unlabelled first category).

    Examples:
        Trends 2000-2025::

            bolster nisra ypbas-substance-use

        Alcohol tables::

            bolster nisra ypbas-substance-use --theme alcohol

    Source:
        https://www.health-ni.gov.uk/publications/young-persons-behaviour-and-attitudes-survey-2025-substance-use-data-tables
    """
    from bolster.data_sources.health_ni import ypbas_substance_use as ys

    console = Console()
    try:
        with console.status("[bold green]Fetching YPBAS substance use tables..."):
            if list_only:
                data = ys.list_tables(force_refresh=force_refresh)
            elif tables:
                data = ys.get_tables(list(tables), survey_year, force_refresh)
            elif theme == "trends":
                data = ys.get_trends(survey_year, force_refresh)
            else:
                data = ys.get_theme(theme, survey_year, force_refresh)
        _emit_ypbas_frame(data, output_format, save, "YPBAS substance use data", console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="nics-pay")
@click.option(
    "--dataset",
    type=click.Choice(
        ["pay-by-grade", "trend", "history", "gender-gap", "community-gap", "uk-comparison"], case_sensitive=False
    ),
    default="pay-by-grade",
    show_default=True,
    help="pay-by-grade: median and quartile pay by grade (latest year). trend: overall median pay by year. "
    "history: median pay by grade and year. gender-gap / community-gap: pay gap by grade. "
    "uk-comparison: NI median pay against England, Scotland and Wales.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_nics_pay_cmd(dataset, output_format, force_refresh, save):
    r"""NI Civil Service pay statistics.

    \b
    Annual NISRA pay statistics for the Northern Ireland Civil Service at
    31 March. Published as an interactive datavis report; the data is read from
    the files embedded in each figure.

    Examples:
        Median and quartile pay by grade::

            bolster nisra nics-pay

        Gender pay gap by grade, saved as JSON::

            bolster nisra nics-pay --dataset gender-gap --format json --save gender_gap.json

    Source:
        https://www.nisra.gov.uk/statistics/ni-civil-service-human-resources/pay-statistics
    """
    from bolster.data_sources.nisra import nics_pay

    console = Console()

    getters = {
        "pay-by-grade": nics_pay.get_pay_by_grade,
        "trend": nics_pay.get_pay_trend,
        "history": nics_pay.get_pay_history_by_grade,
        "gender-gap": nics_pay.get_gender_pay_gap_by_grade,
        "community-gap": nics_pay.get_community_background_pay_gap_by_grade,
        "uk-comparison": nics_pay.get_uk_pay_comparison,
    }

    try:
        with console.status(f"[bold green]Downloading NICS pay data ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]NICS pay data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="teacher-vacancies-absence")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "vacancies",
            "vacancies-by-grade",
            "vacancies-history",
            "sickness-by-school-type",
            "sickness-trend",
            "sickness-by-duration",
            "substitution-costs",
            "substitution-days",
            "retired-cover",
        ],
        case_sensitive=False,
    ),
    default="vacancies",
    show_default=True,
    help="vacancies: filled/unfilled by school type. vacancies-by-grade / vacancies-history: by grade of teacher "
    "(latest year / every year). sickness-*: average days lost per teacher. substitution-costs / substitution-days / "
    "retired-cover: substitute cover cost, share of teaching days, share from retired teachers.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_teacher_vacancies_absence_cmd(dataset, output_format, force_refresh, save):
    r"""Teacher vacancies, sickness absence and substitution costs.

    \b
    Annual Department of Education statistics for grant-aided schools,
    published as an interactive datavis report; the data is read from the
    files embedded in each figure. Distinct from teacher-workforce, which
    counts teachers and pupil:teacher ratios.

    Examples:
        Filled and unfilled vacancies by school type::

            bolster nisra teacher-vacancies-absence

        Days lost to sickness per teacher over time::

            bolster nisra teacher-vacancies-absence --dataset sickness-trend

    Source:
        https://www.education-ni.gov.uk/publications/teacher-workforce-statistics-202526
    """
    from bolster.data_sources.nisra import teacher_vacancies_absence as tva

    console = Console()

    getters = {
        "vacancies": tva.get_vacancies_by_school_type,
        "vacancies-by-grade": tva.get_vacancies_by_grade,
        "vacancies-history": tva.get_vacancies_history_by_grade,
        "sickness-by-school-type": tva.get_sickness_absence_by_school_type,
        "sickness-trend": tva.get_sickness_absence_trend,
        "sickness-by-duration": tva.get_sickness_absence_by_duration,
        "substitution-costs": tva.get_substitution_costs,
        "substitution-days": tva.get_substitution_days_proportion,
        "retired-cover": tva.get_retired_teacher_cover_proportion,
    }

    try:
        with console.status(f"[bold green]Downloading teacher statistics ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]Teacher statistics retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="registrar-general")
@click.option("--latest", is_flag=True, help="Get the most recent quarterly tables data")
@click.option("--quarterly", is_flag=True, help="Show full quarterly time series")
@click.option("--lgd", is_flag=True, help="Show LGD (Local Government District) breakdown")
@click.option("--validate", is_flag=True, help="Run cross-validation against monthly data")
@click.option(
    "--dimension",
    type=click.Choice(["births", "deaths", "all"], case_sensitive=False),
    default="all",
    help="Which dimension to retrieve (default: all)",
)
@click.option("--table", "table_deprecated", hidden=True, default=None)
@click.option("--year", type=int, help="Filter data for specific year")
@click.option("--quarter", type=int, help="Filter data for specific quarter (1-4)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_registrar_general_cmd(
    latest, quarterly, lgd, validate, dimension, table_deprecated, year, quarter, output_format, force_refresh, save
):
    """NISRA Registrar General Quarterly Tables.

    Quarterly vital statistics for Northern Ireland including births, deaths,
    marriages, civil partnerships, and LGD-level breakdowns. Data available
    from Q1 2009 to present.

    Args:
        latest: Get the most recent quarterly tables data
        quarterly: Show full quarterly time series
        lgd: Show LGD (Local Government District) breakdown
        validate: Run cross-validation against monthly data
        dimension: Which dimension to retrieve (births, deaths, or all)
        table_deprecated: Deprecated alias for --dimension (use --dimension instead)
        year: Filter data for specific year
        quarter: Filter data for specific quarter (1-4)
        output_format: Output format (csv or json)
        force_refresh: Force re-download even if cached
        save: Save data to file (specify filename)

    Tables Available:
        births: Quarterly births, stillbirths, birth rates
        deaths: Quarterly deaths, marriages, civil partnerships, death rates
        lgd: Current quarter breakdown by Local Government District

    Examples:
        Get latest quarterly data (all tables)::

            bolster nisra registrar-general --latest

        Get quarterly births time series::

            bolster nisra registrar-general --quarterly --dimension births

        Get LGD breakdown for current quarter::

            bolster nisra registrar-general --lgd

        Cross-validate quarterly vs monthly data::

            bolster nisra registrar-general --validate

        Get specific year/quarter::

            bolster nisra registrar-general --quarterly --year 2024 --quarter 1

        Save to file::

            bolster nisra registrar-general --quarterly --save quarterly.csv

    Cross-Validation:
        The --validate option compares quarterly totals against aggregated
        monthly data from the births and marriages modules. Differences
        within 2% are considered acceptable (timing of registrations).

    Data Notes:
        - Quarterly data from Q1 2009 to present
        - Updated approximately 6 weeks after each quarter ends
        - 11 Local Government Districts in NI
        - Birth/death rates per 1,000 population

    Returns:
        DataFrame with columns varying by table type:
            - quarter: Quarter (Q1, Q2, Q3, Q4)
            - year: Year
            - Various statistical columns depending on table

    Note:
        Source: https://www.nisra.gov.uk/statistics/births-deaths-and-marriages/registrar-general-quarterly-report
    """
    console = Console()

    if table_deprecated is not None:
        click.echo("Warning: --table is deprecated, use --dimension instead", err=True)
        dimension = table_deprecated

    if not any([latest, quarterly, lgd, validate]):
        console.print("[yellow]⚠️  Please specify an option: --latest, --quarterly, --lgd, or --validate[/yellow]")
        console.print("[dim]Use --help for more information[/dim]")
        return

    try:
        with console.status("[bold green]Downloading Registrar General Quarterly Tables..."):
            data = nisra_registrar_general.get_quarterly_vital_statistics(force_refresh=force_refresh)

        # Handle validation mode
        if validate:
            console.print("[bold cyan]Cross-Validation Report[/bold cyan]")
            console.print("=" * 50)

            report = nisra_registrar_general.get_validation_report(force_refresh=force_refresh)

            if not report["summary"].empty:
                console.print("\n[bold]Summary:[/bold]")
                for _, row in report["summary"].iterrows():
                    validation_name = row["validation"].replace("_", " ").title()
                    console.print(f"  {validation_name}:")
                    console.print(f"    Quarters compared: {row['quarters_compared']}")
                    console.print(f"    Average difference: {row['avg_pct_diff']:.2f}%")
                    console.print(f"    Max difference: {row['max_pct_diff']:.2f}%")
                    console.print(f"    Within 2%: {row['within_2pct']}")

            if "births_validation" in report and not report["births_validation"].empty:
                console.print("\n[bold]Births Validation (recent quarters):[/bold]")
                recent = report["births_validation"].tail(8)
                console.print(recent.to_string(index=False))

            if "marriages_validation" in report and not report["marriages_validation"].empty:
                console.print("\n[bold]Marriages Validation (recent quarters):[/bold]")
                recent = report["marriages_validation"].tail(8)
                console.print(recent.to_string(index=False))

            return

        # Handle LGD mode
        if lgd:
            lgd_data = data["lgd"]
            if lgd_data.empty:
                console.print("[yellow]⚠️  LGD data not available[/yellow]")
                return

            console.print("[bold cyan]LGD-Level Statistics (Current Quarter)[/bold cyan]")
            console.print(f"[dim]{len(lgd_data)} Local Government Districts[/dim]\n")

            # Handle file saving
            if save:
                try:
                    if output_format == "json" or save.endswith(".json"):
                        lgd_data.to_json(save, orient="records", indent=2)
                    else:
                        lgd_data.to_csv(save, index=False)
                    console.print(f"[green]💾 Data saved to: {save}[/green]")
                    return
                except Exception as e:
                    console.print(f"[red]❌ Error saving file: {e}[/red]")
                    return

            # Output data
            if output_format == "json":
                click.echo(lgd_data.to_json(orient="records", indent=2))
            else:
                click.echo(lgd_data.to_csv(index=False), nl=False)
            return

        # Handle quarterly time series or latest
        if dimension == "births" or dimension == "all":
            births_data = data["births"]
            if not births_data.empty:
                # Filter by year/quarter if specified
                if year:
                    births_data = births_data[births_data["year"] == year]
                if quarter:
                    births_data = births_data[births_data["quarter"] == quarter]

                if dimension == "births" or (dimension == "all" and not quarterly):
                    output_data = births_data
                else:
                    output_data = births_data if dimension == "births" else None

        if dimension == "deaths" or dimension == "all":
            deaths_data = data["deaths"]
            if not deaths_data.empty:
                if year:
                    deaths_data = deaths_data[deaths_data["year"] == year]
                if quarter:
                    deaths_data = deaths_data[deaths_data["quarter"] == quarter]

                if dimension == "deaths":
                    output_data = deaths_data

        # Show summary for --latest
        if latest and not quarterly:
            console.print("[bold cyan]Registrar General Quarterly Tables - Latest Data[/bold cyan]")
            console.print("=" * 50)

            if not data["births"].empty:
                latest_birth = data["births"].iloc[-1]
                console.print(f"\n[bold]Latest Births (Q{latest_birth['quarter']} {latest_birth['year']}):[/bold]")
                console.print(f"  Total births: {latest_birth['total_births']:,}")
                if "birth_rate" in latest_birth and pd.notna(latest_birth["birth_rate"]):
                    console.print(f"  Birth rate: {latest_birth['birth_rate']:.1f} per 1,000")
                if "stillbirths" in latest_birth and pd.notna(latest_birth["stillbirths"]):
                    console.print(f"  Stillbirths: {int(latest_birth['stillbirths'])}")

            if not data["deaths"].empty:
                latest_death = data["deaths"].iloc[-1]
                console.print(
                    f"\n[bold]Latest Deaths/Marriages (Q{latest_death['quarter']} {latest_death['year']}):[/bold]"
                )
                console.print(f"  Deaths: {latest_death['deaths']:,}")
                if "death_rate" in latest_death and pd.notna(latest_death["death_rate"]):
                    console.print(f"  Death rate: {latest_death['death_rate']:.1f} per 1,000")
                if "marriages" in latest_death and pd.notna(latest_death["marriages"]):
                    console.print(f"  Marriages: {int(latest_death['marriages']):,}")
                if "civil_partnerships" in latest_death and pd.notna(latest_death["civil_partnerships"]):
                    console.print(f"  Civil partnerships: {int(latest_death['civil_partnerships'])}")

            # Show historical range
            if not data["births"].empty:
                min_year = data["births"]["year"].min()
                num_quarters = len(data["births"])
                console.print(f"\n[dim]Historical data: {num_quarters} quarters from Q1 {min_year} to present[/dim]")

            return

        # Handle full data output for --quarterly
        if quarterly:
            if dimension == "all":
                console.print("[bold cyan]Quarterly Vital Statistics[/bold cyan]")
                console.print("\n[bold]Births Data:[/bold]")
                if not data["births"].empty:
                    output = data["births"]
                    if year:
                        output = output[output["year"] == year]
                    if quarter:
                        output = output[output["quarter"] == quarter]
                    console.print(f"[dim]{len(output)} records[/dim]")

                    if save:
                        births_file = save.replace(".", "_births.")
                        output.to_csv(births_file, index=False)
                        console.print(f"[green]💾 Births saved to: {births_file}[/green]")
                    else:
                        if output_format == "json":
                            click.echo(output.to_json(orient="records", date_format="iso", indent=2))
                        else:
                            click.echo(output.to_csv(index=False), nl=False)

                console.print("\n[bold]Deaths/Marriages Data:[/bold]")
                if not data["deaths"].empty:
                    output = data["deaths"]
                    if year:
                        output = output[output["year"] == year]
                    if quarter:
                        output = output[output["quarter"] == quarter]
                    console.print(f"[dim]{len(output)} records[/dim]")

                    if save:
                        deaths_file = save.replace(".", "_deaths.")
                        output.to_csv(deaths_file, index=False)
                        console.print(f"[green]💾 Deaths saved to: {deaths_file}[/green]")
                    else:
                        if output_format == "json":
                            click.echo(output.to_json(orient="records", date_format="iso", indent=2))
                        else:
                            click.echo(output.to_csv(index=False), nl=False)
            else:
                # Single dimension output
                output_data = data["births"] if dimension == "births" else data["deaths"]
                if year:
                    output_data = output_data[output_data["year"] == year]
                if quarter:
                    output_data = output_data[output_data["quarter"] == quarter]

                console.print(f"[bold cyan]Quarterly {dimension.title()} Data[/bold cyan]")
                console.print(f"[dim]{len(output_data)} records[/dim]\n")

                if save:
                    try:
                        if output_format == "json" or save.endswith(".json"):
                            output_data.to_json(save, orient="records", date_format="iso", indent=2)
                        else:
                            output_data.to_csv(save, index=False)
                        console.print(f"[green]💾 Data saved to: {save}[/green]")
                        return
                    except Exception as e:
                        console.print(f"[red]❌ Error saving file: {e}[/red]")
                        return

                if output_format == "json":
                    click.echo(output_data.to_json(orient="records", date_format="iso", indent=2))
                else:
                    click.echo(output_data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]💡 Troubleshooting:[/yellow]")
        console.print("   • Check your internet connection")
        console.print("   • Try again with --force-refresh to bypass cache")
        console.print("   • Visit NISRA website to verify data availability")
        raise click.Abort() from e


@cli.group()
def psni():
    """PSNI (Police Service of Northern Ireland) data sources.

    Access official statistics from the Police Service of Northern Ireland including:
    - Road Traffic Collision statistics (injury collisions, casualties, vehicles)
    - Police recorded crime statistics (from OpenDataNI)

    All data is sourced from OpenDataNI under the Open Government Licence v3.0.
    Geographic breakdowns use 11 Policing Districts aligned with LGDs.
    """
    pass


@psni.command(name="rtc")
@click.option("--year", type=int, help="Specific year to retrieve (default: latest)")
@click.option(
    "--data-type",
    type=click.Choice(["collisions", "casualties", "vehicles", "summary"], case_sensitive=False),
    default="summary",
    help="Type of data to retrieve (default: summary)",
)
@click.option(
    "--by",
    type=click.Choice(["district", "road-user", "year"], case_sensitive=False),
    help="Group results by dimension",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_rtc_cmd(year, data_type, by, output_format, save, force_refresh):
    """PSNI Road Traffic Collision Statistics.

    Retrieves police-recorded injury road traffic collision data including:
    - Collision records with date, location, road conditions
    - Casualty records with severity (fatal/serious/slight), road user type
    - Vehicle records with type and driver details

    Args:
        year: Specific year to retrieve (default: latest)
        data_type: Type of data to retrieve (collisions, casualties, vehicles, or summary)
        by: Group results by dimension (district, road-user, or year)
        output_format: Output format (table, csv, or json)
        save: Save data to file (specify filename)
        force_refresh: Force re-download even if cached

    Examples:
        Get annual summary for all available years::

            bolster psni rtc --data-type summary

        Get 2024 casualties by district::

            bolster psni rtc --year 2024 --data-type casualties --by district

        Get casualties by road user type::

            bolster psni rtc --data-type casualties --by road-user

        Export collision data to CSV::

            bolster psni rtc --year 2024 --data-type collisions --format csv --save collisions.csv

    Data Notes:
        - Data covers injury collisions only (not damage-only)
        - Available from 2013 onwards via OpenDataNI
        - Severity: Fatal, Serious, Slight
        - Updated annually (~6 months after year end)

    Returns:
        DataFrame with various columns depending on data_type and grouping
    """
    from rich.table import Table

    from bolster.data_sources.psni import road_traffic_collisions

    console = Console()

    try:
        console.print("\n[bold blue]🚗 PSNI Road Traffic Collision Statistics[/bold blue]\n")

        if data_type == "summary" or by == "year":
            # Annual summary
            if year:
                console.print("[yellow]Note: --year ignored for summary view[/yellow]\n")
            df = road_traffic_collisions.get_annual_summary()
            title = "Annual RTC Summary"

        elif by == "district":
            df = road_traffic_collisions.get_casualties_by_district(year, force_refresh=force_refresh)
            title = f"Casualties by District ({year or 'latest'})"

        elif by == "road-user":
            df = road_traffic_collisions.get_casualties_by_road_user(year, force_refresh=force_refresh)
            title = f"Casualties by Road User Type ({year or 'latest'})"

        elif data_type == "collisions":
            df = road_traffic_collisions.get_collisions(year, force_refresh=force_refresh)
            title = f"Collision Records ({year or 'latest'})"

        elif data_type == "casualties":
            df = road_traffic_collisions.get_casualties(year, force_refresh=force_refresh)
            title = f"Casualty Records ({year or 'latest'})"

        elif data_type == "vehicles":
            df = road_traffic_collisions.get_vehicles(year, force_refresh=force_refresh)
            title = f"Vehicle Records ({year or 'latest'})"

        else:
            df = road_traffic_collisions.get_annual_summary()
            title = "Annual RTC Summary"

        console.print(f"[bold]{title}[/bold]\n")

        if output_format == "table":
            # Create rich table
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df)} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]✅ Saved to {save}[/green]")

        # Show summary stats
        if data_type == "summary" or by == "year":
            total_fatal = df["fatal"].sum()
            total_casualties = df["casualties"].sum()
            years_covered = f"{df['year'].min()}-{df['year'].max()}"
            console.print(
                f"\n[dim]Data covers {years_covered} | {total_casualties:,} total casualties | {total_fatal:,} fatalities[/dim]"
            )

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="ombudsman")
@click.option(
    "--breakdown",
    type=click.Choice(
        ["totals", "by-district", "by-allegation-type", "by-outcome", "quarterly"],
        case_sensitive=False,
    ),
    default="totals",
    show_default=True,
    help="Which breakdown to retrieve.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    show_default=True,
    help="Output format.",
)
@click.option("--save", metavar="PATH", help="Save output to file.")
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
def psni_ombudsman_cmd(breakdown, output_format, save, force_refresh):
    r"""Police Ombudsman Complaint Statistics.

    Retrieves official complaint statistics published by the Police Ombudsman
    for Northern Ireland, covering complaints, allegations, and case outcomes.

    Available breakdowns:

    \b
    totals            - Total complaints 2000/01 to present
    by-district       - Complaints by policing district, 2011/12+
    by-allegation-type- Allegations by type and subtype, 2011/12+
    by-outcome        - Complaint closures by outcome, 2011/12+
    quarterly         - Quarterly complaints, latest 5 financial years

    Examples:
    \b
        bolster psni ombudsman
        bolster psni ombudsman --breakdown by-district
        bolster psni ombudsman --breakdown quarterly --format csv
        bolster psni ombudsman --breakdown by-allegation-type --save allegations.csv
    """
    from rich.table import Table

    from bolster.data_sources.psni import police_ombudsman

    console = Console()

    # Map CLI choice (hyphens) to module parameter (underscores)
    _breakdown_map = {
        "totals": "totals",
        "by-district": "by_district",
        "by-allegation-type": "by_allegation_type",
        "by-outcome": "by_outcome",
        "quarterly": "quarterly",
    }
    module_breakdown = _breakdown_map[breakdown.lower()]

    try:
        console.print("\n[bold blue]Police Ombudsman Complaint Statistics[/bold blue]\n")
        df = police_ombudsman.get_latest_complaints(module_breakdown, force_refresh=force_refresh)
        title = f"Police Ombudsman — {breakdown}"

        console.print(f"[bold]{title}[/bold]  ({len(df):,} rows)\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="stop-search")
@click.option("--year", help="Filter by financial year, e.g. '2023/24'")
@click.option("--district", help="No district breakdown is available in this dataset (ignored with warning)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@allow_fallback_option
def psni_stop_search_cmd(year, district, output_format, save, force_refresh, allow_fallback):
    """PSNI Stop and Search Statistics (2017/18 onwards).

    Retrieves individual stop and search records for Northern Ireland covering:
    - Financial year and quarter
    - Legislation used (Misuse of Drugs Act, PACE, Justice & Security Act, etc.)
    - PACE-specific search reasons (stolen articles, prohibited articles, blade/point, fireworks)
    - Subject demographics (age group, gender)

    Note: This dataset does not include a policing district breakdown.
    All records are at Northern Ireland level only.

    Examples:
        Show summary table of all records::

            bolster psni stop-search

        Filter to a specific financial year::

            bolster psni stop-search --year 2023/24

        Export all records to CSV::

            bolster psni stop-search --format csv --save stop_search.csv

        Export 2024/25 data as JSON::

            bolster psni stop-search --year 2024/25 --format json

    Returns:
        DataFrame with individual stop and search records.
    """
    from rich.table import Table

    from bolster.data_sources.psni import stop_and_search

    console = Console()

    try:
        if district:
            console.print(
                "[yellow]Note: This dataset has no district-level breakdown. "
                "The --district filter is not applicable and will be ignored.[/yellow]\n"
            )

        console.print("\n[bold blue]Stop and Search Statistics[/bold blue]\n")
        df = stop_and_search.get_latest_stop_and_search(force_refresh=force_refresh, allow_fallback=allow_fallback)

        if year:
            df = df[df["financial_year"] == year]
            if df.empty:
                available = sorted(df["financial_year"].cat.categories.tolist())
                console.print(f"[red]No data found for year '{year}'. Available years: {available}[/red]")
                return

        title = f"Stop and Search Records ({year or 'all years'})"
        console.print(f"[bold]{title}[/bold] — {len(df):,} records\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            display_df = df.head(50)
            for _, row in display_df.iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

        # Summary stats
        years_covered = sorted(df["financial_year"].unique().tolist())
        console.print(
            f"\n[dim]Financial years: {years_covered[0]}–{years_covered[-1]} | "
            f"{len(df):,} records | "
            f"Top legislation: {df['legislation'].value_counts().index[0]}[/dim]"
        )

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="security-situation")
@click.option(
    "--topic",
    type=click.Choice(
        ["deaths", "incidents", "paramilitary", "finds", "terrorism-act", "district"],
        case_sensitive=False,
    ),
    default="deaths",
    show_default=True,
    help="Which breakdown to retrieve",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_security_situation_cmd(topic, output_format, save, force_refresh):
    r"""PSNI Security Situation Statistics.

    Monthly-updated statistics on deaths, security-related incidents,
    paramilitary style attacks, firearms/explosives finds and Terrorism Act
    arrests in Northern Ireland, maintained since 1969. Each series starts
    annual-only and later switches to monthly at a point specific to that
    series.

    Available topics:

    \b
    deaths          - Deaths due to the security situation, 1969-present (annual)
    incidents       - Shooting/bombing/incendiary incidents, 1969-present
    paramilitary    - Paramilitary style shooting/assault casualties, 1973-present
    finds           - Firearms, explosives and ammunition finds, 1969-present
    terrorism-act   - Section 41 Terrorism Act arrests and charges, 2001-present
    district        - Current financial-year-to-date breakdown by policing district

    Examples:
    \b
        bolster psni security-situation
        bolster psni security-situation --topic incidents
        bolster psni security-situation --topic district --format csv
        bolster psni security-situation --topic terrorism-act --save arrests.csv

    Source:
        https://www.psni.police.uk/official-statistics/security-situation-statistics
    """
    from rich.table import Table

    from bolster.data_sources.psni import security_situation

    console = Console()

    _accessors = {
        "deaths": security_situation.get_deaths,
        "incidents": security_situation.get_security_related_incidents,
        "paramilitary": security_situation.get_paramilitary_style_attacks,
        "finds": security_situation.get_firearms_and_explosives_finds,
        "terrorism-act": security_situation.get_terrorism_act_arrests,
        "district": security_situation.get_district_breakdown,
    }

    try:
        console.print("\n[bold blue]PSNI Security Situation Statistics[/bold blue]\n")
        df = _accessors[topic.lower()](force_refresh=force_refresh)
        title = f"Security Situation — {topic}"

        console.print(f"[bold]{title}[/bold]  ({len(df):,} rows)\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="use-of-force")
@click.option(
    "--table",
    type=click.Choice(
        ["summary", "district", "location", "incident-type", "duty-type", "gender-age", "gender", "age", "ethnicity"],
        case_sensitive=False,
    ),
    default="summary",
    show_default=True,
    help="Which table to retrieve",
)
@click.option("--period", help="End date of the edition, e.g. 2025-03-31 (default: latest)")
@click.option("--list-editions", is_flag=True, help="List the published editions and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_use_of_force_cmd(table, period, list_editions, output_format, save, force_refresh):
    r"""PSNI police recorded use of force statistics.

    Uses of force recorded by officers (not people or incidents), from the workbooks
    accompanying the PSNI reports. The newest edition is a rolling 1 October to
    30 September year; earlier editions are April to March years, and the two are never
    combined (see the ``period_type`` column). Gender, age and ethnicity are as perceived
    by the reporting officer.

    \b
    Tables: summary, district, location, incident-type, duty-type, gender-age,
    gender, age, ethnicity

    Examples:
    \b
        bolster psni use-of-force --list-editions
        bolster psni use-of-force --table district
        bolster psni use-of-force --table age --period 2025-03-31 --format csv

    Source:
        https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/statistics-police-use-force
    """
    from rich.table import Table

    from bolster.data_sources.psni import use_of_force

    console = Console()

    _accessors = {
        "summary": use_of_force.get_summary,
        "district": use_of_force.get_by_district,
        "location": use_of_force.get_by_location,
        "incident-type": use_of_force.get_by_incident_type,
        "duty-type": use_of_force.get_by_officer_duty_type,
        "gender-age": use_of_force.get_subject_gender_and_age,
        "gender": lambda **kw: use_of_force.get_subject_profile("gender", **kw),
        "age": lambda **kw: use_of_force.get_subject_profile("age_group", **kw),
        "ethnicity": lambda **kw: use_of_force.get_subject_profile("ethnicity", **kw),
    }

    try:
        console.print("\n[bold blue]PSNI Police Use of Force Statistics[/bold blue]\n")
        if list_editions:
            df = use_of_force.list_editions(force_refresh=force_refresh)
        else:
            df = _accessors[table.lower()](period=period, force_refresh=force_refresh)

        console.print(f"[bold]{len(df):,} rows[/bold]\n")

        if output_format == "table":
            rich_table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                rich_table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                rich_table.add_row(*[str(v) for v in row.values])
            console.print(rich_table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="anti-social-behaviour")
@click.option(
    "--table",
    type=click.Choice(
        ["rolling-year", "year-to-date", "monthly-total", "monthly-district", "annual"], case_sensitive=False
    ),
    default="rolling-year",
    show_default=True,
    help="Which table to retrieve",
)
@click.option("--period", help="End date of the workbook edition, e.g. 2026-03-31 (default: latest)")
@click.option(
    "--geography",
    type=click.Choice(["lgd", "dea", "assembly_area", "health_trust", "urban_rural", "ward"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="Area type for --table annual",
)
@click.option("--list-editions", is_flag=True, help="List the published workbook editions and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_anti_social_behaviour_cmd(table, period, geography, list_editions, output_format, save, force_refresh):
    r"""PSNI anti-social behaviour (ASB) incidents recorded by the police.

    Calls for service recorded under the National Standard for Incident Recording, a separate
    series from recorded crime. Workbook tables (rolling-year, year-to-date, monthly-total,
    monthly-district) read one monthly edition: the latest 12 months to the end of a month, which
    is not a financial year (see the ``period_type`` column). The annual table is the NISRA
    PxStat financial-year series by area and is never combined with the workbook tables.

    \b
    Examples:
        bolster psni anti-social-behaviour --list-editions
        bolster psni anti-social-behaviour --table rolling-year
        bolster psni anti-social-behaviour --table monthly-district --period 2026-03-31
        bolster psni anti-social-behaviour --table annual --geography dea --format csv

    Source:
        https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/anti-social-behaviour-statistics
    """
    from rich.table import Table

    from bolster.data_sources.psni import anti_social_behaviour

    console = Console()

    _accessors = {
        "rolling-year": lambda: anti_social_behaviour.get_rolling_year(period, force_refresh),
        "year-to-date": lambda: anti_social_behaviour.get_financial_year_to_date(period, force_refresh),
        "monthly-total": lambda: anti_social_behaviour.get_monthly_total(period, force_refresh),
        "monthly-district": lambda: anti_social_behaviour.get_monthly_by_district(period, force_refresh),
        "annual": lambda: anti_social_behaviour.get_annual(geography.lower(), force_refresh),
    }

    try:
        console.print("\n[bold blue]PSNI Anti-Social Behaviour Incidents[/bold blue]\n")
        if list_editions:
            df = anti_social_behaviour.list_editions(force_refresh=force_refresh)
        else:
            df = _accessors[table.lower()]()

        console.print(f"[bold]{len(df):,} rows[/bold]\n")

        if output_format == "table":
            rich_table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                rich_table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                rich_table.add_row(*[str(v) for v in row.values])
            console.print(rich_table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="pace")
@click.option(
    "--breakdown",
    type=click.Choice(["stop-search", "arrests"], case_sensitive=False),
    default="stop-search",
    help="Which table to retrieve: 'stop-search' (monthly counts) or 'arrests' (quarterly demographics). Default: stop-search.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_pace_cmd(breakdown, output_format, save, force_refresh):
    """PSNI PACE (Police and Criminal Evidence Order) Statistics.

    Retrieves annual PACE statistics from PSNI Statistics Branch including:
    - Monthly stop and search counts by reason (stolen articles, offensive weapons,
      going equipped, fireworks) with associated arrests
    - Quarterly arrests under PACE by gender and legal-rights requests
      (solicitor, friend/relative)

    Args:
        breakdown: Which table to retrieve ('stop-search' or 'arrests')
        output_format: Output format (table, csv, or json)
        save: Save data to file (specify filename)
        force_refresh: Force re-download even if cached

    Examples:
        Get monthly stop & search breakdown::

            bolster psni pace --breakdown stop-search

        Get quarterly arrest demographics as CSV::

            bolster psni pace --breakdown arrests --format csv

        Save arrests data to file::

            bolster psni pace --breakdown arrests --save pace_arrests.csv

    Data Notes:
        - Single financial year per workbook; PACE_URLS updated each May
        - Stop & search reasons: Stolen Articles, Offensive Weapon/Blade or Point,
          Going Equipped/Prohibited Articles, Fireworks
        - Arrests breakdown: Total, Male, Female, Unknown/Other, Requested
          friend/relative, Requested solicitor
    """
    from rich.table import Table

    from bolster.data_sources.psni import pace

    console = Console()

    try:
        breakdown_key = breakdown.replace("-", "_")
        console.print("\n[bold blue]🔍 PSNI PACE Statistics[/bold blue]\n")

        df = pace.get_latest_pace(breakdown=breakdown_key, force_refresh=force_refresh)
        fy = df["financial_year"].iloc[0] if len(df) > 0 else "unknown"

        title = f"PACE Stop & Search — {fy}" if breakdown == "stop-search" else f"PACE Arrests — {fy}"

        console.print(f"[bold]{title}[/bold]\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]✅ Saved to {save}[/green]")

        if breakdown == "stop-search":
            total_searches = df[df["metric"] == "Searches"]["count"].sum()
            total_arrests = df[df["metric"] == "Arrests"]["count"].sum()
            console.print(
                f"\n[dim]{fy} | {total_searches:,} total searches | {total_arrests:,} arrests following search[/dim]"
            )
        else:
            annual = df[df["quarter"] == "Annual Total"]
            total_row = annual[annual["category"] == "Total"]
            if not total_row.empty:
                total = int(total_row["count"].iloc[0])
                console.print(f"\n[dim]{fy} | {total:,} total PACE arrests[/dim]")

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="motoring-offences")
@click.option(
    "--table",
    default="trends",
    help="Which table to retrieve (default: trends). Use --list-tables to see all options.",
)
@click.option("--list-tables", is_flag=True, help="List available tables and exit")
@click.option("--year", type=int, help="Filter to a single year (tables with a 'year' column only)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def psni_motoring_offences_cmd(table, list_tables, year, output_format, save, force_refresh, summary):
    """PSNI Motoring Offences Statistics.

    Enforcement outcomes for motoring offences in Northern Ireland: fixed
    penalty notices, referrals for prosecution, and driver retraining courses.
    Complements the collisions data, which covers injury events rather than
    enforcement actions.

    Args:
        table: Which table to retrieve (see --list-tables)
        list_tables: List available tables and exit
        year: Filter to a single year
        output_format: Output format (table, csv, or json)
        save: Save data to file (specify filename)
        force_refresh: Force re-download even if cached
        summary: Show summary statistics instead of full data

    Examples:
        Annual disposal-type trends back to 1998::

            bolster psni motoring-offences

        District breakdown with population-adjusted rates::

            bolster psni motoring-offences --table district

        Speeding series for a single year as CSV::

            bolster psni motoring-offences --table speeding --year 2025 --format csv

        Highest speeds detected in each speed limit::

            bolster psni motoring-offences --table top-speeds

    Data Notes:
        - Annual publication (March); ANNUAL_URLS updated each March
        - Trends series runs from 1998; per-offence series from 2011
        - District rates are per 10,000 residents aged 16+
    """
    from rich.table import Table

    from bolster.data_sources.psni import motoring_offences

    console = Console()

    if list_tables:
        console.print("\n[bold blue]Available tables[/bold blue]\n")
        for name in motoring_offences.list_tables():
            console.print(f"  {name}")
        return

    try:
        console.print("\n[bold blue]🚗 PSNI Motoring Offences[/bold blue]\n")

        df = motoring_offences.get_latest_data(table, force_refresh=force_refresh)

        if year is not None:
            if "year" not in df.columns:
                raise click.ClickException(f"Table '{table}' has no 'year' column to filter on")
            df = df[df["year"] == year]
            if df.empty:
                raise click.ClickException(f"No rows for year {year} in table '{table}'")

        if summary:
            df = df.describe(include="all").reset_index()

        if output_format == "table":
            rich_table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                rich_table.add_column(str(col))
            for _, row in df.iterrows():
                rich_table.add_row(*[str(v) for v in row.values])
            console.print(rich_table)

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]✅ Saved to {save}[/green]")

        if not summary and "offences" in df.columns:
            console.print(f"\n[dim]{table} | {len(df):,} rows | {int(df['offences'].sum()):,} offences[/dim]")

    except click.ClickException:
        raise
    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="hate-crime")
@click.option(
    "--geography",
    type=click.Choice(
        ["assembly_area", "health_trust", "urban_rural", "lgd", "dea", "ward"],
        case_sensitive=False,
    ),
    default="lgd",
    help="Area breakdown (default: lgd). Use --list-geographies to see the cubes.",
)
@click.option(
    "--motivation",
    type=click.Choice(["sexual_orientation", "racist", "sectarian"], case_sensitive=False),
    help="Only this motivation (default: all three)",
)
@click.option(
    "--measure",
    type=click.Choice(["crimes", "incidents"], case_sensitive=False),
    help="Only crimes or only incidents (default: both where published)",
)
@click.option("--year", type=int, help="Financial year starting this year (default: latest for table output)")
@click.option("--ni-totals", is_flag=True, help="Show the Northern Ireland totals instead of an area breakdown")
@click.option("--unallocated", is_flag=True, help="Show crimes recorded in Northern Ireland but not placed in an area")
@click.option("--list-geographies", is_flag=True, help="List the area breakdowns and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Bypass the on-disk PxStat cache and re-download")
def psni_hate_crime_cmd(
    geography,
    motivation,
    measure,
    year,
    ni_totals,
    unallocated,
    list_geographies,
    output_format,
    save,
    force_refresh,
):
    """PSNI hate motivated incidents and crimes.

    Police recorded sexual orientation, racist and sectarian incidents and
    crimes by financial year (from 2004/05) and area, read from the PxStat
    HATE* cubes. Only those three motivations are in the cubes, so totals are
    not all hate crime.

    Args:
        geography: Area breakdown
        motivation: Filter to one motivation
        measure: Filter to crimes or incidents
        year: Financial year starting this year
        ni_totals: Show Northern Ireland totals only
        unallocated: Show crimes not placed in an area
        list_geographies: List the area breakdowns and exit
        output_format: Output format (table, csv, or json)
        save: Save data to file (specify filename)
        force_refresh: Bypass the on-disk PxStat cache and re-download

    Examples:
        Racist crimes by district for the latest year::

            bolster psni hate-crime --motivation racist --measure crimes

        Northern Ireland totals for every year as CSV::

            bolster psni hate-crime --ni-totals --format csv

        Ward-level sectarian incidents in 2024/25::

            bolster psni hate-crime --geography ward --motivation sectarian --measure incidents --year 2024

        Crimes recorded in Northern Ireland but not placed in an Assembly Area::

            bolster psni hate-crime --geography assembly_area --unallocated

    Data Notes:
        - Financial years from 2004/05; incidents from 2007/08
        - Every cube includes a Northern Ireland row; area output leaves it out
        - Assembly Area, Health Trust and urban/rural cubes publish crimes only
        - LGD, DEA and ward cubes use the 2014 boundaries
    """
    from rich.table import Table

    from bolster.data_sources.psni import hate_crime

    console = Console()

    if list_geographies:
        console.print("\n[bold blue]Available geographies[/bold blue]\n")
        for row in hate_crime.list_geographies().to_dict("records"):
            console.print(f"  {row['geography']:14} {row['cube']:9} {row['title']}")
        return

    try:
        console.print("\n[bold blue]🚔 PSNI hate motivated incidents and crimes[/bold blue]\n")

        if unallocated:
            df = hate_crime.get_unallocated(geography, force_refresh=force_refresh)
            if motivation:
                df = df[df["motivation"] == motivation]
            if measure:
                df = df[df["measure"] == measure]
        elif ni_totals:
            df = hate_crime.get_hate_crime_ni_totals(
                motivation=motivation, measure=measure, force_refresh=force_refresh
            )
        else:
            df = hate_crime.get_latest_hate_crime(
                geography, motivation=motivation, measure=measure, force_refresh=force_refresh
            )

        if year is None and output_format == "table" and not df.empty:
            year = int(df["year"].max())
        if year is not None:
            df = df[df["year"] == year]
            if df.empty:
                raise click.ClickException(f"No rows for financial year starting {year}")
        df = df.reset_index(drop=True)

        if output_format == "table":
            rich_table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                rich_table.add_column(str(col))
            for _, row in df.iterrows():
                rich_table.add_row(*[str(v) for v in row.values])
            console.print(rich_table)

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]✅ Saved to {save}[/green]")

        if output_format == "table":
            console.print(f"\n[dim]{len(df):,} rows[/dim]")

    except click.ClickException:
        raise
    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="breath-tests")
@click.option(
    "--topic",
    type=click.Choice(["totals", "result", "reason", "month", "day-of-week", "time-of-day"], case_sensitive=False),
    default="totals",
    show_default=True,
    help="Which breakdown to retrieve",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_breath_tests_cmd(topic, output_format, save, force_refresh):
    r"""PSNI Preliminary Breath Tests Statistics.

    How many preliminary breath tests (PBTs) PSNI conducted, their results,
    and why they were carried out — distinct from motoring-offences'
    drink-drug-driving series, which covers enforcement outcomes rather
    than the tests themselves.

    Available topics:

    \b
    totals        - Annual totals and positive/failed-to-provide rate, 2010-present
    result        - Annual breakdown by result (zero/pass/warning/fail/failed to provide)
    reason        - Annual breakdown by reason for test
    month         - Current-year breakdown by month
    day-of-week   - Current-year breakdown by day of week
    time-of-day   - Current-year breakdown by time of day

    Examples:
    \b
        bolster psni breath-tests
        bolster psni breath-tests --topic result
        bolster psni breath-tests --topic day-of-week --format csv

    Source:
        https://www.psni.police.uk/about-us/our-publications-and-reports/official-statistics/motoring-offence-statistics
    """
    from rich.table import Table

    from bolster.data_sources.psni import breath_tests

    console = Console()

    _accessors = {
        "totals": breath_tests.get_annual_totals,
        "result": breath_tests.get_annual_by_result,
        "reason": breath_tests.get_annual_by_reason,
        "month": breath_tests.get_by_month,
        "day-of-week": breath_tests.get_by_day_of_week,
        "time-of-day": breath_tests.get_by_time_of_day,
    }

    try:
        console.print("\n[bold blue]PSNI Preliminary Breath Tests[/bold blue]\n")
        df = _accessors[topic.lower()](force_refresh=force_refresh)
        title = f"Breath Tests — {topic}"

        console.print(f"[bold]{title}[/bold]  ({len(df):,} rows)\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(df):,} rows[/yellow]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]Saved to {save}[/green]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@psni.command(name="road-safety")
@click.option(
    "--dimension",
    type=click.Choice(
        ["annual", "district", "camera-type", "speed", "demographics", "hourly", "detections"],
        case_sensitive=False,
    ),
    default="annual",
    help="Which view to retrieve (default: annual).",
)
@click.option("--year", type=int, help="Restrict to a single calendar year")
@click.option("--camera-type", help="Filter detections by camera type (detections dimension only)")
@click.option("--district", help="Filter detections by Local Government District")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
def psni_road_safety_cmd(dimension, year, camera_type, district, output_format, save, force_refresh):
    """NI Road Safety Partnership safety camera detections.

    Record-level detections from fixed, mobile, average-speed and red light
    running cameras operated by the Northern Ireland Road Safety Partnership,
    published on OpenDataNI from 2011 onwards.

    Dimensions:
        annual - Detections and outcomes per year, with prosecution rate
        district - Detections by Local Government District (with LGD/NUTS3 codes)
        camera-type - Detections by camera type and year
        speed - Detected speed band cross-tabulated against posted limit
        demographics - Offender age band by gender
        hourly - Detections by hour of day
        detections - Raw record-level detections (use --year to limit volume)

    Examples:
        Annual detection totals and prosecution rates::

            bolster psni road-safety

        Detections by district for 2024::

            bolster psni road-safety --dimension district --year 2024

        Mobile camera detections in Belfast as CSV::

            bolster psni road-safety --dimension detections --camera-type "Mobile Speed Camera" --district "Belfast City" --format csv

        Save the hourly profile::

            bolster psni road-safety --dimension hourly --save hourly.csv

    Data Notes:
        - Published in two batches (2011-2019, 2020-2024) with differing headers;
          the module normalises both onto a common schema
        - Reference numbers restart at 1 in each batch and are not globally unique
        - Red light running camera detections record no speed
        - Speed and age are published as bands, not exact values
    """
    from rich.table import Table

    from bolster.data_sources.psni import road_safety_partnership as rsp

    console = Console()

    try:
        console.print("\n[bold blue]🔍 NI Road Safety Partnership[/bold blue]\n")

        if dimension == "annual":
            df = rsp.get_annual_summary(force_refresh=force_refresh)
            title = "Detections by year"
        elif dimension == "district":
            df = rsp.get_detections_by_district(year=year, force_refresh=force_refresh)
            title = "Detections by district"
        elif dimension == "camera-type":
            df = rsp.get_detections_by_camera_type(year=year, force_refresh=force_refresh)
            title = "Detections by camera type"
        elif dimension == "speed":
            df = rsp.get_speed_distribution(year=year, force_refresh=force_refresh)
            title = "Detected speed band by posted limit"
        elif dimension == "demographics":
            df = rsp.get_offender_demographics(year=year, force_refresh=force_refresh)
            title = "Offender age band by gender"
        elif dimension == "hourly":
            df = rsp.get_hourly_profile(year=year, force_refresh=force_refresh)
            title = "Detections by hour of day"
        else:
            df = rsp.get_detections(
                year=year,
                camera_type=camera_type,
                district=district,
                force_refresh=force_refresh,
            )
            title = "Detection records"

        if year and dimension != "annual":
            title = f"{title} — {year}"

        console.print(f"[bold]{title}[/bold]\n")

        if output_format == "table":
            table = Table(show_header=True, header_style="bold cyan")
            for col in df.columns:
                table.add_column(str(col))
            for _, row in df.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(df) > 50:
                console.print(f"[dim]… {len(df) - 50:,} more rows (use --format csv for all)[/dim]")

        elif output_format == "csv":
            click.echo(df.to_csv(index=False), nl=False)

        elif output_format == "json":
            console.print(df.to_json(orient="records", indent=2))

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"\n[green]✅ Saved to {save}[/green]")

        if dimension == "annual":
            latest = df.iloc[-1]
            console.print(
                f"\n[dim]{len(df)} years | {int(latest['year'])}: "
                f"{int(latest['detections']):,} detections, "
                f"{latest['prosecution_rate_pct']}% referred for prosecution[/dim]"
            )
        elif "detections" in df.columns:
            console.print(f"\n[dim]{len(df):,} rows | {int(df['detections'].sum()):,} detections[/dim]")
        else:
            console.print(f"\n[dim]{len(df):,} detection records[/dim]")

    except Exception as e:
        console.print(f"[bold red]❌ Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@nisra.command(name="planning-statistics")
@click.option(
    "--dimension",
    type=click.Choice(["ni", "council", "annual", "council-summary"], case_sensitive=False),
    default="ni",
    help=(
        "Which view to retrieve: 'ni' (quarterly NI-wide, default), "
        "'council' (per-council quarterly), 'annual' (NI financial-year totals), "
        "'council-summary' (per-council aggregate)."
    ),
)
@click.option("--financial-year", help="Filter by financial year, e.g. '2024/25'")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def nisra_planning_statistics_cmd(dimension, financial_year, output_format, force_refresh, save, summary):
    """NISRA Planning Activity Statistics (Department for Infrastructure).

    Quarterly Northern Ireland planning application statistics: applications
    received, decided, approved, withdrawn, and approval rate. NI-wide series
    goes back to Q1 2002/03; council-area breakdowns cover recent quarters
    across the 11 local councils.

    Examples:
        Quarterly NI-wide series (default)::

            bolster nisra planning-statistics

        Per-council quarterly data for the latest financial year::

            bolster nisra planning-statistics --dimension council --financial-year 2024/25

        Annual financial-year totals::

            bolster nisra planning-statistics --dimension annual

        Council summary for 2024/25::

            bolster nisra planning-statistics --dimension council-summary --financial-year 2024/25

        Save to file::

            bolster nisra planning-statistics --save planning.csv

    Source:
        https://www.infrastructure-ni.gov.uk/articles/planning-activity-statistics
    """
    console = Console()

    try:
        dim = dimension.lower()
        with console.status("[bold green]Fetching NI planning statistics..."):
            if dim in ("ni", "annual"):
                data = nisra_planning.get_latest_data(force_refresh=force_refresh)
            else:
                data = nisra_planning.get_latest_council_data(force_refresh=force_refresh)

        if dim == "annual":
            data = nisra_planning.get_annual_totals(data)
        elif dim == "council-summary":
            data = nisra_planning.get_council_summary(data, financial_year=financial_year)
        elif financial_year is not None:
            data = data[data["financial_year"] == financial_year]

        if data.empty:
            console.print("[yellow]No data found for the specified filters[/yellow]")
            return

        console.print("[green]Planning statistics fetched successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")

        if summary and dim in ("ni",):
            total_received = int(data["applications_received"].sum())
            total_decided = int(data["applications_decided"].sum())
            total_approved = int(data["applications_approved"].sum())
            overall_rate = total_approved / total_decided if total_decided else 0.0
            console.print(f"   Applications received: {total_received:,}")
            console.print(f"   Applications decided:  {total_decided:,}")
            console.print(f"   Applications approved: {total_approved:,}")
            console.print(f"   Approval rate:         {overall_rate:.1%}")
            if not save:
                return

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="housing-stock")
@click.option(
    "--geo",
    type=click.Choice(["lgd", "ward", "soa"], case_sensitive=False),
    default="lgd",
    help="Geography level: 'lgd' (default), 'ward', or 'soa'.",
)
@click.option("--year", "year_filter", type=int, default=None, help="Filter to a specific reference year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@allow_fallback_option
def nisra_housing_stock_cmd(geo, year_filter, output_format, force_refresh, save, allow_fallback):  # pragma: no cover
    """NI Housing Stock Statistics (Department of Finance / Land and Property Services).

    Annual dwelling counts by property type (converted apartment, purpose built
    apartment, detached, semi-detached, terrace) at LGD, Ward, or SOA level.
    Coverage: 2008–2026.

    Examples:
        LGD-level housing stock (default)::

            bolster nisra housing-stock

        Filter to a single year::

            bolster nisra housing-stock --year 2024

        Ward-level data::

            bolster nisra housing-stock --geo ward

        Save LGD data to CSV::

            bolster nisra housing-stock --save housing_stock.csv

    Source:
        https://www.finance-ni.gov.uk/topics/housing-stock-statistics
    """
    console = Console()

    try:
        with console.status(f"[bold green]Downloading housing stock data (geo={geo})..."):
            data = nisra_housing_stock.get_latest_housing_stock(
                geo=geo, force_refresh=force_refresh, allow_fallback=allow_fallback
            )

        if year_filter is not None:
            if "year" in data.columns:
                data = data[data["year"] == year_filter]
            if data.empty:
                console.print(f"[yellow]No data found for year {year_filter}[/yellow]")
                return

        console.print("[green]Housing stock data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty and "year" in data.columns:
            console.print(f"[dim]Years: {int(data['year'].min())}–{int(data['year'].max())}[/dim]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="new-dwellings")
@click.option(
    "--measure",
    type=click.Choice(["starts", "completions"], case_sensitive=False),
    default="completions",
    show_default=True,
)
@click.option(
    "--by",
    "breakdown",
    type=click.Choice(["lgd", "legacy-district", "development-type", "property-type"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="lgd: 11 districts from 2015Q2. legacy-district: 26 councils 2005Q1-2015Q1. Others: NI totals from 2005Q1.",
)
@click.option(
    "--development-type",
    type=click.Choice(["all", "private_speculative", "social"], case_sensitive=False),
    default="all",
    show_default=True,
    help="Development type filter (only with --by lgd)",
)
@click.option("--period", help="Quarter such as 2025Q3; an unpublished quarter is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_new_dwellings_cmd(
    measure, breakdown, development_type, period, output_format, force_refresh, save
):  # pragma: no cover
    r"""New dwelling starts and completions (LPS via OpenDataNI), quarterly.

    \b
    Counts of new dwellings started or completed, from NI Building Control
    records, by district, development type (private/speculative or social
    housing) or property type (apartments or houses).

    Examples:
        Completions by district::

            bolster nisra new-dwellings

        Social housing starts by district in one quarter::

            bolster nisra new-dwellings --measure starts --development-type social --period 2025Q3

    Source:
        https://www.opendatani.gov.uk/@land-property/northern-ireland-new-dwelling-completions
    """
    console = Console()
    loaders = {
        ("starts", "legacy-district"): nisra_new_dwellings.get_starts_by_legacy_district,
        ("completions", "legacy-district"): nisra_new_dwellings.get_completions_by_legacy_district,
        ("starts", "development-type"): nisra_new_dwellings.get_starts_by_development_type,
        ("completions", "development-type"): nisra_new_dwellings.get_completions_by_development_type,
        ("starts", "property-type"): nisra_new_dwellings.get_starts_by_property_type,
        ("completions", "property-type"): nisra_new_dwellings.get_completions_by_property_type,
    }

    try:
        with console.status(f"[bold green]Downloading new dwelling {measure} by {breakdown}..."):
            if breakdown == "lgd":
                lgd_loader = (
                    nisra_new_dwellings.get_starts_by_lgd
                    if measure == "starts"
                    else nisra_new_dwellings.get_completions_by_lgd
                )
                data = lgd_loader(development_type=development_type, period=period, force_refresh=force_refresh)
            else:
                data = loaders[(measure, breakdown)](period=period, force_refresh=force_refresh)

        console.print(f"[green]Retrieved {measure} by {breakdown}: {len(data)} rows[/green]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A quarter the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@nisra.command(name="property-vacancy")
@click.option(
    "--source",
    type=click.Choice(["combined", "pxstat", "opendatani"], case_sensitive=False),
    default="combined",
    show_default=True,
    help="combined: PxStat first, OpenDataNI for the other quarters (see the source column).",
)
@click.option("--period", help="Quarter such as 2026Q3; an unpublished quarter is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_property_vacancy_cmd(source, period, output_format, force_refresh, save):  # pragma: no cover
    r"""Quarterly property vacancy rates by district and sector (LPS).

    \b
    Properties recorded as vacant on the LPS rating system, as a percentage of
    all properties, by district for domestic, non-domestic and all properties.

    Examples:
        Latest combined series::

            bolster nisra property-vacancy

        Only the PxStat copy::

            bolster nisra property-vacancy --source pxstat

    Source:
        https://www.opendatani.gov.uk/@land-property/quarterly-property-vacancy-rates-by-district-council-and-sector
    """
    console = Console()
    loaders = {
        "combined": nisra_property_vacancy.get_vacancy_rates,
        "pxstat": nisra_property_vacancy.get_vacancy_rates_pxstat,
        "opendatani": nisra_property_vacancy.get_vacancy_rates_opendatani,
    }

    try:
        with console.status(f"[bold green]Downloading property vacancy rates ({source})..."):
            data = loaders[source](period=period, force_refresh=force_refresh)

        console.print(f"[green]Retrieved vacancy rates ({source}): {len(data)} rows[/green]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A quarter the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@nisra.command(name="census-tenure")
@click.option(
    "--dataset",
    type=click.Choice(["by-lgd", "history"], case_sensitive=False),
    default="by-lgd",
    show_default=True,
    help="by-lgd: households by tenure and district (TS031, 2011 and 2021). history: NI by tenure 1981-2021 (TS001).",
)
@click.option("--year", type=int, help="Census year (by-lgd only); an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_census_tenure_cmd(dataset, year, output_format, force_refresh, save):  # pragma: no cover
    r"""Census household tenure, including private renting, by district.

    \b
    Counts of households (not rents). Private renting in TS031 is
    "Rented from: Private landlord or letting agency".

    Examples:
        bolster nisra census-tenure --year 2021
        bolster nisra census-tenure --dataset history

    Source:
        https://www.nisra.gov.uk/statistics/census
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading census tenure..."):
            if dataset == "history":
                data = nisra_census_tenure.get_household_tenure_history(force_refresh=force_refresh)
            else:
                data = nisra_census_tenure.get_household_tenure_by_lgd(year=year, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


@nisra.command(name="property-sales")
@click.option(
    "--dataset",
    type=click.Choice(
        ["sales-lgd", "sales-urban-rural", "prices-accommodation", "prices-ward", "prices-sale-type"],
        case_sensitive=False,
    ),
    default="sales-lgd",
    show_default=True,
    help="sales-*: quarterly verified sales counts. prices-*: annual descriptive sale-price statistics (GBP).",
)
@click.option("--period", help="Quarter such as 2025Q4 (sales datasets); an unpublished quarter is an error")
@click.option("--year", type=int, help="Calendar year (prices datasets); an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_property_sales_cmd(dataset, period, year, output_format, force_refresh, save):  # pragma: no cover
    r"""Sub-regional residential property sales and sale-price statistics (LPS).

    \b
    Quarterly verified residential sales by district or urban/rural, and annual
    descriptive sale-price statistics (count, minimum, quartiles, median, mean,
    maximum, in GBP) by district and accommodation type, by ward, or by
    district and sale type. Prices are unstandardised and withheld (blank)
    where fewer than 30 sales qualify; use the House Price Index for change.

    Examples:
        Quarterly sales by district::

            bolster nisra property-sales

        Median prices by district and accommodation type in 2024::

            bolster nisra property-sales --dataset prices-accommodation --year 2024

    Source:
        https://www.finance-ni.gov.uk/articles/northern-ireland-house-price-index
    """
    console = Console()
    sales = {
        "sales-lgd": nisra_property_sales.get_verified_sales_by_lgd,
        "sales-urban-rural": nisra_property_sales.get_verified_sales_by_urban_rural,
    }
    prices = {
        "prices-accommodation": nisra_property_sales.get_price_statistics_by_accommodation_type,
        "prices-ward": nisra_property_sales.get_price_statistics_by_ward,
        "prices-sale-type": nisra_property_sales.get_price_statistics_by_sale_type,
    }

    try:
        with console.status(f"[bold green]Downloading property sales ({dataset})..."):
            if dataset in sales:
                data = sales[dataset](period=period, force_refresh=force_refresh)
            else:
                data = prices[dataset](year=year, force_refresh=force_refresh)

        console.print(f"[green]Retrieved {dataset}: {len(data)} rows[/green]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A quarter or year the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@nisra.command(name="housing-indicators")
@click.option(
    "--dataset",
    type=click.Choice(["cost-burden", "cost-burden-ni", "stress", "suitable"], case_sensitive=False),
    default="stress",
    show_default=True,
    help="cost-burden: % households spending 30%+ of income on housing (FRS, 3-year windows). stress: waiting-list "
    "households in housing stress (count). suitable: % satisfied with their home (CHS, with 95% CI).",
)
@click.option("--period", help="Period as published, e.g. 2025/26 or '2021/22 - 2023/24'; unpublished is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_housing_indicators_cmd(dataset, period, output_format, force_refresh, save):  # pragma: no cover
    r"""District housing affordability and pressure indicators (PfG, via PxStat).

    \b
    Survey estimates (cost-burden, suitable) carry sampling error; the stress
    figure is an administrative count of waiting-list applicants.

    Examples:
        Housing stress by district::

            bolster nisra housing-indicators

        Satisfaction with home, with confidence intervals::

            bolster nisra housing-indicators --dataset suitable --period 2025/26
    """
    console = Console()
    loaders = {
        "cost-burden": nisra_housing_indicators.get_housing_cost_burden,
        "cost-burden-ni": nisra_housing_indicators.get_housing_cost_burden_ni,
        "stress": nisra_housing_indicators.get_housing_stress,
        "suitable": nisra_housing_indicators.get_suitable_housing,
    }
    try:
        with console.status(f"[bold green]Downloading housing indicators ({dataset})..."):
            data = loaders[dataset](period=period, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


@nisra.command(name="household-income")
@click.option("--year", type=int, help="Calendar year; an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_household_income_cmd(year, output_format, force_refresh, save):  # pragma: no cover
    """Gross disposable household income per head (GBP, current prices) for NI and the UK nations."""
    console = Console()
    try:
        with console.status("[bold green]Downloading GDHI per head..."):
            data = nisra_household_income.get_gdhi_per_head(year=year, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


@nisra.command(name="mortgage-cases")
@click.option(
    "--dataset",
    type=click.Choice(["cases", "orders"], case_sensitive=False),
    default="cases",
    show_default=True,
    help="cases: received and disposed. orders: final orders by type.",
)
@click.option("--year", type=int, help="Calendar year; an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_mortgage_cases_cmd(dataset, year, output_format, force_refresh, save):  # pragma: no cover
    """Annual High Court mortgage cases and final orders by district (NICTS)."""
    console = Console()
    loader = (
        nisra_mortgage_cases.get_mortgage_cases_by_lgd
        if dataset == "cases"
        else nisra_mortgage_cases.get_mortgage_final_orders_by_lgd
    )
    try:
        with console.status(f"[bold green]Downloading mortgage {dataset}..."):
            data = loader(year=year, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


@nisra.command(name="homelessness")
@click.option(
    "--section",
    type=click.Choice(
        [
            "presentations",
            "acceptances",
            "all",
            *(f"individuals:{t}" for t in nisra_homelessness.list_individuals_tables()),
        ],
        case_sensitive=False,
    ),
    default="presentations",
    help="Households section (presentations, acceptances, all), or an individuals table as individuals:<table> "
    "(default: presentations)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@allow_fallback_option
def nisra_homelessness_cmd(section, output_format, force_refresh, save, allow_fallback):  # pragma: no cover
    """NI Homelessness Bulletin Statistics (DfC / NIHE).

    Biannual homelessness presentations and acceptances by Local Government
    District (LGD) and six-month period (Apr–Sep, Oct–Mar).
    Households sections cover 2018/19 to the newest release that has households
    tables (Oct-Mar 2025/26: DfC's Apr-Sep 2026 bulletin has only individuals
    tables). Individuals tables are chosen with ``--section individuals:<table>``.

    Examples:
        Presentations by LGD (default)::

            bolster nisra homelessness

        Acceptances data::

            bolster nisra homelessness --section acceptances

        Both sections combined::

            bolster nisra homelessness --section all

        Individuals presenting, by district (Apr-Sep 2026 bulletin onwards)::

            bolster nisra homelessness --section individuals:presentations_by_district

        Save to JSON::

            bolster nisra homelessness --section all --format json --save homelessness.json

    Source:
        https://www.communities-ni.gov.uk/articles/northern-ireland-homelessness-bulletin
    """
    console = Console()

    try:
        with console.status(f"[bold green]Downloading homelessness data (section={section})..."):
            if section.startswith("individuals:"):
                data = nisra_homelessness.get_individuals_table(
                    section.split(":", 1)[1], force_refresh=force_refresh, allow_fallback=allow_fallback
                )
            else:
                data = nisra_homelessness.get_latest_data(
                    section=section, force_refresh=force_refresh, allow_fallback=allow_fallback
                )

        console.print("[green]Homelessness data retrieved successfully[/green]")
        release = data.attrs.get("release")
        if release:
            console.print(f"[cyan]Release: {release['title']}[/cyan]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty and "year" in data.columns:
            console.print(f"[dim]Years: {data['year'].min()}–{data['year'].max()}[/dim]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="housing-bulletin")
@click.option(
    "--table",
    default="stock",
    help="Table to show. Use --list-tables to see the options.",
)
@click.option("--list-tables", is_flag=True, help="List available tables and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
@allow_fallback_option
def nisra_housing_bulletin_cmd(table, list_tables, output_format, force_refresh, save, summary, allow_fallback):
    r"""NI Housing Bulletin (DfC, quarterly).

    \b
    Quarterly housing statistics from the Department for Communities - social
    housing starts and completions by tenure, the dwelling stock by tenure and
    district, the social housing waiting list and allocations (in households
    and individuals), new dwelling sales and prices, the Affordable Warmth
    Scheme, and the quarterly homelessness tables (households presenting and
    accepted as homeless, by reason and by household type).

    \b
    The homelessness tables are Northern Ireland-wide; the six-monthly
    LGD-level series is available via `bolster nisra homelessness`.

    Examples:
        Dwelling stock by tenure and district (default)::

            bolster nisra housing-bulletin

        See what tables are published::

            bolster nisra housing-bulletin --list-tables

        Social housing starts by tenure::

            bolster nisra housing-bulletin --table starts

        New dwelling sales and average prices::

            bolster nisra housing-bulletin --table sales --summary

        Households presenting as homeless, by reason::

            bolster nisra housing-bulletin --table presentations-reason

        Save as JSON::

            bolster nisra housing-bulletin --table waiting-list --format json --save wl.json

    Source:
        https://www.communities-ni.gov.uk/articles/northern-ireland-housing-bulletin
    """
    console = Console()

    try:
        if list_tables:
            console.print("[bold]Available tables:[/bold]")
            for name in nisra_housing_bulletin.list_tables():
                console.print(f"   {name}")
            return

        with console.status(f"[bold green]Downloading housing bulletin table '{table}'..."):
            data = nisra_housing_bulletin.get_latest_data(
                table=table, force_refresh=force_refresh, allow_fallback=allow_fallback
            )

        console.print("[green]Housing bulletin data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            if "financial_year" in data.columns:
                console.print(f"   Coverage: {data['financial_year'].min()} to {data['financial_year'].max()}")
            if "lgd" in data.columns:
                console.print(f"   Districts: {data['lgd'].nunique()}")
            numeric = data.select_dtypes(include="number")
            for column in numeric.columns:
                if "price" in column:
                    console.print(f"   {column}: mean {numeric[column].mean():,.0f}")
                else:
                    console.print(f"   {column}: total {numeric[column].sum():,.0f}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        console.print("   - Use --list-tables to check the table name")
        raise click.Abort() from e


@nisra.command(name="housing-statistics")
@click.option("--year", type=int, default=None, help="Reference year of the stock estimate (default: newest edition)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_housing_statistics_cmd(year, output_format, force_refresh, save):
    r"""NI Housing Statistics (DfC, annual): dwelling stock by tenure and district.

    \b
    Table 1.2a of the annual publication. Dwellings rounded to the nearest
    hundred; occupancy and the tenure split are estimated from Census 2021.
    A year that was not published is an error, never another year's data.

    Examples:
        Newest edition::

            bolster nisra housing-statistics

        A specific reference year as JSON::

            bolster nisra housing-statistics --year 2025 --format json

    Source:
        https://www.communities-ni.gov.uk/articles/northern-ireland-housing-statistics
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading housing statistics Table 1.2a..."):
            data = nisra_housing_statistics.get_dwelling_stock_by_tenure(year=year, force_refresh=force_refresh)
        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
        elif output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


_SUICIDE_STATISTICS_TABLES = {
    "by-sex": "get_suicides_by_sex",
    "by-sex-and-age": "get_suicides_by_sex_and_age",
    "by-marital-status": "get_suicides_by_marital_status",
    "rates": "get_suicide_rates",
    "by-occurrence-year": "get_suicides_by_occurrence_year",
    "median-days-to-register": "get_median_days_to_register",
    "by-lgd": "get_suicides_by_lgd",
    "by-hsc-trust": "get_suicides_by_hsc_trust",
    "hsc-trust-rates": "get_hsc_trust_rates",
    "by-constituency": "get_suicides_by_constituency",
    "by-urban-rural": "get_suicides_by_urban_rural",
    "by-deprivation": "get_suicides_by_deprivation",
    "rates-by-deprivation": "get_suicide_rates_by_deprivation",
    "by-method-and-sex": "get_suicides_by_method_and_sex",
    "by-method-and-age": "get_suicides_by_method_and_age",
    "by-method-and-hsc-trust": "get_suicides_by_method_and_hsc_trust",
    "occurring": "get_suicides_by_occurrence",
    "rates-registration-and-occurrence": "get_rates_by_registration_and_occurrence",
    "notes": "get_publisher_notes",
}


@nisra.command(name="suicide-statistics")
@click.option(
    "--table",
    "table",
    type=click.Choice(list(_SUICIDE_STATISTICS_TABLES), case_sensitive=False),
    default="by-sex",
    show_default=True,
    help="Which table to read; 'notes' prints the publisher's Guidance, Notes and Correction Notice sheets",
)
@click.option("--year", type=int, default=None, help="Publication year (default: newest release)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_suicide_statistics_cmd(table, year, output_format, force_refresh, save):
    r"""NISRA suicide statistics: suicides registered in Northern Ireland (annual).

    \b
    Every table of the annual workbook, as published: by sex, age, marital status,
    district, HSC Trust, constituency, urban/rural class, deprivation quintile and
    method, plus registration against occurrence year. Figures are by registration
    year. A year that was not published is an error, never another year's data.

    The publisher's guidance on reporting and use is shown on stderr with every
    table and is available in full with --table notes.

    Examples:
        Registrations by sex with the three-year rolling average::

            bolster nisra suicide-statistics

        The publisher's own guidance and notes::

            bolster nisra suicide-statistics --table notes

    Source:
        https://www.nisra.gov.uk/statistics/cause-death/suicide-deaths
    """
    console = Console()
    Console(stderr=True).print(nisra_suicide_statistics.GUIDANCE_POINTER, markup=False, highlight=False)
    try:
        with console.status("[bold green]Downloading the tables workbook..."):
            fetch = getattr(nisra_suicide_statistics, _SUICIDE_STATISTICS_TABLES[table.lower()])
            data = fetch(year=year, force_refresh=force_refresh)
        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
        elif output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {escape(str(e))}", style="red")
        raise click.Abort() from e


@nisra.command(name="baby-names")
@click.option("--year", type=int, default=None, help="Filter by registration year")
@click.option(
    "--sex",
    type=click.Choice(["Boys", "Girls", "both"], case_sensitive=False),
    default="both",
    help="Filter by sex (default: both)",
)
@click.option("--top", "top_n", type=int, default=None, help="Show only top N names by rank")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_baby_names_cmd(year, sex, top_n, output_format, force_refresh, save):
    r"""NISRA Baby Names for Northern Ireland (1997 to present).

    \b
    Full historical list of all first forenames given to babies registered in
    Northern Ireland, with annual rank and count for every name by sex.

    Examples:
        Top 10 boys' names in 2024::

            bolster nisra baby-names --year 2024 --sex Boys --top 10

        All names for 2023 saved to file::

            bolster nisra baby-names --year 2023 --save baby_names_2023.csv

        Full dataset as JSON::

            bolster nisra baby-names --format json

    Source:
        https://www.nisra.gov.uk/statistics/births/baby-names
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading NISRA baby names data..."):
            data = nisra_baby_names.get_baby_names(force_refresh=force_refresh)

        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        if sex.lower() != "both":
            sex_title = sex.title()
            data = data[data["sex"] == sex_title]
            if data.empty:
                console.print(f"[yellow]No data found for sex '{sex_title}'[/yellow]")
                return

        if top_n is not None:
            data = data[data["rank"] <= top_n]

        console.print("[green]Baby names data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty:
            console.print(
                f"[dim]Years: {data['year'].min()}–{data['year'].max()} | "
                f"Sexes: {', '.join(sorted(data['sex'].unique()))}[/dim]"
            )

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="work-quality")
@click.option("--indicator", default=None, help="Filter by indicator name (e.g. 'job_satisfaction')")
@click.option("--year", type=int, default=None, help="Filter by year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@allow_fallback_option
def nisra_work_quality_cmd(indicator, year, output_format, force_refresh, save, allow_fallback):
    r"""NISRA Work Quality Statistics for Northern Ireland.

    \b
    Seventeen indicators of job quality for employees aged 18 and over,
    drawn from the Labour Force Survey (LFS) and Annual Survey of Hours
    and Earnings (ASHE). Covers 2020 to present with breakdowns by sex,
    age group, deprivation quintile, and skill level.

    Examples:
        All work quality indicators::

            bolster nisra work-quality

        Filter to job satisfaction indicator::

            bolster nisra work-quality --indicator job_satisfaction

        Data for 2023 saved as JSON::

            bolster nisra work-quality --year 2023 --format json --save wq2023.json

    Source:
        https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/work-quality
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading NISRA work quality data..."):
            data = nisra_work_quality.get_latest_work_quality(
                force_refresh=force_refresh, allow_fallback=allow_fallback
            )

        if indicator is not None:
            data = data[data["indicator"] == indicator]
            if data.empty:
                console.print(f"[yellow]No data found for indicator '{indicator}'[/yellow]")
                all_data = nisra_work_quality.get_latest_work_quality(
                    force_refresh=False, allow_fallback=allow_fallback
                )
                available = all_data["indicator"].unique()
                console.print(f"[dim]Available indicators: {', '.join(sorted(available))}[/dim]")
                return

        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print("[green]Work quality data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty and "year" in data.columns:
            console.print(f"[dim]Years: {data['year'].min()}–{data['year'].max()}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="neet")
@click.option(
    "--table",
    type=click.Choice(["quarterly", "status", "uk", "composition", "gender-gap"], case_sensitive=False),
    default="quarterly",
    help="Table to retrieve (default: quarterly)",
)
@click.option("--year", type=int, default=None, help="Filter the quarterly series to a specific year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_neet_cmd(table, year, output_format, force_refresh, save):
    r"""NISRA Young People Not in Education, Employment or Training (NEET).

    \b
    Quarterly Labour Force Survey estimates of 16-24 year olds who are NEET,
    from January-March 2013 to present. NEET is broader than youth
    unemployment: it counts both unemployed and economically inactive young
    people who are not in any education or training.

    \b
    Tables:
        quarterly   - Full time series with counts, rates and 95% confidence intervals
        status      - Labour market status of all 16-24 year olds (latest quarter)
        uk          - NI versus UK NEET rate (latest quarter)
        composition - NEET split into unemployed and economically inactive
        gender-gap  - Male minus female NEET rate, in percentage points

    Examples:
        Full quarterly series::

            bolster nisra neet

        NI versus UK comparison::

            bolster nisra neet --table uk

        2025 quarters saved as JSON::

            bolster nisra neet --year 2025 --format json --save neet2025.json

    Source:
        https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading NISRA NEET data..."):
            if table == "gender-gap":
                data = nisra_neet.get_gender_gap(force_refresh=force_refresh)
            else:
                data = nisra_neet.get_latest_data(table=table, force_refresh=force_refresh)

        if year is not None:
            if "year" not in data.columns:
                console.print(
                    f"[yellow]Table '{table}' is a latest-quarter snapshot and cannot be filtered by year[/yellow]"
                )
                return
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print("[green]NEET data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty and "year" in data.columns:
            console.print(f"[dim]Years: {data['year'].min()}–{data['year'].max()}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="workless-households")
@click.option(
    "--table",
    default="northern-ireland",
    help="Which table to retrieve (default: northern-ireland). Use --list-tables to see all.",
)
@click.option("--list-tables", is_flag=True, help="List available tables and exit")
@click.option("--year", type=int, default=None, help="Filter by year (time series tables only)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full table")
def nisra_workless_households_cmd(table, list_tables, year, output_format, force_refresh, save, summary):
    r"""Working and workless households in Northern Ireland (LFS).

    \b
    Household-level economic activity from the Labour Force Survey. A household
    is "work rich" if every working-age adult is in work, "mixed" if some are,
    and "workless" if none are. This differs from the individual employment
    rate because it captures how employment is distributed across households.

    \b
    Tables:
        northern-ireland          NI quarterly series, 1996-present (default)
        regional                  All UK regions and nations, 1996-present
        status                    Latest NI work rich / mixed / workless split
        household-types           Latest NI households by composition
        female-activity-children  Female activity rate by number of children
        female-activity-age       Female activity rate by age and children
        female-activity-youngest  Female activity rate by age of youngest child

    Examples:
        NI quarterly series::

            bolster nisra workless-households

        Latest economic status split::

            bolster nisra workless-households --table status

        All UK regions for 2025, saved as JSON::

            bolster nisra workless-households --table regional --year 2025 \
                --format json --save regions2025.json

    Source:
        ONS Table C (regional series) and the NISRA quarterly LFS Households
        workbook: https://www.nisra.gov.uk/statistics/work-pay-and-benefits/labour-force-survey
    """
    from rich.console import Console

    console = Console()

    if list_tables:
        console.print("[bold]Available tables:[/bold]")
        for name in nisra_workless_households.list_tables():
            console.print(f"  {name}")
        return

    try:
        with console.status("[bold green]Downloading working and workless household data..."):
            data = nisra_workless_households.get_latest_data(table, force_refresh=force_refresh)

        if year is not None:
            if "year" not in data.columns:
                console.print(f"[yellow]Table '{table}' has no year column[/yellow]")
                return
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print("[green]Working and workless household data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")
        if "year" in data.columns and not data.empty:
            console.print(f"[dim]Years: {data['year'].min()}–{data['year'].max()}[/dim]")

        if summary:
            if "workless_rate" in data.columns:
                latest = data.dropna(subset=["workless_rate"]).iloc[-1]
                console.print(f"\n[bold]{latest['period']}[/bold]")
                console.print(f"  Work rich: {latest['working_rate']:.1f}%")
                console.print(f"  Mixed:     {latest['mixed_rate']:.1f}%")
                console.print(f"  Workless:  {latest['workless_rate']:.1f}%")
            else:
                console.print(f"\n{data.head(10).to_string(index=False)}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Run with --list-tables to see valid table names")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="racial-equality")
@click.option("--indicator", default=None, help="Indicator to retrieve (default: all). Use --list to see them.")
@click.option("--list", "list_indicators", is_flag=True, help="List the available indicators and exit")
@click.option("--year", type=int, default=None, help="Only rows whose period starts in this year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the on-disk PxStat cache and re-download")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_racial_equality_cmd(indicator, list_indicators, year, output_format, force_refresh, save):
    r"""Racial Equality Indicators for Northern Ireland.

    \b
    Annual indicators monitoring the Racial Equality Strategy 2015-2025:
    attitudes to minority ethnic communities, belonging, school outcomes by
    ethnic group, public appointments and police-recorded racist incidents and
    crimes. Output is one tidy row per figure.

    Examples:
        List the indicators::

            bolster nisra racial-equality --list

        Self-reported prejudice, 2025 only::

            bolster nisra racial-equality --indicator prejudice --year 2025

        Police-recorded racist incidents and crimes, saved as JSON::

            bolster nisra racial-equality --indicator racist_incidents_crimes \
                --format json --save racist_crimes.json

    Source:
        NISRA PxStat (``*REI`` cubes): https://data.nisra.gov.uk/
    """
    from rich.console import Console

    console = Console()

    if list_indicators:
        click.echo(nisra_racial_equality.list_indicators().to_csv(index=False), nl=False)
        return

    try:
        with console.status("[bold green]Fetching racial equality indicators..."):
            data = nisra_racial_equality.get_latest_racial_equality_indicators(indicator, force_refresh=force_refresh)

        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[cyan]Rows: {len(data)} | Indicators: {data['indicator'].nunique()}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Run with --list to see valid indicator names")
        raise click.Abort() from e


@nisra.command(name="gender-based-violence")
@click.option(
    "--theme",
    type=click.Choice(sorted(nisra_gbv.THEME_FIELDS), case_sensitive=False),
    default=None,
    help="Theme to retrieve. Use --list to see the series in each.",
)
@click.option("--series", default=None, help="Series within the theme (default: all of the theme)")
@click.option("--list", "list_series", is_flag=True, help="List the available themes and series and exit")
@click.option("--year", type=int, default=None, help="Only rows whose period starts in this year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_gbv_cmd(theme, series, list_series, year, output_format, save):
    r"""Gender-based violence statistics for Northern Ireland.

    \b
    Police recorded victims and domestic abuse, survey experiences, and court
    case processing times, from the NISRA PxStat gender-based violence cubes.
    Recorded counts and survey percentages measure different things and use
    different time bases (financial, calendar and survey years); see
    ``period_basis``. Output is one tidy row per figure.

    Examples:
        List the themes and series::

            bolster nisra gender-based-violence --list

        Police recorded domestic abuse crimes, 2024 financial year::

            bolster nisra gender-based-violence --theme domestic_abuse_recorded \
                --series crimes_all_ages --year 2024

    Source:
        NISRA PxStat (gender-based violence subject): https://data.nisra.gov.uk/
    """
    from rich.console import Console

    console = Console()

    if list_series:
        click.echo(nisra_gbv.list_series().to_csv(index=False), nl=False)
        return
    if theme is None:
        raise click.UsageError("--theme is required (use --list to see the themes and series)")

    getters = {
        "police_recorded_victims": nisra_gbv.get_police_recorded_victims,
        "domestic_abuse_recorded": nisra_gbv.get_domestic_abuse_recorded,
        "survey_experience": nisra_gbv.get_survey_experience,
        "domestic_abuse_survey": nisra_gbv.get_domestic_abuse_survey,
        "case_processing_times": nisra_gbv.get_case_processing_times,
    }

    try:
        with console.status("[bold green]Fetching data..."):
            data = getters[theme](series)

        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[cyan]Rows: {len(data)} | Series: {data['series'].nunique()}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Run with --list to see valid theme and series names")
        raise click.Abort() from e


@nisra.command(name="respect-index")
@click.option(
    "--table",
    type=click.Choice(["index", "questions"], case_sensitive=False),
    default="index",
    help="Table to retrieve (default: index)",
)
@click.option(
    "--group-type",
    type=click.Choice(["all", "sex", "age", "religion", "disability"], case_sensitive=False),
    default=None,
    help="Only this kind of group (index table only)",
)
@click.option("--year", type=int, default=None, help="Only this survey year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Re-discover and re-download the workbook")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_respect_index_cmd(table, group_type, year, output_format, force_refresh, save):
    r"""A Respect Index for Northern Ireland (Everyday Discrimination Scale).

    \b
    The share of adults who feel respected, from the Northern Ireland Life and
    Times survey. Someone counts as respected only if they answered "Never" to all
    nine Everyday Discrimination Scale questions. Output is one row per survey
    year and group.

    Examples:
        The whole series for all adults::

            bolster nisra respect-index --group-type all

        By age in the latest year::

            bolster nisra respect-index --group-type age --year 2025

        Answers to each of the nine questions::

            bolster nisra respect-index --table questions

    Source:
        The Executive Office: https://www.executiveoffice-ni.gov.uk/topics/respect-index
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Fetching the Respect Index..."):
            data = nisra_respect_index.get_latest_data(table, force_refresh=force_refresh)

        if group_type is not None:
            if table != "index":
                console.print("[yellow]--group-type applies to the index table only[/yellow]")
                return
            data = data[data["group_type"] == group_type]
        if year is not None:
            data = data[data["year"] == year]
        if data.empty:
            console.print("[yellow]No data found for those options[/yellow]")
            return

        console.print(f"[cyan]Rows: {len(data)} | Survey years: {data['year'].nunique()}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to re-discover the workbook")
        raise click.Abort() from e


@nisra.command(name="material-footprint")
@click.option(
    "--measure",
    type=click.Choice(["footprint", "per-capita", "all"], case_sensitive=False),
    default="all",
    help="Million tonnes by material, tonnes per person, or both (default: all)",
)
@click.option("--year", type=int, default=None, help="Only this year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the page cache")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_material_footprint_cmd(measure, year, output_format, force_refresh, save):
    r"""Northern Ireland's Material Footprint.

    \b
    A consumption-based measure of the primary raw materials needed to meet the
    demand of Northern Ireland residents, wherever they are extracted: biomass,
    metal ores, fossil fuels and non-metallic minerals, in million tonnes, annually
    from 2001, plus tonnes per person. Output is one tidy row per figure.

    Examples:
        Everything::

            bolster nisra material-footprint

        Tonnes per person in 2023::

            bolster nisra material-footprint --measure per-capita --year 2023

        Material groups saved as JSON::

            bolster nisra material-footprint --measure footprint --format json --save footprint.json

    Source:
        NISRA data-visualisation report linked from GOV.UK, produced by the
        University of Leeds for Defra and the Department for the Economy.
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Fetching material footprint..."):
            data = nisra_material_footprint.get_latest_data(force_refresh=force_refresh)

        wanted = {
            "footprint": [nisra_material_footprint.MEASURE_FOOTPRINT],
            "per-capita": [nisra_material_footprint.MEASURE_PER_CAPITA],
        }.get(measure.lower())
        if wanted is not None:
            data = data[data["measure"].isin(wanted)]
        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[cyan]Rows: {len(data)} | Years: {data['year'].min()}-{data['year'].max()}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - The latest edition's data page may be missing from GOV.UK")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="public-confidence")
@click.option(
    "--breakdown",
    type=click.Choice(
        [
            "awareness",
            "trust-nisra",
            "trust-civil-service",
            "trust-ni-assembly",
            "trust-media",
            "trust-nisra-statistics",
            "all-trust",
        ],
        case_sensitive=False,
    ),
    default="awareness",
    help="Which breakdown to retrieve (default: awareness)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify path)")
def nisra_public_confidence_cmd(breakdown, output_format, force_refresh, save):
    r"""NISRA Public Confidence in Official Statistics (PCOS).

    \b
    Annual survey measuring public awareness of and trust in NISRA and official
    statistics, drawn from the Northern Ireland Continuous Household Survey (CHS).
    Data covers 2009–present for awareness and 2014–present for trust measures.

    Breakdowns:
        awareness             Awareness of NISRA (2009–present)
        trust-nisra           Trust in NISRA as an institution (2014–present)
        trust-civil-service   Trust in the Civil Service (2014–present)
        trust-ni-assembly     Trust in the NI Assembly/elected bodies (2014–present)
        trust-media           Trust in the Media (2014–present)
        trust-nisra-statistics Trust in statistics produced by NISRA (2014–present)
        all-trust             All five trust topics combined (adds topic column)

    Examples:
        Awareness of NISRA over time::

            bolster nisra public-confidence

        Trust in NISRA statistics::

            bolster nisra public-confidence --breakdown trust-nisra-statistics

        All trust topics as JSON::

            bolster nisra public-confidence --breakdown all-trust --format json

        Save awareness data to CSV::

            bolster nisra public-confidence --save awareness.csv

    Source:
        https://www.nisra.gov.uk/statistics/people-and-communities/public-awareness-and-trust-confidence-official-statistics-pcos
    """
    from rich.table import Table

    console = Console()

    # Normalise hyphenated CLI choice to underscore key expected by the module
    breakdown_key = breakdown.replace("-", "_")

    try:
        with console.status("[bold green]Downloading NISRA public confidence data..."):
            data = nisra_public_confidence.get_latest_public_confidence(
                breakdown=breakdown_key,
                force_refresh=force_refresh,
            )

        console.print("[green]Public confidence data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty and "year" in data.columns:
            console.print(f"[dim]Years: {data['year'].min()}–{data['year'].max()}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            rich_table = Table(title=f"NISRA Public Confidence — {breakdown}")
            for col in data.columns:
                rich_table.add_column(col, style="cyan" if col == "year" else "white")
            for _, row in data.iterrows():
                rich_table.add_row(*[str(v) for v in row])
            console.print(rich_table)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="public-expenditure")
@click.option(
    "--view",
    type=click.Choice(["detail", "departments"], case_sensitive=False),
    default="detail",
    help="detail: spend by department, spending area and category; departments: totals by department (default: detail)",
)
@click.option("--year", help="Financial year to show, e.g. 2024/25 (default: all years)")
@click.option(
    "--include-provisional",
    is_flag=True,
    help="Also include the newest year from the NI Executive spending dashboard, flagged provisional",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the cache for the dashboard page")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_public_expenditure_cmd(view, year, include_provisional, output_format, force_refresh, save):
    """NISRA public expenditure — NI Executive spending by department and spending area.

    Spend in £ thousands (cash terms) by financial year, from PxStat matrix PUBEXP
    (final outturn). With --include-provisional the newest year from the NI Executive
    spending dashboard is added, flagged provisional, when PxStat does not yet hold it.

    Source
    ------
    https://www.nisra.gov.uk/statistics/business-economy-and-trade/ni-executive-spending
    """
    from rich.table import Table

    from .data_sources.nisra import public_expenditure as nisra_public_expenditure

    console = Console()

    try:
        if view == "departments":
            data = nisra_public_expenditure.get_department_totals(
                include_provisional=include_provisional, force_refresh=force_refresh
            )
        else:
            data = nisra_public_expenditure.get_latest_data(
                include_provisional=include_provisional, force_refresh=force_refresh
            )

        if year:
            data = data[data["financial_year"] == year]
            if data.empty:
                raise click.ClickException(f"No rows for financial year {year!r}")

        if save:
            if save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            rich_table = Table(title=f"NI public expenditure ({view})")
            for col in data.columns:
                rich_table.add_column(col, style="cyan" if col == "financial_year" else "white")
            for _, row in data.head(200).iterrows():
                rich_table.add_row(*[str(v) for v in row])
            console.print(rich_table)
            if len(data) > 200:
                console.print(f"[yellow]Showing 200 of {len(data)} rows; use --format csv or --save for all[/yellow]")

    except click.ClickException:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="deprivation")
@click.option("--lgd", default=None, help="Filter by Local Government District (case-insensitive substring match)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_deprivation_cmd(lgd, output_format, force_refresh, save):
    """NI Multiple Deprivation Measure 2017 (NIMDM) - SOA-level deprivation ranks.

    Ranks all 890 Super Output Areas on overall deprivation and seven domain
    ranks (income, employment, health/disability, education, access to
    services, living environment, crime/disorder). Rank 1 is the most
    deprived SOA.

    Examples:
        Get all SOA deprivation ranks::

            bolster nisra deprivation

        Filter by Local Government District::

            bolster nisra deprivation --lgd Belfast

        Save to file::

            bolster nisra deprivation --save deprivation.csv

    Data Notes:
        - Source: NIMDM 2017, NISRA
        - 890 Super Output Areas (SOA2001 geography)
        - Static publication; NIMDM2021 pending Census 2021 integration

    Returns:
        DataFrame with columns: lgd, urban_rural, soa_code, soa_name,
        mdm_rank, income_rank, employment_rank, health_disability_rank,
        education_rank, access_to_services_rank, living_environment_rank,
        crime_disorder_rank.

    Note:
        Source: https://www.nisra.gov.uk/publications/nimdm17-soa-level-results
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading NIMDM deprivation data..."):
            data = nisra_deprivation.get_latest_data(force_refresh=force_refresh)

        if lgd:
            data = data[data["lgd"].str.contains(lgd, case=False, na=False)].reset_index(drop=True)

        if data.empty:
            console.print("[yellow]No data found for the specified filters[/yellow]")
            return

        console.print("[green]NIMDM deprivation data retrieved successfully[/green]")
        console.print(f"[cyan]SOAs: {len(data)}[/cyan]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            from rich.table import Table

            rich_table = Table(title="NIMDM Deprivation Ranks")
            for col in data.columns:
                rich_table.add_column(col, style="white")
            for _, row in data.head(20).iterrows():
                rich_table.add_row(*[str(v) for v in row])
            console.print(rich_table)
            if len(data) > 20:
                console.print(f"[dim]... and {len(data) - 20} more rows (use --format csv to see all)[/dim]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="deprivation-lgd")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_deprivation_lgd_cmd(output_format, force_refresh, save):
    """NIMDM 2017 deprivation summarised by Local Government District.

    One row per district: SOA count, number and share of SOAs in the
    most-deprived 10% and 20% of NI SOAs, mean/median MDM rank and mean
    domain ranks. Rank 1 is the most deprived.

    Examples:
        Show the district summary::

            bolster nisra deprivation-lgd

        Save to file::

            bolster nisra deprivation-lgd --save deprivation_lgd.csv

    Data Notes:
        - Health and employment domains are built partly from benefit and
          health data, so they are coupled with benefit uptake; treat
          deprivation as a correlate of need, not an independent explanation
        - NIMDM is the 2017 edition

    Note:
        Source: https://www.nisra.gov.uk/publications/nimdm17-soa-level-results
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading NIMDM deprivation data..."):
            data = nisra_deprivation.summarise_by_lgd(nisra_deprivation.get_latest_data(force_refresh=force_refresh))

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            from rich.table import Table

            rich_table = Table(title="NIMDM 2017 Deprivation by Local Government District")
            for col in ["lgd", "soa_count", "share_most_deprived_10pct", "share_most_deprived_20pct", "mean_mdm_rank"]:
                rich_table.add_column(col, style="white")
            for _, row in data.iterrows():
                rich_table.add_row(
                    row["lgd"],
                    str(row["soa_count"]),
                    f"{row['share_most_deprived_10pct']:.1%}",
                    f"{row['share_most_deprived_20pct']:.1%}",
                    f"{row['mean_mdm_rank']:.0f}",
                )
            console.print(rich_table)
            console.print("[dim]Use --format csv for the median and domain mean ranks[/dim]")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="disease-prevalence")
@click.option("--register", default=None, help="Filter by register name (case-insensitive substring match)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option(
    "--level",
    type=click.Choice(["ni", "gp"], case_sensitive=False),
    default="ni",
    show_default=True,
    help="Data level: 'ni' for NI-level summary, 'gp' for GP-practice-level data",
)
@click.option("--lcg", default=None, help="Filter by LCG name (only applies with --level gp)")
def nisra_disease_prevalence_cmd(register, output_format, force_refresh, save, level, lcg):
    r"""NI Raw Disease Prevalence Statistics (Department of Health).

    \b
    Annual disease register sizes and prevalence per 1,000 patients for
    Northern Ireland, covering 2004/05 to the most recently published year.
    Data originate from GP clinical disease registers (QOF).

    Examples:
        Full NI disease prevalence time series::

            bolster nisra disease-prevalence

        Filter to hypertension register::

            bolster nisra disease-prevalence --register hypertension

        GP-practice-level data for Belfast LCG::

            bolster nisra disease-prevalence --level gp --lcg Belfast

        Export GP data as CSV::

            bolster nisra disease-prevalence --level gp --format csv --save gp.csv

        Latest data as JSON::

            bolster nisra disease-prevalence --format json

    Source:
        https://www.health-ni.gov.uk/articles/prevalence-statistics
    """
    from rich.table import Table as RichTable

    console = Console()

    try:
        if level == "gp":
            with console.status("[bold green]Downloading GP-practice disease prevalence data..."):
                data = nisra_disease_prevalence.get_latest_gp_prevalence(force_refresh=force_refresh)

            if lcg is not None:
                mask = data["lcg"].str.contains(lcg, case=False, na=False)
                data = data[mask]
                if data.empty:
                    console.print(f"[yellow]No data found for LCG matching '{lcg}'[/yellow]")
                    all_lcgs = nisra_disease_prevalence.get_latest_gp_prevalence()["lcg"].dropna().unique()
                    console.print(f"[dim]Available LCGs: {', '.join(sorted(all_lcgs))}[/dim]")
                    return
        else:
            with console.status("[bold green]Downloading NI disease prevalence data..."):
                data = nisra_disease_prevalence.get_latest_disease_prevalence(force_refresh=force_refresh)

        if register is not None:
            mask = data["register"].str.contains(register, case=False, na=False)
            data = data[mask]
            if data.empty:
                console.print(f"[yellow]No data found for register matching '{register}'[/yellow]")
                if level == "gp":
                    available = nisra_disease_prevalence.get_latest_gp_prevalence()["register"].unique()
                else:
                    available = nisra_disease_prevalence.get_latest_disease_prevalence()["register"].unique()
                console.print(f"[dim]Available registers: {', '.join(sorted(available))}[/dim]")
                return

        level_label = "GP Practice" if level == "gp" else "NI Summary"
        console.print("[green]Disease prevalence data retrieved successfully[/green]")
        if level == "gp":
            console.print(
                f"[cyan]Rows: {len(data)} | Practices: {data['practice_code'].nunique()} | "
                f"Registers: {data['register'].nunique()} | "
                f"Years: {data['financial_year'].nunique()}[/cyan]"
            )
        else:
            console.print(
                f"[cyan]Rows: {len(data)} | Registers: {data['register'].nunique()} | "
                f"Years: {data['financial_year'].nunique()}[/cyan]"
            )

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(data.to_csv(index=False), nl=False)
        else:
            # Rich table — show a summary view
            if level == "gp":
                rich_table = RichTable(title=f"NI Disease Prevalence ({level_label})")
                rich_table.add_column("Financial Year", style="cyan", width=12)
                rich_table.add_column("Practice", style="dim", width=8)
                rich_table.add_column("LCG", style="white", width=14)
                rich_table.add_column("Register", style="white")
                rich_table.add_column("Reg. Patients", justify="right", style="green")
                rich_table.add_column("Prev /1000", justify="right", style="yellow")

                for _, row in data.head(200).iterrows():
                    pat = f"{int(row['registered_patients']):,}" if pd.notna(row["registered_patients"]) else "-"
                    prev = f"{row['prevalence_per_1000']:.1f}" if pd.notna(row["prevalence_per_1000"]) else "-"
                    rich_table.add_row(
                        str(row["financial_year"]),
                        str(row["practice_code"]),
                        str(row["lcg"]) if pd.notna(row["lcg"]) else "-",
                        str(row["register"]),
                        pat,
                        prev,
                    )
                if len(data) > 200:
                    console.print(f"[dim](showing first 200 of {len(data):,} rows — use --save to export all)[/dim]")
            else:
                rich_table = RichTable(title=f"NI Disease Prevalence ({level_label})")
                rich_table.add_column("Financial Year", style="cyan", width=14)
                rich_table.add_column("Register", style="white")
                rich_table.add_column("Registered Patients", justify="right", style="green")
                rich_table.add_column("Prevalence /1000", justify="right", style="yellow")

                for _, row in data.iterrows():
                    pat = f"{int(row['registered_patients']):,}" if pd.notna(row["registered_patients"]) else "-"
                    prev = f"{row['prevalence_per_1000']:.1f}" if pd.notna(row["prevalence_per_1000"]) else "-"
                    rich_table.add_row(
                        str(row["financial_year"]),
                        str(row["register"]),
                        pat,
                        prev,
                    )

            console.print(rich_table)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


def _emit_hsc_frame(console, data, output_format, save, title):
    """Save or render an HSC frame, formatting dates and numerics generically."""
    from rich.table import Table as RichTable

    if save:
        try:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return
        except PermissionError:
            console.print(f"[red]Error: Permission denied writing to {save}[/red]")
            return
        except Exception as e:
            console.print(f"[red]Error saving file: {e}[/red]")
            return

    if output_format == "json":
        click.echo(data.to_json(orient="records", indent=2))
        return
    if output_format == "csv":
        click.echo(data.to_csv(index=False), nl=False)
        return

    rich_table = RichTable(title=title)
    numeric = [column for column in data.columns if pd.api.types.is_numeric_dtype(data[column])]
    for column in data.columns:
        rich_table.add_column(
            column.replace("_", " ").title(),
            justify="right" if column in numeric else "left",
            style="green" if column in numeric else "cyan",
        )

    for _, row in data.head(200).iterrows():
        cells = []
        for column in data.columns:
            value = row[column]
            if pd.isna(value):
                cells.append("-")
            elif isinstance(value, pd.Timestamp):
                cells.append(value.date().isoformat())
            elif column in numeric:
                # Rates and shares would collapse to 0.1 at one decimal place; the
                # pay-band view mixes them with absolute WTE in a single column
                cells.append(f"{value:,.3f}" if 0 < abs(value) < 1 else f"{value:,.1f}")
            else:
                cells.append(str(value))
        rich_table.add_row(*cells)

    console.print(rich_table)
    if len(data) > 200:
        console.print(f"[dim](showing first 200 of {len(data):,} rows — use --save to export all)[/dim]")


@nisra.command(name="hsc-workforce")
@click.option(
    "--view",
    type=click.Choice(
        ["summary", "staff-group", "organisation", "cross-tab", "pay-band", "turnover"], case_sensitive=False
    ),
    default="summary",
    show_default=True,
    help="Which breakdown to return",
)
@click.option("--period", default=None, help="Bulletin to read, e.g. 'March 2026' (default: latest)")
@click.option("--sub", is_flag=True, help="Use the profession-level cut (--view staff-group only)")
@click.option(
    "--measure",
    type=click.Choice(["leavers", "joiners", "stability"], case_sensitive=False),
    default="leavers",
    show_default=True,
    help="Turnover series (--view turnover only)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_hsc_workforce_cmd(view, period, sub, measure, output_format, force_refresh, save):
    r"""NI HSC Workforce Statistics (Department of Health).

    \b
    Quarterly size, composition and turnover of the Health and Social Care
    workforce in Northern Ireland, from March 2021 to the latest census point.
    Figures are whole-time equivalents (WTE) unless stated otherwise.

    Examples:
        Headline WTE and headcount time series::

            bolster nisra hsc-workforce

        WTE by staff group::

            bolster nisra hsc-workforce --view staff-group

        Profession-level cut::

            bolster nisra hsc-workforce --view staff-group --sub

        Staff group by employing organisation::

            bolster nisra hsc-workforce --view cross-tab

        Joiners for each financial year::

            bolster nisra hsc-workforce --view turnover --measure joiners

        Read an older bulletin::

            bolster nisra hsc-workforce --period "September 2025"

    Source:
        https://www.health-ni.gov.uk/articles/staff-numbers
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading HSC workforce bulletin..."):
            if view == "summary":
                data = nisra_hsc_workforce.get_workforce_summary(period=period, force_refresh=force_refresh)
            elif view == "staff-group":
                data = nisra_hsc_workforce.get_workforce_by_staff_group(
                    period=period, sub=sub, force_refresh=force_refresh
                )
            elif view == "organisation":
                data = nisra_hsc_workforce.get_workforce_by_organisation(period=period, force_refresh=force_refresh)
            elif view == "cross-tab":
                data = nisra_hsc_workforce.get_staff_group_by_organisation(period=period, force_refresh=force_refresh)
            elif view == "pay-band":
                data = nisra_hsc_workforce.get_pay_band_distribution(period=period, force_refresh=force_refresh)
            else:
                data = nisra_hsc_workforce.get_turnover(period=period, measure=measure, force_refresh=force_refresh)

        if data.empty:
            console.print("[yellow]No data found for the specified options[/yellow]")
            return

        console.print("[green]HSC workforce data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data):,}[/cyan]")

        _emit_hsc_frame(console, data, output_format, save, f"HSC Workforce ({view})")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="hsc-recruitment")
@click.option(
    "--view",
    type=click.Choice(
        ["pay-band", "staff-group", "organisation", "rates", "profession", "doctors"], case_sensitive=False
    ),
    default="staff-group",
    show_default=True,
    help="Which breakdown to return",
)
@click.option("--period", default=None, help="Bulletin to read, e.g. 'March 2026' (default: latest)")
@click.option("--sub", is_flag=True, help="Use the profession-level cut where available")
@click.option(
    "--grade",
    type=click.Choice(["consultant", "locum", "sas"], case_sensitive=False),
    default="consultant",
    show_default=True,
    help="Doctor grade (--view doctors only)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_hsc_recruitment_cmd(view, period, sub, grade, output_format, force_refresh, save):
    r"""NI HSC Active Recruitment Statistics (Department of Health).

    \b
    Quarterly vacancy counts and vacancy rates across the Health and Social
    Care workforce in Northern Ireland, from March 2017 to the latest census
    point. Consultant and SAS doctor vacancies begin in March 2020.

    Examples:
        Vacancies by staff group::

            bolster nisra hsc-recruitment

        Vacancy rates as a proportion of funded posts::

            bolster nisra hsc-recruitment --view rates

        Vacancies by employing organisation::

            bolster nisra hsc-recruitment --view organisation

        Consultant vacancies by specialty::

            bolster nisra hsc-recruitment --view doctors --grade consultant

        Export the profession breakdown::

            bolster nisra hsc-recruitment --view profession --format csv --save vacancies.csv

    Source:
        https://www.health-ni.gov.uk/articles/staff-vacancies
    """
    console = Console()

    try:
        with console.status("[bold green]Downloading HSC vacancies bulletin..."):
            if view == "pay-band":
                data = nisra_hsc_recruitment.get_vacancies_by_pay_band(
                    period=period, sub=sub, force_refresh=force_refresh
                )
            elif view == "staff-group":
                data = nisra_hsc_recruitment.get_vacancies_by_staff_group(
                    period=period, sub=sub, force_refresh=force_refresh
                )
            elif view == "organisation":
                data = nisra_hsc_recruitment.get_vacancies_by_organisation(period=period, force_refresh=force_refresh)
            elif view == "rates":
                data = nisra_hsc_recruitment.get_vacancy_rates(period=period, sub=sub, force_refresh=force_refresh)
            elif view == "profession":
                data = nisra_hsc_recruitment.get_vacancies_by_profession(period=period, force_refresh=force_refresh)
            else:
                data = nisra_hsc_recruitment.get_doctor_vacancies(
                    period=period, grade=grade, force_refresh=force_refresh
                )

        if data.empty:
            console.print("[yellow]No data found for the specified options[/yellow]")
            return

        console.print("[green]HSC vacancy data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data):,}[/cyan]")

        _emit_hsc_frame(console, data, output_format, save, f"HSC Vacancies ({view})")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="gms")
@click.option(
    "--view",
    type=click.Choice(
        [
            "list-size",
            "registered-patients",
            "gp-count",
            "practice-count",
            "funding",
            "proximity",
            "topic",
            "by-practice",
            "list-topics",
        ],
        case_sensitive=False,
    ),
    default="list-size",
    show_default=True,
    help="Which breakdown to return",
)
@click.option(
    "--cadence",
    type=click.Choice(["annual", "quarterly"], case_sensitive=False),
    default="annual",
    show_default=True,
    help="Publication cadence (--view topic/by-practice/list-topics only; other views are annual-only)",
)
@click.option("--topic", default=None, help="Topic name for --view topic; see --view list-topics")
@click.option(
    "--level",
    type=click.Choice(["trust", "lgd", "federation", "deprivation_quintile", "none"], case_sensitive=False),
    default="trust",
    show_default=True,
    help="Geography level; use 'none' for topics with a single NI-wide/UK-wide breakdown",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_gms_cmd(view, cadence, topic, level, output_format, force_refresh, save):
    r"""NI General Medical Services (GMS) Statistics (BSO/FPS).

    \b
    GP practices, GPs, registered patients, funding and access equity across
    Northern Ireland, by Health and Social Care Trust, Local Government
    District, or GP Federation. Annual figures run 2014 to present (GP
    headcount back to 1985); quarterly figures run from 2017/18.

    Examples:
        Average GP list size by trust::

            bolster nisra gms

        Registered patients by GP Federation::

            bolster nisra gms --view registered-patients --level federation

        Patient-to-practice proximity by deprivation quintile::

            bolster nisra gms --view proximity --level deprivation_quintile

        List every topic available in the annual workbook::

            bolster nisra gms --view list-topics

        A specific topic not covered by a named view::

            bolster nisra gms --view topic --topic gps_by_contractor_type --level none

        Per-practice quarterly patient counts::

            bolster nisra gms --view by-practice --cadence quarterly

    Source:
        https://www.gov.uk/government/collections/general-medical-services-gms-statistics-for-northern-ireland
    """
    console = Console()
    level_value = None if level == "none" else level

    try:
        with console.status("[bold green]Downloading GMS statistics...[/bold green]"):
            if view == "list-topics":
                topics = nisra_gms.list_annual_topics() if cadence == "annual" else nisra_gms.list_quarterly_topics()
                for topic_name, topic_level in topics:
                    console.print(f"  {topic_name}" + (f" (level={topic_level})" if topic_level else ""))
                return
            if view == "list-size":
                data = nisra_gms.get_list_size(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "registered-patients":
                data = nisra_gms.get_registered_patients(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "gp-count":
                data = nisra_gms.get_gp_count(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "practice-count":
                data = nisra_gms.get_practice_count(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "funding":
                data = nisra_gms.get_funding_per_patient(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "proximity":
                data = nisra_gms.get_patient_proximity(level=level_value or "trust", force_refresh=force_refresh)
            elif view == "by-practice":
                data = (
                    nisra_gms.get_latest_registered_patients_by_practice(force_refresh=force_refresh)
                    if cadence == "annual"
                    else nisra_gms.get_latest_quarterly_patients_by_practice(force_refresh=force_refresh)
                )
            else:
                if not topic:
                    raise click.UsageError("--topic is required for --view topic; see --view list-topics")
                data = (
                    nisra_gms.get_annual_data(topic, level_value, force_refresh=force_refresh)
                    if cadence == "annual"
                    else nisra_gms.get_quarterly_data(topic, level_value, force_refresh=force_refresh)
                )

        if data.empty:
            console.print("[yellow]No data found for the specified options[/yellow]")
            return

        console.print("[green]GMS data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data):,}[/cyan]")

        _emit_hsc_frame(console, data, output_format, save, f"GMS ({view})")

    except click.UsageError:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="ophthalmic")
@click.option(
    "--view",
    type=click.Choice(
        ["activity", "practices", "practitioners", "annual-activity", "annual-practices", "unallocated"],
        case_sensitive=False,
    ),
    default="activity",
    show_default=True,
    help="Which breakdown to return (views starting 'annual-' and 'unallocated' read PxStat)",
)
@click.option(
    "--measure",
    type=click.Choice(["sight_tests", "vouchers", "repairs_replacements"], case_sensitive=False),
    default="sight_tests",
    show_default=True,
    help="Quarterly activity measure (--view activity only)",
)
@click.option(
    "--level",
    type=click.Choice(["trust", "lgd", "age_sex", "assembly_area", "dea"], case_sensitive=False),
    default="trust",
    show_default=True,
    help="Breakdown: quarterly activity takes trust, lgd or age_sex; quarterly practices trust or lgd; "
    "annual views trust, lgd, assembly_area or dea",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download of the quarterly workbook even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_ophthalmic_cmd(view, measure, level, output_format, force_refresh, save):
    r"""NI General Ophthalmic Services (GOS) Statistics (BSO/FPS).

    \b
    NHS sight tests, vouchers, repairs and replacements, and the practices and
    practitioners that claim for them. Quarterly figures run from Q1 2017/18 and
    are marked provisional by the publisher; annual figures (from PxStat) run
    2017/18 to present. Counts are of claims paid in the period.

    Examples:
        Quarterly sight tests by Health Trust::

            bolster nisra ophthalmic

        Quarterly vouchers by Local Government District::

            bolster nisra ophthalmic --measure vouchers --level lgd

        Sight tests by gender and age group::

            bolster nisra ophthalmic --level age_sex

        Quarterly practice counts::

            bolster nisra ophthalmic --view practices

        Annual activity by Assembly Area::

            bolster nisra ophthalmic --view annual-activity --level assembly_area

        Activity in the Northern Ireland total but in no area::

            bolster nisra ophthalmic --view unallocated

    Data source:
        https://www.gov.uk/government/collections/general-ophthalmic-services-statistics-for-northern-ireland
    """
    console = Console()
    level_value = level.lower()

    try:
        with console.status("[bold green]Downloading ophthalmic services statistics...[/bold green]"):
            if view == "activity":
                data = nisra_ophthalmic.get_quarterly_activity(
                    measure.lower(), level_value, force_refresh=force_refresh
                )
            elif view == "practices":
                data = nisra_ophthalmic.get_quarterly_practices(level_value, force_refresh=force_refresh)
            elif view == "practitioners":
                data = nisra_ophthalmic.get_quarterly_practitioners(force_refresh=force_refresh)
            elif view == "annual-activity":
                data = nisra_ophthalmic.get_annual_activity(level_value)
            elif view == "annual-practices":
                data = nisra_ophthalmic.get_annual_practices(level_value)
            else:
                data = nisra_ophthalmic.get_annual_unallocated(level_value)

        if data.empty:
            console.print("[yellow]No data found for the specified options[/yellow]")
            return

        console.print("[green]Ophthalmic services data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data):,}[/cyan]")

        _emit_hsc_frame(console, data, output_format, save, f"Ophthalmic services ({view})")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check the --view and --level combination is one the view supports")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="dental")
@click.option(
    "--view",
    type=click.Choice(
        [
            "registrations",
            "treatments",
            "practices",
            "dentists",
            "annual-registrations",
            "annual-treatments",
            "annual-dentists",
            "unallocated",
        ],
        case_sensitive=False,
    ),
    default="registrations",
    show_default=True,
    help="Which breakdown to return (views starting 'annual-' and 'unallocated' read PxStat)",
)
@click.option(
    "--measure",
    type=click.Choice(["fillings", "extractions", "x_rays", "crowns"], case_sensitive=False),
    default="fillings",
    show_default=True,
    help="Quarterly treatment measure (--view treatments only)",
)
@click.option(
    "--level",
    type=click.Choice(["trust", "lgd", "assembly_area", "age_sex", "dea"], case_sensitive=False),
    default="trust",
    show_default=True,
    help="Breakdown: quarterly registrations take trust, lgd, assembly_area or age_sex; quarterly treatments "
    "trust, lgd or age_sex; quarterly practices and dentists trust, lgd or assembly_area; annual views trust, lgd, "
    "assembly_area or dea",
)
@click.option(
    "--series",
    type=click.Choice(["treatments", "registrations", "dentists_and_surgeries"], case_sensitive=False),
    default="treatments",
    show_default=True,
    help="Annual series to compare with its Northern Ireland total (--view unallocated only)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download of the quarterly workbook even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_dental_cmd(view, measure, level, series, output_format, force_refresh, save):
    r"""NI General Dental Services (GDS) Statistics (BSO/FPS).

    \b
    NHS dental registrations, treatments (fillings, extractions, crowns and
    X-rays), and the practices and dentists that provide them. Quarterly figures
    run from Q1 2017/18 and are marked provisional by the publisher; annual
    figures (from PxStat) run 2013/14 to present. Quarterly registrations are a
    snapshot, not additive across quarters.

    Examples:
        Quarterly registrations by Health Trust::

            bolster nisra dental

        Quarterly fillings by Local Government District::

            bolster nisra dental --view treatments --measure fillings --level lgd

        Registrations by gender and age group::

            bolster nisra dental --level age_sex

        Quarterly dental practices by Assembly Area::

            bolster nisra dental --view practices --level assembly_area

        Annual registrations by age band::

            bolster nisra dental --view annual-registrations

        Treatments in the Northern Ireland total but in no area::

            bolster nisra dental --view unallocated --series treatments

    Data source:
        https://www.gov.uk/government/collections/general-dental-services-statistics-for-northern-ireland
    """
    console = Console()
    level_value = level.lower()

    try:
        with console.status("[bold green]Downloading dental services statistics...[/bold green]"):
            if view == "registrations":
                data = nisra_dental.get_quarterly_registrations(level_value, force_refresh=force_refresh)
            elif view == "treatments":
                data = nisra_dental.get_quarterly_treatments(measure.lower(), level_value, force_refresh=force_refresh)
            elif view == "practices":
                data = nisra_dental.get_quarterly_practices(level_value, force_refresh=force_refresh)
            elif view == "dentists":
                data = nisra_dental.get_quarterly_dentists(level_value, force_refresh=force_refresh)
            elif view == "annual-registrations":
                data = nisra_dental.get_annual_registrations(level_value)
            elif view == "annual-treatments":
                data = nisra_dental.get_annual_treatments(level_value)
            elif view == "annual-dentists":
                data = nisra_dental.get_annual_dentists_and_surgeries(level_value)
            else:
                data = nisra_dental.get_annual_unallocated(series.lower(), level_value)

        if data.empty:
            console.print("[yellow]No data found for the specified options[/yellow]")
            return

        console.print("[green]Dental services data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data):,}[/cyan]")

        _emit_hsc_frame(console, data, output_format, save, f"Dental services ({view})")

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check the --view and --level combination is one the view supports")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="quarterly-employment-survey")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option(
    "--adjusted/--unadjusted",
    default=True,
    help="Use seasonally adjusted series (default: adjusted)",
)
@click.option("--year", type=int, default=None, help="Filter by year")
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_qes_cmd(output_format, adjusted, year, force_refresh, save):
    r"""NISRA Quarterly Employment Survey (QES).

    \b
    Employee jobs in Northern Ireland by sector (manufacturing, construction,
    services, other), Q1 1998 to present. Seasonally adjusted by default.

    Examples:
        All QES data (seasonally adjusted)::

            bolster nisra quarterly-employment-survey

        Unadjusted series saved as JSON::

            bolster nisra quarterly-employment-survey --unadjusted --format json --save qes.json

        Filter to 2024::

            bolster nisra quarterly-employment-survey --year 2024

    Source:
        https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/quarterly-employment-survey
    """
    from bolster.data_sources.nisra import quarterly_employment_survey as qes_module

    console = Console()
    try:
        with console.status("[bold green]Downloading NISRA Quarterly Employment Survey data..."):
            data = qes_module.get_latest_qes(force_refresh=force_refresh, adjusted=adjusted)

        if year is not None:
            data = data[data["year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for year {year}[/yellow]")
                return

        console.print(f"[cyan]📊 {len(data):,} records[/cyan]")

        if save:
            if output_format == "json":
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]✅ Saved to {save}[/green]")
        elif output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="claimant-count")
@click.option(
    "--breakdown",
    type=click.Choice(["headline", "age", "lgd", "pca", "ttwa"], case_sensitive=False),
    default="headline",
    help="Data breakdown to retrieve (default: headline)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_claimant_count_cmd(breakdown, output_format, force_refresh, save):
    r"""NISRA Claimant Count statistics (UC + JSA).

    \b
    Monthly experimental statistics measuring the number of people claiming
    Universal Credit (UC) or Jobseeker's Allowance (JSA) principally for
    the reason of being unemployed. Data covers Northern Ireland with
    multiple geographic and demographic breakdowns.

    Breakdowns available:
        headline    NI total by sex, seasonally adjusted + non-SA (from 1997)
        age         NI total by age band: 16-24, 25-49, 50+ (from 2013)
        lgd         11 Local Government Districts (current month snapshot)
        pca         18 Parliamentary Constituency Areas (current month snapshot)
        ttwa        10 Travel-to-Work Areas (current month snapshot)

    Examples:
        Show latest headline claimant count in a table::

            bolster nisra claimant-count

        Show age breakdown as CSV::

            bolster nisra claimant-count --breakdown age --format csv

        Save LGD data to file::

            bolster nisra claimant-count --breakdown lgd --save lgd.csv

        Export PCA data as JSON::

            bolster nisra claimant-count --breakdown pca --format json --save pca.json

    Source:
        https://www.nisra.gov.uk/statistics/labour-market-and-social-welfare/claimant-count
    """
    from rich.table import Table

    from bolster.data_sources.nisra import claimant_count as cc_module

    console = Console()

    try:
        with console.status(f"[bold green]Downloading NISRA claimant count ({breakdown})..."):
            data = cc_module.get_latest_claimant_count(breakdown=breakdown, force_refresh=force_refresh)

        console.print(f"[green]Claimant count ({breakdown}) retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")

        if not data.empty and "date" in data.columns:
            min_date = data["date"].min()
            max_date = data["date"].max()
            if pd.notna(min_date) and pd.notna(max_date):
                console.print(f"[dim]Date range: {min_date.strftime('%b %Y')} – {max_date.strftime('%b %Y')}[/dim]")

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", date_format="iso", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "table":
            table = Table(title=f"Claimant Count — {breakdown}", show_header=True, header_style="bold cyan")
            for col in data.columns:
                table.add_column(str(col))
            for _, row in data.head(50).iterrows():
                table.add_row(*[str(v) for v in row.values])
            console.print(table)
            if len(data) > 50:
                console.print(f"\n[yellow]Showing first 50 of {len(data)} rows[/yellow]")

        elif output_format == "csv":
            click.echo(data.to_csv(index=False))

        elif output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        console.print("   - Visit NISRA website to verify data availability")
        raise click.Abort() from e


@nisra.command(name="armed-forces-veterans")
@click.option(
    "--table",
    default="AFV001",
    show_default=True,
    help="Table number to show, e.g. AFV001. Use --list-tables to see the catalogue.",
)
@click.option("--list-tables", is_flag=True, help="List the full table catalogue and exit")
@click.option(
    "--geography",
    type=click.Choice(["NI", "LGD", "HSCT"], case_sensitive=False),
    help="Filter to a single geography level (default: all levels available for the table)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_armed_forces_veterans_cmd(table, list_tables, geography, output_format, force_refresh, save):
    r"""Census 2021: UK Armed Forces Veterans for Northern Ireland.

    \b
    A one-off Census 2021 topic report estimating NI's veteran population by
    linking the Ministry of Defence's Service Leavers Database against Census
    records. Published as 138 separate cross-tabulation tables (age, sex,
    health, housing, employment and more) at NI, LGD and/or HSCT level.

    \b
    This is a static snapshot — the underlying data will never change, so
    downloads are cached indefinitely.

    Examples:
        Headline veteran/non-veteran population (default table)::

            bolster nisra armed-forces-veterans

        See the full table catalogue::

            bolster nisra armed-forces-veterans --list-tables

        A specific table, filtered to one geography level::

            bolster nisra armed-forces-veterans --table AFV009 --geography LGD

        Save as JSON::

            bolster nisra armed-forces-veterans --table AFV001 --format json --save afv001.json

    Source:
        https://www.nisra.gov.uk/publications/census-2021-uk-armed-forces-veterans-for-northern-ireland
    """
    from rich.table import Table

    console = Console()

    try:
        if list_tables:
            catalogue = nisra_armed_forces_veterans.list_tables(force_refresh=force_refresh)
            table_ui = Table(title="Armed Forces Veterans — Table Catalogue", show_lines=False)
            table_ui.add_column("Table", style="bold cyan")
            table_ui.add_column("Title")
            table_ui.add_column("Geographies", style="dim")
            for _, row in catalogue.iterrows():
                table_ui.add_row(str(row["table_number"]), str(row["table_title"]), str(row["geographies"]))
            console.print(table_ui)
            return

        with console.status(f"[bold green]Downloading table {table}..."):
            data = nisra_armed_forces_veterans.get_table(table, geography=geography, force_refresh=force_refresh)

        console.print("[green]Armed Forces Veterans data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@nisra.command(name="census-health")
@click.option(
    "--level",
    type=click.Choice(["ni", "hsct", "lgd", "dea"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="Geography level (dea is not available with --by-age-sex).",
)
@click.option("--by-age-sex", is_flag=True, help="Use the age (8 bands) by sex table instead of the headline table.")
@click.option(
    "--measure",
    type=click.Choice(["disability", "general-health"], case_sensitive=False),
    default="disability",
    show_default=True,
    help="Long-term health problem or disability, or general health.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_census_health_cmd(level, by_age_sex, measure, output_format, save):
    r"""Census 2021 health and disability counts (census day 21 March 2021).

    \b
    Self-reported long-term health problem or disability (3 categories) or
    general health (5 categories), in tidy long format keyed on area codes.

    Examples:
        Disability by district::

            bolster nisra census-health --level lgd

        Disability by district, age band and sex::

            bolster nisra census-health --level lgd --by-age-sex

        General health by district electoral area::

            bolster nisra census-health --level dea --measure general-health

    Source:
        https://data.nisra.gov.uk/
    """
    console = Console()
    try:
        fetch = (
            nisra_census_health.get_disability if measure == "disability" else nisra_census_health.get_general_health
        )
        with console.status("[bold green]Downloading Census 2021 health data..."):
            data = fetch(level=level, by_age_sex=by_age_sex)

        console.print(f"[cyan]Measure: {measure} | Level: {level} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e)) from e


@nisra.command(name="life-expectancy")
@click.option(
    "--source",
    type=click.Choice(["pxstat", "workbook-summary", "workbook-area"], case_sensitive=False),
    default="pxstat",
    show_default=True,
    help="PxStat history, the workbook's five-window summary (incl. deprivation gap), or the workbook's newest window by area.",
)
@click.option(
    "--measure",
    type=click.Choice(["birth", "age65"], case_sensitive=False),
    default="birth",
    show_default=True,
    help="PxStat only: life expectancy at birth or at age 65.",
)
@click.option(
    "--level",
    type=click.Choice(["aa", "lgd", "hsct", "dea"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="Geography level (workbook-area supports hsct and lgd only).",
)
@click.option("--period", default=None, help="PxStat only: a window such as 2022-24 (error if the cube lacks it).")
@click.option("--force-refresh", is_flag=True, help="Workbook sources: bypass caches.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--save", help="Save data to file (specify filename)")
def nisra_life_expectancy_cmd(source, measure, level, period, force_refresh, output_format, save):
    r"""Period life expectancy (rolling three-year windows) for Northern Ireland.

    \b
    PxStat carries the history but lags the release workbook; the workbook carries
    the newest window and the most/least deprived gap. Sources are never merged and
    every row has a source column. Adjacent windows overlap by two years.

    Examples:
        Life expectancy at birth by district, all windows::

            bolster nisra life-expectancy --level lgd

        Life expectancy at 65 for one window::

            bolster nisra life-expectancy --measure age65 --period 2020-22

        Newest window by Trust from the workbook::

            bolster nisra life-expectancy --source workbook-area --level hsct

        Deprivation gap summary from the workbook::

            bolster nisra life-expectancy --source workbook-summary

    Source:
        https://www.health-ni.gov.uk/articles/life-expectancy-northern-ireland
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading life expectancy data..."):
            if source == "pxstat":
                data = nisra_life_expectancy.get_life_expectancy(measure=measure, level=level, period=period)
            elif source == "workbook-summary":
                data = nisra_life_expectancy.get_latest_workbook_summary(force_refresh=force_refresh)
            else:
                data = nisra_life_expectancy.get_latest_workbook_by_geography(level=level, force_refresh=force_refresh)

        console.print(f"[cyan]Source: {source} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e)) from e


@nisra.command(name="pxstat-search")
@click.argument("pattern")
@click.option(
    "--geography",
    type=click.Choice(list(nisra_pxstat.GEOGRAPHIES), case_sensitive=False),
    default=None,
    help="Only matrices whose code ends in this geography suffix.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--fuzzy", is_flag=True, help="If nothing matches, rank near matches by word similarity")
@click.option("--no-synonyms", is_flag=True, help="Do not retry an empty search with the curated synonym map")
@click.option("--force-refresh", is_flag=True, help="Re-download the matrix catalogue instead of using the cache")
def nisra_pxstat_search_cmd(pattern, geography, output_format, fuzzy, no_synonyms, force_refresh):
    r"""Search the NISRA PxStat catalogue for matrices.

    \b
    PATTERN is a case-insensitive regular expression matched against each
    matrix's label, code and dimension names. Output is one row per matrix: code,
    label, geography suffix (LGD, DEA, SOA, HSCT, NI or other), last_updated,
    first_period, last_period, dimensions and stale (catalogue update more than
    two years old; check last_period for the data's own end). With --fuzzy and
    no match, near matches are listed best first with a score column. A word with
    no direct match that is in the curated synonym map (e.g. energy, dwelling) is
    retried with its mapped terms and the output gains a matched_via column
    (synonym:<term>); --no-synonyms turns this off.

    Examples:
        Find business inquiry matrices::

            bolster nisra pxstat-search "business inquiry"

        Only the Local Government District breakdowns::

            bolster nisra pxstat-search "apprentice" --geography LGD

        Tolerate typos::

            bolster nisra pxstat-search "dwelings" --fuzzy

    Source:
        NISRA PxStat: https://data.nisra.gov.uk/
    """
    try:
        data = nisra_pxstat.search_matrices(
            pattern,
            geography=geography,
            details=True,
            search_dimensions=True,
            fuzzy=fuzzy,
            synonyms=not no_synonyms,
            force_refresh=force_refresh,
        )
    except (ValueError, nisra_pxstat.PxStatError) as e:
        raise click.ClickException(str(e)) from e

    if output_format == "json":
        click.echo(data.to_json(orient="records", indent=2))
    else:
        click.echo(data.to_csv(index=False), nl=False)


@nisra.command(name="pxstat-describe")
@click.argument("matrix")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format for the category listing (default: csv)",
)
def nisra_pxstat_describe_cmd(matrix, output_format):
    r"""Describe one NISRA PxStat matrix.

    \b
    Prints the title, last-updated date, row count and period range to
    stderr, then one row per dimension category (dimension, dimension_label,
    role, code, label) to stdout. Category labels can change letter case
    between re-publications, so key analyses on the codes.

    Examples:
        Describe weekly deaths::

            bolster nisra pxstat-describe WDTHS

    Source:
        NISRA PxStat: https://data.nisra.gov.uk/
    """
    try:
        info = nisra_pxstat.describe(matrix)
    except nisra_pxstat.PxStatError as e:
        raise click.ClickException(str(e)) from e

    click.echo(f"{info.matrix}: {info.label}", err=True)
    click.echo(
        f"Updated: {info.updated:%Y-%m-%d} | Rows: {info.rows} | "
        f"Periods ({info.period_dimension}): {info.period_first} to {info.period_last}",
        err=True,
    )
    if output_format == "json":
        click.echo(info.dimensions.to_json(orient="records", indent=2))
    else:
        click.echo(info.dimensions.to_csv(index=False), nl=False)


@nisra.command(name="highest-qualification")
@click.option(
    "--topic",
    type=click.Choice(["levels", "participation", "level-2-3"], case_sensitive=False),
    default="levels",
    show_default=True,
    help="Which measure to show.",
)
@click.option(
    "--breakdown",
    default="NI",
    show_default=True,
    help="For --topic level-2-3: one of LEVEL_2_3_BREAKDOWNS (NI, Male, Female, age bands, Disabled, "
    "Not_disabled, Deprivation).",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def nisra_highest_qualification_cmd(topic, breakdown, output_format, force_refresh, save):
    r"""Highest qualification level held and participation in education/training (LFS).

    \b
    Annual Labour Force Survey release: highest qualification level held
    (No qualifications through Level 6+) for working-age adults (16-64),
    the lifelong learning participation indicator (25-64), and a Level 2+/
    Level 3+ attainment breakdown by Local Government District, sex, age
    band, disability and deprivation quintile.

    Examples:
        Qualification levels, NI and UK::

            bolster nisra highest-qualification

        Lifelong learning participation::

            bolster nisra highest-qualification --topic participation

        Level 2+/3+ attainment by LGD::

            bolster nisra highest-qualification --topic level-2-3 --breakdown NI

        Level 2+/3+ attainment for males, saved as JSON::

            bolster nisra highest-qualification --topic level-2-3 --breakdown Male --format json --save male.json

    Source:
        https://www.nisra.gov.uk/statistics/work-pay-and-benefits/labour-force-survey
    """
    console = Console()

    try:
        if topic == "levels":
            with console.status("[bold green]Downloading qualification levels..."):
                data = nisra_highest_qualification.get_qualification_levels(force_refresh=force_refresh)
        elif topic == "participation":
            with console.status("[bold green]Downloading participation data..."):
                data = nisra_highest_qualification.get_participation(force_refresh=force_refresh)
        else:
            with console.status(f"[bold green]Downloading Level 2/3 attainment ({breakdown})..."):
                data = nisra_highest_qualification.get_qualified_level_2_3(breakdown, force_refresh=force_refresh)

        console.print("[green]Highest qualification data retrieved successfully[/green]")
        console.print(f"[cyan]Topic: {topic} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@psni.command(name="crime")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"], case_sensitive=False),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save data to file (specify filename)")
def psni_crime_cmd(output_format, save):
    r"""PSNI historical crime statistics (Apr 2001–Dec 2021).

    \b
    ⚠️  This data source is STALE. The PSNI no longer publishes the structured
    OpenDataNI crime statistics dataset used by this module. The data covers
    April 2001 to December 2021 only and will not be updated.

    For more recent crime data, consult the PSNI's published statistical reports
    at https://www.psni.police.uk/statistics/

    \b
    Examples:
        bolster psni crime --format csv --save crime_history.csv
        bolster psni crime --format json
    """
    from bolster.data_sources.psni import crime_statistics

    console = Console()
    try:
        with console.status("[bold yellow]Loading historical PSNI crime data (Apr 2001–Dec 2021)..."):
            df = crime_statistics.get_historical_crime_statistics()

        console.print("[yellow]⚠️  Data covers Apr 2001–Dec 2021 only (source no longer updated)[/yellow]")
        console.print(
            f"[cyan]📊 {len(df):,} records across {df['year_month'].nunique() if 'year_month' in df.columns else '?'} months[/cyan]"
        )

        if save:
            if output_format == "json":
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]✅ Saved to {save}[/green]")
        elif output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        else:
            click.echo(df.to_csv(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@dfc.command(name="neighbourhood-renewal")
@click.option("--area", help="Area name as shown by --list, e.g. 'Andersonstown'; case and punctuation are ignored.")
@click.option("--list", "list_only", is_flag=True, help="List the Neighbourhood Renewal Areas and their page URLs.")
@click.option(
    "--all", "all_areas", is_flag=True, help="Fetch every area (36 pages of about 5 MB each; slow on a cold cache)."
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfc_neighbourhood_renewal_cmd(area, list_only, all_areas, output_format, force_refresh, save):
    r"""Neighbourhood Renewal Area profiles.

    \b
    Annual Department for Communities statistical profiles of the 36
    Neighbourhood Renewal Areas (about 60 charts each: population, employment,
    health, education, crime, census). The pages have no downloadable files, so
    the data is read from the Plotly JSON embedded in each page.

    Examples:
        List the areas::

            bolster dfc neighbourhood-renewal --list

        One area, as long-form CSV::

            bolster dfc neighbourhood-renewal --area Andersonstown

        Every area, saved to file::

            bolster dfc neighbourhood-renewal --all --save nra_profiles.csv

    Source:
        https://www.communities-ni.gov.uk/articles/neighbourhood-renewal-area-profiles-2026
    """
    from bolster.data_sources.dfc import neighbourhood_renewal_profiles as nra

    console = Console()

    if sum([bool(area), list_only, all_areas]) != 1:
        raise click.UsageError("Give exactly one of --area, --list or --all.")

    try:
        if list_only:
            areas = nra.list_areas(force_refresh=force_refresh)
            data = pd.DataFrame({"area": list(areas), "url": list(areas.values())})
        elif all_areas:
            with console.status("[bold green]Downloading all 36 profiles (this takes a while)..."):
                data = nra.get_all_area_profiles(force_refresh=force_refresh)
        else:
            with console.status(f"[bold green]Downloading profile for {area}..."):
                data = nra.get_area_profile(area, force_refresh=force_refresh)

        console.print(f"[cyan]Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfc.command(name="child-maintenance")
@click.option(
    "--table",
    default="all",
    help="Table key, or 'all' (default). Use --list-tables to see the options.",
)
@click.option("--list-tables", is_flag=True, help="List available table keys and exit")
@click.option(
    "--historical",
    is_flag=True,
    help="Stitch several releases together for the full back series",
)
@click.option(
    "--max-publications",
    type=int,
    default=8,
    show_default=True,
    help="How many releases to merge (with --historical)",
)
@click.option("--year", type=int, help="Filter to a single calendar year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def dfc_child_maintenance_cmd(
    table,
    list_tables,
    historical,
    max_publications,
    year,
    output_format,
    force_refresh,
    save,
    summary,
):
    r"""Child Maintenance Service statistics for Northern Ireland.

    \b
    Quarterly figures on the NI Child Maintenance Service: applications and
    their clearance, the composition of arrangements, children covered, paying
    parent numbers and demographics, maintenance due and paid, and enforcement
    collections. Data runs from December 2019, with applications back to
    December 2015.

    \b
    A single release carries only a few years of history, and paying parent
    characteristics only a single quarter, so --historical is what gets you the
    full published run.

    Examples:
        Every table from the latest release::

            bolster dfc child-maintenance

        Enforcement collections only::

            bolster dfc child-maintenance --table enforcement

        Full demographic back series::

            bolster dfc child-maintenance --table paying_parent_characteristics --historical

        Save as CSV::

            bolster dfc child-maintenance --historical --save cms.csv

    Source:
        https://www.communities-ni.gov.uk/topics/child-maintenance-service-statistics
    """
    from rich.console import Console

    console = Console()

    if list_tables:
        console.print("[bold]Available tables:[/bold]")
        for key in dfc_child_maintenance.list_tables():
            console.print(f"   {key}")
        return

    try:
        label = "historical" if historical else "latest"
        with console.status(f"[bold green]Downloading Child Maintenance Service data ({label})..."):
            if historical:
                df = dfc_child_maintenance.get_historical_data(
                    max_publications=max_publications, force_refresh=force_refresh
                )
            else:
                df = dfc_child_maintenance.get_latest_data(force_refresh=force_refresh)

        if table != "all":
            available = dfc_child_maintenance.list_tables()
            if table not in available:
                console.print(f"[red]Unknown table: {table}[/red]")
                console.print(f"[yellow]Available: {', '.join(available)}[/yellow]")
                raise click.Abort()
            df = df[df["table"] == table]

        if year:
            df = df[df["year"] == year]

        if df.empty:
            console.print("[yellow]No data matched those filters[/yellow]")
            return

        console.print("[green]Child Maintenance Service data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(df)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d}")
            console.print(f"   Quarters: {df['date'].nunique()}")
            for key, group in df.groupby("table"):
                span = f"{group['date'].min():%Y-%m} to {group['date'].max():%Y-%m}"
                console.print(f"   {key:32} {len(group):5,} rows  {span}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.astype(str).to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


_VACANCY_FACTSHEET_DIMENSIONS = ("quarterly", "monthly", "vacancy-type", "soc", "sic", "jbo", "nimdm")
_VACANCY_AREA_DIMENSIONS = ("annual", "lgd", "assembly-area", "hsct", "dea")


@dfc.command(name="vacancies")
@click.option(
    "--dimension",
    type=click.Choice(_VACANCY_FACTSHEET_DIMENSIONS + _VACANCY_AREA_DIMENSIONS, case_sensitive=False),
    default="quarterly",
    show_default=True,
    help=(
        "Series to fetch. Factsheet: quarterly (NI total by quarter), monthly, vacancy-type, soc, sic, jbo, "
        "nimdm (current financial year). Annual from PxStat: annual (NI total), lgd, assembly-area, hsct, dea"
    ),
)
@click.option("--release", help="Factsheet release as YYYY-MM (default: latest); factsheet dimensions only")
@click.option("--list-releases", is_flag=True, help="List the available factsheet releases and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full data")
def dfc_vacancies_cmd(dimension, release, list_releases, output_format, force_refresh, save, summary):
    """Employment vacancies notified to the Department for Communities.

    Vacancy positions that employers notify to DfC through JobApplyNI. These are
    notified vacancies, a subset of all vacancies, not a vacancy rate. Factsheet
    series come from the quarterly DfC publication; annual series by area come
    from NISRA PxStat, with financial years from 2014/15.

    Examples:
        Quarterly NI series::

            bolster dfc vacancies

        Vacancies by occupation in the latest release::

            bolster dfc vacancies --dimension soc

        Annual figures by district, saved as CSV::

            bolster dfc vacancies --dimension lgd --save vacancies_lgd.csv

        A factsheet from an earlier release::

            bolster dfc vacancies --dimension vacancy-type --release 2024-02

    Source:
        https://www.communities-ni.gov.uk/topics/employment-vacancy-statistics
    """
    from rich.console import Console

    from bolster.data_sources.dfc import employment_vacancies as vacancies

    console = Console()
    dimension = dimension.lower()

    if list_releases:
        try:
            for publication in vacancies.list_publications(force_refresh=force_refresh):
                console.print(f"   {publication['release']}  {publication['url']}")
        except vacancies.VacanciesDataError as e:
            console.print(f"[bold red]Error:[/bold red] {e}", style="red")
            raise click.Abort() from e
        return

    if release and dimension in _VACANCY_AREA_DIMENSIONS:
        raise click.UsageError("--release applies to factsheet dimensions only; annual PxStat series have no releases")

    try:
        with console.status(f"[bold green]Downloading employment vacancies ({dimension})..."):
            if dimension == "quarterly":
                df = vacancies.get_quarterly_vacancies(release=release, force_refresh=force_refresh)
            elif dimension == "monthly":
                df = vacancies.get_monthly_vacancies(release=release, force_refresh=force_refresh)
            elif dimension in _VACANCY_FACTSHEET_DIMENSIONS:
                df = vacancies.get_vacancy_breakdown(
                    dimension.replace("-", "_"), release=release, force_refresh=force_refresh
                )
            elif dimension == "annual":
                df = vacancies.get_annual_vacancies()
            else:
                df = vacancies.get_vacancies_by_geography(dimension.replace("-", "_"))

        console.print("[green]Employment vacancies retrieved successfully[/green]")
        console.print(f"[cyan]Dimension: {dimension} | Rows: {len(df)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Rows: {len(df):,}")
            for column in ("financial_year", "quarter_start", "month"):
                if column in df.columns:
                    console.print(f"   {column}: {df[column].min()} to {df[column].max()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.astype(str).to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfc.command(name="pip")
@click.option(
    "--table",
    type=click.Choice(["lgd", "age-sex", "flows", "award-levels"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help=(
        "lgd: claims in payment by local government district; age-sex: by age band and sex; "
        "flows: monthly registrations, clearances and award rates; award-levels: monthly claims by level of award"
    ),
)
@click.option("--release", help="Release as YYYY-MM (default: latest)")
@click.option(
    "--history",
    "show_history",
    is_flag=True,
    help="lgd and age-sex only: every release from --since (default 2023-02) as one time series",
)
@click.option("--since", help="With --history: first release as YYYY-MM")
@click.option("--list-releases", is_flag=True, help="List the available releases and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full data")
def dfc_pip_cmd(table, release, show_history, since, list_releases, output_format, force_refresh, save, summary):
    """Personal Independence Payment (PIP) statistics from the Department for Communities.

    Claims in payment (rounded to 10; suppressed cells are blank) by local government
    district or by age band and sex, and monthly registrations, clearances, award rates
    and award levels. Tables are found by title, so older releases work where they carry
    the table.

    Examples:
        Claims by district in the latest release::

            bolster dfc pip

        Claims by age band and sex, one release::

            bolster dfc pip --table age-sex --release 2025-08

        District claims across every release since February 2023::

            bolster dfc pip --table lgd --history --save pip_lgd.csv

        Monthly registrations, clearances and award rates::

            bolster dfc pip --table flows

    Source:
        https://www.communities-ni.gov.uk/articles/personal-independence-payment-statistics
    """
    from rich.console import Console

    from bolster.data_sources.dfc import personal_independence_payment as pip

    console = Console()
    table = table.lower()

    if list_releases:
        try:
            for publication in pip.list_publications(force_refresh=force_refresh):
                console.print(f"   {publication['release']}  {publication['url']}")
        except pip.PIPDataError as e:
            console.print(f"[bold red]Error:[/bold red] {e}", style="red")
            raise click.Abort() from e
        return

    if show_history and table not in ("lgd", "age-sex"):
        raise click.UsageError("--history applies to the lgd and age-sex tables only")
    if since and not show_history:
        raise click.UsageError("--since needs --history")
    if show_history and release:
        raise click.UsageError("--history walks every release; use --since/--history, not --release")

    try:
        with console.status(f"[bold green]Downloading PIP statistics ({table})..."):
            if show_history:
                df = pip.history(table.replace("-", "_"), since=since, force_refresh=force_refresh)  # type: ignore[arg-type]
            elif table == "lgd":
                df = pip.get_claims_by_lgd(release, force_refresh=force_refresh)
            elif table == "age-sex":
                df = pip.get_claims_by_age_sex(release, force_refresh=force_refresh)
            elif table == "flows":
                df = pip.get_monthly_flows(release, force_refresh=force_refresh)
            else:
                df = pip.get_award_levels(release, force_refresh=force_refresh)

        console.print("[green]PIP statistics retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(df)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Rows: {len(df):,}")
            for column in ("release", "as_at", "month"):
                if column in df.columns:
                    console.print(f"   {column}: {df[column].min()} to {df[column].max()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.astype(str).to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfc.command(name="universal-credit")
@click.option(
    "--table",
    type=click.Choice(
        [
            "claimants",
            "lgd",
            "age",
            "age-sex",
            "households",
            "family-types",
            "average-payment",
            "advances",
            "sanctions",
            "move-to-uc-notifications",
            "move-to-uc-claims",
            "cap-households",
            "cap-average-amount",
            "cap-amount-bands",
            "cap-children",
            "cap-family-type",
            "cap-supplementary-payments",
            "cap-lgd",
            "conditionality",
            "elements-households",
            "elements-average-amount",
            "housing-support",
            "housing-payment-route",
            "housing-social-payment-route",
            "housing-private-payment-route",
            "lha-brma",
        ],
        case_sensitive=False,
    ),
    default="claimants",
    show_default=True,
    help=(
        "claimants: monthly claimants; lgd / age: claimants by district / age band; age-sex: age band by gender at "
        "the release month; households, family-types, average-payment, advances, sanctions: monthly household series; "
        "move-to-uc-notifications / move-to-uc-claims: legacy-benefit migration snapshots (from the 2024-05 release); "
        "cap-*: benefit cap series and cap-lgd by district (from the 2025-08 release); "
        "conditionality: claimants by conditionality regime; elements-*: households (or average amount) by "
        "additional element; housing-*: households with housing support and who it is paid to; "
        "lha-brma: Local Housing Allowance households by Broad Rental Market Area (from the 2025-08 release)"
    ),
)
@click.option("--release", help="Release as YYYY-MM (default: latest)")
@click.option("--list-releases", is_flag=True, help="List the available releases and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full data")
def dfc_universal_credit_cmd(table, release, list_releases, output_format, force_refresh, save, summary):
    """Universal Credit statistics from the Department for Communities.

    Monthly claimants and households (rounded to 10; suppressed cells are blank), by
    local government district, age band and family type. Tables are found by title, so
    older releases work where they carry the table.

    Examples:
        Monthly claimants over the latest release's window::

            bolster dfc universal-credit

        Claimants by district, with LGD codes::

            bolster dfc universal-credit --table lgd

        Age band by gender at the release month::

            bolster dfc universal-credit --table age-sex --release 2025-11

        Average monthly payment by family type::

            bolster dfc universal-credit --table average-payment

        Move to UC notifications by status at the release month::

            bolster dfc universal-credit --table move-to-uc-notifications

        Households whose payment is capped, by month::

            bolster dfc universal-credit --table cap-households

        Claimants in each conditionality regime, by month::

            bolster dfc universal-credit --table conditionality

        Households with housing support paid to the claimant or the landlord::

            bolster dfc universal-credit --table housing-payment-route

    Source:
        https://www.communities-ni.gov.uk/articles/universal-credit-statistics
    """
    from rich.console import Console

    from bolster.data_sources.dfc import universal_credit as uc

    console = Console()
    table = table.lower()

    if list_releases:
        try:
            for publication in uc.list_publications(force_refresh=force_refresh):
                console.print(f"   {publication['release']}  {publication['url']}")
        except uc.UCDataError as e:
            console.print(f"[bold red]Error:[/bold red] {e}", style="red")
            raise click.Abort() from e
        return

    try:
        with console.status(f"[bold green]Downloading Universal Credit statistics ({table})..."):
            if table == "lgd":
                df = uc.get_claimants_by_lgd(release, force_refresh=force_refresh)
            elif table == "age":
                df = uc.get_claimants_by_age(release, force_refresh=force_refresh)
            elif table == "age-sex":
                df = uc.get_claimants_by_age_sex(release, force_refresh=force_refresh)
            elif table == "move-to-uc-notifications":
                df = uc.get_move_to_uc_notifications(release, force_refresh=force_refresh)
            elif table == "move-to-uc-claims":
                df = uc.get_move_to_uc_claims(release, force_refresh=force_refresh)
            elif table == "conditionality":
                df = uc.get_conditionality(release, force_refresh=force_refresh)
            elif table == "lha-brma":
                df = uc.get_lha_by_brma(release, force_refresh=force_refresh)
            elif table.startswith("elements-"):
                df = uc.get_additional_elements(table[9:].replace("-", "_"), release, force_refresh=force_refresh)  # type: ignore[arg-type]
            elif table.startswith("housing-"):
                df = uc.get_housing_support(table[8:].replace("-", "_"), release, force_refresh=force_refresh)  # type: ignore[arg-type]
            elif table == "cap-lgd":
                df = uc.get_benefit_cap_by_lgd(release, force_refresh=force_refresh)
            elif table.startswith("cap-"):
                df = uc.get_benefit_cap(table[4:].replace("-", "_"), release, force_refresh=force_refresh)  # type: ignore[arg-type]
            else:
                df = uc.get_series(table.replace("-", "_"), release, force_refresh=force_refresh)  # type: ignore[arg-type]

        console.print("[green]Universal Credit statistics retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(df)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Rows: {len(df):,}")
            console.print(f"   month: {df['month'].min()} to {df['month'].max()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.astype(str).to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfc.command(name="young-people")
@click.option(
    "--topic",
    type=click.Choice(["sport", "culture"], case_sensitive=False),
    default="sport",
    show_default=True,
    help="Series: sport, or culture (culture, arts and heritage; ten workbooks)",
)
@click.option("--year", type=int, help="Survey wave, such as 2022 (default: the latest)")
@click.option("--workbook", help="Workbook key, or part of one (default: every workbook of the wave)")
@click.option(
    "--kind",
    type=click.Choice(["estimates", "comparisons"], case_sensitive=False),
    default="estimates",
    show_default=True,
    help="estimates: every figure of the wave. comparisons: the tables comparing it with the previous wave",
)
@click.option("--list-waves", is_flag=True, help="List the survey waves of the topic and exit")
@click.option("--list-workbooks", is_flag=True, help="List the workbooks of the wave and exit")
@click.option("--lenient", is_flag=True, help="Skip tables with an unrecognised layout instead of stopping")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full data")
def dfc_young_people_cmd(
    topic, year, workbook, kind, list_waves, list_workbooks, lenient, output_format, force_refresh, save, summary
):
    """Young people's experience of culture, arts, heritage and sport.

    Findings from the Young Persons' Behaviour and Attitudes Survey (YPBAS) of pupils in
    Years 8 to 12, published by the Department for Communities every three years. Figures
    are percentages of surveyed pupils, by sex, year group, religious background,
    disability and free school meals, with confidence intervals and the number of respondents.

    Examples:
        Sport participation in the latest wave::

            bolster dfc young-people

        What changed since the previous wave, and whether the survey calls it significant::

            bolster dfc young-people --kind comparisons

        Culture, arts and heritage: one of its ten workbooks::

            bolster dfc young-people --topic culture --workbook experience-of-heritage

        An earlier wave, saved as CSV::

            bolster dfc young-people --year 2022 --save sport_2022.csv

        The waves available::

            bolster dfc young-people --topic culture --list-waves

    Source:
        https://www.communities-ni.gov.uk/articles/experience-sport-northern-ireland
        https://www.communities-ni.gov.uk/articles/culture-arts-and-heritage-statistics
    """
    from rich.console import Console

    from bolster.data_sources.dfc import young_people_culture_sport as young_people

    console = Console()
    topic = topic.lower()

    try:
        if list_waves:
            for wave in young_people.list_waves(topic, force_refresh=force_refresh):
                console.print(f"   {wave['year']}  {wave['url']}")
            return
        if list_workbooks:
            for book in young_people.list_workbooks(topic, year, force_refresh=force_refresh):
                console.print(f"   {book['key']}  {book['name']}")
            return

        with console.status(f"[bold green]Downloading young people's {topic} data ({kind})..."):
            if kind.lower() == "comparisons":
                df = young_people.get_wave_comparisons(
                    topic, year=year, workbook=workbook, force_refresh=force_refresh, strict=not lenient
                )
            else:
                df = young_people.get_survey_tables(
                    topic, year=year, workbook=workbook, force_refresh=force_refresh, strict=not lenient
                )

        console.print(f"[green]Young people's {topic} data retrieved successfully[/green]")
        console.print(f"[cyan]Kind: {kind} | Rows: {len(df)}[/cyan]")
        for skipped in df.attrs.get("skipped_tables", []):
            console.print(f"[yellow]Skipped {skipped['workbook']} {skipped['sheet']}: {skipped['reason']}[/yellow]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Rows: {len(df):,}")
            if len(df):
                console.print(f"   Survey years: {', '.join(str(y) for y in sorted(df['survey_year'].unique()))}")
                console.print(
                    f"   Workbooks: {df['workbook'].nunique()} | Tables: {df.groupby('workbook')['table_id'].nunique().sum()}"
                )
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        console.print("   - An older wave may use a table layout the module does not read: try --lenient")
        raise click.Abort() from e


@dfc.command(name="benefit-durations")
@click.option(
    "--benefit", help="Benefit key, such as pension-credit (use --list). Required except with --extract-dates."
)
@click.option(
    "--dataset",
    type=click.Choice(["duration", "esa-age", "esa-phase", "retained", "extract-dates"], case_sensitive=False),
    default="duration",
    show_default=True,
    help="duration: quarterly claimants by duration. esa-age/esa-phase: ESA snapshots. "
    "retained: cohort retention (Carer's Allowance only). extract-dates: claimants at each extract date",
)
@click.option("--release", help="Release as YYYY-MM, such as 2026-08 (default: latest)")
@click.option("--list", "list_only", is_flag=True, help="List the benefits and their tables, then exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfc_benefit_durations_cmd(benefit, dataset, release, list_only, output_format, force_refresh, save):
    """How long benefit claimants have been claiming, and claimants by extract date.

    Reads the Department for Communities Benefit Statistics Summary workbooks (duration
    of claim, quarterly, five years) and the provisional claimants-by-extract-date workbook.
    Counts are rounded to 10 (summary) or 100 (extract dates). The "Under 3 months" band
    is undercounted because claims enter payment after the claim start date.

    Examples:
        List benefits and which tables they have::

            bolster dfc benefit-durations --list

        Pension Credit claimants by duration of claim::

            bolster dfc benefit-durations --benefit pension-credit

        ESA claimants by age band and duration::

            bolster dfc benefit-durations --dataset esa-age

        Carer's Allowance retention from 3-6 months to 1-2 years::

            bolster dfc benefit-durations --benefit carers-allowance --dataset retained

        PIP claims in payment at each extract date::

            bolster dfc benefit-durations --dataset extract-dates --benefit pip

    Source:
        https://www.communities-ni.gov.uk/articles/benefits-statistics-summary
    """
    from rich.console import Console

    from bolster.data_sources.dfc import benefit_statistics_summary as bss

    console = Console()
    try:
        if list_only:
            click.echo(bss.list_benefits().to_csv(index=False), nl=False)
            return

        dataset = dataset.lower()
        if dataset in ("duration", "retained") and not benefit:
            raise click.UsageError("--benefit is required for this dataset (see --list)")

        with console.status("[bold green]Downloading benefit statistics..."):
            if dataset == "duration":
                df = bss.get_duration_of_claim(benefit, release=release, force_refresh=force_refresh)
            elif dataset == "retained":
                df = bss.retained_share(benefit, release=release, force_refresh=force_refresh)
            elif dataset == "extract-dates":
                df = bss.get_claimants_by_extract_date(benefit, force_refresh=force_refresh)
            else:
                df = bss.get_esa_duration_snapshot(
                    by=dataset.removeprefix("esa-"), release=release, force_refresh=force_refresh
                )

        if save:
            if output_format == "json" or save.endswith(".json"):
                df.to_json(save, orient="records", indent=2, date_format="iso")
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to: {save}[/green]")
        elif output_format == "json":
            click.echo(df.to_json(orient="records", indent=2, date_format="iso"))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts piped CSV.
            click.echo(df.to_csv(index=False), nl=False)

    except click.UsageError:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


_PENSION_CREDIT_DATASETS = {
    "national": "get_national_take_up",
    "family-type": "get_take_up_by_family_type",
    "age": "get_take_up_by_age",
    "lgd": "get_take_up_by_lgd",
    "unclaimed-bands": "get_unclaimed_amount_bands",
}


@dfc.command(name="pension-credit-takeup")
@click.option(
    "--dataset",
    type=click.Choice([*_PENSION_CREDIT_DATASETS, "tables"], case_sensitive=False),
    default="national",
    show_default=True,
    help="national: take-up by year (Tables 1-2). family-type, age, lgd, unclaimed-bands: latest year "
    "(Tables 3-6). tables: list the workbook's tables",
)
@click.option("--year", type=int, help="Financial year start, such as 2023 for 2023/24 (default: every year published)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfc_pension_credit_takeup_cmd(dataset, year, output_format, force_refresh, save):
    r"""Pension Credit take-up estimates for Northern Ireland (Department for Communities).

    Annual estimates of the share of people entitled to Pension Credit who claim it, by caseload and by
    expenditure. Rates are fractions, amounts are pounds per week, and only point estimates are published.
    These are Official Statistics in Development: earlier years are revised in each edition.

    \b
    Examples:

        National take-up for every year in the latest edition::

            bolster dfc pension-credit-takeup

        Take-up by Local Government District::

            bolster dfc pension-credit-takeup --dataset lgd

        The workbook's tables::

            bolster dfc pension-credit-takeup --dataset tables

    Source:
        https://www.communities-ni.gov.uk/articles/pension-credit-statistics
    """
    from rich.console import Console

    from bolster.data_sources.dfc import pension_credit_takeup as pc

    console = Console()
    try:
        dataset = dataset.lower()
        with console.status("[bold green]Downloading Pension Credit take-up estimates..."):
            if dataset == "tables":
                df = pc.list_tables(force_refresh=force_refresh)
            else:
                df = getattr(pc, _PENSION_CREDIT_DATASETS[dataset])(year=year, force_refresh=force_refresh)

        if save:
            if output_format == "json" or save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to: {save}[/green]")
        elif output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts piped CSV.
            click.echo(df.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


_GAMBLING_DATASETS = ("licences", "industry")


@dfc.command(name="gambling")
@click.option(
    "--dataset",
    type=click.Choice(_GAMBLING_DATASETS, case_sensitive=False),
    default="licences",
    show_default=True,
    help="licences: permits, certificates and registrations by category. industry: businesses, employment, turnover, duty",
)
@click.option("--release", "release_year", type=int, help="Release year, e.g. 2025 (default: latest)")
@click.option("--all-releases", is_flag=True, help="Stack every release, with a release column, to see revisions")
@click.option("--list-releases", is_flag=True, help="List the available release years and exit")
@click.option("--category", help="Licences only: keep one category, e.g. bingo_clubs")
@click.option("--series", help="Industry only: keep one series, e.g. land_based_turnover")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show a summary instead of the full data")
def dfc_gambling_cmd(
    dataset, release_year, all_releases, list_releases, category, series, output_format, force_refresh, save, summary
):
    """Northern Ireland gambling licensing and industry data.

    Annual statistics from the Department for Communities: amusement permits and
    gaming machines, certificates, licences and registrations for gaming machines,
    lotteries, bingo clubs, bookmaking offices and bookmakers, plus registered
    gambling businesses, employment, land-based turnover and betting and gaming duty.
    Each release carries a five-year window for the licence series, and the industry
    series are revised between releases.

    Examples:
        Licences and permits in the latest release::

            bolster dfc gambling

        One category::

            bolster dfc gambling --category bookmaking_offices

        Industry series, saved as CSV::

            bolster dfc gambling --dataset industry --save gambling_industry.csv

        Turnover as published in every release, to see revisions::

            bolster dfc gambling --dataset industry --series land_based_turnover --all-releases

    Source:
        https://www.communities-ni.gov.uk/topics/betting-gaming-lotteries-and-amusements
    """
    from rich.console import Console

    from bolster.data_sources.dfc import gambling_licensing as gambling

    console = Console()
    dataset = dataset.lower()

    if list_releases:
        try:
            for year in gambling.list_releases(force_refresh=force_refresh):
                console.print(f"   {year}")
        except gambling.GamblingDataError as e:
            console.print(f"[bold red]Error:[/bold red] {e}", style="red")
            raise click.Abort() from e
        return

    if release_year is not None and all_releases:
        raise click.UsageError("--release and --all-releases cannot be used together")
    if category and dataset != "licences":
        raise click.UsageError("--category applies to the licences dataset only")
    if series and dataset != "industry":
        raise click.UsageError("--series applies to the industry dataset only")
    if category and category not in gambling.list_categories():
        raise click.UsageError(f"Unknown category {category!r}; choose from {gambling.list_categories()}")
    if series and series not in gambling.list_series():
        raise click.UsageError(f"Unknown series {series!r}; choose from {gambling.list_series()}")

    try:
        with console.status(f"[bold green]Downloading gambling {dataset} data..."):
            if all_releases:
                df = gambling.get_all_releases(force_refresh=force_refresh)[dataset]
            elif dataset == "licences":
                df = gambling.get_licences(release_year, force_refresh=force_refresh)
            else:
                df = gambling.get_industry(release_year, force_refresh=force_refresh)
            if category:
                df = df[df["category"] == category]
            if series:
                df = df[df["series"] == series]

        console.print("[green]Gambling data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(df)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Rows: {len(df):,}")
            console.print(f"   Releases: {sorted(df['release'].unique().tolist())}")
            console.print(f"   Years: {df['year'].min()} to {df['year'].max()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    df.astype(str).to_json(save, orient="records", indent=2)
                else:
                    df.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        else:
            # Not console.print: rich wraps at the terminal width, which corrupts
            # the CSV when the output is piped.
            click.echo(df.to_csv(index=False), nl=False)

    except click.Abort:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.group(name="education")
def education():
    """Education statistics for Northern Ireland.

    Access official education data from the Department of Education Northern
    Ireland (DE NI), including pupil suspension and expulsion statistics.
    """
    pass


@education.command(name="suspensions")
@click.option("--year", default=None, help="Filter by academic year (e.g. '2023/24')")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def education_suspensions_cmd(year, output_format, force_refresh, save, summary):
    r"""NI Pupil Suspensions and Expulsions (Department of Education).

    \b
    Annual suspension statistics for pupils of compulsory school age in
    Northern Ireland, covering 2011/12 to present.

    Examples:
        Full suspension time series::

            bolster education suspensions

        Filter to a single academic year::

            bolster education suspensions --year 2023/24

        Summary overview::

            bolster education suspensions --summary

        Save as CSV::

            bolster education suspensions --save suspensions.csv

    Source:
        https://www.education-ni.gov.uk/articles/pupil-suspensions-and-expulsions
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading NI pupil suspensions data..."):
            data = education_suspensions.get_latest_suspensions(force_refresh=force_refresh)

        if year is not None:
            data = data[data["academic_year"] == year]
            if data.empty:
                console.print(f"[yellow]No data found for academic year '{year}'[/yellow]")
                return

        console.print("[green]Pupil suspensions data retrieved successfully[/green]")
        console.print(f"[cyan]Rows: {len(data)}[/cyan]")
        if not data.empty:
            console.print(f"[dim]Coverage: {data['academic_year'].iloc[0]} to {data['academic_year'].iloc[-1]}[/dim]")

        if summary:
            latest = data.iloc[-1]
            console.print("\n[bold]Latest year:[/bold]")
            console.print(f"   Academic year: {latest['academic_year']}")
            console.print(f"   Pupils suspended: {latest['pupils_suspended']:,}")
            pct = latest["pct_pupils_suspended"]
            if pct is not None and not pd.isna(pct):
                console.print(f"   Percentage suspended: {pct:.1%}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfe.command(name="apprenticeships-ni")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "lgd",
            "assembly-area",
            "lgd-by-type",
            "stem",
            "bulletin-starts-level",
            "bulletin-starts-provider",
            "bulletin-quarterly",
            "bulletin-lgd",
            "bulletin-constituency",
        ],
        case_sensitive=False,
    ),
    default="lgd",
    show_default=True,
    help="lgd: occupancy by district and level. assembly-area: occupancy by Assembly Area and level. "
    "lgd-by-type: ApprenticeshipsNI plus HLA starts and occupancy by district. stem: narrow-STEM by sex. "
    "bulletin-*: tables from the latest Excel bulletin (starts by level or provider, quarterly participants, "
    "participants by district or constituency).",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the cache (bulletin-* datasets)")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_apprenticeships_ni_cmd(dataset, output_format, force_refresh, save):
    r"""ApprenticeshipsNI statistics from NISRA PxStat and the DfE Excel bulletin.

    \b
    Department for the Economy ApprenticeshipsNI occupancy by district,
    Assembly Area and level, the combined ApprenticeshipsNI/HLA starts
    and STEM-by-sex series, and starts and participants tables from the
    latest bulletin workbook.

    Examples:
        Occupancy by district and level::

            bolster dfe apprenticeships-ni

        Narrow-STEM apprenticeships by sex::

            bolster dfe apprenticeships-ni --dataset stem

        Participants by parliamentary constituency in the latest quarter::

            bolster dfe apprenticeships-ni --dataset bulletin-constituency

    Source:
        https://www.economy-ni.gov.uk/articles/apprenticeshipsni-statistics
    """
    from bolster.data_sources.dfe import apprenticeships_ni as ani

    console = Console()

    getters = {
        "lgd": ani.get_occupancy_by_lgd,
        "assembly-area": ani.get_occupancy_by_assembly_area,
        "lgd-by-type": ani.get_by_lgd_and_type,
        "stem": ani.get_stem_by_sex,
    }
    bulletin_getters = {
        "bulletin-starts-level": ani.get_bulletin_starts_by_level,
        "bulletin-starts-provider": ani.get_bulletin_starts_by_provider,
        "bulletin-quarterly": ani.get_participants_by_quarter,
        "bulletin-lgd": ani.get_participants_by_lgd,
        "bulletin-constituency": ani.get_participants_by_constituency,
    }

    try:
        with console.status(f"[bold green]Fetching ApprenticeshipsNI ({dataset})..."):
            if dataset in bulletin_getters:
                data = bulletin_getters[dataset](force_refresh=force_refresh)
            else:
                data = getters[dataset]()

        console.print("[green]ApprenticeshipsNI data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        raise click.Abort() from e


@dfe.command(name="traineeships-ni")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "starts-college",
            "starts-sex",
            "starts-age-group",
            "starts-stem",
            "starts-deprivation",
            "starts-lgd",
            "starts-programme-length",
            "participants-sex",
            "participants-lgd",
            "participants-dependants",
            "participants-disability",
            "participants-ethnicity",
            "participants-marital-status",
            "participants-religion-brought-up",
            "participants-religious-belief",
            "participants-sexual-orientation",
            "leaving-reasons",
            "performance",
            "performance-vocational",
            "performance-essential-skills",
            "tables",
        ],
        case_sensitive=False,
    ),
    default="starts-sex",
    show_default=True,
    help="starts-*: starts by FE college, sex, age group, STEM, deprivation quintile, district or programme "
    "length. participants-*: participants by sex, district or equality group. leaving-reasons: grouped reasons "
    "for leaving. performance*: final year retention, achievement and success rates. tables: list the "
    "workbook's tables.",
)
@click.option("--year", help="Academic year to keep, e.g. 2025/26 (an unpublished year is an error)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the page and download caches")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_traineeships_ni_cmd(dataset, year, output_format, force_refresh, save):
    r"""Traineeships (Level 2) statistics from the DfE Excel tables.

    \b
    Department for the Economy Traineeships (Level 2) starts, participants,
    reasons for leaving and final year performance, read from the latest
    academic-year workbook.

    Examples:
        Starts by sex for every published academic year::

            bolster dfe traineeships-ni

        Starts by district in 2025/26::

            bolster dfe traineeships-ni --dataset starts-lgd --year 2025/26

    Source:
        https://www.economy-ni.gov.uk/articles/traineeships-level-2-ni-statistics
    """
    from bolster.data_sources.dfe import traineeships_ni as tni

    console = Console()

    try:
        with console.status(f"[bold green]Fetching Traineeships ({dataset})..."):
            if dataset == "tables":
                data = tni.list_tables(force_refresh=force_refresh)
            elif dataset == "leaving-reasons":
                data = tni.get_leaving_reasons(academic_year=year, force_refresh=force_refresh)
            elif dataset == "performance":
                data = tni.get_performance_rates(force_refresh=force_refresh)
            elif dataset == "performance-vocational":
                data = tni.get_vocational_performance_rates(force_refresh=force_refresh)
            elif dataset == "performance-essential-skills":
                data = tni.get_essential_skills_performance(force_refresh=force_refresh)
            elif dataset.startswith("participants-"):
                data = tni.get_participants_by(
                    dataset.removeprefix("participants-").replace("-", "_"),
                    academic_year=year,
                    force_refresh=force_refresh,
                )
            else:
                data = tni.get_starts_by(
                    dataset.removeprefix("starts-").replace("-", "_"), academic_year=year, force_refresh=force_refresh
                )

        console.print("[green]Traineeships data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        raise click.Abort() from e


@dfe.command(name="further-education-activity")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "enrolments-lgd",
            "enrolments-assembly-area",
            "achievements-lgd",
            "achievements-assembly-area",
            "activity-lgd",
            "activity-assembly-area",
            "enrolments-dea",
            "achievements-dea",
            "activity-dea",
            "enrolments-hsct",
            "achievements-hsct",
            "activity-hsct",
            "college-enrolments",
            "college-students",
            "college-regulated-students",
            "college-achievements",
            "college-regulated-status",
            "college-performance",
        ],
        case_sensitive=False,
    ),
    default="activity-lgd",
    show_default=True,
    help=(
        "Regulated FE enrolments, achievements, or both joined, by district (lgd), Assembly Area, District "
        "Electoral Area (dea) or Health and Social Care Trust (hsct) from PxStat; or the bulletin's "
        "college-level tables (college-*), which include 2025/26."
    ),
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the cache (college-* datasets)")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_further_education_activity_cmd(dataset, output_format, force_refresh, save):
    r"""Further Education sector activity from NISRA PxStat and the DfE Excel bulletin.

    \b
    Department for the Economy regulated FE college enrolments and
    achievements by Local Government District, Assembly Area, District
    Electoral Area and Health and Social Care Trust of residence (PxStat), and
    college-level tables from the latest bulletin workbook.

    Examples:
        Enrolments and achievements by district::

            bolster dfe further-education-activity

        Enrolments by Assembly Area::

            bolster dfe further-education-activity --dataset enrolments-assembly-area

        Retention, achievement and success rates by college::

            bolster dfe further-education-activity --dataset college-performance

    Source:
        https://www.economy-ni.gov.uk/articles/further-education-college-statistics
    """
    from bolster.data_sources.dfe import further_education_activity as fea

    console = Console()

    getters = {
        "enrolments-lgd": fea.get_enrolments_by_lgd,
        "enrolments-assembly-area": fea.get_enrolments_by_assembly_area,
        "achievements-lgd": fea.get_achievements_by_lgd,
        "achievements-assembly-area": fea.get_achievements_by_assembly_area,
        "activity-lgd": fea.get_activity_by_lgd,
        "activity-assembly-area": fea.get_activity_by_assembly_area,
        "enrolments-dea": fea.get_enrolments_by_dea,
        "achievements-dea": fea.get_achievements_by_dea,
        "activity-dea": fea.get_activity_by_dea,
        "enrolments-hsct": fea.get_enrolments_by_hsct,
        "achievements-hsct": fea.get_achievements_by_hsct,
        "activity-hsct": fea.get_activity_by_hsct,
    }
    bulletin_getters = {
        "college-enrolments": fea.get_college_enrolments,
        "college-students": fea.get_college_students,
        "college-regulated-students": fea.get_college_regulated_students,
        "college-achievements": fea.get_college_achievements,
        "college-regulated-status": fea.get_enrolments_and_students_by_regulated_status,
        "college-performance": fea.get_college_performance,
    }

    try:
        with console.status(f"[bold green]Fetching FE sector activity ({dataset})..."):
            if dataset in bulletin_getters:
                data = bulletin_getters[dataset](force_refresh=force_refresh)
            else:
                data = getters[dataset]()

        console.print("[green]FE sector activity data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        raise click.Abort() from e


@dfe.command(name="further-education-outcomes")
@click.option(
    "--dataset",
    type=click.Choice(["outcomes", "lgd", "work-quality"], case_sensitive=False),
    default="outcomes",
    show_default=True,
    help="outcomes: what leavers did next. lgd: where employed leavers work. work-quality: permanent contract, "
    "guaranteed hours, Real Living Wage.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_further_education_outcomes_cmd(dataset, output_format, force_refresh, save):
    r"""Further Education Outcomes: what college leavers went on to do.

    \b
    Annual Department for the Economy survey of FE college leavers,
    published as an interactive datavis report; the data is read from the
    files embedded in each figure.

    Examples:
        What leavers did next::

            bolster dfe further-education-outcomes

        Where employed leavers work::

            bolster dfe further-education-outcomes --dataset lgd

    Source:
        https://www.economy-ni.gov.uk/publications/further-education-outcomes-202425
    """
    from bolster.data_sources.dfe import further_education_outcomes as feo

    console = Console()

    getters = {
        "outcomes": feo.get_leaver_outcomes,
        "lgd": feo.get_leavers_working_by_lgd,
        "work-quality": feo.get_work_quality_indicators,
    }

    try:
        with console.status(f"[bold green]Downloading FE outcomes ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]FE outcomes retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", date_format="iso", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", date_format="iso", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfe.command(name="enrolments")
@click.option(
    "--topic",
    type=click.Choice(["ni-domiciled", "ni-heis"], case_sensitive=False),
    default="ni-domiciled",
    show_default=True,
    help="ni-domiciled: NI-domiciled students at any UK HEI. ni-heis: all enrolments at NI's own HEIs.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_enrolments_cmd(topic, output_format, force_refresh, save):
    r"""Enrolments at UK Higher Education Institutions: NI Analysis.

    \b
    Annual DfE bulletin, sourced from HESA: NI-domiciled students enrolled
    at any UK HEI (by level, mode and location), and all enrolments at NI's
    own HEIs regardless of domicile (by level, mode and country of
    domicile). Academic years 2015/16 to present.

    Examples:
        NI-domiciled students at any UK HEI::

            bolster dfe enrolments

        All enrolments at NI's own HEIs, by domicile::

            bolster dfe enrolments --topic ni-heis

        Save as JSON::

            bolster dfe enrolments --topic ni-heis --format json --save ni_heis.json

    Source:
        https://www.economy-ni.gov.uk/articles/higher-education-enrolments
    """
    console = Console()

    try:
        with console.status(f"[bold green]Downloading enrolments data ({topic})..."):
            if topic == "ni-domiciled":
                data = dfe_higher_education_enrolments.get_ni_domiciled_enrolments(force_refresh=force_refresh)
            else:
                data = dfe_higher_education_enrolments.get_ni_hei_enrolments(force_refresh=force_refresh)

        console.print("[green]Enrolments data retrieved successfully[/green]")
        console.print(f"[cyan]Topic: {topic} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfe.command(name="qualifications")
@click.option(
    "--topic",
    type=click.Choice(["ni-domiciled", "ni-heis"], case_sensitive=False),
    default="ni-domiciled",
    show_default=True,
    help="ni-domiciled: NI-domiciled students gaining qualifications at any UK HEI. "
    "ni-heis: all qualifications gained at NI's own HEIs.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_qualifications_cmd(topic, output_format, force_refresh, save):
    r"""Qualifications gained at UK Higher Education Institutions: NI Analysis.

    \b
    Annual DfE bulletin, sourced from HESA -- the direct companion to
    `bolster dfe enrolments`: NI-domiciled students gaining qualifications
    at any UK HEI (by level, mode and location), and all qualifications
    gained at NI's own HEIs regardless of domicile (by level, mode and
    country of domicile). Academic years 2015/16 to present.

    Examples:
        NI-domiciled students at any UK HEI::

            bolster dfe qualifications

        All qualifications gained at NI's own HEIs, by domicile::

            bolster dfe qualifications --topic ni-heis

        Save as JSON::

            bolster dfe qualifications --topic ni-heis --format json --save ni_heis.json

    Source:
        https://www.economy-ni.gov.uk/articles/higher-education-qualifications
    """
    console = Console()

    try:
        with console.status(f"[bold green]Downloading qualifications data ({topic})..."):
            if topic == "ni-domiciled":
                data = dfe_higher_education_qualifications.get_ni_domiciled_qualifications(force_refresh=force_refresh)
            else:
                data = dfe_higher_education_qualifications.get_ni_hei_qualifications(force_refresh=force_refresh)

        console.print("[green]Qualifications data retrieved successfully[/green]")
        console.print(f"[cyan]Topic: {topic} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfe.command(name="apprenticeships")
@click.option(
    "--table",
    default="A2",
    show_default=True,
    help="Table id to show, e.g. A2. Use --list-tables to see the catalogue.",
)
@click.option("--list-tables", is_flag=True, help="List the full table catalogue and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def dfe_apprenticeships_cmd(table, list_tables, output_format, force_refresh, save):
    r"""Higher Level Apprenticeships (HLA) in Higher Education Institutions NI.

    \b
    Annual DfE bulletin: HLA (Level 6/7 apprenticeship) starts, participants
    and qualifiers in NI HEIs since 2018/19, published as 29 tables (A =
    starts, B = participants, C = qualifiers, S = supplementary
    demographics for the latest year only) -- by provider, sex, age,
    level, subject, STEM indicator, deprivation quintile, LGD and
    Parliamentary Constituency.

    Examples:
        Starts by sex (default table)::

            bolster dfe apprenticeships

        See the full table catalogue::

            bolster dfe apprenticeships --list-tables

        NI-domiciled starts by Local Government District::

            bolster dfe apprenticeships --table A8

        Qualifiers, saved as JSON::

            bolster dfe apprenticeships --table C1 --format json --save qualifiers.json

    Source:
        https://www.economy-ni.gov.uk/articles/higher-level-apprenticeships-northern-ireland-heis-statistical-fact-sheets
    """
    from rich.table import Table

    console = Console()

    try:
        if list_tables:
            catalogue = dfe_higher_level_apprenticeships.list_tables(force_refresh=force_refresh)
            table_ui = Table(title="Higher Level Apprenticeships — Table Catalogue", show_lines=False)
            table_ui.add_column("Table", style="bold cyan")
            table_ui.add_column("Title")
            for _, row in catalogue.iterrows():
                table_ui.add_row(str(row["table_id"]), str(row["title"]))
            console.print(table_ui)
            return

        with console.status(f"[bold green]Downloading table {table}..."):
            data = dfe_higher_level_apprenticeships.get_table(table, force_refresh=force_refresh)

        console.print("[green]HLA data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.group(name="dfi")
def dfi():
    """NI Department for Infrastructure statistics.

    Access official statistics from the Department for Infrastructure,
    including the Young Persons' Behaviour and Attitudes Survey module on
    travel to and from school and the clinically seriously injured (MAIS 3+)
    road casualty series.
    """
    pass


@dfi.command(name="school-travel")
@click.option(
    "--table",
    type=click.Choice(["detail", "trend"], case_sensitive=False),
    default="detail",
    help="Detail tables with confidence intervals, or the multi-year trend (default: detail)",
)
@click.option(
    "--breakdown",
    type=click.Choice(["all", "sex", "year_group"], case_sensitive=False),
    help="Filter detail tables to one breakdown type",
)
@click.option("--question", help="Filter to questions containing this text (case-insensitive)")
@click.option("--list-questions", is_flag=True, help="List available questions and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def dfi_school_travel_cmd(table, breakdown, question, list_questions, output_format, force_refresh, save, summary):
    r"""YPBAS: travel to and from school.

    \b
    How young people travel to and from school, how they would like to
    travel, perceived road safety, and walking/cycling participation. Detail
    tables carry 95% confidence intervals and break down by sex and school
    year group; trend tables cover 2016, 2019, 2022 and 2025.

    Examples:
        Latest detail tables::

            bolster dfi school-travel

        Multi-year trend::

            bolster dfi school-travel --table trend

        Year-group breakdown for one question::

            bolster dfi school-travel --breakdown year_group --question "travel most of the way TO school"

        List the available questions::

            bolster dfi school-travel --list-questions

    Source:
        https://www.infrastructure-ni.gov.uk/articles/young-persons-behaviour-and-attitude-survey
    """
    from rich.console import Console

    console = Console()

    try:
        if list_questions:
            with console.status("[bold green]Downloading YPBAS school travel data..."):
                questions = dfi_school_travel.list_questions(force_refresh=force_refresh)
            for text in questions:
                click.echo(text)
            return

        with console.status("[bold green]Downloading YPBAS school travel data..."):
            if table == "trend":
                data = dfi_school_travel.get_trend_data(force_refresh=force_refresh)
            else:
                data = dfi_school_travel.get_latest_data(force_refresh=force_refresh)

        if breakdown and table == "detail":
            data = data[data["breakdown_type"] == breakdown.lower()]

        if question:
            data = data[data["question"].str.contains(question, case=False, na=False)]

        if data.empty:
            console.print("[yellow]No rows match those filters[/yellow]")
            return

        console.print("[green]School travel data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Questions: {data['question'].nunique()}")
            if table == "trend":
                years = sorted(data["survey_year"].unique().tolist())
                console.print(f"   Survey years: {', '.join(str(y) for y in years)}")
            else:
                console.print(f"   Survey year: {int(data['survey_year'].iloc[0])}")
                console.print(f"   Breakdowns: {', '.join(sorted(data['breakdown'].unique()))}")
                console.print(f"   Suppressed cells: {int(data['suppressed'].sum())}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfi.command(name="ev-attitudes")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "car-access",
            "ev-ownership",
            "purchase-likelihood",
            "purchase-timing",
            "encouragers",
            "discouragers",
            "charge-point-distance",
        ],
        case_sensitive=False,
    ),
    default="purchase-likelihood",
    show_default=True,
    help="car-access: own or have access to a car/van. ev-ownership: owned an electric vehicle. "
    "purchase-likelihood: likelihood of buying one next. purchase-timing: when a purchase is likely. "
    "encouragers / discouragers: options that would encourage / discourage a purchase. "
    "charge-point-distance: furthest respondents would travel to a public charge point.",
)
@click.option("--survey-year", help="Keep one survey year, e.g. 2025/26 (error if not published)")
@click.option("--breakdown", help="Keep one breakdown: all, age, sex, settlement, lgd, deprivation, disability, year")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cached pages and downloads")
@click.option("--save", help="Save data to file (specify filename)")
def dfi_ev_attitudes_cmd(dataset, survey_year, breakdown, output_format, force_refresh, save):
    r"""Attitudes towards electric vehicles (Continuous Household Survey).

    \b
    Percentage of respondents giving each answer, with the unweighted base,
    by age, sex, rural/urban, district, deprivation quintile and disability.
    The workbook publishes no confidence intervals; cells suppressed for
    disclosure are blank, never zero.

    Examples:
        Likelihood of buying an electric vehicle next::

            bolster dfi ev-attitudes

        Distance to a public charge point by district::

            bolster dfi ev-attitudes --dataset charge-point-distance --breakdown lgd

    Source:
        https://www.infrastructure-ni.gov.uk/publications/attitudes-towards-electric-vehicles-northern-ireland-202526
    """
    from rich.console import Console

    console = Console()
    getters = {
        "car-access": dfi_ev_attitudes.get_car_access,
        "ev-ownership": dfi_ev_attitudes.get_ev_ownership,
        "purchase-likelihood": dfi_ev_attitudes.get_purchase_likelihood,
        "purchase-timing": dfi_ev_attitudes.get_purchase_timing,
        "encouragers": dfi_ev_attitudes.get_encouragers,
        "discouragers": dfi_ev_attitudes.get_discouragers,
        "charge-point-distance": dfi_ev_attitudes.get_charge_point_distance,
    }

    try:
        with console.status(f"[bold green]Fetching EV attitudes data ({dataset})..."):
            data = getters[dataset.lower()](survey_year=survey_year, force_refresh=force_refresh)
        if breakdown:
            data = data[data["breakdown"] == breakdown.lower()]

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfi.command(name="mais3-road-casualties")
@click.option(
    "--table",
    type=click.Choice(
        [
            "vs-police",
            "severity",
            "sex",
            "age",
            "road-user",
            "road-user-comparison",
            "age-sex",
            "road-user-severity",
            "rolling-severity",
            "rolling-age",
            "rolling-road-user",
        ],
        case_sensitive=False,
    ),
    default="vs-police",
    help="Which table to return (default: vs-police)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the page and download caches")
@click.option("--save", help="Save data to file (specify filename)")
def dfi_mais3_cmd(table, output_format, force_refresh, save):
    r"""Clinically seriously injured (MAIS 3+) road casualties.

    \b
    Hospital admissions for road traffic collisions scored on the Abbreviated
    Injury Scale, with the PSNI-reported serious injuries beside them. MAIS 3+
    is a clinical score and the police figure is a judgement at the scene:
    they are different measures and are not additive. Northern Ireland only.

    Examples:
        MAIS 3+ beside police serious injuries, 1999 onwards::

            bolster dfi mais3-road-casualties

        By road user type::

            bolster dfi mais3-road-casualties --table road-user

        Latest five years by age band and sex, or three-year rolling averages::

            bolster dfi mais3-road-casualties --table age-sex
            bolster dfi mais3-road-casualties --table rolling-severity

    Source:
        https://www.infrastructure-ni.gov.uk/articles/clinically-serious-injured-mais-3-road-casualties-northern-ireland
    """
    from rich.console import Console

    console = Console()
    accessors = {
        "vs-police": dfi_mais3.get_mais3_vs_police,
        "severity": dfi_mais3.get_admissions_by_severity,
        "sex": dfi_mais3.get_by_sex,
        "age": dfi_mais3.get_by_age,
        "road-user": dfi_mais3.get_by_road_user,
        "road-user-comparison": dfi_mais3.get_road_user_comparison,
        "age-sex": dfi_mais3.get_by_age_and_sex,
        "road-user-severity": dfi_mais3.get_admissions_by_road_user_and_severity,
        "rolling-severity": dfi_mais3.get_rolling_average_by_severity,
        "rolling-age": dfi_mais3.get_rolling_average_by_age,
        "rolling-road-user": dfi_mais3.get_rolling_average_by_road_user,
    }

    try:
        with console.status("[bold green]Reading MAIS 3+ workbook..."):
            data = accessors[table.lower()](force_refresh=force_refresh)

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@dfi.command(name="planning-statistics")
@click.option(
    "--financial-year", help="Year such as 2025/26 (default: every published year); an unpublished year is an error"
)
@click.option(
    "--by",
    "by",
    type=click.Choice(["stats-category", "housing-type", "classification", "application-type"], case_sensitive=False),
    help="Split each council and year further (stats-category: Residential is the housing category)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass the cache and re-download")
@click.option("--save", help="Save data to file (specify filename)")
def dfi_planning_statistics_cmd(financial_year, by, output_format, force_refresh, save):  # pragma: no cover
    r"""Planning applications received, decided, approved and withdrawn by council.

    \b
    Counted from the Department for Infrastructure's application-level annual
    datasets on OpenDataNI: applications received, decided (approved or
    refused), approved, withdrawn and live at 31 March, by council and
    financial year, with the approval rate. Counts are of applications, not
    dwellings.

    Examples:
        Every council and year::

            bolster dfi planning-statistics

        Housing and other development categories for one year::

            bolster dfi planning-statistics --financial-year 2025/26 --by stats-category

    Source:
        https://www.opendatani.gov.uk/@department-for-infrastructure/northern-ireland-planning-statistics-annual-dataset
    """
    console = Console()
    try:
        with console.status("[bold green]Reading planning application datasets..."):
            data = dfi_planning_statistics.get_activity_by_council(
                financial_year=financial_year, by=by.replace("-", "_") if by else None, force_refresh=force_refresh
            )
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A year the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.group(name="justice")
def justice():
    """NI Department of Justice / NICTS statistics.

    Access official justice statistics from the Department of Justice, its
    sponsored bodies, and the Northern Ireland Courts and Tribunals Service
    (NICTS) - mortgage actions for possession, quarterly court business figures,
    PBNI probation caseload, and first time entrants to the criminal justice
    system.
    """
    pass


@justice.command(name="first-time-entrants")
@click.option(
    "--breakdown",
    type=click.Choice(["all", "age_band", "gender", "offence", "disposal", "summary"], case_sensitive=False),
    default="all",
    help="Breakdown to show (default: all)",
)
@click.option("--table", help="Filter to a single table id, e.g. 1a")
@click.option("--year", help="Filter to a single financial year, e.g. 2024-25")
@click.option("--measure", help="Filter to a single measure, e.g. first_count")
@click.option("--headline", is_flag=True, help="Show the headline first time offender percentage series")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_first_time_entrants_cmd(
    breakdown, table, year, measure, headline, output_format, force_refresh, save, summary
):
    r"""DoJ first time entrants to the criminal justice system.

    \b
    People receiving their first conviction or diversionary disposal in NI,
    broken down by age band, gender, offence classification and disposal type,
    alongside the headline percentage of all offenders who are first time
    entrants. Financial years, latest edition covering 2011-12 onwards.

    Examples:
        Everything::

            bolster justice first-time-entrants

        Headline first time offender percentage over time::

            bolster justice first-time-entrants --headline

        By age band::

            bolster justice first-time-entrants --breakdown age_band

        Offence counts for the latest year::

            bolster justice first-time-entrants --breakdown offence --measure first_count

        A single table as JSON::

            bolster justice first-time-entrants --table 3e --format json

    Source:
        https://www.justice-ni.gov.uk/articles/first-time-entrant-statistics
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading first time entrants data..."):
            if headline:
                data = justice_first_time_entrants.get_headline_series(force_refresh=force_refresh)
            else:
                data = justice_first_time_entrants.get_latest_data(breakdown=breakdown, force_refresh=force_refresh)

        if table:
            data = data[data["table"].str.lower() == table.lower()]
        if year:
            data = data[data["year"] == year]
        if measure:
            data = data[data["measure"] == measure]

        if data.empty:
            console.print("[yellow]No data matches the requested filters[/yellow]")
            return

        console.print("[green]First time entrants data retrieved successfully[/green]")
        console.print(f"[cyan]Breakdown: {'headline' if headline else breakdown} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {data['year'].min()} to {data['year'].max()}")
            console.print(f"   Tables: {data['table'].nunique()}")
            console.print(f"   Categories: {data['category'].nunique()}")
            console.print(f"   Measures: {', '.join(sorted(data['measure'].unique()))}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="legal-aid")
@click.option(
    "--measure",
    type=click.Choice(list(justice_legal_aid.MEASURES), case_sensitive=False),
    default="applications_granted",
    help="Which table to extract (default: applications_granted).",
)
@click.option(
    "--year",
    type=int,
    help="Start of the financial year the edition closes, e.g. 2025 for March 2026 (default: latest)",
)
@click.option("--list-tables", is_flag=True, help="List the table titles in the bulletin workbooks and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def justice_legal_aid_cmd(measure, year, list_tables, output_format, force_refresh, save):
    r"""Legal aid statistics for Northern Ireland (applications granted and expenditure).

    \b
    Annual Department of Justice figures from the Legal Services Agency NI:
    applications granted and authorised expenditure by category of service
    (criminal courts, PACE, civil advice and assistance, representation,
    exceptional funding) on a financial year basis from 2019/20, plus
    registered providers, solicitor firms and applications granted by local
    government district and deprivation quintile.

    Examples:
        Applications granted by category of service and case type::

            bolster justice legal-aid

        Authorised expenditure in pounds::

            bolster justice legal-aid --measure authorised_expenditure

        Applications granted by local government district (2025/26)::

            bolster justice legal-aid --measure applications_by_lgd

        An earlier edition, as JSON::

            bolster justice legal-aid --year 2023 --format json

    Source:
        https://www.justice-ni.gov.uk/topics/legal-aid-statistics
    """
    from rich.console import Console

    console = Console()

    try:
        if list_tables:
            for bulletin in ("annual", "utilisation"):
                console.print(f"[bold]{bulletin}[/bold]")
                for title in justice_legal_aid.list_tables(bulletin, year=year, force_refresh=force_refresh):
                    console.print(f"   {title}")
            return

        with console.status("[bold green]Downloading legal aid statistics..."):
            data = justice_legal_aid.get_latest_data(measure, year=year, force_refresh=force_refresh)

        if data.empty:
            console.print("[yellow]No data returned[/yellow]")
            return

        console.print(f"[cyan]Measure: {measure} | Rows: {len(data)} | Source: {data.attrs['publication_url']}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


_YOUTH_ENGAGEMENT_DATASETS = {
    "referrals": "get_referral_outcomes",
    "referrals-gender": "get_referral_outcomes_by_gender",
    "referrals-age": "get_referral_outcomes_by_age",
    "other-outcome-reasons": "get_other_outcome_reasons",
    "clinic-outcomes": "get_clinic_outcomes",
    "clinic-outcomes-gender": "get_clinic_outcomes_by_gender",
    "clinic-outcomes-age": "get_clinic_outcomes_by_age",
    "removal-reasons": "get_removal_reasons",
    "stage-durations": "get_stage_durations",
    "legal-representation": "get_legal_representation",
    "victim-involvement": "get_victim_involvement",
    "survey-young-person": "get_clinic_survey",
    "survey-parent-carer": "get_clinic_survey",
    "checks": "get_consistency_checks",
    "tables": "list_tables",
}


@justice.command(name="youth-engagement")
@click.option(
    "--dataset",
    type=click.Choice(list(_YOUTH_ENGAGEMENT_DATASETS), case_sensitive=False),
    default="referrals",
    show_default=True,
    help="Which table to read; checks compares totals across tables and tables lists the workbook's worksheets",
)
@click.option("--year", type=int, help="Start of the edition's financial year, e.g. 2025 for 2025/26 (default: latest)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def justice_youth_engagement_cmd(dataset, year, output_format, force_refresh, save):
    r"""Youth Engagement statistics for Northern Ireland (Department of Justice).

    \b
    Annual counts of cases relating to young people aged 10 to 17 who came into
    formal contact with the criminal justice system and were prosecuted by the
    PPS, the referral decision, and the Youth Engagement clinic process that
    follows. Counts are cases, not people, and exclude informal out of court
    disposals such as Community Resolution Notices. Cases awaiting a PPS
    decision have no outcome yet, so the latest year is incomplete.

    \b
    Examples:

        Referral decisions by financial year::

            bolster justice youth-engagement

        Clinic outcomes by age at the date of offence::

            bolster justice youth-engagement --dataset clinic-outcomes-age

        Check that totals agree across the tables::

            bolster justice youth-engagement --dataset checks

    Source:
        https://www.justice-ni.gov.uk/topics/statistics-and-research/youth-justice-statistics
    """
    from rich.console import Console

    from bolster.data_sources.justice import youth_engagement as ye

    console = Console()
    try:
        dataset = dataset.lower()
        loader = getattr(ye, _YOUTH_ENGAGEMENT_DATASETS[dataset])
        extra = (
            {"respondent": dataset.removeprefix("survey-").replace("-", "_")} if dataset.startswith("survey-") else {}
        )
        with console.status("[bold green]Downloading Youth Engagement statistics..."):
            data = loader(year=year, force_refresh=force_refresh, **extra)

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to: {save}[/green]")
        elif output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        raise click.Abort() from e


@justice.command(name="mortgages")
@click.option(
    "--table",
    type=click.Choice(["received", "disposed", "final-orders"], case_sensitive=False),
    default="received",
    help="Which table to show (default: received)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_mortgages_cmd(table, output_format, force_refresh, save, summary):
    r"""NICTS Mortgages: Action for Possession.

    \b
    Quarterly statistics on mortgage possession proceedings in the Chancery
    Division of the NI High Court: cases received, cases disposed, and the
    final orders made. Covers 2007 to present (final orders from 2017).

    Examples:
        Quarterly cases received::

            bolster justice mortgages

        Cases disposed::

            bolster justice mortgages --table disposed

        Final orders by type::

            bolster justice mortgages --table final-orders

        Save as CSV::

            bolster justice mortgages --save mortgages.csv

    Source:
        https://www.justice-ni.gov.uk/publications/nicts-mortgages-action-possession
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading NICTS mortgages data..."):
            all_data = justice_mortgages.get_latest_data(force_refresh=force_refresh)

        if table == "final-orders":
            if "final_orders" not in all_data:
                console.print("[yellow]Final orders data not available in this bulletin[/yellow]")
                return
            data = all_data["final_orders"]
        else:
            data = all_data[table]

        console.print("[green]Mortgages data retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if summary and table in ("received", "disposed"):
            annual = data.groupby("year")["annual_total"].first().dropna()
            peak_year = int(annual.idxmax())  # ty: ignore[invalid-argument-type]  # pandas types index labels as Hashable
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {int(data['year'].min())}-{int(data['year'].max())}")
            console.print(f"   Peak year: {peak_year} ({int(annual.max()):,} applications)")  # ty: ignore[invalid-argument-type]  # pandas types Series.max() loosely
            console.print(f"   Latest complete annual total: {int(annual.iloc[-1]):,} ({int(annual.index[-1])})")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="nicts-quarterly")
@click.option(
    "--court",
    default="all",
    help="Court dataset key, or 'all' (default). Use --list-courts to see the options.",
)
@click.option("--list-courts", is_flag=True, help="List available court dataset keys and exit")
@click.option("--year", type=int, help="Filter to a single calendar year")
@click.option("--quarter", type=int, help="Filter to a single quarter (1-4); excludes annual totals")
@click.option("--annual", is_flag=True, help="Show annual totals only, excluding quarterly rows")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_nicts_quarterly_cmd(court, list_courts, year, quarter, annual, output_format, force_refresh, save, summary):
    r"""NICTS quarterly provisional court business figures.

    \b
    Case receipts, disposals and outstanding workload across all ten NICTS
    court datasets — Court of Appeal (criminal and civil), the three High
    Court divisions, Crown, County, Magistrates', Children Order proceedings,
    and judicial sitting days. Annual totals from 2017 plus quarterly figures
    for the most recent years.

    Examples:
        Every court, every period::

            bolster justice nicts-quarterly

        See which court keys are available::

            bolster justice nicts-quarterly --list-courts

        Crown Court only::

            bolster justice nicts-quarterly --court crown_court

        Magistrates' Courts, most recent full year::

            bolster justice nicts-quarterly --court magistrates_courts --year 2024

        Annual totals as JSON::

            bolster justice nicts-quarterly --annual --format json

    Source:
        https://www.justice-ni.gov.uk/publications/nicts-business-data
    """
    from rich.console import Console

    console = Console()

    try:
        if list_courts:
            with console.status("[bold green]Downloading NICTS quarterly data..."):
                courts = justice_nicts_quarterly.list_courts(force_refresh=force_refresh)
            console.print("[bold]Available courts:[/bold]")
            for name in courts:
                console.print(f"   {name}")
            return

        with console.status("[bold green]Downloading NICTS quarterly data..."):
            data = justice_nicts_quarterly.get_latest_data(court=court, force_refresh=force_refresh)

        if year is not None:
            data = data[data["year"] == year]
        if annual:
            data = data[data["quarter"].isna()]
        if quarter is not None:
            data = data[data["quarter"] == quarter]

        if data.empty:
            console.print("[yellow]No data matches the requested filters[/yellow]")
            return

        console.print("[green]NICTS quarterly data retrieved successfully[/green]")
        console.print(f"[cyan]Court: {court} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {int(data['year'].min())}-{int(data['year'].max())}")
            console.print(f"   Courts: {data['court'].nunique()}")
            console.print(f"   Categories: {data['category'].nunique()}")
            console.print(f"   Periods: {data['period'].nunique()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="pbni-caseload")
@click.option(
    "--frequency",
    type=click.Choice(["annual", "quarterly"], case_sensitive=False),
    default="annual",
    help="Publication cadence (default: annual)",
)
@click.option(
    "--dimension",
    default="caseload",
    help="Breakdown to show, or 'all'. Use --list-dimensions to see the options.",
)
@click.option("--list-dimensions", is_flag=True, help="List available dimensions and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_pbni_caseload_cmd(frequency, dimension, list_dimensions, output_format, force_refresh, save, summary):
    r"""PBNI: Probation Board NI caseload statistics.

    \b
    Snapshots of everyone under probation supervision in Northern Ireland -
    caseload and service-user counts, order types, demographics, ACE/PPANI/SROSH
    risk assessments, and victims registered with the Victim Information Scheme.
    Annual bulletins run from 2022; quarterly bulletins from 2024.

    Examples:
        Annual caseload headline series::

            bolster justice pbni-caseload

        Quarterly series::

            bolster justice pbni-caseload --frequency quarterly

        See what breakdowns are published::

            bolster justice pbni-caseload --list-dimensions

        Order types held by service users::

            bolster justice pbni-caseload --dimension order_type

        Save as CSV::

            bolster justice pbni-caseload --save pbni.csv

    Source:
        https://www.gov.uk/government/statistics/probation-board-ni-annual-caseload
    """
    from rich.console import Console

    console = Console()

    try:
        if list_dimensions:
            console.print(f"[bold]{frequency.capitalize()} dimensions:[/bold]")
            for name in justice_pbni.list_dimensions(frequency):
                console.print(f"   {name}")
            return

        with console.status(f"[bold green]Downloading PBNI {frequency} caseload data..."):
            data = justice_pbni.get_latest_data(dimension=dimension, frequency=frequency, force_refresh=force_refresh)

        if isinstance(data, dict):
            console.print("[green]PBNI caseload data retrieved successfully[/green]")
            for name, frame in data.items():
                console.print(f"\n[bold cyan]{name}[/bold cyan] ({len(frame)} rows)")
                click.echo(frame.to_csv(index=False), nl=False)
            return

        console.print("[green]PBNI caseload data retrieved successfully[/green]")
        console.print(f"[cyan]Frequency: {frequency} | Dimension: {dimension} | Rows: {len(data)}[/cyan]")

        if summary and dimension == "caseload":
            latest = data.iloc[-1]
            first = data.iloc[0]
            change = latest["caseload"] - first["caseload"]
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {first['date']:%Y-%m-%d} to {latest['date']:%Y-%m-%d}")
            console.print(f"   Latest caseload: {int(latest['caseload']):,}")
            console.print(f"   Latest service users: {int(latest['service_users']):,}")
            console.print(f"   Orders per service user: {latest['caseload'] / latest['service_users']:.2f}")
            console.print(f"   Change over period: {change:+,}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        console.print("   - Use --list-dimensions to check the dimension name")
        raise click.Abort() from e


@justice.command(name="pps-statistical-bulletin")
@click.option(
    "--table",
    default="all",
    help="Table key such as '1a' or '3a', or 'all' (default). Use --list-tables to see the options.",
)
@click.option("--list-tables", is_flag=True, help="List available table keys and exit")
@click.option("--year", help="Filter to a financial year, e.g. '2024/25'")
@click.option("--historical", is_flag=True, help="Stitch several annual bulletins into one series")
@click.option(
    "--max-publications",
    type=int,
    default=5,
    help="Number of annual bulletins to combine when --historical is set (default: 5)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_pps_statistical_bulletin_cmd(
    table, list_tables, year, historical, max_publications, output_format, force_refresh, save, summary
):
    r"""Public Prosecution Service statistical bulletin.

    \b
    PPS casework statistics: files and defendants received from police,
    prosecution and diversion decisions by offence group, the time taken to
    reach a decision, and the outcomes of contested Crown and Magistrates'
    court cases. Each annual bulletin restates the prior financial year, so a
    single download covers two years.

    Examples:
        Every table in the latest bulletin::

            bolster justice pps-statistical-bulletin

        See which table keys are available::

            bolster justice pps-statistical-bulletin --list-tables

        Files received from police (table 1a)::

            bolster justice pps-statistical-bulletin --table 1a

        Prosecution decisions for one financial year::

            bolster justice pps-statistical-bulletin --table 3a --year 2024/25

        Five bulletins stitched into one series::

            bolster justice pps-statistical-bulletin --historical --format json

    Source:
        https://www.ppsni.gov.uk/pps-statistical-bulletin
    """
    from rich.console import Console

    console = Console()

    try:
        if list_tables:
            with console.status("[bold green]Downloading PPS statistical bulletin..."):
                tables = justice_pps_statistical_bulletin.list_tables(force_refresh=force_refresh)
            console.print("[bold]Available tables:[/bold]")
            for name in tables:
                console.print(f"   {name}")
            return

        with console.status("[bold green]Downloading PPS statistical bulletin..."):
            if historical:
                data = justice_pps_statistical_bulletin.get_historical_data(
                    max_publications=max_publications, force_refresh=force_refresh
                )
                if table != "all":
                    data = data[data["table"] == table.lower()]
            else:
                data = justice_pps_statistical_bulletin.get_latest_data(table=table, force_refresh=force_refresh)

        if year:
            data = data[data["financial_year"] == year]

        if data.empty:
            console.print("[yellow]No data matches the requested filters[/yellow]")
            return

        console.print("[green]PPS statistical bulletin retrieved successfully[/green]")
        console.print(f"[cyan]Table: {table} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            console.print(f"   Coverage: {data['financial_year'].min()}-{data['financial_year'].max()}")
            console.print(f"   Tables: {data['table'].nunique()}")
            console.print(f"   Categories: {data['category'].nunique()}")
            console.print(f"   Suppressed cells: {int(data['value'].isna().sum())}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="pps-thematic-bulletins")
@click.argument("series", type=click.Choice(["sexual-offences", "hate-crime"], case_sensitive=False))
@click.option(
    "--table",
    default="all",
    help="Table key such as '4a' or '3a', or 'all' (default). Use --list-tables to see the options.",
)
@click.option("--list-tables", is_flag=True, help="List available table keys and exit")
@click.option("--trends", is_flag=True, help="Sexual offences only: the 2015/16-to-date Overall Trends workbook")
@click.option("--year", help="Filter to a financial year, e.g. '2024/25'")
@click.option("--historical", is_flag=True, help="Stitch several annual bulletins into one series")
@click.option(
    "--max-publications",
    type=int,
    default=5,
    help="Number of annual bulletins to combine when --historical is set (default: 5)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
def justice_pps_thematic_bulletins_cmd(
    series, table, list_tables, trends, year, historical, max_publications, output_format, force_refresh, save
):
    r"""Public Prosecution Service thematic bulletins.

    \b
    Cases involving sexual offences, and cases involving hate crime: decisions,
    timeliness and court outcomes. Each bulletin restates the prior financial
    year. Tables that do not add up to their stated totals are refused.

    Examples:
        Tables available for hate crime::

            bolster justice pps-thematic-bulletins hate-crime --list-tables

        Sexual offences decisions (table 4a) for one year::

            bolster justice pps-thematic-bulletins sexual-offences --table 4a --year 2024/25

        The sexual offences series from 2015/16::

            bolster justice pps-thematic-bulletins sexual-offences --trends

        Hate crime across five bulletins::

            bolster justice pps-thematic-bulletins hate-crime --historical --format json

    Source:
        https://www.ppsni.gov.uk/thematic-bulletins-sexual-offences
        https://www.ppsni.gov.uk/node/516
    """
    from rich.console import Console

    console = Console()
    series = series.replace("-", "_")

    try:
        if list_tables:
            with console.status("[bold green]Downloading PPS thematic bulletin..."):
                tables = justice_pps_thematic_bulletins.list_tables(series, force_refresh=force_refresh)
            console.print("[bold]Available tables:[/bold]")
            for name in tables:
                console.print(f"   {name.split(':')[-1]}")
            return

        with console.status("[bold green]Downloading PPS thematic bulletin..."):
            if trends:
                if series != "sexual_offences":
                    raise click.UsageError("--trends is only published for sexual-offences")
                data = justice_pps_thematic_bulletins.get_overall_trends(force_refresh=force_refresh)
            elif historical:
                data = justice_pps_thematic_bulletins.get_historical_data(
                    series, max_publications=max_publications, force_refresh=force_refresh
                )
                if table != "all":
                    data = data[data["table"] == f"{series}:{table.lower()}"]
            else:
                data = justice_pps_thematic_bulletins.get_latest_data(series, table=table, force_refresh=force_refresh)

        if year:
            data = data[data["financial_year"] == year]

        if data.empty:
            console.print("[yellow]No data matches the requested filters[/yellow]")
            return

        console.print(f"[cyan]{series} | Rows: {len(data)} | Tables: {data['table'].nunique()}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except click.UsageError:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="prosecutions-convictions")
@click.option(
    "--dataset",
    type=click.Choice(["cases", "prosecutions", "out-of-court", "diversionary", "all"], case_sensitive=False),
    default="prosecutions",
    help="Which table to extract (default: prosecutions). 'all' returns the full long frame.",
)
@click.option(
    "--by",
    type=click.Choice(["gender", "age"], case_sensitive=False),
    default="gender",
    help="Breakdown for --dataset diversionary (default: gender)",
)
@click.option("--year", type=int, help="Publication year (default: most recent)")
@click.option("--list-tables", is_flag=True, help="List the tables in the workbook and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_prosecutions_convictions_cmd(dataset, by, year, list_tables, output_format, force_refresh, save, summary):
    r"""Court prosecutions, convictions and out of court disposals in NI.

    \b
    Annual Department of Justice figures covering how criminal cases are
    resolved: convictions and conviction rates by court tier, the mix of out
    of court disposals (cautions, informed warnings, penalty notices, youth
    conference plans), and diversionary disposals broken down by gender and
    age band.

    Examples:
        Conviction rates by court tier::

            bolster justice prosecutions-convictions

        Cases dealt with, court versus out of court::

            bolster justice prosecutions-convictions --dataset cases

        Out of court disposals by type::

            bolster justice prosecutions-convictions --dataset out-of-court

        Diversionary disposals by age band::

            bolster justice prosecutions-convictions --dataset diversionary --by age

        An earlier publication as JSON::

            bolster justice prosecutions-convictions --year 2022 --format json

    Source:
        https://www.justice-ni.gov.uk/articles/court-prosecution-conviction-and-out-court-disposal-statistics
    """
    from rich.console import Console

    console = Console()

    try:
        if list_tables:
            with console.status("[bold green]Downloading prosecutions and convictions data..."):
                tables = justice_prosecutions.list_tables(year=year)
            console.print("[bold]Available tables:[/bold]")
            for row in tables.to_dict("records"):
                console.print(f"   {row['table_id']:>4}  {row['table_title']} ({row['records']} records)")
            return

        with console.status("[bold green]Downloading prosecutions and convictions data..."):
            if dataset == "cases":
                data = justice_prosecutions.get_cases_dealt_with(year=year)
            elif dataset == "out-of-court":
                data = justice_prosecutions.get_out_of_court_disposals(year=year)
            elif dataset == "diversionary":
                data = justice_prosecutions.get_diversionary_disposals(year=year, by=by)
            elif dataset == "all":
                data = justice_prosecutions.get_latest_data(year=year, force_refresh=force_refresh)
            else:
                data = justice_prosecutions.get_prosecutions_convictions(year=year)

        if data.empty:
            console.print("[yellow]No data returned[/yellow]")
            return

        console.print("[green]Prosecutions and convictions data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            if "year" in data.columns:
                console.print(f"   Coverage: {int(data['year'].min())}-{int(data['year'].max())}")
            if "conviction_rate" in data.columns:
                latest = data[data["year"] == data["year"].max()]
                for row in latest.itertuples():
                    console.print(f"   {row.court}: {row.conviction_rate:.1%} of {int(row.total_findings):,} findings")
            elif "table_id" in data.columns:
                console.print(f"   Tables: {data['table_id'].nunique()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="yja-workload")
@click.option(
    "--dataset",
    type=click.Choice(
        ["referrals", "referral-types", "areas", "custody-age", "custody-population", "pace", "all"],
        case_sensitive=False,
    ),
    default="referrals",
    help="Which table to extract (default: referrals). 'all' returns the full long frame.",
)
@click.option("--year", type=int, help="Start of the financial year to fetch, e.g. 2025 for 2025/26 (default: latest)")
@click.option("--list-tables", is_flag=True, help="List the tables in the workbook and exit")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_yja_workload_cmd(dataset, year, list_tables, output_format, force_refresh, save, summary):
    r"""Youth Justice Agency annual workload statistics for NI.

    \b
    Annual Department of Justice figures on the Youth Justice Agency's work:
    referrals of children to the Youth Justice Service (and the rate per 1,000
    of the 10-17 population), referral type and area, and children held in
    Woodlands Juvenile Justice Centre by age, legal status and PACE conversion.
    Financial years from 2008/09.

    Examples:
        Referrals, children involved and rate per 1,000::

            bolster justice yja-workload

        Referrals by type (diversionary, court ordered, ...)::

            bolster justice yja-workload --dataset referral-types

        Referrals by local government district::

            bolster justice yja-workload --dataset areas

        Children in custody by age band::

            bolster justice yja-workload --dataset custody-age

        Every table in the 2025/26 bulletin, as JSON::

            bolster justice yja-workload --dataset all --year 2025 --format json

    Source:
        https://www.justice-ni.gov.uk/publications/youth-justice-agency-annual-workload-statistics-2025-26
    """
    from rich.console import Console

    console = Console()

    try:
        if list_tables:
            with console.status("[bold green]Downloading Youth Justice Agency workload data..."):
                tables = justice_yja_workload.list_tables(year=year)
            console.print("[bold]Available tables:[/bold]")
            for row in tables.to_dict("records"):
                console.print(f"   {row['table_id']:>4}  {row['table_title']} ({row['records']} records)")
            return

        with console.status("[bold green]Downloading Youth Justice Agency workload data..."):
            if dataset == "referral-types":
                data = justice_yja_workload.get_referrals_by_type(year=year)
            elif dataset == "areas":
                data = justice_yja_workload.get_referrals_by_area(year=year)
            elif dataset == "custody-age":
                data = justice_yja_workload.get_children_in_custody_by_age(year=year)
            elif dataset == "custody-population":
                data = justice_yja_workload.get_custody_population(year=year)
            elif dataset == "pace":
                data = justice_yja_workload.get_pace_conversion(year=year)
            elif dataset == "all":
                data = justice_yja_workload.get_latest_data(year=year, force_refresh=force_refresh)
            else:
                data = justice_yja_workload.get_referrals_summary(year=year)

        if data.empty:
            console.print("[yellow]No data returned[/yellow]")
            return

        console.print("[green]Youth Justice Agency workload data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            if "financial_year" in data.columns:
                console.print(f"   Coverage: {data['financial_year'].iloc[0]} to {data['financial_year'].iloc[-1]}")
            if "rate_per_1000" in data.columns:
                latest = data.iloc[-1]
                console.print(
                    f"   {latest.financial_year}: {int(latest.referrals):,} referrals, "
                    f"{int(latest.children):,} children ({latest.rate_per_1000:.1f} per 1,000)"
                )
            elif "table_id" in data.columns:
                console.print(f"   Tables: {data['table_id'].nunique()}")
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="safe-community-survey")
@click.option(
    "--dataset",
    type=click.Choice(
        [
            "victimisation",
            "victimisation-ci",
            "reporting",
            "worry",
            "confidence",
            "crime-change",
            "local-crime-change",
            "asb",
            "fear-effect",
            "police-job",
            "local-police",
            "partnerships",
            "justice-system",
        ],
        case_sensitive=False,
    ),
    default="victimisation",
    show_default=True,
    help="victimisation: crime prevalence 2020/21-2024/25. victimisation-ci: latest year with 95% confidence "
    "intervals. reporting: share of crimes reported to police. worry: worry about crime. confidence: confidence "
    "in the police. crime-change / local-crime-change: perceived change in overall / local crime. asb: "
    "anti-social behaviour seen as a problem. fear-effect: effect of fear of crime on quality of life. "
    "police-job: rating of the local police. local-police: agreement with statements about the local police. "
    "partnerships: confidence in police and partner agencies. justice-system: confidence in the criminal "
    "justice system.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cached pages and downloads")
@click.option("--save", help="Save data to file (specify filename)")
def justice_safe_community_survey_cmd(dataset, output_format, force_refresh, save):
    r"""Northern Ireland Safe Community Survey findings (Department of Justice).

    \b
    Survey estimates for Northern Ireland as a whole: the percentage of
    households or adults victimised, the share of crimes reported to the
    police, worry about crime, perceptions of crime and anti-social behaviour,
    and confidence in the police and the criminal justice system. Estimates
    carry their unweighted base; the confidence-interval dataset adds the 95%
    interval. The workbook has no age, sex or area breakdown.

    Examples:
        Victimisation by crime type and year::

            bolster justice safe-community-survey

        Latest year with confidence intervals::

            bolster justice safe-community-survey --dataset victimisation-ci

        Confidence in the police::

            bolster justice safe-community-survey --dataset confidence

        How good a job the local police are doing::

            bolster justice safe-community-survey --dataset police-job

    Source:
        https://www.justice-ni.gov.uk/publications/experience-crime-and-perceptions-crime-policing-and-justice-and-organised-crime-findings-202425-northern-ireland-safe-community-survey-niscs
    """
    from rich.console import Console

    console = Console()
    scs = justice_safe_community_survey
    getters = {
        "victimisation": scs.get_victimisation_series,
        "victimisation-ci": scs.get_victimisation_with_ci,
        "reporting": scs.get_reporting_rate,
        "worry": scs.get_worry_about_crime,
        "confidence": scs.get_confidence_in_police,
        "crime-change": scs.get_perceived_change_in_crime,
        "local-crime-change": scs.get_perceived_change_in_local_crime,
        "asb": scs.get_antisocial_behaviour_perceptions,
        "fear-effect": scs.get_fear_of_crime_impact,
        "police-job": scs.get_police_performance_rating,
        "local-police": scs.get_confidence_in_local_police,
        "partnerships": scs.get_confidence_in_police_partnerships,
        "justice-system": scs.get_confidence_in_justice_system,
    }

    try:
        with console.status(f"[bold green]Fetching Safe Community Survey data ({dataset})..."):
            data = getters[dataset](force_refresh=force_refresh)

        console.print("[green]Safe Community Survey data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if save:
            if output_format == "json" or save.endswith(".json"):
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved to: {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@justice.command(name="reoffending")
@click.option(
    "--dataset",
    type=click.Choice(["rates", "age-gender", "disposal", "offence"], case_sensitive=False),
    default="rates",
    help="Which table to extract (default: rates, the annual series for every cohort).",
)
@click.option(
    "--cohort",
    type=int,
    help="Start of the cohort year whose workbook to read, e.g. 2023 for 2023/24 (default: latest)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Force re-download even if cached")
@click.option("--save", help="Save data to file (specify filename)")
@click.option("--summary", is_flag=True, help="Show summary statistics instead of full data")
def justice_reoffending_cmd(dataset, cohort, output_format, force_refresh, save, summary):
    r"""Adult and youth one-year proven reoffending rates for NI.

    \b
    Annual Department of Justice figures: of everyone given a non-custodial or
    diversionary disposal, or released from custody, in a financial year (the
    cohort), the share who committed a further offence within a year that was
    proven by a court outcome. The annual series runs from the 2010/11 cohort;
    the other tables cover one cohort by age and gender, disposal, and baseline
    offence category. Rates are withheld where a cohort is smaller than 50.

    Examples:
        Annual rates for all offenders, adults and youths::

            bolster justice reoffending

        Latest cohort by disposal::

            bolster justice reoffending --dataset disposal

        The 2022/23 cohort's baseline offence categories, as JSON::

            bolster justice reoffending --dataset offence --cohort 2022 --format json

    Source:
        https://www.justice-ni.gov.uk/publications/adult-and-youth-reoffending-northern-ireland-202324-cohort
    """
    from rich.console import Console

    console = Console()

    try:
        with console.status("[bold green]Downloading reoffending data..."):
            if dataset == "age-gender":
                data = justice_reoffending.get_reoffending_by_age_gender(cohort=cohort, force_refresh=force_refresh)
            elif dataset == "disposal":
                data = justice_reoffending.get_reoffending_by_disposal(cohort=cohort, force_refresh=force_refresh)
            elif dataset == "offence":
                data = justice_reoffending.get_reoffending_by_offence_category(
                    cohort=cohort, force_refresh=force_refresh
                )
            else:
                data = justice_reoffending.get_reoffending_rates(cohort=cohort, force_refresh=force_refresh)

        if data.empty:
            console.print("[yellow]No data returned[/yellow]")
            return

        console.print("[green]Reoffending data retrieved successfully[/green]")
        console.print(f"[cyan]Dataset: {dataset} | Rows: {len(data)}[/cyan]")

        if summary:
            console.print("\n[bold]Summary:[/bold]")
            if "cohort" in data.columns:
                console.print(f"   Coverage: {data['cohort'].iloc[0]} to {data['cohort'].iloc[-1]}")
                latest = data[data["cohort_start"] == data["cohort_start"].max()]
                for row in latest.itertuples():
                    console.print(
                        f"   {row.cohort} {row.group}: {row.rate_pct:.1f}% ({int(row.reoffenders):,} of {int(row.cohort_size):,})"
                    )
            if not save:
                return

        if save:
            try:
                if output_format == "json" or save.endswith(".json"):
                    data.astype(str).to_json(save, orient="records", indent=2)
                else:
                    data.to_csv(save, index=False)
                console.print(f"[green]Saved to: {save}[/green]")
                return
            except PermissionError:
                console.print(f"[red]Error: Permission denied writing to {save}[/red]")
                return
            except Exception as e:
                console.print(f"[red]Error saving file: {e}[/red]")
                return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.command(name="ons-cpi")
@click.option(
    "--series",
    "series_code",
    type=click.Choice(sorted(ONS_CPI_SERIES), case_sensitive=False),
    help="ONS series code (omit to fetch all series).",
)
@click.option(
    "--resolution",
    type=click.Choice(["monthly", "quarterly", "annual"], case_sensitive=False),
    default="monthly",
    help="Time resolution (default: monthly).",
)
@click.option("--year", type=int, help="Filter data to a single calendar year.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv).",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to a file (specify filename).")
def ons_cpi_cmd(series_code, resolution, year, output_format, force_refresh, save):
    r"""ONS UK inflation indices (CPI, CPIH, RPI).

    Retrieves headline UK inflation measures from the ONS open time-series API,
    each available as a 12-month annual rate (%) and as a price index:

    \b
      L55O  CPIH annual rate     L522  CPIH index (2015=100)
      D7G7  CPI annual rate      D7BT  CPI index  (2015=100)
      CZBH  RPI annual rate      CHAW  RPI index  (1987=100)

    RPI runs back to 1948. All series share a fixed schema (date, year,
    quarter, month, resolution, series, value, unit, geography, source).

    Examples:
        bolster ons-cpi --series D7G7 --resolution monthly
        bolster ons-cpi --resolution annual --year 2024
        bolster ons-cpi --series CZBH --format json --save rpi.json

    Source:
        https://www.ons.gov.uk/economy/inflationandpriceindices
    """
    console = Console()
    try:
        if series_code:
            data = get_ons_cpi_series(series_code.upper(), resolution=resolution, force_refresh=force_refresh)
        else:
            data = get_ons_cpi_latest(resolution=resolution, force_refresh=force_refresh)

        if year:
            data = data[data["year"] == year]

        if save:
            if output_format == "json":
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


def _emit_frame(data, output_format, save, console):  # pragma: no cover
    """Print a frame as CSV or JSON, or save it to ``save``."""
    if save:
        if output_format == "json" or save.endswith(".json"):
            data.to_json(save, orient="records", indent=2, date_format="iso")
        else:
            data.to_csv(save, index=False)
        console.print(f"[green]Saved {len(data)} rows to {save}[/green]")
        return
    if output_format == "json":
        click.echo(data.to_json(orient="records", indent=2, date_format="iso"))
    else:
        click.echo(data.to_csv(index=False), nl=False)


@cli.command(name="ons-private-rents")
@click.option(
    "--dataset",
    type=click.Choice(["monthly", "historical", "long-run"], case_sensitive=False),
    default="monthly",
    show_default=True,
    help="monthly: PIPR from 2015-01 (all areas). historical: chain-linked series from 2005 (nations and regions). "
    "long-run: historical before 2015 joined to monthly from 2015.",
)
@click.option("--period", help="Month such as 2026-09 (monthly and historical); an unpublished month is an error")
@click.option(
    "--area-type",
    type=click.Choice(["uk", "great_britain", "country", "english_region", "local_authority", "brma"]),
    help="Keep one kind of area (monthly only); brma includes the eight Northern Ireland areas",
)
@click.option(
    "--breakdown",
    type=click.Choice(sorted(set(ONS_RENT_BREAKDOWNS.values())) + ["every"]),
    default="all",
    show_default=True,
    help="Bedroom or dwelling-type breakdown (monthly only); every = all breakdowns",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def ons_private_rents_cmd(
    dataset, period, area_type, breakdown, output_format, force_refresh, save
):  # pragma: no cover
    r"""ONS Price Index of Private Rents (UK, nations, regions, local areas).

    \b
    Rent index (January 2023 = 100), monthly and annual change and average
    monthly rent (GBP) from the ONS PIPR workbooks. Northern Ireland rents are
    advertised new lets and lag the other nations by two months (blank, not
    zero); the eight NI Broad Rental Market Areas have no ONS area code.

    Examples:
        bolster ons-private-rents --area-type country --period 2026-09
        bolster ons-private-rents --area-type brma | grep "Northern Ireland"
        bolster ons-private-rents --dataset long-run --format json

    Source:
        https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading ONS private rents..."):
            if dataset == "monthly":
                data = get_ons_private_rents(
                    period=period,
                    area_type=area_type,
                    breakdown=None if breakdown == "every" else breakdown,
                    force_refresh=force_refresh,
                )
            elif dataset == "historical":
                data = get_ons_historical_rents(period=period, force_refresh=force_refresh)
            else:
                data = get_ons_long_run_rents(force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A month the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="uk-house-price-index")
@click.option(
    "--dataset",
    type=click.Choice(["countries-regions", "ni-districts"], case_sensitive=False),
    default="countries-regions",
    show_default=True,
    help="countries-regions: monthly index, average price and changes. ni-districts: latest-quarter NI district prices.",
)
@click.option("--period", help="Month such as 2026-09 (countries-regions); an unpublished month is an error")
@click.option(
    "--area-type",
    type=click.Choice(["uk", "great_britain", "country", "english_region"]),
    help="Keep one kind of area (countries-regions only)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def uk_house_price_index_cmd(dataset, period, area_type, output_format, force_refresh, save):  # pragma: no cover
    r"""ONS UK House Price Index by country and region, with NI districts.

    \b
    Index (January 2023 = 100), average price (GBP), annual change and
    seasonally adjusted monthly change. The Northern Ireland series is the
    quarterly LPS index copied forward across months (quarterly_source column).

    Examples:
        bolster uk-house-price-index --area-type country --period 2026-09
        bolster uk-house-price-index --dataset ni-districts

    Source:
        https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/ukhousepriceindexmonthlypricestatistics
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading UK House Price Index..."):
            if dataset == "ni-districts":
                data = get_uk_hpi_ni_districts(force_refresh=force_refresh)
            else:
                data = get_uk_house_price_index(period=period, area_type=area_type, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A month the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="boe-mortgage-market")
@click.option(
    "--dataset",
    type=click.Choice(["rates", "approvals"], case_sensitive=False),
    default="rates",
    show_default=True,
    help="rates: quoted fixed mortgage rates by LTV. approvals: house purchase and remortgaging approvals.",
)
@click.option("--period", help="Month such as 2026-10; an unpublished month is an error")
@click.option("--start-year", type=int, default=2000, show_default=True, help="First calendar year to request")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def boe_mortgage_market_cmd(dataset, period, start_year, output_format, force_refresh, save):  # pragma: no cover
    r"""Bank of England quoted mortgage rates and mortgage approvals (UK).

    \b
    Monthly UK series from the Bank of England IADB, each carrying its series
    code and the Bank's description. Northern Ireland has no separate mortgage
    rate or approvals series: these are UK aggregates.

    Examples:
        bolster boe-mortgage-market --period 2026-10
        bolster boe-mortgage-market --dataset approvals --start-year 2021

    Source:
        https://www.bankofengland.co.uk/boeapps/database/
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading Bank of England mortgage data..."):
            loader = get_boe_mortgage_approvals if dataset == "approvals" else get_boe_quoted_mortgage_rates
            data = loader(period=period, start_year=start_year, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A month the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="ecb-mortgage-rates")
@click.option(
    "--dataset",
    type=click.Choice(["rates", "volumes"], case_sensitive=False),
    default="rates",
    show_default=True,
    help="rates: new-business house-purchase rate (per cent). volumes: new-business volume (EUR million).",
)
@click.option(
    "--area",
    "areas",
    multiple=True,
    type=click.Choice(sorted(ECB_MORTGAGE_AREAS)),
    help="ECB area code, repeatable (IE Ireland, U2 euro area); default both",
)
@click.option("--period", help="Month such as 2026-10; an unpublished month is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def ecb_mortgage_rates_cmd(dataset, areas, period, output_format, force_refresh, save):  # pragma: no cover
    r"""ECB new-business house-purchase lending rates and volumes (Ireland, euro area).

    \b
    ECB MFI interest rate statistics (MIR): the annualised agreed rate on new
    loans to households for house purchase, and the new-business volume.
    Northern Ireland uses sterling and has no euro mortgage statistics.

    Examples:
        bolster ecb-mortgage-rates --area IE --period 2026-10
        bolster ecb-mortgage-rates --dataset volumes

    Source:
        https://data.ecb.europa.eu/data/datasets/MIR/
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading ECB MIR data..."):
            loader = get_ecb_house_purchase_volumes if dataset == "volumes" else get_ecb_house_purchase_rates
            data = loader(areas=list(areas) or None, period=period, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A month the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="cso-property-market")
@click.option(
    "--dataset",
    type=click.Choice(["rppi", "rppi-status", "rents", "completions", "completions-la", "completions-annual"]),
    default="rppi",
    show_default=True,
    help=(
        "rppi: Residential Property Price Index (monthly). rppi-status: national RPPI new vs existing (quarterly). "
        "rents: RTB average new-tenancy rent (EUR/month). completions: national quarterly new dwelling "
        "completions. completions-la: by local authority. completions-annual: annual by Eircode routing key."
    ),
)
@click.option(
    "--area", help="RPPI category (e.g. 'Dublin - houses'), RTB location (e.g. Dublin) or local authority name"
)
@click.option("--base", type=click.Choice(["2015", "2005"]), default="2015", show_default=True, help="RPPI base year")
@click.option(
    "--frequency",
    type=click.Choice(["annual", "half-yearly", "quarterly"]),
    default="annual",
    show_default=True,
    help="RTB rent frequency",
)
@click.option("--period", help="One period (2026-10, 2026Q3, 2025); an unpublished period is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def cso_property_market_cmd(
    dataset, area, base, frequency, period, output_format, force_refresh, save
):  # pragma: no cover
    r"""Ireland (Republic) house prices, RTB rents and new dwelling completions (CSO).

    \b
    Central Statistics Office PxStat cubes, in euro: the Residential Property
    Price Index (HPM09 / HPM06 / HPQ01), the Residential Tenancies Board
    average monthly rent of new tenancies (RIA02 / RIH02 / RIQ02) and new
    dwelling completions (NDQ01 / NDQ06 / NDA01). Context for comparison with
    Northern Ireland, not a substitute for the NISRA and LPS series.

    Examples:
        bolster cso-property-market --dataset rppi --area "Dublin - houses" --period 2026-10
        bolster cso-property-market --dataset rents --frequency quarterly --area Dublin

    Source:
        https://data.cso.ie/
    """
    console = Console()
    module = cso_property_market_module
    try:
        with console.status("[bold green]Downloading CSO data..."):
            if dataset == "rppi":
                data = module.get_residential_property_price_index(
                    base=base, area=area, period=period, force_refresh=force_refresh
                )
            elif dataset == "rppi-status":
                data = module.get_rppi_by_dwelling_status(period=period, force_refresh=force_refresh)
            elif dataset == "rents":
                data = module.get_rtb_average_rents(
                    frequency=frequency, location=area, period=period, force_refresh=force_refresh
                )
            elif dataset == "completions":
                data = module.get_new_dwelling_completions(period=period, force_refresh=force_refresh)
            elif dataset == "completions-la":
                data = module.get_new_dwelling_completions_by_local_authority(
                    local_authority=area, period=period, force_refresh=force_refresh
                )
            else:
                data = module.get_new_dwelling_completions_annual(period=period, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A period the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="eurostat-housing")
@click.option(
    "--dataset",
    type=click.Choice(["hpi", "rents", "overburden"]),
    default="hpi",
    show_default=True,
    help=(
        "hpi: house price index and rates of change (prc_hpi_q, quarterly). rents: HICP actual rental payments "
        "(prc_hicp_minr, monthly). overburden: housing cost overburden rate (ilc_lvho07a, annual)."
    ),
)
@click.option(
    "--area",
    "areas",
    multiple=True,
    type=click.Choice(sorted(eurostat_housing_module.AREAS)),
    help="Eurostat geo code, repeatable (default all)",
)
@click.option("--period", help="One period (2026Q2, 2026-11, 2025); an unpublished period is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def eurostat_housing_cmd(dataset, areas, period, output_format, force_refresh, save):  # pragma: no cover
    r"""Eurostat housing indicators: EU, euro area, Ireland and large member states.

    \b
    House price index (annual and quarterly change, new and existing
    dwellings), HICP actual rentals for housing and the housing cost
    overburden rate, each with Eurostat's observation flag (p provisional,
    e estimated, b break in series).

    Examples:
        bolster eurostat-housing --area IE --area EU27_2020 --period 2026Q2
        bolster eurostat-housing --dataset overburden --area IE

    Source:
        https://ec.europa.eu/eurostat/web/main/data/database
    """
    console = Console()
    module = eurostat_housing_module
    loader = {
        "hpi": module.get_house_price_index,
        "rents": module.get_rental_hicp,
        "overburden": module.get_housing_cost_overburden,
    }[dataset]
    try:
        with console.status("[bold green]Downloading Eurostat data..."):
            data = loader(areas=list(areas) or None, period=period, force_refresh=force_refresh)
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A period the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="hmrc-property-transactions")
@click.option("--period", help="Month such as 2026-10; an unpublished month is an error")
@click.option(
    "--area-code",
    help="ONS code: N92000002 NI, E92000001 England, S92000003 Scotland, W92000004 Wales, K02000001 UK",
)
@click.option(
    "--property-type",
    type=click.Choice(sorted(HMRC_PROPERTY_TYPES)),
    help="residential or non_residential (default both)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def hmrc_property_transactions_cmd(
    period, area_code, property_type, output_format, force_refresh, save
):  # pragma: no cover
    r"""HMRC monthly property transactions of GBP 40,000 or more (UK and nations).

    \b
    Residential and non-residential completions, from April 2005. England and
    Northern Ireland are counted from Stamp Duty Land Tax returns; the latest
    months are provisional. Seasonally adjusted counts exist for the UK only.

    Examples:
        bolster hmrc-property-transactions --area-code N92000002 --property-type residential
        bolster hmrc-property-transactions --period 2026-10

    Source:
        https://www.gov.uk/government/statistics/monthly-property-transactions-completed-in-the-uk-with-value-40000-or-above
    """
    console = Console()
    try:
        with console.status("[bold green]Downloading HMRC property transactions..."):
            data = get_hmrc_property_transactions(
                period=period, area_code=area_code, property_type=property_type, force_refresh=force_refresh
            )
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A month the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="invest-ni")
@click.option(
    "--dataset",
    type=click.Choice(["lgd", "sector", "published-offers", "published-by-lgd"], case_sensitive=False),
    default="lgd",
    show_default=True,
    help="lgd/sector: ODS total tables incl. undisclosed offers. published-*: the disclosed offers in the XLSX detail.",
)
@click.option(
    "--group-by",
    type=click.Choice(["type_of_support", "sector", "ownership", "business_size"], case_sensitive=False),
    help="Extra breakdown (only with --dataset published-by-lgd)",
)
@click.option("--financial-year", help="Year such as 2025/26; an unpublished year is an error")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv)",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to file (specify filename)")
def invest_ni_cmd(dataset, group_by, financial_year, output_format, force_refresh, save):  # pragma: no cover
    r"""Invest NI offers of financial assistance by district and financial year.

    \b
    Offers approved 2021/22 to 2025/26: number of offers, assistance offered,
    investment promoted and jobs to be created. An offer is not a payment.
    The total tables include offers that are not disclosed; the detail file
    holds only the disclosed ones, so its sums are lower.

    Examples:
        bolster invest-ni --financial-year 2025/26
        bolster invest-ni --dataset published-by-lgd --group-by sector

    Source:
        https://www.opendatani.gov.uk/@invest-northern-ireland/invest-ni-open-data-latest-5year
    """
    console = Console()
    try:
        with console.status("[bold green]Reading Invest NI open data..."):
            if dataset == "lgd":
                data = invest_ni_module.get_offers_by_lgd(financial_year=financial_year, force_refresh=force_refresh)
            elif dataset == "sector":
                data = invest_ni_module.get_offers_by_sector(financial_year=financial_year, force_refresh=force_refresh)
            elif dataset == "published-offers":
                data = invest_ni_module.get_published_offers(financial_year=financial_year, force_refresh=force_refresh)
            else:
                data = invest_ni_module.get_published_offers_by_lgd(
                    group_by=group_by, financial_year=financial_year, force_refresh=force_refresh
                )
        _emit_frame(data, output_format, save, console)
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}", style="red")
        console.print("   - A year the publisher does not issue is an error, not a fallback")
        raise click.Abort() from e


@cli.command(name="ecb-interest-rates")
@click.option(
    "--rate",
    type=click.Choice(["mrr_fr", "dfr", "mlfr", "all"], case_sensitive=False),
    default="all",
    help="Which rate to fetch (default: all).",
)
@click.option(
    "--resolution",
    type=click.Choice(["monthly", "quarterly", "annual"], case_sensitive=False),
    default="monthly",
    help="Time resolution (default: monthly).",
)
@click.option(
    "--changes",
    is_flag=True,
    help="Show the event-based history of rate changes instead of the resampled level series (requires --rate to be a single rate, not 'all').",
)
@click.option("--year", type=int, help="Filter data to a single calendar year.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv).",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to a file (specify filename).")
def ecb_interest_rates_cmd(rate, resolution, changes, year, output_format, force_refresh, save):
    """European Central Bank key interest rates (Eurozone).

    Retrieves the ECB's three official policy rates -- Main Refinancing
    Operations rate (mrr_fr), Deposit Facility Rate (dfr), and Marginal
    Lending Facility Rate (mlfr) -- from the ECB Data Portal's SDMX-JSON API.

    The level series shares a fixed schema with the other macroeconomic
    modules (date, year, quarter, month, resolution, series, value, unit,
    geography, source) so it can be joined against UK inflation and base-rate
    series for UK/NI vs Eurozone comparison.

    Examples:
        bolster ecb-interest-rates --resolution monthly
        bolster ecb-interest-rates --rate dfr --resolution annual --year 2024
        bolster ecb-interest-rates --rate mrr_fr --changes --format json

    Source:
        https://data.ecb.europa.eu/
    """
    console = Console()
    try:
        if changes:
            if rate == "all":
                raise click.UsageError("--changes requires a single --rate (mrr_fr, dfr, or mlfr), not 'all'")
            data = get_ecb_rate_changes(rate, force_refresh=force_refresh)
        else:
            data = get_ecb_interest_rates(rate=rate, resolution=resolution, force_refresh=force_refresh)

        if year:
            data = data[data["year"] == year]

        if save:
            if output_format == "json":
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except click.UsageError:
        raise
    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.command(name="boe-base-rate")
@click.option(
    "--resolution",
    type=click.Choice(["daily", "monthly", "quarterly", "annual"], case_sensitive=False),
    default="monthly",
    help="Time resolution (default: monthly).",
)
@click.option(
    "--changes",
    is_flag=True,
    help="Show the event-based history of rate changes (back to 1694) instead of the level series.",
)
@click.option("--year", type=int, help="Filter data to a single calendar year.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["csv", "json"], case_sensitive=False),
    default="csv",
    help="Output format (default: csv).",
)
@click.option("--force-refresh", is_flag=True, help="Bypass cache and re-download.")
@click.option("--save", help="Save data to a file (specify filename).")
def boe_base_rate_cmd(resolution, changes, year, output_format, force_refresh, save):
    """Bank of England official Bank Rate (base rate).

    Retrieves the unified UK base rate from the Bank of England's published
    spreadsheet. The daily level series runs back to 1973; the event-based
    history of rate changes (--changes) runs back to 1694.

    The level series shares a fixed schema with the other macroeconomic
    modules (date, year, quarter, month, resolution, series, value, unit,
    geography, source) so it can be joined against inflation and other series.

    Examples:
        bolster boe-base-rate --resolution monthly
        bolster boe-base-rate --resolution annual --year 2024
        bolster boe-base-rate --changes --format json --save changes.json

    Source:
        https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp
    """
    console = Console()
    try:
        if changes:
            data = get_boe_rate_changes(force_refresh=force_refresh)
        else:
            data = get_boe_base_rate(resolution=resolution, force_refresh=force_refresh)

        if year:
            data = data[data["year"] == year]

        if save:
            if output_format == "json":
                data.astype(str).to_json(save, orient="records", indent=2)
            else:
                data.to_csv(save, index=False)
            console.print(f"[green]Saved {len(data)} rows to {save}[/green]")
            return

        if output_format == "json":
            click.echo(data.astype(str).to_json(orient="records", indent=2))
        else:
            click.echo(data.to_csv(index=False), nl=False)

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        console.print("\n[yellow]Troubleshooting:[/yellow]")
        console.print("   - Check your internet connection")
        console.print("   - Try again with --force-refresh to bypass cache")
        raise click.Abort() from e


@cli.group(name="niassembly")
def niassembly_group():
    """NI Assembly AIMS — Members, Questions, and Votes.

    Commands for accessing data from the Northern Ireland Assembly
    Information Management System (AIMS) API.
    """
    pass


@niassembly_group.command(name="members")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table).",
)
@click.option("--save", help="Save data to a file (specify filename).")
def niassembly_members_cmd(output_format, save):
    """List all current Members of the Legislative Assembly (MLAs).

    Fetches the live MLA roster from the NI Assembly AIMS API, including
    name, party, and constituency for each of the 90 members.

    Examples:
        bolster niassembly members
        bolster niassembly members --format csv
        bolster niassembly members --save mlas.csv
    """
    console = Console()
    try:
        with console.status("[bold green]Fetching current MLAs..."):
            df = niassembly_members.get_current_members()

        if df.empty:
            console.print("[yellow]No MLA data returned.[/yellow]")
            return

        if save:
            if save.endswith(".json"):
                df.to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} MLAs to {save}[/green]")
            return

        display_cols = ["PersonId", "MemberFullDisplayName", "PartyName", "ConstituencyName"]
        available = [c for c in display_cols if c in df.columns]
        out = df[available]

        if output_format == "json":
            click.echo(df.to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            console.print(f"[dim]Current MLAs ({len(df)})[/dim]")
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@niassembly_group.command(name="questions")
@click.option(
    "--department",
    "department",
    default="Department of Health",
    show_default=True,
    help=(
        "Department name (full or abbreviation) or integer AIMS OrganisationId. "
        "E.g. 'Department of Health', 'DoH', or 82."
    ),
)
@click.option("--member-id", "person_id", type=int, help="Filter by MLA PersonId instead.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table).",
)
@click.option("--save", help="Save data to a file (specify filename).")
def niassembly_questions_cmd(department, person_id, output_format, save):
    """List Assembly questions by department or by MLA.

    Fetches oral and written questions from the NI Assembly AIMS API.
    By default returns questions directed to the Department of Health.
    Use --member-id to retrieve questions tabled by a specific MLA.

    Examples:
        bolster niassembly questions --department "Department of Finance"
        bolster niassembly questions --department DoJ
        bolster niassembly questions --member-id 5797
        bolster niassembly questions --department DoH --format csv
    """
    console = Console()
    try:
        if person_id:
            with console.status(f"[bold green]Fetching questions for PersonId {person_id}..."):
                df = niassembly_questions.get_questions_by_member(person_id)
            label = f"Questions by PersonId {person_id}"
        else:
            with console.status(f"[bold green]Fetching questions for {department!r}..."):
                df = niassembly_questions.get_questions_by_department(department)
            label = f"Questions — {department}"

        if df.empty:
            console.print("[yellow]No questions returned.[/yellow]")
            return

        if save:
            if save.endswith(".json"):
                df.astype(str).to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} questions to {save}[/green]")
            return

        display_cols = ["DocumentId", "Reference", "TabledDate", "QuestionText", "TablerName"]
        available = [c for c in display_cols if c in df.columns]
        out = df[available].head(50)

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            if len(df) > 50:
                console.print(f"[dim]{label} — {len(df):,} total, showing first 50[/dim]")
            else:
                console.print(f"[dim]{label} — {len(df)} questions[/dim]")
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@niassembly_group.command(name="votes")
@click.option(
    "--start-date",
    default="2022-05-01",
    show_default=True,
    help="Start date for division search (YYYY-MM-DD).",
)
@click.option(
    "--end-date",
    default=None,
    help="End date for division search (YYYY-MM-DD, default: today).",
)
@click.option(
    "--division-id",
    type=int,
    help="Fetch per-member vote records for a specific division DocumentID.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table).",
)
@click.option("--save", help="Save data to a file (specify filename).")
def niassembly_votes_cmd(start_date, end_date, division_id, output_format, save):
    """List Assembly divisions (votes) or per-member vote records.

    By default returns a summary of all divisions since the start of the
    current mandate.  Use --division-id to retrieve per-member vote records
    for a specific division.

    Examples:
        bolster niassembly votes
        bolster niassembly votes --start-date 2024-01-01
        bolster niassembly votes --division-id 406283
        bolster niassembly votes --format csv --save divisions.csv
    """
    console = Console()
    try:
        if division_id:
            with console.status(f"[bold green]Fetching votes for division {division_id}..."):
                df = niassembly_votes.get_division_votes(division_id)
            label = f"Votes — Division {division_id}"
            display_cols = ["PersonID", "MemberName", "Vote", "Designation"]
        else:
            with console.status("[bold green]Fetching Assembly divisions..."):
                df = niassembly_votes.get_all_divisions(start_date=start_date, end_date=end_date)
            label = f"Assembly Divisions ({start_date} – {end_date or 'today'})"
            display_cols = ["DocumentID", "DivisionDate", "DivisionSubject", "DivisonType"]

        if df.empty:
            console.print("[yellow]No data returned.[/yellow]")
            return

        if save:
            if save.endswith(".json"):
                df.astype(str).to_json(save, orient="records", indent=2)
            else:
                df.to_csv(save, index=False)
            console.print(f"[green]Saved {len(df)} rows to {save}[/green]")
            return

        available = [c for c in display_cols if c in df.columns]
        out = df[available].head(50)

        if output_format == "json":
            click.echo(df.astype(str).to_json(orient="records", indent=2))
        elif output_format == "csv":
            click.echo(df.to_csv(index=False))
        else:
            if len(df) > 50:
                console.print(f"[dim]{label} — {len(df):,} total, showing first 50[/dim]")
            else:
                console.print(f"[dim]{label} — {len(df)} rows[/dim]")
            click.echo(out.to_string(index=False))

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {str(e)}", style="red")
        raise click.Abort() from e


@cli.group()
def translink():
    """Translink NI live departures and vehicle positions.

    Commands for querying Translink bus and rail departure boards and
    live vehicle positions from the Translink VMI feed.
    """
    pass


@translink.command(name="departures")
@click.argument("stop_name")
@click.option("--n", default=5, show_default=True, help="Number of departures to return")
@click.option("--vehicles", "with_vehicles", is_flag=True, help="Enrich with live vehicle positions")
@click.option("--enrich-stops", is_flag=True, help="Resolve ATCOCodes to stop names (with --vehicles)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_departures_cmd(stop_name, n, with_vehicles, enrich_stops, output_format, save):
    r"""Show next N departures from a Translink stop.

    STOP_NAME is the name or partial name of the stop to query.

    Examples:
        bolster translink departures "Cambria Street"
        bolster translink departures "Cambria Street" --n 10 --vehicles
        bolster translink departures "Great Victoria Street" --format csv
    """
    from rich.table import Table

    console = Console()

    try:
        with console.status(f"[bold green]Fetching departures from '{stop_name}'..."):
            if with_vehicles:
                df = get_departures_with_vehicles(stop_name, n=n, enrich_stops=enrich_stops)
            else:
                df = get_departures_by_name(stop_name, n=n)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if df.empty:
        console.print("[yellow]No departures found (outside service hours?)[/yellow]")
        return

    if output_format == "csv":
        output = df.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        output = df.to_json(orient="records", date_format="iso", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    stop = df["stop_name"].iloc[0] if "stop_name" in df.columns else stop_name
    table = Table(title=f"Departures from {stop}", show_lines=False)
    table.add_column("Time (UTC)", style="cyan", no_wrap=True)
    table.add_column("Service", style="bold")
    table.add_column("Destination")
    table.add_column("Delay", justify="right")
    table.add_column("RT", justify="center")
    if with_vehicles:
        table.add_column("Vehicle")
        table.add_column("Next Stop")

    for _, row in df.iterrows():
        dep_time = str(row["actual_departure"])[:19] if pd.notna(row["actual_departure"]) else "-"
        delay = row.get("delay_minutes", 0)
        delay_str = f"+{delay:.0f}m" if delay > 0 else (f"{delay:.0f}m" if delay < 0 else "on time")
        delay_style = "red" if delay > 2 else ("green" if delay < 0 else "")
        rt_str = "✓" if row.get("is_real_time") else ""
        cols = [
            dep_time,
            row.get("service", ""),
            row.get("destination", ""),
            f"[{delay_style}]{delay_str}[/{delay_style}]" if delay_style else delay_str,
            rt_str,
        ]
        if with_vehicles:
            vid = row.get("vehicle_id") or "-"
            next_stop = row.get("next_stop_name") or row.get("next_stop") or "-"
            cols += [str(vid), str(next_stop)]
        table.add_row(*cols)

    console.print(table)

    if save:
        df.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


@translink.command(name="vehicles")
@click.option("--line", help="Filter by line number (e.g. 11E, G1)")
@click.option("--operator", help="Filter by operator (MET, ULB, GDR)")
@click.option("--enrich-stops", is_flag=True, help="Resolve ATCOCodes to stop names")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_vehicles_cmd(line, operator, enrich_stops, output_format, save):
    r"""Show live Translink vehicle positions from the VMI feed.

    Examples:
        bolster translink vehicles
        bolster translink vehicles --line 11E
        bolster translink vehicles --operator MET --format csv
    """
    from rich.table import Table

    console = Console()

    try:
        with console.status("[bold green]Fetching live vehicle positions..."):
            df = get_live_vehicles(line=line, operator=operator, enrich_stops=enrich_stops)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if df.empty:
        console.print("[yellow]No vehicles found (outside service hours or no match)[/yellow]")
        return

    if output_format == "csv":
        output = df.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        output = df.to_json(orient="records", date_format="iso", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    title = "Live Translink Vehicles"
    if line:
        title += f" — Line {line.upper()}"
    if operator:
        title += f" — Operator {operator.upper()}"
    table = Table(title=title, show_lines=False)
    table.add_column("Vehicle ID", style="cyan")
    table.add_column("Line", style="bold")
    table.add_column("Direction")
    table.add_column("Journey")
    table.add_column("Delay(s)", justify="right")
    table.add_column("Lat", justify="right")
    table.add_column("Lon", justify="right")
    if enrich_stops:
        table.add_column("Next Stop")

    for _, row in df.iterrows():
        delay_val = row.get("delay_seconds")
        delay_str = str(int(delay_val)) if pd.notna(delay_val) else "-"
        lat = f"{row['latitude']:.5f}" if pd.notna(row.get("latitude")) else "-"
        lon = f"{row['longitude']:.5f}" if pd.notna(row.get("longitude")) else "-"
        cols = [
            str(row.get("vehicle_id", "")),
            str(row.get("line", "")),
            str(row.get("direction", "")),
            str(row.get("journey_id", "")),
            delay_str,
            lat,
            lon,
        ]
        if enrich_stops:
            cols.append(str(row.get("next_stop_name") or "-"))
        table.add_row(*cols)

    console.print(table)
    console.print(f"[dim]{len(df)} vehicles[/dim]")

    if save:
        df.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


@translink.command(name="route")
@click.argument("origin")
@click.argument("destination")
@click.option("--n", default=5, show_default=True, help="Number of journeys to return")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_route_cmd(origin, destination, n, output_format, save):
    r"""Show next N direct journeys between two stops.

    Bails out if no direct service runs between ORIGIN and DESTINATION —
    does not suggest connections or changes.

    Examples:
        bolster translink route "Central Library" "Flax Street"
        bolster translink route "Great Victoria Street" "Lisburn Bus Centre" --n 3
    """
    from rich.table import Table

    console = Console()

    try:
        with console.status(f"[bold green]Finding direct services '{origin}' → '{destination}'..."):
            df = get_direct_journeys(origin, destination, n=n)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if output_format == "csv":
        output = df.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        output = df.to_json(orient="records", date_format="iso", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    table = Table(title=f"{df['origin'].iloc[0]} → {df['destination'].iloc[0]}", show_lines=False)
    table.add_column("Service", style="bold")
    table.add_column("Departs", style="cyan", no_wrap=True)
    table.add_column("Arrives", style="cyan", no_wrap=True)
    table.add_column("Days")

    for _, row in df.iterrows():
        dep = row["scheduled_departure"]
        arr = row["scheduled_arrival"]
        dep_fmt = f"{dep[:2]}:{dep[2:]}" if len(dep) == 4 else dep
        arr_fmt = f"{arr[:2]}:{arr[2:]}" if len(arr) == 4 else arr
        days_map = "MTWTFSS"
        days_str = "".join(d if row["days"][i] == "1" else "·" for i, d in enumerate(days_map))
        table.add_row(row["service"], dep_fmt, arr_fmt, days_str)

    console.print(table)

    if save:
        df.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


@translink.command(name="poll")
@click.option("--operator", help="Filter by operator (MET, ULB, GDR)")
@click.option("--enrich-stops", is_flag=True, help="Resolve ATCOCodes to stop names before storing")
@click.option(
    "--db-path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Snapshot store location (default: ~/.cache/bolster/snapshots/translink_vmi.db)",
)
@click.option("--watch", is_flag=True, help="Keep polling every --interval seconds until Ctrl-C")
@click.option(
    "--interval",
    default=66,
    show_default=True,
    help="Seconds between polls with --watch (matches the VMI feed's own refresh cadence)",
)
def translink_poll_cmd(operator, enrich_stops, db_path, watch, interval):
    r"""Take a snapshot of live Translink vehicle positions and store it locally.

    Each invocation makes one VMI request and appends the result to a local sqlite
    store. There's no historical API for this feed, so building up anything
    `bolster translink lateness` can report on means calling this repeatedly — on a
    schedule (cron/systemd timer) for unattended collection, or with --watch to
    quickly accumulate enough to test against in one terminal session.

    Examples:
        bolster translink poll
        bolster translink poll --operator MET --watch
        bolster translink poll --watch --interval 30
    """
    console = Console()
    path = db_path or translink_default_db_path()

    if not watch:
        try:
            written = translink_poll_once(operator=operator, enrich_stops=enrich_stops, db_path=db_path)
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")
            raise SystemExit(1) from e
        console.print(f"[green]Wrote {written} rows[/green] to {path}")
        return

    console.print(f"[bold]Watching[/bold] every {interval}s — writing to {path}. Press Ctrl-C to stop.")
    total_rows, total_polls = 0, 0
    started = time.monotonic()
    try:
        while True:
            try:
                written = translink_poll_once(operator=operator, enrich_stops=enrich_stops, db_path=db_path)
                total_rows += written
                total_polls += 1
                stamp = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
                console.print(f"[dim]{stamp}[/dim]  wrote {written} rows (total {total_rows})")
            except Exception as e:
                console.print(f"[red]Poll failed, continuing:[/red] {e}")
            time.sleep(interval)
    except KeyboardInterrupt:
        elapsed = time.monotonic() - started
        console.print(f"\n[bold]Stopped.[/bold] {total_polls} polls, {total_rows} rows, {elapsed:.0f}s elapsed.")


@translink.command(name="lateness")
@click.option(
    "--db-path",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Snapshot store location (default: ~/.cache/bolster/snapshots/translink_vmi.db)",
)
@click.option(
    "--group-by",
    type=click.Choice(["line", "stop", "journey"]),
    default="line",
    show_default=True,
    help="How to aggregate delay samples",
)
@click.option("--line", help="Filter to one line before aggregating (case-insensitive)")
@click.option("--since", help="Only snapshots polled at or after this time (e.g. 2026-06-01)")
@click.option("--min-samples", default=5, show_default=True, help="Drop groups with fewer samples than this")
@click.option("--enrich-stops", is_flag=True, help="Resolve ATCOCodes to stop names (with --group-by stop)")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_lateness_cmd(db_path, group_by, line, since, min_samples, enrich_stops, output_format, save):
    r"""Report lateness statistics from locally polled Translink VMI snapshots.

    Reads whatever `bolster translink poll` has accumulated so far — run that first
    (with --watch for a few minutes, or on a schedule) to have anything to report on.
    Per-journey grouping is best-effort: journey_id is an HHMM string, not a globally
    unique trip id, so two distinct journeys departing in the same clock minute can
    collide into one row.

    Examples:
        bolster translink lateness
        bolster translink lateness --group-by stop --enrich-stops
        bolster translink lateness --line 11E --group-by journey
    """
    console = Console()

    try:
        with console.status("[bold green]Reading snapshot store..."):
            df = read_translink_snapshots(db_path=db_path, since=since)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if df.empty:
        console.print("[yellow]No snapshots found — run `bolster translink poll` first.[/yellow]")
        return

    if line:
        df = df[df["line"].str.upper() == line.upper()]
        if df.empty:
            console.print(f"[yellow]No snapshots for line {line.upper()}[/yellow]")
            return

    if group_by == "line":
        result = lateness_by_line(df, min_samples=min_samples)
    elif group_by == "stop":
        result = lateness_by_stop(df, min_samples=min_samples, enrich_stops=enrich_stops)
    else:
        result = lateness_by_journey(df, min_samples=min_samples)

    if result.empty:
        console.print(f"[yellow]No groups with at least {min_samples} samples yet — keep polling.[/yellow]")
        return

    if output_format == "csv":
        output = result.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        output = result.to_json(orient="records", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    from rich.table import Table

    table = Table(title=f"Translink lateness by {group_by}", show_lines=False)
    for col in result.columns:
        table.add_column(str(col))
    for _, row in result.iterrows():
        table.add_row(*[f"{v:.1f}" if isinstance(v, float) else str(v) for v in row])

    console.print(table)
    console.print(f"[dim]{len(result)} groups from {len(df)} snapshots[/dim]")

    if save:
        result.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


@translink.command(name="board")
@click.argument("stop")
@click.option("--n", default=5, show_default=True, help="Number of departures to return")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_board_cmd(stop, n, output_format, save):
    r"""Show a simple departure board: Service, Destination, Scheduled, Predicted, Due in, Vehicle.

    STOP can be a stop name, partial name, NaPTAN ATCOCode, or Translink StopId.
    Times are shown in local time (Europe/London). Scheduled and Predicted
    prefer the CIF-derived values from a verified vehicle's own trip, together
    as a pair (see :func:`get_departures_with_vehicles`), falling back to the
    journey-planner's own estimate only when no vehicle is verified for that
    departure. Predicted is blank when there's no delay to report either way.

    Vehicle is the matched VMI vehicle's fleet number (e.g. "TM-3562"), not a
    registration/numberplate (the VMI feed doesn't carry one) — blank when none
    is verified.

    Examples:
        bolster translink board "Cambria Street"
        bolster translink board "Cambria Street" --n 10 --format json
    """
    tz = "Europe/London"
    console = Console()

    try:
        with console.status(f"[bold green]Fetching departures from '{stop}'..."):
            now = pd.Timestamp.now(tz="UTC")
            # Over-fetch slightly: a stale boundary row can otherwise leave fewer than n results.
            df = get_departures_with_vehicles(stop, n=n + 2)
            if not df.empty:
                # Prefer the vehicle-derived pair together over the journey-planner's
                # own pair, never one field from each (see get_departures_with_vehicles).
                effective_scheduled = df["vehicle_scheduled_departure"].where(
                    df["vehicle_scheduled_departure"].notna(), df["planned_departure"]
                )
                effective_predicted = df["vehicle_predicted_departure"].where(
                    df["vehicle_predicted_departure"].notna(), df["actual_departure"]
                )
                upcoming = effective_predicted >= now
                df = df[upcoming].copy()
                effective_scheduled = effective_scheduled[upcoming]
                effective_predicted = effective_predicted[upcoming]
                order = effective_predicted.sort_values().index
                df = df.loc[order]
                effective_scheduled = effective_scheduled.loc[order]
                effective_predicted = effective_predicted.loc[order]
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if df.empty:
        console.print("[yellow]No departures found (outside service hours?)[/yellow]")
        return

    df = df.head(n)
    effective_scheduled = effective_scheduled.loc[df.index]
    effective_predicted = effective_predicted.loc[df.index]
    delay_minutes = (effective_predicted - effective_scheduled).dt.total_seconds() / 60

    board = pd.DataFrame(
        {
            "service": df["service"],
            "destination": df["destination"],
            "scheduled": effective_scheduled.dt.tz_convert(tz),
            # No delay means no prediction to show — leave it blank rather than
            # repeating the Scheduled value under a different column heading.
            "predicted": effective_predicted.dt.tz_convert(tz).where(delay_minutes.round(1) != 0),
            "due_in_minutes": ((effective_predicted - now).dt.total_seconds() / 60).round().astype(int),
            "delay_minutes": delay_minutes,
            "vehicle": df["vehicle_id"],
        }
    ).reset_index(drop=True)

    if output_format == "csv":
        output = board.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        # DataFrame.to_json()'s date_format="iso" always normalises tz-aware timestamps to
        # UTC ("Z"), discarding the local-time conversion above — format them ourselves instead.
        json_board = board.copy()
        json_board["scheduled"] = json_board["scheduled"].apply(lambda ts: ts.isoformat())
        json_board["predicted"] = json_board["predicted"].apply(lambda ts: ts.isoformat() if pd.notna(ts) else None)
        output = json_board.to_json(orient="records", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    from rich.table import Table

    stop_name = df["stop_name"].iloc[0] if "stop_name" in df.columns else stop
    table = Table(title=f"Departure board — {stop_name} ({tz})", show_lines=False)
    table.add_column("Service", style="bold")
    table.add_column("Destination")
    table.add_column("Scheduled", style="cyan", no_wrap=True)
    table.add_column("Predicted", style="cyan", no_wrap=True)
    table.add_column("Due in", justify="right")
    table.add_column("Vehicle", style="dim")

    for _, row in board.iterrows():
        delay = row["delay_minutes"]
        if pd.isna(row["predicted"]):
            predicted_cell = "[dim]-[/dim]"
        else:
            pred_style = "red" if delay > 0 else ("green" if delay < 0 else "")
            predicted_str = row["predicted"].strftime("%H:%M")
            predicted_cell = f"[{pred_style}]{predicted_str}[/{pred_style}]" if pred_style else predicted_str
        vehicle_cell = row["vehicle"] if pd.notna(row["vehicle"]) else "[dim]-[/dim]"
        table.add_row(
            row["service"],
            row["destination"],
            row["scheduled"].strftime("%H:%M"),
            predicted_cell,
            f"{row['due_in_minutes']} min",
            vehicle_cell,
        )

    console.print(table)

    if save:
        board.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


@translink.command(name="find-stop")
@click.argument("query")
@click.option("--n", default=5, show_default=True, help="Maximum number of distinct stop names to match")
@click.option(
    "--cutoff",
    default=0.6,
    show_default=True,
    help="Minimum similarity score (0-1) to include a match",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "csv", "json"]),
    default="table",
    help="Output format (default: table)",
)
@click.option("--save", help="Save output to file (specify filename)")
def translink_find_stop_cmd(query, n, cutoff, output_format, save):
    r"""Fuzzy-search for a Translink stop by name, entirely locally.

    Matches against the local CIF stop table (no live request beyond the cached CIF
    download) — unlike the stop resolution used by `departures`/`board`/`vehicles`,
    which forwards to Translink's own live search and inherits whatever matching
    their server does. Only finds stops present in the CIF table: around 15% of stops
    seen in the live VMI feed aren't in it (newer stops) and won't show up here even
    though they're real.

    Examples:
        bolster translink find-stop "victoria sq"
        bolster translink find-stop "cambria steet" --cutoff 0.4
    """
    console = Console()

    try:
        with console.status(f"[bold green]Searching stops for '{query}'..."):
            results = find_stop_fuzzy(query, n=n, cutoff=cutoff)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1) from e

    if not results:
        console.print(
            f"[yellow]No stops matched '{query}' at cutoff {cutoff}[/yellow] "
            "(try a lower --cutoff, or `bolster translink board` which uses Translink's own live search)"
        )
        return

    df = pd.DataFrame(results)

    if output_format == "csv":
        output = df.to_csv(index=False)
        if save:
            with open(save, "w") as f:
                f.write(output)
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    if output_format == "json":
        output = df.to_json(orient="records", indent=2)
        if save:
            with open(save, "w") as f:
                f.write(output)  # ty: ignore[invalid-argument-type]  # pandas types to_json() as str | None, but it is str without a path
            console.print(f"[green]Saved to {save}[/green]")
        else:
            click.echo(output)
        return

    from rich.table import Table

    table = Table(title=f"Stop search — '{query}'", show_lines=False)
    table.add_column("ATCO Code", style="cyan")
    table.add_column("Name", style="bold")
    table.add_column("Score", justify="right")

    for _, row in df.iterrows():
        table.add_row(row["atco_code"], row["name"], f"{row['score']:.2f}")

    console.print(table)

    if save:
        df.to_csv(save, index=False)
        console.print(f"[green]Saved to {save}[/green]")


_UNCATEGORISED = "OTHER"

_SOURCE_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("WEATHER & ENVIRONMENT", ("get-precipitation",)),
    ("WATER & UTILITIES", ("water-quality",)),
    ("GOVERNMENT & POLITICS", ("ni-executive", "ni-elections", "niassembly")),
    (
        "BUSINESS & PROPERTY",
        (
            "companies-house",
            "ni-house-prices",
            "gender-pay-gap",
            "ons-private-rents",
            "uk-house-price-index",
            "hmrc-property-transactions",
            "cso-property-market",
            "eurostat-housing",
            "invest-ni",
        ),
    ),
    (
        "ECONOMY & FINANCE",
        ("ons-cpi", "boe-base-rate", "boe-mortgage-market", "ecb-interest-rates", "ecb-mortgage-rates"),
    ),
    ("TRANSPORT", ("translink", "dva")),
    ("ENTERTAINMENT & LIFESTYLE", ("cinema-listings",)),
    ("RSS & FEEDS", ("rss",)),
    ("NISRA", ("nisra",)),
    ("PSNI", ("psni",)),
    ("GOVERNMENT DEPARTMENTS", ("daera", "dfc", "dfe", "dfi", "education", "justice")),
)
"""Display order for :func:`list_sources`.

Commands missing from this map fall through to ``OTHER`` rather than being dropped,
so an uncategorised command is a cosmetic gap rather than an invisible one.
"""


def _describe_commands(name: str, command: click.Command) -> list[tuple[str, str]]:
    """Flatten a command and any subcommands into ``(invocation, summary)`` rows."""
    rows = [(name, command.get_short_help_str(88))]
    if isinstance(command, click.Group):
        for sub_name, sub_command in sorted(command.commands.items()):
            rows.extend(_describe_commands(f"{name} {sub_name}", sub_command))
    return rows


@cli.command()
def list_sources():
    """List all available data sources and their descriptions.

    The catalogue is introspected from the Click command tree, so every registered
    command is listed with the summary line from its own docstring.
    """
    category_of = {name: label for label, names in _SOURCE_CATEGORIES for name in names}
    buckets: dict[str, list[tuple[str, str]]] = {label: [] for label, _ in _SOURCE_CATEGORIES}
    buckets[_UNCATEGORISED] = []

    for name, command in sorted(cli.commands.items()):
        if name == "list-sources":
            continue
        buckets[category_of.get(name, _UNCATEGORISED)].extend(_describe_commands(name, command))

    width = max(len(invocation) for rows in buckets.values() for invocation, _ in rows) + 2

    click.echo("\nBolster - Available Data Sources")
    click.echo("=" * 50)

    for label, rows in buckets.items():
        if not rows:
            continue
        click.echo(f"\n{label}")
        for invocation, summary in rows:
            click.echo(f"  {invocation.ljust(width)}{summary}")

    click.echo("\nUSAGE EXAMPLES")
    click.echo("  bolster water-quality BT1 5GS              # Water quality by postcode")
    click.echo("  bolster nisra deaths --dimension totals    # Weekly death registrations")
    click.echo("  bolster dva --latest --summary             # DVA test statistics summary")
    click.echo("  bolster rss nisra-statistics               # Browse NISRA publications")
    click.echo("  bolster ni-executive --format json         # Executive data as JSON")
    click.echo("  bolster companies-house farset             # Search for Farset companies")
    click.echo("  bolster ni-elections --election-year 2022  # 2022 election results")
    click.echo("  bolster <command> --help                   # Command-specific help")

    click.echo(f"\nBolster v{__version__} - Northern Ireland & UK Data Sources")


if __name__ == "__main__":
    sys.exit(cli())  # pragma: no cover
