import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

from app.core.config import REPO_ROOT, settings
from app.db.session import make_engine

TEST_DATABASE = "tradepulse_test"


def recreate_database(url) -> None:
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {url.database} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {url.database}"))
    admin.dispose()


@pytest.fixture(scope="session")
def engine():
    """A freshly migrated test database. The development database is never touched."""
    url = make_url(settings.database_url).set(database=TEST_DATABASE)
    recreate_database(url)
    test_url = url.render_as_string(hide_password=False)
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.attributes["url"] = test_url
    command.upgrade(config, "head")
    test_engine = make_engine(test_url)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def connection(engine):
    """Everything a test writes is rolled back."""
    with engine.connect() as conn:
        transaction = conn.begin()
        yield conn
        transaction.rollback()
