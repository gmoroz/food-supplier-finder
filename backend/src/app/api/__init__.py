"""HTTP API."""

from fastapi import APIRouter

from app.api.items.routes import router as items_router

api_router = APIRouter()
api_router.include_router(items_router)
