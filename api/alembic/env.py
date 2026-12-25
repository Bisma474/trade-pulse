import logging

from alembic import context

from app import models  # noqa: F401  (registers the tables)
from app.db.base import Base
from app.db.session import make_engine

logging.basicConfig(format="%(message)s")
logging.getLogger("alembic").setLevel(logging.INFO)


def include_name(name, type_, parent_names) -> bool:
    """Compare only the default (public) schema and etl."""
    return type_ != "schema" or name in (None, "etl")


def run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def main() -> None:
    # Tests pass their own database URL through config.attributes.
    engine = make_engine(context.config.attributes.get("url"))
    with engine.connect() as connection:
        run_migrations(connection)
    engine.dispose()


main()
