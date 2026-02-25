from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query
from sqlalchemy.orm import Session

from . import crud, models, schemas
from .auth import require_bearer_token
from .config import settings
from .db import create_tables, get_session, wait_for_database


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_database()
    create_tables()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    description="Open-source queue/case backend inspired by Blue Prism work queues.",
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/queues", response_model=schemas.QueueRead, status_code=201)
def create_queue(
    payload: schemas.QueueCreate,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.create_queue(session, payload)


@app.get("/api/v1/queues", response_model=list[schemas.QueueRead])
def list_queues(
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.list_queues(session)


@app.get("/api/v1/queues/{queue_id}/aggregate", response_model=schemas.WorkQueueAggregateRead)
def get_queue_aggregate(
    queue_id: int,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.get_queue_aggregate(session, queue_id)


@app.get("/api/v1/queues/{queue_id}/logs", response_model=list[schemas.WorkQueueLogRead])
def list_queue_logs(
    queue_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.list_queue_logs(session, queue_id, limit=limit)


@app.post("/api/v1/queues/{queue_id}/items", response_model=schemas.WorkItemRead, status_code=201)
def add_work_item(
    queue_id: int,
    payload: schemas.WorkItemCreate,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.add_work_item(session, queue_id, payload)


@app.get("/api/v1/queues/{queue_id}/items", response_model=list[schemas.WorkItemRead])
def list_work_items(
    queue_id: int,
    status_filter: models.WorkItemStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.list_work_items(session, queue_id, status_filter=status_filter, limit=limit)


@app.post("/api/v1/queues/{queue_id}/items/lock", response_model=schemas.WorkItemRead)
def lock_next_work_item(
    queue_id: int,
    payload: schemas.LockNextItemRequest,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.lock_next_work_item(session, queue_id, payload)


@app.post("/api/v1/items/{item_id}/complete", response_model=schemas.WorkItemRead)
def complete_work_item(
    item_id: int,
    payload: schemas.CompleteItemRequest,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.complete_work_item(session, item_id, payload)


@app.post("/api/v1/items/{item_id}/exception", response_model=schemas.WorkItemRead)
def exception_work_item(
    item_id: int,
    payload: schemas.ExceptionItemRequest,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.exception_work_item(session, item_id, payload)


@app.post("/api/v1/items/{item_id}/pending", response_model=schemas.WorkItemRead)
def pending_work_item(
    item_id: int,
    payload: schemas.PendingItemRequest,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.pending_work_item(session, item_id, payload)


@app.post("/api/v1/items/{item_id}/defer", response_model=schemas.WorkItemRead)
def defer_work_item(
    item_id: int,
    payload: schemas.DeferItemRequest,
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.defer_work_item(session, item_id, payload)


@app.get("/api/v1/items/{item_id}/events", response_model=list[schemas.WorkItemEventRead])
def list_item_events(
    item_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
    _: None = Depends(require_bearer_token),
):
    return crud.list_item_events(session, item_id, limit=limit)
