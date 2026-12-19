"""Northern Ireland Department for Infrastructure (DfI) data sources.

Modules wrapping statistical publications from the Department for Infrastructure:

- school_travel: Young Persons' Behaviour and Attitudes Survey (YPBAS) travel
  to/from school module - how pupils travel, how they would like to travel,
  perceived road safety, and walking/cycling participation, with 95% confidence
  intervals and breakdowns by sex and school year group.
- mais3_road_casualties: clinically seriously injured (MAIS 3+) road casualties, from hospital
  admissions scored on the Abbreviated Injury Scale, beside PSNI-reported serious injuries, with
  breakdowns by sex, age and road user type.
- ev_attitudes: Continuous Household Survey attitudes towards electric vehicles (car access,
  ownership, purchase likelihood and timing, encouragers, discouragers, charge point distance), by
  age, sex, settlement, district, deprivation and disability, with unweighted bases.
- planning_statistics: planning applications received, decided, approved, withdrawn and live by council,
  financial year and development category (application-level OpenDataNI datasets; Residential is housing).

Most have corresponding CLI commands under ``bolster dfi ...``.
"""
