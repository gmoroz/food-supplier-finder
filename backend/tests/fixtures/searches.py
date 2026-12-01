"""Настройка клиента для тестов поиска."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import supplier_collector
from app.config import settings
from app.services.collection.protocols import SupplierCollector


def configure_search(client: AsyncClient, monkeypatch: pytest.MonkeyPatch, collector: SupplierCollector) -> None:
    """Настроить ключи и подменить сборщик в клиенте."""
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid"}))
    monkeypatch.setattr(settings, "max_searches_per_day", 50)
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    application = transport.app
    assert isinstance(application, FastAPI)
    application.dependency_overrides[supplier_collector] = lambda: collector
