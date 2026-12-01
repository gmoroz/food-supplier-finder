"""Ошибки этапов конвейера поставщиков."""


class CollectionError(Exception):
    """Базовая ошибка конвейера."""


class SourceRejectedError(CollectionError):
    """Ошибка при отклонении API-ключа источником."""


class SourceUnavailableError(CollectionError):
    """Ошибка при недоступности источника после повторов."""


class NoCandidatesError(CollectionError):
    """Ошибка, когда источники не нашли кандидатов."""


class SiteFailedError(CollectionError):
    """Ошибка загрузки или разбора сайта."""
