"""Проверки доступа и весов скоринга."""

import pytest
from httpx import AsyncClient

from app.api.dependencies import access_key
from app.api.routes import router
from app.config import settings
from app.const.scoring import SCORE_WEIGHTS


def test_router_authentication_applies_to_new_routes() -> None:
    assert any(dependency.dependency is access_key for dependency in router.dependencies)


async def test_access_valid_key_returns_no_content(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid-key"}))

    response = await client.get("/api/v1/access", headers={"X-Access-Key": "valid-key"})

    assert response.status_code == 204
    assert response.content == b""


async def test_scoring_valid_key_returns_weights(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid-key"}))

    response = await client.get("/api/v1/scoring", headers={"X-Access-Key": "valid-key"})

    assert response.status_code == 200
    assert response.json() == {"weights": SCORE_WEIGHTS}
