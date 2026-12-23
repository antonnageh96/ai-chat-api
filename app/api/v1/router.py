"""Aggregate router for API version 1."""

from fastapi import APIRouter

from app.api.v1.endpoints import auth, conversations, health, messages, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(conversations.router)
api_router.include_router(messages.router)
