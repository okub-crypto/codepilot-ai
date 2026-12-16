"""Aggregates every v1 route module."""

from fastapi import APIRouter

from app.api.v1 import auth, chat, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(chat.router)
