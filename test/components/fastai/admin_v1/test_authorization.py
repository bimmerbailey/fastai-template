import uuid

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from fastai.auth.token_service import TokenService
from fastai.users.schemas import UserUpdate

pytestmark = pytest.mark.integration

PUBLIC_PATHS = {"/livez", "/readyz"}


def _protected_endpoints(app: FastAPI) -> list[tuple[str, str]]:
    """Every (method, url) that must be admin-only, read from the OpenAPI schema.

    Discovering these dynamically means a newly added router fails these tests
    if it is registered without the admin check.
    """
    return [
        (method.upper(), path.replace("{", "").replace("}", ""))
        for path, operations in app.openapi()["paths"].items()
        if path not in PUBLIC_PATHS
        for method in operations
    ]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_every_endpoint_rejects_anonymous(
    app: FastAPI, anonymous_client: AsyncClient
) -> None:
    endpoints = _protected_endpoints(app)
    assert endpoints
    for method, url in endpoints:
        res = await anonymous_client.request(method, url)
        assert res.status_code == 401, f"{method} {url}"


@pytest.mark.asyncio
async def test_every_endpoint_rejects_non_admin(
    app: FastAPI,
    anonymous_client: AsyncClient,
    create_user,
    token_service: TokenService,
) -> None:
    user = await create_user(admin=False)
    headers = _bearer(token_service.create_access_token(user.id))
    for method, url in _protected_endpoints(app):
        res = await anonymous_client.request(method, url, headers=headers)
        assert res.status_code == 403, f"{method} {url}"


@pytest.mark.asyncio
async def test_rejects_invalid_token(anonymous_client: AsyncClient) -> None:
    res = await anonymous_client.get("/users", headers=_bearer("not-a-jwt"))
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_rejects_refresh_token(
    anonymous_client: AsyncClient, create_user, token_service: TokenService
) -> None:
    admin = await create_user(admin=True)
    headers = _bearer(token_service.create_refresh_token(admin.id))
    res = await anonymous_client.get("/users", headers=headers)
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_rejects_unknown_user(
    anonymous_client: AsyncClient, token_service: TokenService
) -> None:
    token = token_service.create_access_token(uuid.uuid4(), scopes=["admin"])
    res = await anonymous_client.get("/users", headers=_bearer(token))
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_demoted_admin_loses_access_before_token_expires(
    anonymous_client: AsyncClient,
    create_user,
    token_service: TokenService,
    test_db_session,
) -> None:
    admin = await create_user(admin=True)
    headers = _bearer(token_service.create_access_token(admin.id, scopes=["admin"]))
    assert (await anonymous_client.get("/users", headers=headers)).status_code == 200

    await admin.update(test_db_session, UserUpdate(is_admin=False))

    assert (await anonymous_client.get("/users", headers=headers)).status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("path", sorted(PUBLIC_PATHS))
async def test_health_endpoints_stay_public(
    anonymous_client: AsyncClient, path: str
) -> None:
    res = await anonymous_client.get(path)
    assert res.status_code == 200
