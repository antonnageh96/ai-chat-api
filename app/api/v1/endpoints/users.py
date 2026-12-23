"""Authenticated user profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DBSession
from app.schemas.common import ErrorResponse
from app.schemas.user import UserResponse, UserUpdateRequest
from app.services.user import UserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Missing or invalid access token.",
        },
    },
    summary="Get current user profile",
    description="Returns the authenticated user's public profile.",
)
async def get_current_user_profile(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Missing or invalid access token.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error.",
        },
    },
    summary="Update current user profile",
    description="Updates allowed non-privileged fields (currently display_name).",
)
async def update_current_user_profile(
    payload: UserUpdateRequest,
    current_user: CurrentUser,
    session: DBSession,
) -> UserResponse:
    updated = await UserService(session).update_profile(current_user, payload)
    return UserResponse.model_validate(updated)
