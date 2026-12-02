PAGE_TIMEOUT_SECONDS = 15.0
PAGE_MAX_RESPONSE_BYTES = 2_000_000
PAGE_RETRIES = 3
PAGE_RETRY_DELAY_SECONDS = 0.5
PAGE_LINK_TERMS = ("контакт", "доставк", "оплат", "оптов", "оптом", "компани", "сертификат")
# Почтовые ящики отделов, а не сотрудников: их показывают первыми, потому что заказ уходит туда
ROLE_EMAIL_NAMES = frozenset(
    {"info", "sales", "zakaz", "opt", "order", "orders", "office", "mail", "contact", "contacts", "shop"}
)
