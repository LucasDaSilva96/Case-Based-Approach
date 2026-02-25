# Open Case Queue Backend (Blue Prism-style Work Queue)

This repository provides an open-source Python backend and MariaDB schema for a case/work-queue approach similar to Blue Prism RPA work queues.

The current schema intentionally mirrors key Blue Prism queue concepts:

- queue `ident` (numeric PK) + queue `id` (UUID)
- queue item `ident` (numeric PK) + queue item `id` (UUID)
- separate case lock table (`case_locks`)
- queue aggregates (`work_queue_item_aggregates`)
- queue operation log (`work_queue_logs`)

## MVP Features

- Add item to queue
- Lock next available item (worker-safe claim)
- Mark item `COMPLETED`
- Mark item `EXCEPTION`
- Return item to `PENDING`
- Defer item until a future timestamp
- Event/audit log per item

## Stack

- Python + FastAPI
- SQLAlchemy ORM
- MariaDB
- Docker / Docker Compose

## Developer Documentation

- `docs/DEVELOPER_GUIDE.md` (local setup, auth, worker flow, extension guidance)
- `docs/API_REFERENCE.md` (endpoint request/response examples)
- `docs/WORKER_PATTERNS.md` (retry/defer, idempotency, and worker design patterns)
- `examples/workers/python_worker.py` (runnable Python worker template)

## Quick Start

1. Copy environment defaults:

```bash
cp .env.example .env
```

Set `API_BEARER_TOKEN` in `.env` to a value your scripts/clients will send as `Authorization: Bearer <token>`.

2. Start API + MariaDB:

```bash
make up-d
```

3. Open Swagger UI:

- `http://localhost:8000/docs`

## Example Flow (curl)

Create a queue:

```bash
curl -X POST http://localhost:8000/api/v1/queues \
  -H 'Authorization: Bearer change-me-local-token' \
  -H 'Content-Type: application/json' \
  -d '{"name":"invoices","description":"Invoice processing queue"}'
```

Add an item:

```bash
curl -X POST http://localhost:8000/api/v1/queues/1/items \
  -H 'Authorization: Bearer change-me-local-token' \
  -H 'Content-Type: application/json' \
  -d '{"payload":{"invoice_id":"INV-1001"},"priority":10}'
```

Lock next item:

```bash
curl -X POST http://localhost:8000/api/v1/queues/1/items/lock \
  -H 'Authorization: Bearer change-me-local-token' \
  -H 'Content-Type: application/json' \
  -d '{"worker_id":"robot-01","lock_timeout_seconds":300}'
```

Use the returned `lock_id` (or legacy request field `lock_token`) to complete, exception, defer, or return the item to pending.

## Notes

- Tables are created automatically on API startup (`create_all`) for the initial scaffold.
- For production use, add migrations (Alembic), auth, and stronger queue/locking policies.
- `/healthz` remains unauthenticated; `/api/v1/*` endpoints require the configured Bearer token.
