"""Northern Ireland Department for the Economy (DfE) data sources.

Modules wrapping annual higher-education statistical publications from the
Department for the Economy, published at https://www.economy-ni.gov.uk. Both
series in this package are ultimately sourced from HESA (the Higher
Education Statistics Agency) and share the same annual release programme.

- apprenticeships_ni: ApprenticeshipsNI occupancy by district, Assembly Area and level, plus the combined
  ApprenticeshipsNI/HLA starts and STEM-by-sex series (NISRA PxStat), plus starts and participants tables
  from the latest Excel bulletin (including parliamentary constituency).
- further_education_activity: Regulated FE enrolments and achievements by district, Assembly Area, District
  Electoral Area and Health and Social Care Trust (NISRA PxStat), plus college-level tables from the
  latest Excel bulletin.
- further_education_outcomes: What FE college leavers went on to do -- employment, further learning,
  where they work, and work quality (NISRA datavis report).
- higher_education_enrolments: NI-domiciled student enrolments at UK HEIs,
  and enrolments at NI's own HEIs regardless of domicile.
- higher_education_qualifications: the enrolments module's direct
  companion -- NI-domiciled students gaining qualifications at UK HEIs, and
  qualifications gained at NI's own HEIs regardless of domicile.
- higher_level_apprenticeships: HLA (Level 6/7 apprenticeship) starts,
  participants and qualifiers in Higher Education Institutions.
- traineeships_ni: Traineeships (Level 2) starts, participants, reasons for leaving and final year performance
  from the department's annual Excel tables.

Corresponding CLI commands live under ``bolster dfe ...``.
"""

from bolster.data_sources.dfe import (
    apprenticeships_ni,
    further_education_activity,
    further_education_outcomes,
    higher_education_enrolments,
    higher_education_qualifications,
    higher_level_apprenticeships,
    traineeships_ni,
)

__all__ = [
    "apprenticeships_ni",
    "further_education_activity",
    "further_education_outcomes",
    "higher_education_enrolments",
    "higher_education_qualifications",
    "higher_level_apprenticeships",
    "traineeships_ni",
]
