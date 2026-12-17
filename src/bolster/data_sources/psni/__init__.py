"""PSNI (Police Service of Northern Ireland) Data Sources.

This module provides access to PSNI open data including:
- Crime Statistics: Police recorded crime data with monthly updates
- Road Traffic Collisions: Injury collision, casualty, and vehicle data
- Police Ombudsman: Complaint statistics from 2000/01 to present
- PACE Statistics: Annual stop & search and arrests under the Police and
  Criminal Evidence (PACE) Order
- Motoring Offences: Annual enforcement statistics (fixed penalty notices,
  prosecutions, driver retraining courses) by offence, disposal and district
- Road Safety Partnership: Record-level safety camera detections from 2011
- Security Situation Statistics: Deaths, security-related incidents,
  paramilitary style attacks, firearms/explosives finds and Terrorism Act
  arrests, monthly from 1969 to present
- Police Use of Force: Officer-recorded uses of force by type of force, policing
  district, location, incident type and duty type, with the officer-perceived
  gender, age and ethnicity of the person
- Anti-Social Behaviour: Police-recorded ASB incidents (calls for service): rolling 12 months and
  monthly counts by policing district from the PSNI workbook, annual financial-year counts by area
  from PxStat (``ASB*`` cubes)
- Hate Crime: Sexual orientation, racist and sectarian incidents and crimes by
  financial year and area (PxStat ``HATE*`` cubes)

Data is sourced from OpenDataNI and the Police Ombudsman's Office under the
Open Government Licence v3.0.
Geographic breakdowns use the 11 Policing Districts which align with
Northern Ireland's Local Government Districts (LGDs), enabling integration
with other NISRA datasets.

Example:
    >>> from bolster.data_sources.psni import crime_statistics, road_traffic_collisions
    >>> crime_statistics.get_lgd_code("Belfast City")
    'N09000003'
    >>> casualties = road_traffic_collisions.get_casualties()
    >>> 'severity' in casualties.columns
    True

See individual module docstrings for detailed documentation.
"""

from . import (
    anti_social_behaviour,
    hate_crime,
    motoring_offences,
    pace,
    road_safety_partnership,
    security_situation,
    stop_and_search,
    use_of_force,
)
from ._base import (
    PSNIDataError,
    PSNIDataNotFoundError,
    PSNIDataStaleError,
    PSNIValidationError,
    clear_cache,
)
from .crime_statistics import (
    filter_by_crime_type,
    filter_by_date_range,
    filter_by_district,
    get_available_crime_types,
    get_available_districts,
    get_crime_trends,
    get_data_source_info,
    get_historical_crime_statistics,
    get_latest_crime_statistics,
    get_lgd_code,
    get_nuts3_code,
    get_nuts_region_name,
    get_outcome_rates_by_district,
    get_total_crimes_by_district,
    parse_crime_statistics_file,
    validate_crime_statistics,
)
from .police_ombudsman import (
    get_annual_publication_url,
    get_latest_complaints,
    get_quarterly_publication_url,
    parse_annual,
    parse_quarterly,
    validate_complaints,
)
from .road_traffic_collisions import (
    get_annual_summary as get_rtc_annual_summary,
)
from .road_traffic_collisions import (
    get_available_years as get_rtc_available_years,
)
from .road_traffic_collisions import (
    get_casualties,
    get_casualties_by_district,
    get_casualties_by_road_user,
    get_casualties_with_collision_details,
    get_collisions,
    get_vehicles,
)
from .road_traffic_collisions import (
    validate_data as validate_rtc_data,
)

__all__ = [
    # PACE Statistics
    "pace",
    # Motoring Offences module
    "motoring_offences",
    # Stop and Search module
    "stop_and_search",
    # Road Safety Partnership module
    "road_safety_partnership",
    # Security Situation Statistics module
    "security_situation",
    # Hate Crime module
    "hate_crime",
    # Police use of force statistics module
    "use_of_force",
    # Anti-social behaviour incidents module
    "anti_social_behaviour",
    # Crime Statistics - Main functions
    "get_historical_crime_statistics",
    "get_latest_crime_statistics",
    "parse_crime_statistics_file",
    "validate_crime_statistics",
    # Crime Statistics - Filtering functions
    "filter_by_district",
    "filter_by_crime_type",
    "filter_by_date_range",
    # Crime Statistics - Analysis functions
    "get_total_crimes_by_district",
    "get_crime_trends",
    "get_outcome_rates_by_district",
    # Crime Statistics - Helper functions
    "get_available_crime_types",
    "get_available_districts",
    "get_data_source_info",
    # Road Traffic Collisions - Main functions
    "get_collisions",
    "get_casualties",
    "get_vehicles",
    "get_casualties_with_collision_details",
    "validate_rtc_data",
    # Road Traffic Collisions - Analysis functions
    "get_rtc_annual_summary",
    "get_casualties_by_district",
    "get_casualties_by_road_user",
    # Road Traffic Collisions - Helper functions
    "get_rtc_available_years",
    # Geographic utilities
    "get_lgd_code",
    "get_nuts3_code",
    "get_nuts_region_name",
    # Police Ombudsman
    "get_annual_publication_url",
    "get_quarterly_publication_url",
    "get_latest_complaints",
    "parse_annual",
    "parse_quarterly",
    "validate_complaints",
    # Cache management
    "clear_cache",
    # Exceptions
    "PSNIDataError",
    "PSNIDataNotFoundError",
    "PSNIDataStaleError",
    "PSNIValidationError",
]
