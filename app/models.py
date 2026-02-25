from __future__ import annotations

from datetime import datetime
from enum import Enum, IntEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Enum as SAEnum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .utils import utcnow


def _uuid_str() -> str:
    return str(uuid4())


class WorkItemStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    EXCEPTION = "EXCEPTION"


class WorkItemEventType(str, Enum):
    ADDED = "ADDED"
    LOCKED = "LOCKED"
    COMPLETED = "COMPLETED"
    EXCEPTION = "EXCEPTION"
    PENDING = "PENDING"
    DEFERRED = "DEFERRED"


class QueueOperationCode(IntEnum):
    ADDED = 1
    LOCKED = 2
    COMPLETED = 3
    EXCEPTION = 4
    PENDING = 5
    DEFERRED = 6


class WorkQueue(Base):
    __tablename__ = "work_queues"

    ident: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), default=_uuid_str, nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_field: Mapped[str | None] = mapped_column(String(255), nullable=True)
    running: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    target_sessions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active_lock_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    active_lock_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    active_lock_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    process_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resource_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    snapshot_configuration_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    session_exception_retry: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    encrypt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    items: Mapped[list["WorkItem"]] = relationship(back_populates="queue", cascade="all, delete-orphan")
    aggregate: Mapped["WorkQueueItemAggregate | None"] = relationship(
        back_populates="queue",
        cascade="all, delete-orphan",
        uselist=False,
    )
    logs: Mapped[list["WorkQueueLog"]] = relationship(back_populates="queue", cascade="all, delete-orphan")


class WorkItem(Base):
    __tablename__ = "work_items"
    __table_args__ = (
        Index("ix_work_items_queue_status", "queue_ident", "status"),
        Index("ix_work_items_queue_available", "queue_ident", "status", "deferred_until", "lock_expires_at"),
        Index("ix_work_items_key_value", "key_value"),
        Index("ix_work_items_uuid", "id"),
    )

    ident: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(36), default=_uuid_str, nullable=False, unique=True)
    queue_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    queue_ident: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("work_queues.ident", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    key_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[WorkItemStatus] = mapped_column(
        SAEnum(WorkItemStatus, name="work_item_status"),
        default=WorkItemStatus.PENDING,
        nullable=False,
    )
    attempt: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    exception_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    exception_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    deferred_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    work_time: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prev_work_time: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempt_work_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    process_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lock_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    lock_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    lock_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sla: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sla_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    is_suggested: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    exception_detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    encrypt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, onupdate=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    queue: Mapped["WorkQueue"] = relationship(back_populates="items")
    events: Mapped[list["WorkItemEvent"]] = relationship(back_populates="item", cascade="all, delete-orphan")
    case_lock: Mapped["CaseLock | None"] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        uselist=False,
    )


class CaseLock(Base):
    __tablename__ = "case_locks"

    id: Mapped[int] = mapped_column(BigInteger, ForeignKey("work_items.ident", ondelete="CASCADE"), primary_key=True)
    lock_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lock_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    item: Mapped["WorkItem"] = relationship(back_populates="case_lock")


class WorkQueueItemAggregate(Base):
    __tablename__ = "work_queue_item_aggregates"

    queue_ident: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("work_queues.ident", ondelete="CASCADE"),
        primary_key=True,
    )
    completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pending: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exceptioned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deferred: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_work_time: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_work_time: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    date_updated: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, onupdate=utcnow, nullable=False)

    queue: Mapped["WorkQueue"] = relationship(back_populates="aggregate")


class WorkQueueLog(Base):
    __tablename__ = "work_queue_logs"
    __table_args__ = (
        Index("ix_work_queue_logs_queue_time", "queue_ident", "event_time"),
    )

    log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, nullable=False)
    queue_ident: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("work_queues.ident", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    queue_op: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    key_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    queue: Mapped["WorkQueue"] = relationship(back_populates="logs")


class WorkItemEvent(Base):
    __tablename__ = "work_item_events"
    __table_args__ = (
        Index("ix_work_item_events_item_created", "item_ident", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_ident: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("work_items.ident", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[WorkItemEventType] = mapped_column(
        SAEnum(WorkItemEventType, name="work_item_event_type"),
        nullable=False,
    )
    actor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=utcnow, nullable=False)

    item: Mapped["WorkItem"] = relationship(back_populates="events")
