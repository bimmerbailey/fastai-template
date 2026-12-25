import uuid
from typing import Annotated

import structlog.contextvars
from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import OAuth2PasswordBearer, SecurityScopes

from fastai.auth.token_service import TokenError, TokenService
from fastai.users.models import User
from fastai.users.schemas import AuthenticatedUser
from fastai.utils.dependencies import SessionDep

# NOTE: Not re-exported from ``fastai.auth`` — ``fastai.users`` imports that
# package, so doing so would create a circular import.

security_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/token",
    scopes={
        "admin": "Full administrative access.",
    },
    auto_error=False,
)


def get_token_service(request: Request) -> TokenService:
    """Retrieve token service from application state."""
    token_service: TokenService = request.app.state.token_service
    return token_service


async def get_current_user(
    session: SessionDep,
    token_service: TokenService = Depends(get_token_service),
    token: str | None = Depends(security_scheme),
) -> AuthenticatedUser:
    """Extract and validate the access token from the Authorization header,
    then return the corresponding user."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = token_service.decode_access_token(token=token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.detail,
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await User.get(session, uuid.UUID(payload.sub))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedUser.model_validate(user)


async def get_scoped_user(
    security_scopes: SecurityScopes,
    session: SessionDep,
    token_service: TokenService = Depends(get_token_service),
    token: str | None = Depends(security_scheme),
) -> AuthenticatedUser:
    """Extract and validate the access token, checking OAuth2 scopes.

    When used via ``Security(..., scopes=[...])``, the required scopes are
    checked against the scopes embedded in the JWT.
    """
    authenticate_value = "Bearer"
    if security_scopes.scopes:
        authenticate_value += f' scope="{security_scopes.scope_str}"'

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing access token.",
            headers={"WWW-Authenticate": authenticate_value},
        )

    try:
        payload = token_service.decode_access_token(token=token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.detail,
            headers={"WWW-Authenticate": authenticate_value},
        )

    user = await User.get(session, uuid.UUID(payload.sub))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
            headers={"WWW-Authenticate": authenticate_value},
        )

    # Scopes are fixed when the token is issued, so check the current admin flag
    # too: a demoted admin must lose access before their token expires.
    granted_scopes = set(payload.scopes)
    if not user.is_admin:
        granted_scopes.discard("admin")

    for scope in security_scopes.scopes:
        if scope not in granted_scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions.",
                headers={"WWW-Authenticate": authenticate_value},
            )

    structlog.contextvars.bind_contextvars(actor=user.id)
    return AuthenticatedUser.model_validate(user)


TokenServiceDep = Annotated[TokenService, Depends(get_token_service)]
CurrentUserDep = Annotated[AuthenticatedUser, Security(get_scoped_user)]
