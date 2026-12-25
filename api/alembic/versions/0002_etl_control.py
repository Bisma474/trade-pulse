"""Pipeline control tables and their configuration rows."""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).parents[1] / "sql" / "0002_etl_control.sql"


def upgrade() -> None:
    op.execute(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    for table in ("run_log", "task_dependency", "task_config"):
        op.drop_table(table, schema="etl")
    op.execute("DROP SCHEMA etl")
