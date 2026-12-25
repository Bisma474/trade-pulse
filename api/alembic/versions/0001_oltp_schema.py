"""OLTP schema (docs/schema-design.md section 5)."""
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).parents[1] / "sql" / "0001_oltp_schema.sql"
# Children first, so no CASCADE is needed.
TABLES = (
    "positions", "price_history", "trades", "orders", "portfolios", "stocks", "traders",
)
IDLE_SETTING = "idle_in_transaction_session_timeout"


def upgrade() -> None:
    op.execute(SQL_FILE.read_text(encoding="utf-8"))
    # Protects the Bronze watermark overlap (section 8.1).
    op.execute(f"ALTER ROLE CURRENT_USER SET {IDLE_SETTING} = '1min'")


def downgrade() -> None:
    op.execute(f"ALTER ROLE CURRENT_USER RESET {IDLE_SETTING}")
    for table in TABLES:
        op.drop_table(table)
    op.execute("DROP FUNCTION set_updated_at()")
    op.execute("DROP EXTENSION citext")
