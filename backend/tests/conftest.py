import os
import tempfile
import uuid
from collections.abc import AsyncGenerator
from contextlib import contextmanager

# Settings are cached on first import, so configure the environment before importing the app.
_TMP = tempfile.mkdtemp(prefix="machgrc-tests-")
os.environ["FILESTORE_DIR"] = os.path.join(_TMP, "files")
os.environ["APP_ENV"] = "development"
os.environ["DEV_AUTH_BYPASS"] = "false"
os.environ["OPENAI_API_KEY"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-0123456789"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.database import Base  # noqa: E402
from app.core.dependencies import get_current_user, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402

TEST_DATABASE_URL = f"sqlite+aiosqlite:///{os.path.join(_TMP, 'test.db')}"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
@event.listens_for(test_engine.sync_engine, "connect")
def _fast_sqlite(dbapi_conn, _record):
    # Tests do not need durability; fsync makes every commit seconds slow on some Docker VMs.
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA synchronous=OFF")
    cur.execute("PRAGMA journal_mode=MEMORY")
    cur.close()


test_session = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with test_session() as session:
        yield session


def make_test_user() -> User:
    return User(
        id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        keycloak_id="test-keycloak-id",
        email="test@machgrc.local",
        full_name="Test User",
        role="super_admin",
        is_active=True,
    )


async def override_get_current_user():
    return make_test_user()


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[get_current_user] = override_get_current_user


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def db():
    async with test_session() as session:
        yield session


@pytest_asyncio.fixture
async def test_org(client):
    resp = await client.post("/api/v1/organizations", json={"name": "Test Org", "slug": "test-org-shared"})
    return resp.json()["id"]


def make_test_user_with_role(role: str, org_id: uuid.UUID | str | None = None) -> User:
    return User(
        id=uuid.uuid4(),
        org_id=uuid.UUID(str(org_id)) if org_id else uuid.uuid4(),
        keycloak_id=f"test-{role}-{uuid.uuid4().hex[:6]}",
        email=f"{role}@machgrc.local",
        full_name=f"Test {role.title()}",
        role=role,
        is_active=True,
    )


@contextmanager
def acting_as(role: str, org_id: uuid.UUID | str | None = None):
    """Temporarily authenticate requests as a user with the given role in the given org."""
    user = make_test_user_with_role(role, org_id)

    async def _override():
        return user

    previous = app.dependency_overrides[get_current_user]
    app.dependency_overrides[get_current_user] = _override
    try:
        yield user
    finally:
        app.dependency_overrides[get_current_user] = previous


@pytest_asyncio.fixture
async def seeded(db):
    """Seed the CMMC frameworks plus SOC 2 into the test database."""
    from seeds.cmmc_framework import seed_cmmc_frameworks
    from seeds.soc2_framework import seed_soc2_framework

    await seed_cmmc_frameworks(db)
    await seed_soc2_framework(db)

    from sqlalchemy import select
    from app.models.framework import Framework

    frameworks = (await db.execute(select(Framework))).scalars().all()
    return {f.name: str(f.id) for f in frameworks}


@pytest.fixture
def auth_headers() -> dict:
    """Authentication is replaced by a dependency override in tests, so no header is needed."""
    return {}

@pytest_asyncio.fixture
async def org_id(test_org):
    """Alias used by several legacy test modules."""
    return test_org