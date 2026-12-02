"""Проверка ключа доступа."""

import hashlib
import hmac

from app.config import settings
from app.enums import ErrorCode
from app.services.exceptions import ServiceError


def hash_access_key(access_key: str) -> str:
    """Вернуть SHA-256-хеш ключа доступа."""
    return hashlib.sha256(access_key.encode()).hexdigest()


def verify_access_key(access_key: str | None) -> str:
    """Проверить ключ access_key и вернуть его либо отклонить запрос."""
    supplied = hashlib.sha256((access_key or "").encode()).digest()
    valid = False
    for configured in settings.access_keys:
        valid |= hmac.compare_digest(supplied, hashlib.sha256(configured.encode()).digest())
    if not access_key or not valid:
        raise ServiceError(401, ErrorCode.UNAUTHORIZED, "Ключ доступа не подошёл")
    return access_key
