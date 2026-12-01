SCORE_WEIGHTS: dict[str, int] = {
    "relevance": 30,
    "region": 25,
    "contacts": 15,
    "terms": 15,
    "legal": 10,
    "documents": 5,
}

RELEVANCE_SHARES = {"yes": 2, "partial": 1, "no": 0}
RELEVANCE_DENOMINATOR = 2
REGION_SHARES = {"in_region": 10, "delivers": 7, "unknown": 3, "other_region": 0}
REGION_DENOMINATOR = 10
CONTACTS_DENOMINATOR = 2
TERMS_DENOMINATOR = 3
