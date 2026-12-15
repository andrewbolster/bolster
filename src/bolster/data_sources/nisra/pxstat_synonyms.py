"""Curated everyday-word to catalogue-term map for :func:`~bolster.data_sources.nisra.pxstat.search_matrices`.

The PxStat catalogue has no subject or keyword text, so a search for ``energy`` or
``dwelling`` finds nothing even though matrices about electricity or housing exist.
:data:`SYNONYMS` maps such a word to terms that really occur in matrix labels, codes or
dimension names. It is only consulted when a direct search returns nothing.

Every term must match at least one matrix in the live catalogue (checked by the
``network`` test in ``tests/test_nisra_pxstat_synonyms.py``). Terms are matched case-insensitively as
whole words with an optional plural ``s``/``es`` (``house`` finds ``house``/``houses``, not ``household``), so list
other spellings (``farm``, ``farming``) separately.
"""

SYNONYMS: dict[str, tuple[str, ...]] = {
    "energy": ("electricity", "renewable", "gas", "fuel", "heating", "emissions"),
    "power": ("electricity", "renewable", "fuel"),
    "dwelling": ("house", "housing", "tenure", "rent", "mortgage", "property"),
    "dwellings": ("house", "housing", "tenure", "rent", "mortgage", "property"),
    "homes": ("house", "housing", "tenure", "rent", "mortgage", "property"),
    "benefits": ("benefit", "claimant", "pensioner", "deprivation"),
    "welfare": ("benefit", "claimant", "pensioner", "deprivation"),
    "wage": ("earnings", "income", "employment", "labour"),
    "wages": ("earnings", "income", "employment", "labour"),
    "salary": ("earnings", "income", "employment", "labour"),
    "worker": ("employment", "labour", "earnings"),
    "workers": ("employment", "labour", "earnings"),
    "unemployed": ("unemployment", "employment", "labour", "claimant"),
    "holiday": ("tourism", "accommodation"),
    "holidays": ("tourism", "accommodation"),
    "visitor": ("tourism", "accommodation"),
    "visitors": ("tourism", "accommodation"),
    "tourist": ("tourism", "accommodation"),
    "tourists": ("tourism", "accommodation"),
    "hotel": ("accommodation", "tourism"),
    "hotels": ("accommodation", "tourism"),
    "economy": ("income", "employment", "business", "price", "trade", "export"),
    "inflation": ("price", "prices"),
    "company": ("business", "businesses", "enterprise"),
    "companies": ("business", "businesses", "enterprise"),
    "climate": ("emissions", "environment", "pollution", "air"),
    "sewage": ("water", "waste", "environment"),
    "rubbish": ("waste", "environment"),
    "landfill": ("waste", "environment"),
    "recycling": ("waste", "environment"),
    "rivers": ("river", "water"),
    "cars": ("vehicle", "vehicles", "road", "traffic", "licence"),
    "elderly": ("pensioner",),
    "ageing": ("pensioner",),
    "aging": ("pensioner",),
    "kids": ("children", "youth", "school"),
    "exam": ("education", "school", "pupils"),
    "exams": ("education", "school", "pupils"),
    "livestock": ("farm", "farming", "agriculture"),
    "crop": ("farm", "farming", "agriculture"),
    "crops": ("farm", "farming", "agriculture"),
    "died": ("death", "deaths", "mortality"),
    "demographic": ("population", "births", "deaths", "migration", "ethnic"),
    "demographics": ("population", "births", "deaths", "migration", "ethnic"),
    "wealth": ("income", "deprivation", "poverty", "property"),
    "courts": ("court", "justice", "sentence", "prison"),
    "jail": ("prison", "justice", "offence"),
    "sick": ("illness", "disability", "patient", "hospital"),
    "sickness": ("illness", "disability", "patient", "hospital"),
    "museum": ("culture", "arts", "sport"),
    "museums": ("culture", "arts", "sport"),
    "immigration": ("migration",),
}
