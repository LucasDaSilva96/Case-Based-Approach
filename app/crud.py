from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models, schemas
from .config import settings
from .utils import to_utc_naive, utcnow


def _record_event(
    session: Session,
    *,
    item_ident: int,
    event_type: models.WorkItemEventType,
    actor: str | None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        models.WorkItemEvent(
            item_ident=item_ident,
            event_type=event_type,
            actor=actor,
            details=details,
        )
    )


def _record_queue_log(
    session: Session,
    *,
    queue_ident: int,
    queue_op: models.QueueOperationCode,
    item: models.WorkItem | None = None,
    actor: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        models.WorkQueueLog(
            queue_ident=queue_ident,
            queue_op=int(queue_op),
            item_id=item.id if item is not None else None,
            key_value=item.key_value if item is not None else None,
            actor=actor,
            details=details,
        )
    )


def _get_queue_or_404(session: Session, queue_id: int) -> models.WorkQueue:
    queue = session.get(models.WorkQueue, queue_id)
    if queue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Queue not found")
    return queue


def _get_item_or_404(session: Session, item_id: int) -> models.WorkItem:
    item = session.get(models.WorkItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work item not found")
    return item


def _assert_valid_lock(item: models.WorkItem, lock_id: str) -> None:
    now = utcnow()
    if not item.lock_id or item.lock_id != lock_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invalid lock id")
    if item.lock_expires_at and item.lock_expires_at <= now:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lock expired")
    if item.case_lock and item.case_lock.lock_id and item.case_lock.lock_id != lock_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Case lock mismatch")


def _upsert_case_lock(
    session: Session,
    *,
    item: models.WorkItem,
    session_id: str | None,
    worker_id: str | None,
) -> None:
    case_lock = item.case_lock
    if case_lock is None:
        case_lock = models.CaseLock(id=item.ident)
        session.add(case_lock)
        item.case_lock = case_lock
    case_lock.lock_time = item.lock_time
    case_lock.session_id = session_id
    case_lock.lock_id = item.lock_id
    case_lock.worker_id = worker_id


def _delete_case_lock(session: Session, item: models.WorkItem) -> None:
    if item.case_lock is not None:
        session.delete(item.case_lock)


def _clear_lock(item: models.WorkItem) -> None:
    item.lock_time = None
    item.lock_id = None
    item.lock_expires_at = None
    item.locked_by = None


def _sync_queue_aggregate(session: Session, queue_ident: int) -> models.WorkQueueItemAggregate:
    # SessionLocal disables autoflush, so persist pending item/lock changes before recomputing counters.
    session.flush()
    aggregate = session.get(models.WorkQueueItemAggregate, queue_ident)
    if aggregate is None:
        aggregate = models.WorkQueueItemAggregate(queue_ident=queue_ident)
        session.add(aggregate)
        session.flush()

    now = utcnow()
    wi = models.WorkItem
    stmt = select(
        func.count(wi.ident),
        func.coalesce(func.sum(case((wi.status == models.WorkItemStatus.COMPLETED, 1), else_=0)), 0),
        func.coalesce(func.sum(case((wi.status == models.WorkItemStatus.PENDING, 1), else_=0)), 0),
        func.coalesce(func.sum(case((wi.status == models.WorkItemStatus.EXCEPTION, 1), else_=0)), 0),
        func.coalesce(
            func.sum(
                case(
                    (
                        and_(
                            wi.status == models.WorkItemStatus.PENDING,
                            wi.deferred_until.is_not(None),
                            wi.deferred_until > now,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(
            func.sum(
                case(
                    (
                        and_(
                            wi.lock_id.is_not(None),
                            wi.lock_expires_at.is_not(None),
                            wi.lock_expires_at > now,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ),
        func.coalesce(func.sum(wi.work_time), 0),
        func.coalesce(func.avg(case((wi.status == models.WorkItemStatus.COMPLETED, wi.work_time), else_=None)), 0),
    ).where(wi.queue_ident == queue_ident)

    total, completed, pending, exceptioned, deferred, locked, total_work_time, average_work_time = session.execute(stmt).one()
    aggregate.total = int(total or 0)
    aggregate.completed = int(completed or 0)
    aggregate.pending = int(pending or 0)
    aggregate.exceptioned = int(exceptioned or 0)
    aggregate.deferred = int(deferred or 0)
    aggregate.locked = int(locked or 0)
    aggregate.total_work_time = int(total_work_time or 0)
    aggregate.average_work_time = int(float(average_work_time or 0))
    aggregate.date_updated = now
    return aggregate


def create_queue(session: Session, payload: schemas.QueueCreate) -> models.WorkQueue:
    queue = models.WorkQueue(
        name=payload.name.strip(),
        description=payload.description,
        key_field=payload.key_field,
        running=payload.running,
        max_attempts=payload.max_attempts,
        target_sessions=payload.target_sessions,
        process_id=payload.process_id,
        resource_group_id=payload.resource_group_id,
        session_exception_retry=payload.session_exception_retry,
    )
    session.add(queue)
    try:
        session.flush()
        session.add(models.WorkQueueItemAggregate(queue_ident=queue.ident))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Queue name already exists") from exc
    session.refresh(queue)
    return queue


def list_queues(session: Session) -> list[models.WorkQueue]:
    stmt = select(models.WorkQueue).order_by(models.WorkQueue.name.asc())
    return list(session.execute(stmt).scalars().all())


def get_queue_aggregate(session: Session, queue_id: int) -> models.WorkQueueItemAggregate:
    _get_queue_or_404(session, queue_id)
    aggregate = session.get(models.WorkQueueItemAggregate, queue_id)
    if aggregate is None:
        aggregate = _sync_queue_aggregate(session, queue_id)
        session.commit()
        session.refresh(aggregate)
    return aggregate


def list_queue_logs(session: Session, queue_id: int, limit: int = 100) -> list[models.WorkQueueLog]:
    _get_queue_or_404(session, queue_id)
    stmt = (
        select(models.WorkQueueLog)
        .where(models.WorkQueueLog.queue_ident == queue_id)
        .order_by(models.WorkQueueLog.event_time.desc(), models.WorkQueueLog.log_id.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


def add_work_item(session: Session, queue_id: int, payload: schemas.WorkItemCreate) -> models.WorkItem:
    queue = _get_queue_or_404(session, queue_id)
    now = utcnow()
    item = models.WorkItem(
        queue_ident=queue.ident,
        queue_id=queue.id,
        key_value=payload.key_value,
        payload=payload.payload,
        status=models.WorkItemStatus.PENDING,
        priority=payload.priority,
        deferred_until=to_utc_naive(payload.deferred_until),
        session_id=payload.session_id,
        process_name=payload.process_name or queue.name,
        sla=payload.sla,
        sla_datetime=to_utc_naive(payload.sla_datetime),
        is_suggested=payload.is_suggested,
        loaded_at=now,
        last_updated=now,
    )
    session.add(item)
    session.flush()
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.ADDED,
        actor=None,
        details={
            "priority": item.priority,
            "deferred_until": item.deferred_until.isoformat() if item.deferred_until else None,
            "queue_item_uuid": item.id,
        },
    )
    _record_queue_log(
        session,
        queue_ident=queue.ident,
        queue_op=models.QueueOperationCode.ADDED,
        item=item,
        details={"status": item.status.value},
    )
    _sync_queue_aggregate(session, queue.ident)
    session.commit()
    session.refresh(item)
    return item


def list_work_items(
    session: Session,
    queue_id: int,
    status_filter: models.WorkItemStatus | None = None,
    limit: int = 100,
) -> list[models.WorkItem]:
    _get_queue_or_404(session, queue_id)
    stmt = select(models.WorkItem).where(models.WorkItem.queue_ident == queue_id)
    if status_filter is not None:
        stmt = stmt.where(models.WorkItem.status == status_filter)
    stmt = stmt.order_by(models.WorkItem.created_at.desc(), models.WorkItem.ident.desc()).limit(limit)
    return list(session.execute(stmt).scalars().all())


def lock_next_work_item(session: Session, queue_id: int, payload: schemas.LockNextItemRequest) -> models.WorkItem:
    queue = _get_queue_or_404(session, queue_id)
    now = utcnow()
    timeout_seconds = payload.lock_timeout_seconds or settings.default_lock_timeout_seconds

    availability_filters = and_(
        models.WorkItem.queue_ident == queue.ident,
        models.WorkItem.status == models.WorkItemStatus.PENDING,
        or_(models.WorkItem.deferred_until.is_(None), models.WorkItem.deferred_until <= now),
        or_(models.WorkItem.lock_expires_at.is_(None), models.WorkItem.lock_expires_at <= now),
    )
    if queue.max_attempts > 0:
        availability_filters = and_(availability_filters, models.WorkItem.attempt < queue.max_attempts)

    stmt = (
        select(models.WorkItem)
        .where(availability_filters)
        .order_by(models.WorkItem.priority.desc(), models.WorkItem.loaded_at.asc(), models.WorkItem.ident.asc())
        .with_for_update(skip_locked=True)
    )

    item = session.execute(stmt).scalars().first()
    if item is None:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No available work item")

    lock_id = str(uuid4())
    item.attempt += 1
    item.locked_by = payload.worker_id
    item.lock_time = now
    item.lock_expires_at = now + timedelta(seconds=timeout_seconds)
    item.lock_id = lock_id
    item.session_id = payload.session_id or item.session_id
    if payload.process_name:
        item.process_name = payload.process_name
    item.last_updated = now

    _upsert_case_lock(session, item=item, session_id=item.session_id, worker_id=payload.worker_id)
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.LOCKED,
        actor=payload.worker_id,
        details={
            "lock_timeout_seconds": timeout_seconds,
            "lock_expires_at": item.lock_expires_at.isoformat(),
            "lock_id": lock_id,
        },
    )
    _record_queue_log(
        session,
        queue_ident=queue.ident,
        queue_op=models.QueueOperationCode.LOCKED,
        item=item,
        actor=payload.worker_id,
        details={"lock_id": lock_id, "lock_expires_at": item.lock_expires_at.isoformat()},
    )
    _sync_queue_aggregate(session, queue.ident)

    session.commit()
    session.refresh(item)
    return item


def complete_work_item(session: Session, item_id: int, payload: schemas.CompleteItemRequest) -> models.WorkItem:
    item = _get_item_or_404(session, item_id)
    _assert_valid_lock(item, payload.lock_id)
    actor = payload.worker_id or item.locked_by
    now = utcnow()

    if payload.session_id:
        item.session_id = payload.session_id
    if payload.work_time is not None:
        item.prev_work_time = item.work_time
        item.attempt_work_time = payload.work_time
        item.work_time += payload.work_time

    item.status = models.WorkItemStatus.COMPLETED
    item.completed_at = now
    item.finished_at = now
    item.exception_at = None
    item.exception_reason = None
    item.exception_detail = None
    item.deferred_until = None
    item.last_updated = now

    _delete_case_lock(session, item)
    _clear_lock(item)
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.COMPLETED,
        actor=actor,
        details={
            "result": payload.result,
            "work_time": payload.work_time,
        },
    )
    _record_queue_log(
        session,
        queue_ident=item.queue_ident,
        queue_op=models.QueueOperationCode.COMPLETED,
        item=item,
        actor=actor,
        details={"work_time": payload.work_time},
    )
    _sync_queue_aggregate(session, item.queue_ident)

    session.commit()
    session.refresh(item)
    return item


def exception_work_item(session: Session, item_id: int, payload: schemas.ExceptionItemRequest) -> models.WorkItem:
    item = _get_item_or_404(session, item_id)
    _assert_valid_lock(item, payload.lock_id)
    actor = payload.worker_id or item.locked_by
    now = utcnow()

    if payload.session_id:
        item.session_id = payload.session_id
    if payload.work_time is not None:
        item.prev_work_time = item.work_time
        item.attempt_work_time = payload.work_time
        item.work_time += payload.work_time

    item.status = models.WorkItemStatus.EXCEPTION
    item.exception_at = now
    item.completed_at = None
    item.finished_at = now
    item.exception_reason = payload.reason
    item.exception_detail = payload.details
    item.deferred_until = None
    item.last_updated = now

    _delete_case_lock(session, item)
    _clear_lock(item)
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.EXCEPTION,
        actor=actor,
        details={
            "reason": payload.reason,
            "details": payload.details,
            "work_time": payload.work_time,
        },
    )
    _record_queue_log(
        session,
        queue_ident=item.queue_ident,
        queue_op=models.QueueOperationCode.EXCEPTION,
        item=item,
        actor=actor,
        details={"reason": payload.reason},
    )
    _sync_queue_aggregate(session, item.queue_ident)

    session.commit()
    session.refresh(item)
    return item


def pending_work_item(session: Session, item_id: int, payload: schemas.PendingItemRequest) -> models.WorkItem:
    item = _get_item_or_404(session, item_id)
    _assert_valid_lock(item, payload.lock_id)
    actor = payload.worker_id or item.locked_by
    now = utcnow()

    if payload.session_id:
        item.session_id = payload.session_id

    item.status = models.WorkItemStatus.PENDING
    item.completed_at = None
    item.finished_at = None
    item.deferred_until = None
    if payload.clear_exception:
        item.exception_at = None
        item.exception_reason = None
        item.exception_detail = None
    item.last_updated = now

    _delete_case_lock(session, item)
    _clear_lock(item)
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.PENDING,
        actor=actor,
        details={"clear_exception": payload.clear_exception},
    )
    _record_queue_log(
        session,
        queue_ident=item.queue_ident,
        queue_op=models.QueueOperationCode.PENDING,
        item=item,
        actor=actor,
        details={"clear_exception": payload.clear_exception},
    )
    _sync_queue_aggregate(session, item.queue_ident)

    session.commit()
    session.refresh(item)
    return item


def defer_work_item(session: Session, item_id: int, payload: schemas.DeferItemRequest) -> models.WorkItem:
    item = _get_item_or_404(session, item_id)
    _assert_valid_lock(item, payload.lock_id)
    actor = payload.worker_id or item.locked_by
    now = utcnow()

    if payload.session_id:
        item.session_id = payload.session_id

    defer_until = to_utc_naive(payload.defer_until)
    item.status = models.WorkItemStatus.PENDING
    item.deferred_until = defer_until
    item.completed_at = None
    item.finished_at = None
    item.last_updated = now

    _delete_case_lock(session, item)
    _clear_lock(item)
    _record_event(
        session,
        item_ident=item.ident,
        event_type=models.WorkItemEventType.DEFERRED,
        actor=actor,
        details={"defer_until": defer_until.isoformat()},
    )
    _record_queue_log(
        session,
        queue_ident=item.queue_ident,
        queue_op=models.QueueOperationCode.DEFERRED,
        item=item,
        actor=actor,
        details={"defer_until": defer_until.isoformat()},
    )
    _sync_queue_aggregate(session, item.queue_ident)

    session.commit()
    session.refresh(item)
    return item


def list_item_events(session: Session, item_id: int, limit: int = 100) -> list[models.WorkItemEvent]:
    _get_item_or_404(session, item_id)
    stmt = (
        select(models.WorkItemEvent)
        .where(models.WorkItemEvent.item_ident == item_id)
        .order_by(models.WorkItemEvent.created_at.desc(), models.WorkItemEvent.id.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())
