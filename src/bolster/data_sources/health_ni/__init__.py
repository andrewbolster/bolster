"""Health and Social Care (DoH) data sources for Northern Ireland.

Data published by the Department of Health at https://www.health-ni.gov.uk.

Modules:
    - cancer_waiting_times: Cancer treatment waiting times (14-day, 31-day, 62-day targets)
    - child_protection: Children's Social Care child protection statistics
    - dental_services: BSO/FPS General Dental Services statistics (registrations, treatments, practices, dentists)
    - diagnostic_waiting_times: Quarterly diagnostic waiting times by HSC Trust
    - disease_prevalence: Annual GP disease register sizes and prevalence per 1,000 patients
    - elective_waiting_times: Elective and outpatient waiting times
    - emergency_care_waiting_times: Emergency care (A&E) waiting times against the 4-hour target
    - gms: BSO/FPS General Medical Services statistics (GP practices, GPs, patients, funding, access equity)
    - health_visiting_reviews: Pre-school health visitor reviews (early/on time/late/no contact) by HSC Trust
    - hsc_recruitment: Active recruitment (vacancy) statistics for the HSC workforce
    - hsc_workforce: Quarterly HSC workforce size, composition and turnover
    - direct_payments: Quarterly Direct Payment numbers and amounts paid by HSC Trust and client group
    - smoking_cessation: Stop smoking service quit dates and 4/52 week outcomes (PxStat, plus the 2025/26 Excel bulletin)
    - ypbas_gambling / ypbas_substance_use: Young Persons' Behaviour and Attitudes Survey 2025 gambling and
      smoking/e-cigarette/alcohol/drug tables (percent of pupils with the publisher's bases and 95% intervals)
    - ophthalmic_services: BSO/FPS General Ophthalmic Services statistics (sight tests, vouchers, practices, practitioners)
    - hospital_activity: Hospital bed activity (available/occupied beds,
      admissions), independent-sector activity and theatre usage -- distinct
      from elective_waiting_times, which covers patients queued for treatment
"""

from bolster.data_sources.health_ni import (
    cancer_waiting_times,
    child_protection,
    dental_services,
    diagnostic_waiting_times,
    direct_payments,
    disease_prevalence,
    elective_waiting_times,
    emergency_care_waiting_times,
    gms,
    health_visiting_reviews,
    hospital_activity,
    hsc_recruitment,
    hsc_workforce,
    ophthalmic_services,
    smoking_cessation,
    ypbas_gambling,
    ypbas_substance_use,
)

__all__ = [
    "cancer_waiting_times",
    "child_protection",
    "dental_services",
    "diagnostic_waiting_times",
    "direct_payments",
    "disease_prevalence",
    "elective_waiting_times",
    "emergency_care_waiting_times",
    "gms",
    "health_visiting_reviews",
    "hospital_activity",
    "hsc_recruitment",
    "hsc_workforce",
    "ophthalmic_services",
    "smoking_cessation",
    "ypbas_gambling",
    "ypbas_substance_use",
]
