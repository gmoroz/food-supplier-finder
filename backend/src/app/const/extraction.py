LLM_TIMEOUT_SECONDS = 30.0
LLM_ATTEMPTS = 3
LLM_RETRY_DELAY_SECONDS = 0.5
TEXT_FRAGMENT_MAX_LENGTH = 150
TEXT_FRAGMENT_EDGE_LENGTH = 60
FACT_FIELDS = ("name", "offering", "city", "address", "work_region", "min_order", "price", "delivery", "documents")
# Вердикт «не нашли» фрагментом не подтвердить, поэтому он принимается без номеров.
UNCONFIRMABLE_VERDICTS = {"category_match": "no", "delivery_to_region": "unknown", "supplier_type": "unknown"}
