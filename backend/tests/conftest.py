"""
SuperScout Backend — Test Configuration & Shared Fixtures

Provides SQLite in-memory database session, FastAPI TestClient, and sample entity fixtures.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.auth import User
from app.models.enums import UserRole

# SQLite In-Memory Database Engine for isolated testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create all database tables in memory before running tests."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session():
    """Provide a transactional in-memory database session for tests."""
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()


@pytest.fixture
def app(db_session):
    """Create FastAPI app with DB dependency overridden to use in-memory SQLite session."""
    fastapi_app = create_app()

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    return fastapi_app


@pytest.fixture
def anon_client(app):
    """Provide synchronous TestClient with NO authentication headers."""
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def client(app, db_session):
    """Provide authenticated Admin TestClient backed by a real signed JWT for legacy API suite."""
    test_admin = User(
        full_name="Pytest Admin",
        email="pytest.admin@superscout.local",
        password_hash=hash_password("PytestAdmin!2026"),
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
        token_version=1,
    )
    db_session.add(test_admin)
    db_session.flush()
    token = create_access_token(
        user_id=test_admin.id,
        role=UserRole.ADMIN.value,
        token_version=test_admin.token_version,
    )
    with TestClient(
        app,
        raise_server_exceptions=False,
        headers={"Authorization": f"Bearer {token}"},
    ) as test_client:
        yield test_client
