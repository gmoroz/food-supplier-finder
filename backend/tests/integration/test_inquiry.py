"""HTTP-контракт черновика письма."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models.searches import Search, SearchCard
from app.database.session import get_session
from app.enums import SearchStatus
from app.main import create_app
from app.schemas.inquiry import InquiryRead
from app.services.llm import LlmRequestError
from tests.fixtures.suppliers import supplier_card


async def test_inquiry_route_success_and_errors(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    now = datetime.now(UTC)
    search = Search(
        id=uuid4(),
        status=SearchStatus.DONE,
        created_at=now,
        updated_at=now,
        finished_at=now,
        **dict.fromkeys(("category", "region", "normalized_category", "normalized_region"), "тест"),
    )
    db_session.add(search)
    await db_session.flush()
    db_session.add(
        SearchCard(
            search_id=search.id,
            domain="one.example",
            card=supplier_card("one.example", 20).model_dump(mode="json"),
            created_at=now,
        )
    )
    await db_session.flush()
    application = create_app()
    application.dependency_overrides[get_session] = lambda: db_session
    llm = AsyncMock()
    llm.request.return_value = InquiryRead(subject="Запрос КП", body="Здравствуйте")
    application.state.inquiry_llm = llm
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        headers = {"X-Access-Key": "first"}
        response = await client.post("/api/v1/suppliers/one.example/inquiry", headers=headers, json={})
        assert response.status_code == 200
        assert response.json() == {"subject": "Запрос КП", "body": "Здравствуйте"}
        assert (
            await client.post("/api/v1/suppliers/missing.example/inquiry", headers=headers, json={})
        ).status_code == 404
        assert (
            await client.post("/api/v1/suppliers/one.example/inquiry", headers=headers, json={"category": "а"})
        ).status_code == 422
        assert (await client.post("/api/v1/suppliers/one.example/inquiry", json={})).status_code == 401
        llm.request.side_effect = LlmRequestError("ошибка")
        response = await client.post("/api/v1/suppliers/one.example/inquiry", headers=headers, json={})
        assert response.status_code == 503
        assert response.json()["error_code"] == "llm_unavailable"
