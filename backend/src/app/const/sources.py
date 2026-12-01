BROWSER_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
PRODUCTCENTER_URL = "https://productcenter.ru"
YANDEX_SEARCH_URL = "https://searchapi.api.cloud.yandex.net/v2/web/search"
SOURCE_TIMEOUT_SECONDS = 15.0
SOURCE_MAX_RESPONSE_BYTES = 2_000_000
SOURCE_RETRIES = 3
SOURCE_RETRY_DELAY_SECONDS = 0.5

EXCLUDED_DOMAINS = frozenset(
    {
        "2gis.ru",
        "avito.ru",
        "facebook.com",
        "instagram.com",
        "market.yandex.ru",
        "ok.ru",
        "ozon.ru",
        "productcenter.ru",
        "pulscen.ru",
        "t.me",
        "vk.com",
        "wildberries.ru",
        "yandex.ru",
        "youtube.com",
    }
)
