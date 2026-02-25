from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from .models import WorkItemEventType, WorkItemStatus


ORM_MODEL_CONFIG = ConfigDict(from_attributes=True, populate_by_name=True)


class QueueCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    key_field: str | None = Field(default=None, max_length=255)
    max_attempts: int = Field(default=0, ge=0)
    running: bool = False
    target_sessions: int = Field(default=0, ge=0)
    process_id: str | None = Field(default=None, max_length=36)
    resource_group_id: str | None = Field(default=None, max_length=36)
    session_exception_retry: bool = False


class QueueRead(BaseModel):
    model_config = ORM_MODEL_CONFIG

    ident: int
    id: str
    name: str
    description: str | None
    key_field: str | None
    running: bool
    max_attempts: int
    target_sessions: int
    process_id: str | None
    resource_group_id: str | None
    session_exception_retry: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WorkQueueAggregateRead(BaseModel):
    model_config = ORM_MODEL_CONFIG

    queue_ident: int
    completed: int
    pending: int
    exceptioned: int
    deferred: int
    average_work_time: int
    total: int
    total_work_time: int
    locked: int
    date_updated: datetime


class WorkQueueLogRead(BaseModel):
    model_config = ORM_MODEL_CONFIG

    log_id: int
    event_time: datetime
    queue_ident: int
    queue_op: int
    item_id: str | None
    key_value: str | None
    actor: str | None
    details: dict[str, Any] | None


class WorkItemCreate(BaseModel):
    payload: dict[str, Any] = Field(validation_alias=AliasChoices("payload", "data"))
    key_value: str | None = Field(
        default=None,
        max_length=255,
        validation_alias=AliasChoices("key_value", "business_key"),
    )
    priority: int = 0
    deferred_until: datetime | None = None
    session_id: str | None = Field(default=None, max_length=36)
    process_name: str | None = Field(default=None, max_length=255)
    sla: int | None = None
    sla_datetime: datetime | None = None
    is_suggested: bool | None = None


class WorkItemRead(BaseModel):
    model_config = ORM_MODEL_CONFIG

    ident: int
    id: str
    queue_ident: int
    queue_id: str
    key_value: str | None
    payload: dict[str, Any]
    status: WorkItemStatus
    priority: int
    attempt: int
    deferred_until: datetime | None
    locked_by: str | None
    lock_id: str | None
    lock_time: datetime | None
    lock_expires_at: datetime | None
    session_id: str | None
    process_name: str | None
    loaded_at: datetime
    completed_at: datetime | None
    exception_at: datetime | None
    exception_reason: str | None
    exception_detail: dict[str, Any] | None
    work_time: int
    prev_work_time: int
    attempt_work_time: int | None
    finished_at: datetime | None
    sla: int | None
    sla_datetime: datetime | None
    is_suggested: bool | None
    last_updated: datetime
    created_at: datetime
    updated_at: datetime


class LockNextItemRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=255)
    lock_timeout_seconds: int = Field(default=300, ge=1, le=86_400)
    session_id: str | None = Field(default=None, max_length=36)
    process_name: str | None = Field(default=None, max_length=255)


class ItemTokenRequest(BaseModel):
    lock_id: str = Field(min_length=1, max_length=64, validation_alias=AliasChoices("lock_id", "lock_token"))
    worker_id: str | None = Field(default=None, max_length=255)
    session_id: str | None = Field(default=None, max_length=36)


class CompleteItemRequest(ItemTokenRequest):
    result: dict[str, Any] | None = None
    work_time: int | None = Field(default=None, ge=0)


class ExceptionItemRequest(ItemTokenRequest):
    reason: str = Field(min_length=1)
    details: dict[str, Any] | None = None
    work_time: int | None = Field(default=None, ge=0)


class PendingItemRequest(ItemTokenRequest):
    clear_exception: bool = True


class DeferItemRequest(ItemTokenRequest):
    defer_until: datetime


class WorkItemEventRead(BaseModel):
    model_config = ORM_MODEL_CONFIG

    id: int
    item_ident: int
    event_type: WorkItemEventType
    actor: str | None
    details: dict[str, Any] | None
    created_at: datetime
