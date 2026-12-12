"""Shared fixtures: an isolated test database, migrated once, with per-test rollback."""

import os
import uuid
from collections.abc import AsyncIterator

# Settings must point at the test database before any app module is imported.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://crm:crm@localhost:5432/crm_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-0123456789"
os.environ["REFRESH_COOKIE_SECURE"] = "false"
# Redis is shared between tests and not rolled back; rate limit tests switch this on.
os.environ["AUTH_RATE_LIMIT_ENABLED"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.core.db import get_session  # noqa: E402
from app.core.permissions import Role  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.deals.service import add_default_pipeline  # noqa: E402
from app.modules.organizations.models import Organization  # noqa: E402
from app.modules.users.models import User  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))
PASSWORD = "correct-horse-battery"


async def recreate_database(url: str) -> None:
    db_name = make_url(url).database
    admin = create_async_engine(
        make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}" WITH (FORCE)'))
        await conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    await admin.dispose()


def alembic_config(url: str) -> Config:
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "migrations"))
    cfg.attributes["database_url"] = url
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
async def migrated_engine() -> AsyncIterator[object]:
    await recreate_database(TEST_DATABASE_URL)
    import asyncio

    # Alembic's env.py runs its own event loop, so run it in a worker thread.
    await asyncio.to_thread(command.upgrade, alembic_config(TEST_DATABASE_URL), "head")
    engine = create_async_engine(TEST_DATABASE_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(migrated_engine) -> AsyncIterator[AsyncSession]:  # type: ignore[no-untyped-def]
    """Each test runs inside a transaction that is rolled back afterwards.

    Service-level commits become savepoint releases, so tests stay fully isolated.
    """
    async with migrated_engine.connect() as conn:
        outer = await conn.begin()
        db = AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield db
        finally:
            await db.close()
            await outer.rollback()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


class UserFactory:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def org(self, name: str = "Acme") -> Organization:
        org = Organization(name=name)
        self.session.add(org)
        await self.session.flush()
        add_default_pipeline(self.session, org.id)
        await self.session.flush()
        return org

    async def user(
        self,
        org: Organization,
        role: Role = Role.SALES_REP,
        *,
        team_id: uuid.UUID | None = None,
        is_active: bool = True,
        email: str | None = None,
    ) -> User:
        user = User(
            organization_id=org.id,
            email=email or f"{uuid.uuid4().hex[:10]}@example.com",
            full_name=f"{role.value.title()} User",
            password_hash=hash_password(PASSWORD),
            role=role,
            team_id=team_id,
            is_active=is_active,
        )
        self.session.add(user)
        await self.session.flush()
        return user


class Org:
    """An organization with an admin, a manager whose team has two reps, and a teamless rep."""

    def __init__(
        self,
        org: Organization,
        admin: User,
        manager: User,
        rep_a: User,
        rep_b: User,
        outsider: User,
    ) -> None:
        self.org, self.admin, self.manager = org, admin, manager
        self.rep_a, self.rep_b, self.outsider = rep_a, rep_b, outsider


async def make_org(factory: "UserFactory", session: AsyncSession, name: str = "Acme") -> Org:
    from app.modules.teams.models import Team

    org = await factory.org(name)
    admin = await factory.user(org, Role.ADMIN)
    manager = await factory.user(org, Role.MANAGER)
    team = Team(organization_id=org.id, name="East", manager_id=manager.id)
    session.add(team)
    await session.flush()
    manager.team_id = team.id
    rep_a = await factory.user(org, team_id=team.id)
    rep_b = await factory.user(org, team_id=team.id)
    outsider = await factory.user(org)
    await session.flush()
    return Org(org, admin, manager, rep_a, rep_b, outsider)


@pytest.fixture
async def acme(factory: "UserFactory", session: AsyncSession) -> Org:
    return await make_org(factory, session)


@pytest.fixture
def factory(session: AsyncSession) -> UserFactory:
    return UserFactory(session)


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id, organization_id=user.organization_id, role=user.role.value
    )
    return {"Authorization": f"Bearer {token}"}
