"""Data sources - mostly Northern Ireland focused stuff.

Various scrapers and API wrappers for NI government data:
- ni_water: Water quality by postcode/zone
- metoffice: UK precipitation maps
- wikipedia: NI Executive history parsing
- ni_house_price_index: Housing market data
- cineworld: Movie listings
- companies_house: UK company data
- eoni: Electoral data
- dva: Driver & Vehicle Agency monthly test statistics
- gender_pay_gap: UK Gender Pay Gap reporting data (all employers 250+, 2017–present)
- ons_cpi: ONS UK inflation indices (CPI, CPIH, RPI) — annual rates and price indices
- health_ni: Department of Health NI statistics (waiting times, disease prevalence, child protection)
- nisra: NISRA statistics (deaths, births, labour market, population, etc.)
- justice: NI Department of Justice / NICTS statistics (mortgage possession actions)
- ons_cpi: ONS UK inflation indices (CPI, CPIH, RPI)
- ons_private_rents: ONS Price Index of Private Rents (UK, countries, regions, NI Broad Rental Market Areas)
- uk_house_price_index: ONS UK House Price Index by country and region, with NI districts
- boe_base_rate: Bank of England official Bank Rate (base rate)
- boe_mortgage_market: Bank of England quoted mortgage rates and mortgage approvals (UK)
- ecb_mortgage_rates: ECB new-business house-purchase lending rates and volumes (Ireland, euro area)
- cso_property_market: CSO Ireland house prices (RPPI), RTB average rents and new dwelling completions (PxStat, EUR)
- eurostat_housing: Eurostat house price index, HICP rents and housing cost overburden (EU, euro area, member states)
- invest_ni: Invest NI offers of financial assistance by district and financial year (OpenDataNI)
- hmrc_property_transactions: HMRC monthly residential and non-residential property transactions (UK and nations)
- niassembly: NI Assembly AIMS — MLAs, Questions, and Votes (OGL v3.0)
- translink: Live and scheduled bus/rail departures + vehicle positions (Translink NI)
- electricity_renewables: NI electricity consumption and renewable generation statistics (DfE/NISRA, quarterly)
- daera_agricultural_census: June Agricultural and Horticultural Census (NISRA PxStat FC* + DAERA workbook, annual)
- daera_greenhouse_gas: NI Greenhouse Gas Inventory 1990–present (DAERA, annual)
- ecb_interest_rates: ECB Eurozone key interest rates (MRR, DFR, MLFR), 1999–present

Most have corresponding CLI commands.
"""
