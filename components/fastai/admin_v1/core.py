from fastapi import FastAPI, Security
from sqlalchemy.ext.asyncio import AsyncEngine

from fastai.admin_v1 import documents, health, users
from fastai.auth.dependencies import get_scoped_user
from fastai.auth.settings import AuthSettings
from fastai.auth.token_service import TokenService
from fastai.events.core import EventPublisher
from fastai.storage.core import StorageSettings


def init_admin_v1_app(
    engine: AsyncEngine,
    storage_settings: StorageSettings,
    event_publisher: EventPublisher,
    auth_settings: AuthSettings | None = None,
) -> FastAPI:
    """Create the admin v1 FastAPI sub-application.

    This is a standalone FastAPI app that can be mounted on the main
    application or deployed independently. It receives its own database
    engine so that ``request.app.state.db_engine`` resolves correctly
    within the sub-app's dependency chain.

    Every router except health requires an access token with the ``admin``
    scope. Health stays public so that probes can reach it.

    Args:
        engine: The async database engine.
        storage_settings: Settings for object storage.
        event_publisher: Publisher for document events.
        auth_settings: JWT authentication settings. Must use the same secret
            as the app issuing the tokens. Defaults will be loaded from
            environment variables if not provided.
    """
    auth = auth_settings or AuthSettings()  # pyright: ignore[reportCallIssue]

    app = FastAPI(
        title="Admin API v1",
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    app.state.db_engine = engine
    app.state.storage_settings = storage_settings
    app.state.event_publisher = event_publisher
    app.state.token_service = TokenService(auth)

    require_admin = [Security(get_scoped_user, scopes=["admin"])]
    app.include_router(documents.router, dependencies=require_admin)
    app.include_router(users.router, dependencies=require_admin)
    app.include_router(health.router)

    return app
