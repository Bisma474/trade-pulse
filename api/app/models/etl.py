"""Pipeline control tables (docs/pipeline-control-design.md section 3)."""
from datetime import timedelta
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, INTERVAL
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import BigPk, Moment, Timestamp

TASK_KEY = "etl.task_config.task_name"


class TaskConfig(Base):
    __tablename__ = "task_config"
    __table_args__ = {"schema": "etl"}

    task_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    layer: Mapped[str] = mapped_column(String(8))
    handler: Mapped[str] = mapped_column(String(80))
    source_table: Mapped[str | None] = mapped_column(String(80))
    target_path: Mapped[str] = mapped_column(String(200))
    load_type: Mapped[str] = mapped_column(String(12))
    watermark_column: Mapped[str | None] = mapped_column(String(63))
    overlap: Mapped[timedelta] = mapped_column(INTERVAL, server_default=text("'0'"))
    key_columns: Mapped[list[str]] = mapped_column(ARRAY(Text))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))


class TaskDependency(Base):
    __tablename__ = "task_dependency"
    __table_args__ = {"schema": "etl"}

    task_name: Mapped[str] = mapped_column(
        String(80),
        ForeignKey(TASK_KEY, name="task_dependency_task_name_fkey"),
        primary_key=True,
    )
    depends_on: Mapped[str] = mapped_column(
        String(80),
        ForeignKey(TASK_KEY, name="task_dependency_depends_on_fkey"),
        primary_key=True,
    )


class RunLog(Base):
    __tablename__ = "run_log"
    __table_args__ = (
        Index(
            "idx_run_log_last_success", "task_name", text("run_id DESC"),
            postgresql_where=text("status = 'SUCCESS'"),
        ),
        {"schema": "etl"},
    )

    run_id: Mapped[BigPk]
    batch_id: Mapped[UUID]
    task_name: Mapped[str] = mapped_column(
        String(80), ForeignKey(TASK_KEY, name="run_log_task_name_fkey")
    )
    status: Mapped[str] = mapped_column(String(8), server_default="RUNNING")
    started_at: Mapped[Timestamp]
    finished_at: Mapped[Moment | None]
    watermark_from: Mapped[Moment | None]
    watermark_to: Mapped[Moment | None]
    rows_read: Mapped[int | None] = mapped_column(BigInteger)
    rows_written: Mapped[int | None] = mapped_column(BigInteger)
    rows_rejected: Mapped[int | None] = mapped_column(BigInteger)
    error_message: Mapped[str | None] = mapped_column(Text)
