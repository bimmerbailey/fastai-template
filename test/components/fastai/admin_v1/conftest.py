import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from faststream.nats import NatsBroker, TestNatsBroker
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from fastai.admin_v1.core import init_admin_v1_app
from fastai.auth.settings import AuthSettings
from fastai.auth.token_service import TokenService
from fastai.database.core import PostgresSettings
from fastai.documents.models import Document
from fastai.documents.schemas import DocumentCreate
from fastai.events import NatsSettings
from fastai.events.core import EventPublisher
from fastai.storage.core import StorageSettings


@pytest_asyncio.fixture
async def event_publisher() -> AsyncGenerator[EventPublisher, None]:
    """Create an EventPublisher backed by an in-memory TestNatsBroker."""
    settings = NatsSettings()  # pyright: ignore[reportCallIssue]
    broker = NatsBroker()
    async with TestNatsBroker(broker) as test_broker:
        yield EventPublisher(settings, broker=test_broker)


@pytest.fixture
def auth_settings() -> AuthSettings:
    """JWT settings shared by the app and the tokens minted in tests."""
    return AuthSettings(
        secret_key=SecretStr("test-secret-key-at-least-32-characters-long")
    )


@pytest.fixture
def token_service(auth_settings: AuthSettings) -> TokenService:
    return TokenService(auth_settings)


@pytest_asyncio.fixture
async def app(
    test_db_settings: PostgresSettings,
    test_db_engine,
    storage_settings: StorageSettings,
    event_publisher: EventPublisher,
    auth_settings: AuthSettings,
) -> AsyncGenerator[FastAPI, None]:
    """Create FastAPI test application with storage configured."""
    application = init_admin_v1_app(
        test_db_engine,
        storage_settings=storage_settings,
        event_publisher=event_publisher,
        auth_settings=auth_settings,
    )
    yield application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Create synchronous test client."""
    return TestClient(app)


@pytest_asyncio.fixture
async def anonymous_client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """Create asynchronous test client without credentials."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


@pytest_asyncio.fixture
async def admin_client(
    app: FastAPI, create_user, token_service: TokenService
) -> AsyncGenerator[AsyncClient, None]:
    """Create asynchronous test client authenticated as an admin."""
    admin = await create_user(email="admin@example.com", admin=True)
    token = token_service.create_access_token(admin.id, scopes=["admin"])
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {token}"},
    ) as ac:
        yield ac


@pytest_asyncio.fixture
async def create_document_in_db(test_db_session):
    """Insert a document directly into the DB (no S3 interaction)."""

    async def _create(
        *,
        filename: str = "report.pdf",
        content_type: str = "application/pdf",
        file_size: int = 1024,
        storage_path: str | None = None,
        content_hash: str = "abc123def456",
    ) -> Document:
        storage_path = storage_path or f"documents/{uuid.uuid4()}/report.pdf"
        doc_in = DocumentCreate(
            filename=filename,
            content_type=content_type,
            file_size=file_size,
            storage_path=storage_path,
            content_hash=content_hash,
        )
        return await Document.create(test_db_session, doc_in)

    return _create
