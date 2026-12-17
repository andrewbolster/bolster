"""Northern Ireland justice system data sources.

Modules wrapping statistical publications from the Department of Justice (DoJ),
its sponsored bodies, the Northern Ireland Courts and Tribunals Service (NICTS)
and the Public Prosecution Service (PPS):

- first_time_entrants: First time entrants to the criminal justice system,
  broken down by age band, gender, offence classification and disposal type.
- legal_aid: Legal aid applications granted and authorised expenditure (annual statistics,
  financial years from 2019/20), and utilisation by provider, district and deprivation quintile.
- mortgages: Mortgage actions for possession (cases received, disposed, and
  final orders made in the Chancery Division of the NI High Court).
- nicts_quarterly: Quarterly provisional court business figures across all ten
  NICTS court datasets, from the Court of Appeal to the Magistrates' Courts.
- pbni_caseload: Probation Board for Northern Ireland caseload statistics
  (annual and quarterly snapshots of people under probation supervision).
- pps_statistical_bulletin: PPS casework statistics covering files received,
  prosecution and diversion decisions, timeliness, and court outcomes.
- pps_thematic_bulletins: PPS thematic bulletins on cases involving sexual
  offences (with its 2015/16-to-date trends workbook) and hate crime.
- prosecutions_convictions: Annual court prosecutions, convictions and out of
  court disposals, including conviction rates by court tier and diversionary
  disposals by gender and age.
- reoffending: Adult and youth one-year proven reoffending rates by cohort
  (from 2010/11), age, gender, disposal and baseline offence category.
- safe_community_survey: Northern Ireland Safe Community Survey findings
  (victimisation with confidence intervals, reporting to police, worry about
  crime and confidence in the police, 2020/21 to 2024/25 interviews).
- yja_workload: Youth Justice Agency annual workload statistics (referrals to the
  Youth Justice Service and children in Woodlands Juvenile Justice Centre,
  financial years from 2008/09).
- youth_engagement: Youth Engagement statistics (cases of 10 to 17 year olds prosecuted by the PPS, the referral
  decision and the clinic process that follows; counts of cases, not people; five financial years).

Most have corresponding CLI commands under ``bolster justice ...``.
"""

from . import (
    legal_aid,
    mortgages,
    nicts_quarterly,
    pbni_caseload,
    prosecutions_convictions,
    reoffending,
    safe_community_survey,
    yja_workload,
    youth_engagement,
)

__all__ = [
    "legal_aid",
    "mortgages",
    "nicts_quarterly",
    "pbni_caseload",
    "prosecutions_convictions",
    "reoffending",
    "safe_community_survey",
    "yja_workload",
    "youth_engagement",
]
