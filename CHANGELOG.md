# Changelog

## \[0.16.0\] - 2027-01-02

- feat: read the remaining traineeships performance and equality tables (#2586)

## \[0.15.2\] - 2027-01-02

- refactor: share the OpenDataNI (CKAN) lookups and the filter-to-one-value-or-raise block (#2570)
- fix: align the versioning docs with minor-for-breaking and categorise the three new commands (#2569)
- fix: an empty Translink vehicle feed or departures list keeps its documented columns (#2579)

## \[0.15.1\] - 2027-01-02

- fix: align the versioning docs with minor-for-breaking and categorise the three new commands (#2569)
- fix: an empty Translink vehicle feed or departures list keeps its documented columns (#2579)

## \[0.15.0\] - 2026-12-23

- feat!: nisra.births.get_latest_births() returns the registration DataFrame by default (#2561)

## \[0.14.0\] - 2026-12-19

- feat: property market data (sales, rents, mortgages, building activity) (#2546)

## \[0.13.10\] - 2026-12-18

- feat(nisra): add primary school-level enrolments, 2009/10 onward (#2542)

## \[0.13.9\] - 2026-12-17

- feat(justice): add Youth Engagement statistics (#2539)

## \[0.13.8\] - 2026-12-17

- feat(psni): add anti-social behaviour incidents (#2537)

## \[0.13.7\] - 2026-12-17

- feat(dfc): add Pension Credit take-up estimates (#2535)

## \[0.13.6\] - 2026-12-16

- feat(psni): add police use of force statistics (#2529)

## \[0.13.5\] - 2026-12-16

- fix(dfc): read the September 2026 ods release of child maintenance statistics (#2527)

## \[0.13.4\] - 2026-12-16

- feat(daera): add June agricultural and horticultural census (#2524)
- feat(pxstat): fall back to a curated synonym map when a search finds nothing (#2520)

## \[0.13.3\] - 2026-12-15

- feat(pxstat): fall back to a curated synonym map when a search finds nothing (#2520)

## \[0.13.2\] - 2026-12-15

- feat(pxstat): search_matrices details on by default; homelessness fails loudly without lgd_code (#2516)

## \[0.13.1\] - 2026-12-14

Manual release triggered

## \[0.13.0\] - 2026-12-08

- fix(nisra): correct the mislabelled rate_per_1000 column in homelessness (#2437)

Note: 0.13.0 was published on 2026-12-08 but the version on `main` was not advanced to it, so releases 0.12.31 to 0.12.34 (below) were numbered lower than 0.13.0 although they contain later changes. PyPI's latest version therefore resolved to 0.13.0 until the next release, which supersedes both.

## \[0.12.34\] - 2026-12-13

- feat: add lgd_code and year_start columns to frames that lacked them and document the conventions (#2504)
- feat: add is_total and level columns to frames that mix totals and categories (#2502)
- feat(pxstat): search by subject, add last-updated and stale hints, opt-in fuzzy (#2500)
- feat: consistent force_refresh and a disk cache for PxStat reads (#2498)
- build: default local development to Python 3.12 (#2495)
- refactor: share the workbook-by-title and count-parsing helpers (#2486)
- refactor: read legacy .xls workbooks with calamine instead of xlrd (#2483)
- feat(dfi): add attitudes towards electric vehicles (CHS) module (#2481)
- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.33\] - 2026-12-13

- feat: add is_total and level columns to frames that mix totals and categories (#2502)
- feat(pxstat): search by subject, add last-updated and stale hints, opt-in fuzzy (#2500)
- feat: consistent force_refresh and a disk cache for PxStat reads (#2498)
- build: default local development to Python 3.12 (#2495)
- refactor: share the workbook-by-title and count-parsing helpers (#2486)
- refactor: read legacy .xls workbooks with calamine instead of xlrd (#2483)
- feat(dfi): add attitudes towards electric vehicles (CHS) module (#2481)
- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.32\] - 2026-12-13

- feat(pxstat): search by subject, add last-updated and stale hints, opt-in fuzzy (#2500)
- feat: consistent force_refresh and a disk cache for PxStat reads (#2498)
- build: default local development to Python 3.12 (#2495)
- refactor: share the workbook-by-title and count-parsing helpers (#2486)
- refactor: read legacy .xls workbooks with calamine instead of xlrd (#2483)
- feat(dfi): add attitudes towards electric vehicles (CHS) module (#2481)
- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.31\] - 2026-12-13

- feat: consistent force_refresh and a disk cache for PxStat reads (#2498)
- build: default local development to Python 3.12 (#2495)
- refactor: share the workbook-by-title and count-parsing helpers (#2486)
- refactor: read legacy .xls workbooks with calamine instead of xlrd (#2483)
- feat(dfi): add attitudes towards electric vehicles (CHS) module (#2481)
- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.30\] - 2026-12-12

- refactor: read legacy .xls workbooks with calamine instead of xlrd (#2483)
- feat(dfi): add attitudes towards electric vehicles (CHS) module (#2481)
- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.29\] - 2026-12-11

- feat(traineeships-ni): add Traineeships (Level 2) starts, participants, leavers and performance (#2479)
- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.28\] - 2026-12-11

- feat(ypbas): add YPBAS 2025 gambling and substance use tables (#2477)
- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.27\] - 2026-12-11

- feat(school-enrolments): add school census enrolments from PxStat plus provisional headline (#2474)
- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.26\] - 2026-12-11

- feat(nisra): add suicide statistics tables reader (#2473)
- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.25\] - 2026-12-11

- feat(legal-aid): add legal aid annual statistics (applications granted, expenditure, utilisation) (#2464)
- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.24\] - 2026-12-10

- feat(nisra): add annual housing statistics dwelling stock by tenure (Table 1.2a) (#2462)
- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.23\] - 2026-12-10

- feat(life-expectancy): add NI life expectancy module (PxStat history, workbook 2023-25 and deprivation gap) (#2460)
- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.22\] - 2026-12-10

- feat(nisra): add gender-based violence PxStat cubes (#2458)
- feat(research-development): add NISRA R&D survey module (#2457)
- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.21\] - 2026-12-10

- feat(dfc): add conditionality, additional elements, housing support and LHA tables to Universal Credit (#2455)
- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.20\] - 2026-12-09

- feat(health_ni): read the 2025/26 smoking cessation bulletin workbook (Tables 3, 8, 22b/22c) (#2453)
- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.19\] - 2026-12-09

- feat(dfe): read ApprenticeshipsNI bulletin starts and participants tables (#2451)
- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.18\] - 2026-12-09

- feat(dfe): add further education activity bulletin tables (#2445)
- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.17\] - 2026-12-09

- fix(companies-house): do not crash on records with a blank postcode (#2447)
- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.16\] - 2026-12-09

- fix(nisra): serve households homelessness tables from the latest release that has them and add the individuals tables (#2446)
- fix: stop using deprecated pandas 3.1 APIs (#2443)
- fix: type-check cleanly under pandas 3.1 (#2441)
- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.15\] - 2026-12-08

- feat(justice): read more Safe Community Survey tables (#2439)

## \[0.12.14\] - 2026-12-08

- fix(dfi): return mais3 get_by_sex rows in source column order (#2436)

## \[0.12.13\] - 2026-12-08

- feat(dfc): add Move-to-UC and benefit cap tables to Universal Credit (#2434)

## \[0.12.12\] - 2026-12-08

- feat(health_ni): read the remaining smoking cessation matrices (#2432)
- feat(dfi): read the remaining MAIS 3+ workbook tables (#2423)

## \[0.12.11\] - 2026-12-07

- feat(dfi): read the remaining MAIS 3+ workbook tables (#2423)

## \[0.12.10\] - 2026-12-05

- feat(health_ni): add Direct Payment statistics (#2419)

## \[0.12.9\] - 2026-12-05

- feat(dfi): add MAIS 3+ seriously injured road casualty statistics (#2413)

## \[0.12.8\] - 2026-12-05

- feat(justice): add Safe Community Survey statistics (#2410)

## \[0.12.7\] - 2026-12-05

- feat(health_ni): add smoking cessation services statistics (#2407)

## \[0.12.6\] - 2026-12-04

- feat(dfe): add Further Education sector activity statistics (#2404)

## \[0.12.5\] - 2026-12-04

- feat(dfe): add ApprenticeshipsNI statistics (#2401)
- refactor: use the shared LGD lookup in four data sources (#2400)
- refactor: share financial-year label and label-cleaning helpers across data sources (#2399)

## \[0.12.4\] - 2026-12-04

- fix(companies_house): always fetch the bulk download page fresh (#2397)
- refactor(nisra): use shared month parsing in labour_market; document as_timestamp (#2395)
- fix(health_ni): find older HSC workforce bulletins when the series page lists only the latest (#2396)
- feat(dfc): add benefit duration-of-claim statistics (#2377)
- feat(nisra): add deprivation summaries by local government district (#2374)
- feat(dfc): add Personal Independence Payment statistics (#2376)

## \[0.12.3\] - 2026-12-04

- fix(health_ni): find older HSC workforce bulletins when the series page lists only the latest (#2396)
- feat(dfc): add benefit duration-of-claim statistics (#2377)
- feat(nisra): add deprivation summaries by local government district (#2374)
- feat(dfc): add Personal Independence Payment statistics (#2376)

## \[0.12.2\] - 2026-12-03

- fix(cli): derive nisra feed --check-coverage from the real module catalogue (#2359)

## \[0.12.1\] - 2026-12-03

- fix: satisfy ty 0.0.107 on NaT-typed timestamps and make the Translink alias test deterministic (#2382)
- feat(annual-business-inquiry): add NI Annual Business Inquiry (turnover, purchases, GVA by industry) (#2363)
- fix(companies_house): raise a clear error when the bulk download page has no data link (#2365)

## \[0.12.0\] - 2026-12-03

- feat(utils): add shared LGD lookup and boundary geometry (#2373)
- feat(nisra): add PxStat matrix discovery helpers (search_matrices, describe) (#2372)
- feat(economic-trade-statistics): add NI Economic Trade Statistics (NIETS) (#2364)

## \[0.11.21\] - 2026-11-22

- fix: raise instead of silently substituting hard-coded releases; add explicit allow_fallback opt-in (#2339)
- feat(justice): read PPS thematic bulletins (sexual offences, hate crime) (#2334)

## \[0.11.20\] - 2026-11-22

- feat(justice): read PPS thematic bulletins (sexual offences, hate crime) (#2334)

## \[0.11.19\] - 2026-11-22

- fix(health_ni): match PxStat dimension labels regardless of case in disease prevalence (#2335)
- fix: accept abbreviated month names in publication filename patterns (#2326)

## \[0.11.18\] - 2026-11-18

- fix: accept abbreviated month names in publication filename patterns (#2326)

## \[0.11.17\] - 2026-11-17

- fix(nisra): accept abbreviated month names in LFS quarterly filenames (#2322)
- feat(gambling): add NI gambling licensing and industry data (#2314)

## \[0.11.16\] - 2026-11-17

- feat(gambling): add NI gambling licensing and industry data (#2314)

## \[0.11.15\] - 2026-11-16

- fix(psni): correct road collision vehicle-type and casualty-class code maps (#2308)
- fix(population): make area options match the published file (#2315)
- feat(young-people-culture-sport): add YPBAS culture, arts, heritage and sport (#2303)
- feat(respect-index): add NI Respect Index (Everyday Discrimination Scale) (#2302)

## \[0.11.14\] - 2026-11-12

- feat(public-expenditure): add NI Executive public expenditure module (#2292)
- feat(racial-equality): add NI Racial Equality Indicators from PxStat (#2293)

## \[0.11.13\] - 2026-11-12

- feat(racial-equality): add NI Racial Equality Indicators from PxStat (#2293)

## \[0.11.12\] - 2026-11-12

- feat(health-visiting-reviews): add pre-school health visitor review statistics (#2290)

## \[0.11.11\] - 2026-11-11

- fix(translink): name the out-of-bounds vehicles in validation errors (#2261)

## \[0.11.10\] - 2026-10-28

## \[0.11.9\] - 2026-10-22

- feat(ashe): read the published 2026 tables; never substitute another year (#2253)

## \[0.11.8\] - 2026-10-17

- fix: nisra feed --days crash; make the insights agent routine-ready (#2234)

## \[0.11.7\] - 2026-10-08

- feat(justice): add Youth Justice Agency workload statistics (#2225)
- fix(translink): restore the "next N" contract when no vehicles are live

## \[0.11.6\] - 2026-10-03

- fix(translink): restore the "next N" contract when no vehicles are live

## \[0.11.5\] - 2026-09-30

- feat: NISRA datavis embedded-download extractor + 4 new data sources (#2200)

## \[0.11.4\] - 2026-09-29

Manual release triggered

## \[0.11.3\] - 2026-09-29

- fix(nisra): tolerate September 2026 publication changes (population, NICEI, LGD, tourism) (#2195)

## \[0.11.1\] - 2026-09-14

- feat(dfe): add higher_level_apprenticeships module (#2163)

## \[0.11.0\] - 2026-09-13

- feat(dfe): add higher_education_enrolments module (new provider) (#2161)

## \[0.10.2\] - 2026-09-13

- feat(nisra): add Highest Qualification and Participation module (#2159)
- feat(nisra): add Census 2021 Armed Forces Veterans module (#2156)

## \[0.10.1\] - 2026-09-13

- feat(nisra): add Census 2021 Armed Forces Veterans module (#2156)

## \[0.10.0\] - 2026-09-13

- feat: add PSNI Preliminary Breath Tests module (#2154)

## \[0.9.0\] - 2026-09-12

- feat: add DAERA Air Quality Statistics module (#2151)

## \[0.8.2\] - 2026-09-12

- fix: open version-bump PRs with BOLSTER_TOKEN, not GITHUB_TOKEN (#2148)

## \[0.8.1\] - 2026-09-09

- fix: grant contents:write so publish.yml can create GitHub Releases (#2143)

## \[0.8.0\] - 2026-09-09

Catch-up release: v0.7.7 was tagged and published on 2026-09-04, but its
version-bump PR never merged to `main` (it drifted into a conflict with
everything below and was closed unmerged, see #2140) — so `v0.7.7` on PyPI
is code-identical to 0.7.6, and everything since has been sitting on `main`
unreleased under any version. This catches `main` up under the correct
semver bump (minor, not patch, since real features shipped) rather than
reusing the already-published 0.7.7.

- feat: add PSNI Security Situation Statistics module (#2129)
- feat: add NI General Medical Services (GMS) statistics module (#2128)
- feat(ecb_interest_rates): add ECB Eurozone key interest rates (#2127)
- refactor: migrate remaining modules to bind_download_file() (#2126)
- fix: release-logic.yml's changelog writer still left a double blank line (#2124)
- fix: escape changelog version headers for mdformat compliance (#2123)
- fix: patch and minor releases automatic, major requires manual dispatch (#2138)

## \[0.7.6\] - 2026-09-04

- fix: pr-labeler.yml still labelled feat: PRs version:minor (#2119)

## \[0.7.5\] - 2026-09-03

- fix(elective_waiting_times): handle NISRA's Table 1/2 sheet rename (#2115)
- fix: don't let prose false-positives force a major release (#2113)
- fix: feat: commits bump patch, not minor, below 1.0.0 (#2111)
- feat: add bolster.utils.availability — merged ICS free/busy utility (#2107)

## \[0.7.4\] - 2026-09-03

- fix: stop testing find_stop against a phrase Translink's own search mishandles (#2109)
- fix(rebase): update up to 5 PRs per trigger, not just one (#2103)

## \[0.7.3\] - 2026-09-01

- fix(release-logic): push the branch and tag via BOLSTER_TOKEN (#2094)
- fix: point package Documentation metadata at ReadTheDocs (#2091)
- refactor(cache): extract shared download_file/stitch_publications helpers (#2095)

## \[0.7.2\] - 2026-08-31

- fix(release): pass secrets to release-logic.yml + fix docs_url (#2090)

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## \[Unreleased\]

## \[0.7.1\] - 2026-08-31

### Added

- `health_ni` — new top-level data source package for Department of Health NI statistics;
  six modules migrated from `nisra/` where DoH is the canonical publisher (#1963)
  - `health_ni.cancer_waiting_times` — cancer referral and treatment waiting times (PxStat)
  - `health_ni.child_protection` — child protection registrations and case conferences
  - `health_ni.diagnostic_waiting_times` — diagnostic waiting times by test type (PxStat)
  - `health_ni.disease_prevalence` — NI disease register statistics at NI, LGD, HSCT, and GP-practice level
  - `health_ni.elective_waiting_times` — inpatient/day-case and outpatient waiting times
  - `health_ni.emergency_care_waiting_times` — A&E 4-hour target performance by Trust
- `health_ni.disease_prevalence.get_latest_gp_prevalence()` — GP-practice-level disease
  prevalence restored from DoH Excel workbook Table 4/5 sheets; ~17 financial years,
  ~360 practices, 17 disease registers (#1963)
- `translink` — live departure boards and vehicle positions (#1917)
  - `get_departures_by_name()` / `get_departures()` — next-N departures from any Translink stop
  - `get_live_vehicles()` — live vehicle snapshot from Translink VMI feed
  - `get_departures_with_vehicles()` — departure boards enriched with VMI vehicle positions
  - Stop metadata from Open Data NI ATCO-CIF zips (12,700+ stops, ING→WGS84 conversion)
  - CLI: `bolster translink departures <stop>` and `bolster translink vehicles`
- `nisra.deprivation` — NI Multiple Deprivation Measure 2017 (NIMDM); SOA-level overall
  and domain deprivation ranks via PxStat (#1933)
- `nisra.business_register` — NI Business Register (IDBR); annual VAT/PAYE business counts
  by industry, legal status, and LGD via PxStat (#1934)
- `nisra.housing_stock` — NI Housing Stock Statistics (DoF/LPS); annual property counts
  by type and district (#1898)
- `nisra.diagnostic_waiting_times` — NI Diagnostic Waiting Times via PxStat DWT matrix (#1899)
- `niassembly` — NI Assembly AIMS data source; MLAs, oral/written questions, and votes (#1897)

### Changed

- `nisra.cancer_waiting_times`, `nisra.child_protection`, `nisra.diagnostic_waiting_times`,
  `nisra.disease_prevalence`, `nisra.elective_waiting_times`, `nisra.emergency_care_waiting_times`
  are now at `health_ni.*`; the old paths are removed (#1963)
- Dropped Python 3.10 support; minimum is now Python 3.11 (#1935)
- Eight NISRA modules migrated from Excel scraping to the PxStat API, eliminating CI
  rate-limit errors and improving reliability (#1895)

### Fixed

- `_parse_numeric_col` comma-stripping guard now uses `pd.api.types.is_string_dtype()`
  instead of `dtype == object`; was silently skipping PyArrow-backed strings under
  pandas 3.0, leaving comma-formatted numbers unparsed (#1962)
- `wikipedia` scraper now raises `ParseError` on pages with no HTML tables instead of
  swallowing `ImportError` from missing `html5lib` (#1960)
- `ni_water` CSV fetch now uses the shared retry session instead of bypassing it via
  `pd.read_csv(url)` (#1953)
- HTTP retry logic: added jitter backoff and caching for `application/json` and
  `rss+xml` responses to reduce CI flakiness (#1958)
- `metoffice` module: added explicit timeout to all `session.get()` calls (#1942)
- CI: PyTest concurrency scoped per-ref to prevent cross-branch job starvation (#1950)
- Web integration tests replaced with local server fixtures to avoid third-party
  rate-limiting in CI (#1961)

### Also in this release

Merging main into this long-open branch pulled in two months of work landed
after the curated summary above was written. Listed as-is rather than
recategorised/rewritten, to stay accurate without re-editorialising history:

- fix(release): auto-merge patch release PRs directly (#2087)
- Fix CSV output corruption from Rich Console word-wrapping (#2085)
- fix(release-logic): handle repos with no existing tags (#2082)
- Release bolster.help; the domain now serves the chat interface (#2080)
- fix(health_ni): find turnover in the bulletin that carries it (#2081)
- Fix doctest rot and enforce doctests in CI (#2060)
- refactor(web): shared link-scraping helpers + fix list-sources coverage (#2057)
- refactor(cli): introspect list-sources from the Click command tree (#2059)
- fix(health-ni): repair disease prevalence source resolution (#2040)
- feat(psni): add motoring offences statistics module (#2029)
- feat(neet): add NISRA Young People NEET statistics (#2030)
- feat(nisra): add working and workless households (LFS) data source (#2028)
- feat: Family Resources Survey Report NI (DfC) (#2026)
- feat(health_ni): add HSC workforce and active recruitment statistics (#2024)
- feat(justice): add court prosecutions, convictions and out of court disposals (#2017)
- feat(dfi): add YPBAS travel to/from school data source (#2015)
- feat: add PPS Statistical Bulletin data source (#2014)
- feat(nisra): add NI Housing Bulletin data source (#2027)
- feat(teacher-workforce): add NISRA teacher workforce statistics module (#2013)
- feat(justice): add DoJ first time entrants to the criminal justice system (#2012)
- feat(daera): add NI Greenhouse Gas Inventory data source (#2035)
- feat(psni): add NI Road Safety Partnership safety camera detections (#2034)
- fix(ci): stop .codecov.yaml shadowing the cli.py coverage ignore (#2025)
- Stabilise the test suite: skip WAF-blocked source, fix ruff violations in tests/ (#2016)
- feat: add Child Maintenance Service statistics (DfC) (#2011)
- fix(health-ni): resolve disease prevalence via article page, not site search (#2044)
- feat(school-leavers): NI School Leavers Survey via PxStat (#2007)
- feat: add PBNI caseload statistics (annual + quarterly) (#2008)
- feat(justice): NICTS quarterly court business figures (#2009)
- refactor: consolidate \_hash_url duplicates onto bolster.utils.cache.hash_url (#2003)
- refactor(nisra): extract shared two-hop URL discovery into \_base.py (#2002)
- feat(electricity-renewables): NI Electricity Consumption and Renewable Generation (#1992)
- feat(homelessness): NI Homelessness Bulletin module (DfC/NIHE) (#1991)
- fix(labour_market): add monthly LMR track + fix force_refresh propagation (#1999)
- fix(ni_water): dynamic CKAN API lookup for resource URLs (#2000)
- fix(ci): restore write permissions in release-logic.yml (#1982)
- fix(ci): use --group fuzz flag for atheris install (#1981)
- fix(ci): address Scorecards findings — permissions, fuzzing, continue-on-error (#1980)
- feat(security): OpenSSF Best Practices compliance + Scorecards (#1970)
- fix(dva): handle sheet name format change and datetime date values (#1975)
- feat(agents): clarify agent triggers/scope, add data-maintenance agent, auto-retry timed-out CI (#1964)
- Update concurrency group format in pytest.yml
- Update concurrency group name in pytest workflow
- ci+fix(web): restore PyTest concurrency throttle, widen page cache to text/\* and skip params (#1948)
- fix(release): refresh open release PR's changelog on every main push (#1947)
- revert(ci): remove global pytest-all concurrency group (#1946)
- feat(cache): report file-download cache hit/miss counts after tests (#1945)
- fix(rebase): skip PRs with a pending PyTest run already queued (#1943)
- revert(ci): back to single global pytest-all concurrency group (#1941)
- fix(ci): scope pytest concurrency to workflow level, not job level (#1940)
- fix: only auto-release patch versions; minor and major require manual dispatch (#1894)
- fix: rebase workflow skips PRs due to UNKNOWN mergeStateStatus (#1892)
- fix: use BOLSTER_TOKEN PAT for auto-merge to trigger downstream workflows (#1891)
- fix: resolve 4 CLI bugs (#1867, #1868, #1869, #1870) (#1889)
- feat: dispatch bolster-release event to mcp.bolster.online on release (#1872)
- feat(boe): add Bank of England base rate data source (#1860)
- feat(ons): add ONS CPI/CPIH/RPI inflation data source (#1859)
- feat(nisra): add drug-related and drug misuse deaths data source (#1855)
- feat(justice): add NICTS mortgages actions for possession module (#1852)

## \[0.7.0\] - 2026-05-28

### Added

- `nisra.disease_prevalence` — NI raw disease register statistics; Table 1 registered
  patients and Table 2 prevalence per 1,000 patients across 17 disease categories (#1836)
- `nisra.disease_prevalence.get_latest_gp_prevalence` — GP-practice-level prevalence
  from 17 Table 5 sheets with practice lookup from Table 4 (359 practices) (#1839)
- `nisra.public_confidence` — Public Confidence in Official Statistics (PCOS) survey;
  awareness and trust indicators back to 2009 (#1835)
- `nisra.claimant_count` — monthly UC+JSA claimant count statistics from DfC/ONS;
  NI headline back to April 1997, with LGD and SOA breakdowns (#1833)
- `nisra.child_protection` — child protection registrations and case conferences (#1828)
- `nisra.elective_waiting_times` — elective and outpatient waiting times; inpatient/day-case
  and outpatient queues from DoH NI (#1830)
- `psni.stop_and_search` — PSNI stop & search records from OpenDataNI; 199,661 records
  covering 2017/18–2024/25 with PACE reason flags, legislation, and demographic breakdowns (#1837)
- `psni.pace` — annual PSNI PACE statistics; monthly stop & search by reason and quarterly
  arrests by gender/category back to 2013/14 (#1838)
- `psni.police_ombudsman` — annual and quarterly Police Ombudsman complaint statistics;
  complaints by district, allegation type, and outcome back to 2000/01 (#1834)
- CLI commands for `baby-names`, `work-quality`, and `education-suspensions` (#1827)
- `bolster nisra quarterly-employment-survey` — QES employee jobs by sector (#1840)

### Fixed

- `nisra/__init__.py` now correctly exports `elective_waiting_times` (was omitted despite
  module existing since #1830) (#1840)
- `psni/__init__.py` now exports `PSNIDataStaleError` and `get_historical_crime_statistics` (#1840)
- `bolster nisra labour-market --dimension all` no longer hardcodes the current quarter (#1840)
- `bolster dva` no longer requires `--latest` flag (#1840)
- `psni.crime_statistics.get_latest_crime_statistics()` now raises `PSNIDataStaleError`
  with guidance; historical data available via `get_historical_crime_statistics()` (#1823)

## \[0.6.0\] - 2026-05-21

### Added

- `nisra.population_projections` now includes LGD sub-area projections (2022-based, 2022–2047) (#1822)
- `daera_waste` — NI LAC municipal waste statistics from DAERA; waste collected, landfilled,
  and recycled by Local Authority (#1825)

## \[0.5.0\] - 2026-05-20

### Added

- `nisra.stillbirths` — monthly stillbirth registrations (#1762)
- `nisra.population_projections` updated to 2024-based NI-level series (#1762)
- `nisra.index_of_production` — quarterly Index of Production (IOP) (#1763)
- `nisra.index_of_services` — quarterly Index of Services (IOS) (#1763)
- `nisra.quarterly_employment_survey` — employee jobs by sector, Q1 1998 to present (#1764)
- `nisra.planning_statistics` — NI planning applications by council (quarterly) (#1784)
- `nisra.ashe` extended with real earnings, occupation/industry change, and pay distribution
  dimensions — Figures 2, 3, 6, 7, 8, 11, 12 (#1789)
- `gender_pay_gap` — UK Gender Pay Gap Reporting service data source (#1741)
- Sphinx documentation deployed to bolster.help via GitHub Pages (#1740)
- Weekly NISRA feed drift detection via TF-IDF (#1732)

### Changed

- `nisra` economic indicator modules consolidated into dedicated files —
  `composite_index`, `index_of_production`, `index_of_services` refactored out of
  monolithic module (#1819)
- All NISRA CLI commands standardised to use `--dimension` flag (deprecated `--table`) (#1788)

### Fixed

- `nisra.population` scraper fixed after NISRA site restructure broke URL discovery (#1758)
- `nisra.composite_index` URL updated to new `/economic-output/` path (#1809)
- `nisra.population_projections` URL auto-discovery updated for 2024-based series (#1812)
- CI retry backoff capped to prevent 2-hour hangs when NISRA servers rate-limit CI runners (#1796)
- `ashe` linked-tables parsing refactored to content-fingerprint detection for resilience (#1748)

## \[0.4.0\] - 2024-11-26

### Added

- PSNI Road Traffic Collision statistics module
- Data source info helper for crime statistics
- NISRA feed command for RSS discovery

### Changed

- Moved occupancy to tourism subpackage

______________________________________________________________________

## Version Numbering

This project uses [Semantic Versioning](https://semver.org/):

- **MAJOR** version when you make incompatible API changes
- **MINOR** version when you add functionality in a backwards compatible manner
- **PATCH** version when you make backwards compatible bug fixes
