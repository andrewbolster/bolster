"""Northern Ireland Department for Communities (DfC) data sources.

Modules wrapping statistical publications from the Department for Communities,
published at https://www.communities-ni.gov.uk.

- benefit_statistics_summary: Duration of claim (how long claimants have been on Carer's Allowance, DLA, Income
  Support, Jobseeker's Allowance, Pension Credit and ESA) from the quarterly Benefit Statistics Summary, and
  claimants by extract date for every benefit including PIP.
- child_maintenance: Quarterly Child Maintenance Service statistics covering
  applications, arrangements, children covered, paying parent compliance and
  characteristics, maintenance due and paid, and enforcement collections.
- neighbourhood_renewal_profiles: Annual statistical profiles of the 36 Neighbourhood Renewal Areas
  (population, employment, health, education, crime and census charts) read from the Plotly data in
  each area's NISRA datavis page.
- family_resources_survey: Annual Family Resources Survey report covering
  household income and state support, tenure, carers and disability, and
  household food security and food bank usage.
- employment_vacancies: Vacancies notified to DfC, by quarter and month from
  the DfC factsheet, and by financial year and area from NISRA PxStat.
- gambling_licensing: Annual gambling licences, permits and registrations by
  category, plus registered businesses, employment, land-based turnover and
  betting and gaming duty, from the DfC tables workbook for each release.
- pension_credit_takeup: Annual Pension Credit take-up estimates (caseload and expenditure) for Northern Ireland by
  financial year, family type, age, local government district and band of weekly unclaimed amount.
- personal_independence_payment: Quarterly Personal Independence Payment statistics: claims in
  payment by local government district and by age band and sex, plus monthly registrations,
  clearances, award rates and claims by level of award.
- universal_credit: Quarterly Universal Credit statistics: monthly claimants (total, by local government
  district and by age band), claimants by age and gender, and monthly households, family types, average
  payments, new claim advances and sanctions, Move to UC and benefit cap tables, claimants by
  conditionality regime, additional elements, housing support and Local Housing Allowance.
- young_people_culture_sport: Triennial Young Persons' Behaviour and Attitudes Survey
  findings on young people's experience of culture, arts, heritage and sport, by sex,
  year group, religion, disability and free school meals.

Corresponding CLI commands live under ``bolster dfc ...``.
"""

from bolster.data_sources.dfc import (
    benefit_statistics_summary,
    child_maintenance,
    employment_vacancies,
    family_resources_survey,
    gambling_licensing,
    neighbourhood_renewal_profiles,
    pension_credit_takeup,
    personal_independence_payment,
    universal_credit,
    young_people_culture_sport,
)

__all__ = [
    "benefit_statistics_summary",
    "child_maintenance",
    "employment_vacancies",
    "family_resources_survey",
    "gambling_licensing",
    "neighbourhood_renewal_profiles",
    "pension_credit_takeup",
    "personal_independence_payment",
    "universal_credit",
    "young_people_culture_sport",
]
