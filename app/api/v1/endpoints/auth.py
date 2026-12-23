"""Authentication endpoints (register, login, current user)."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import AppSettings, CurrentUser, DBSession
from app.schemas.auth import LoginRequest, RegisterRequest, RegisterResponse, TokenResponse
from app.schemas.common import ErrorResponse
from app.schemas.user import UserResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Email already exists."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error.",
        },
    },
    summary="Register a new user",
    description="Creates a user account with a normalized email and Argon2-hashed password.",
)
async def register(
    payload: RegisterRequest,
    session: DBSession,
    settings: AppSettings,
) -> RegisterResponse:
    user = await AuthService(session, settings).register(payload)
    return RegisterResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Invalid email or password.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error.",
        },
    },
    summary="Authenticate and obtain a JWT access token",
    description="Returns a signed bearer access token for valid credentials.",
)
async def login(
    payload: LoginRequest,
    session: DBSession,
    settings: AppSettings,
) -> TokenResponse:
    return await AuthService(session, settings).login(payload)


@router.get(
    "/me",
    response_model=UserResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Missing or invalid access token.",
        },
    },
    summary="Get the authenticated user",
    description="Returns the public profile of the currently authenticated user.",
)
async def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)
