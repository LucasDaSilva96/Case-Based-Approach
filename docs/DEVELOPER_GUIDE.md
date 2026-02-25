# Developer Guide

## Purpose

This project provides a Blue Prism-style work queue backend (Python API + MariaDB) so automation teams can build script-based workers while keeping a shared database as the system of record.

Use this guide to run the stack locally, authenticate requests, and implement worker scripts against the queue API.

For endpoint-by-endpoint request/response examples, see `docs/API_REFERENCE.md`.
For retry/defer and worker implementation conventions, see `docs/WORKER_PATTERNS.md`.

## Architecture at a Glance

- `app/main.py`: FastAPI routes (`/api/v1/*`)
- `app/crud.py`: queue lifecycle rules (lock, complete, exception, pending, defer)
- `app/models.py`: Blue Prism-aligned schema (`work_queues`, `work_items`, `case_locks`, aggregates, logs)
- `docker-compose.yml`: MariaDB + API runtime

Important model pattern:

- Queues and items use both `ident` (numeric PK) and `id` (UUID), similar to Blue Prism.

## Local Setup (Docker)

1. Copy environment defaults:

```bash
cp .env.example .env
```

2. Set a shared API token in `.env`:

```env
API_BEARER_TOKEN=dev-local-token
```

3. Start the stack:

```bash
make up-d
```

4. Open the API docs:

- `http://localhost:8000/docs`

## Local Setup (API outside Docker)

Run MariaDB in Docker, then run the API locally for faster iteration:

```bash
docker compose up -d db
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
make api-dev
```

Set `DB_HOST=localhost` in `.env` when running the API outside Docker.

## Authentication (Bearer Token)

All `/api/v1/*` routes require:

```http
Authorization: Bearer <API_BEARER_TOKEN>
```

- `/healthz` is public.
- If the token is missing/invalid, the API returns `401`.

## Queue Workflow (What a Worker Should Do)

1. Lock the next available item from a queue
2. Process the business payload
3. Mark the item as `COMPLETED`, `EXCEPTION`, `PENDING`, or `DEFERRED`

Endpoints:

- `POST /api/v1/queues/{queue_id}/items/lock`
- `POST /api/v1/items/{item_id}/complete`
- `POST /api/v1/items/{item_id}/exception`
- `POST /api/v1/items/{item_id}/pending`
- `POST /api/v1/items/{item_id}/defer`

Use the returned `lock_id` when updating item state.

## Example Worker Script (Python)

Starter template in the repo: `examples/workers/python_worker.py`.

```python
import os
import requests

BASE_URL = "http://localhost:8000"
TOKEN = os.environ["API_BEARER_TOKEN"]
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

queue_id = 1

lock_resp = requests.post(
    f"{BASE_URL}/api/v1/queues/{queue_id}/items/lock",
    json={"worker_id": "script-worker-01", "lock_timeout_seconds": 300},
    headers=HEADERS,
    timeout=30,
)

if lock_resp.status_code == 404:
    print("No work available")
    raise SystemExit(0)

lock_resp.raise_for_status()
item = lock_resp.json()

try:
    payload = item["payload"]
    # Do business logic here using payload
    requests.post(
        f"{BASE_URL}/api/v1/items/{item['ident']}/complete",
        json={"lock_id": item["lock_id"], "worker_id": "script-worker-01"},
        headers=HEADERS,
        timeout=30,
    ).raise_for_status()
except Exception as exc:
    requests.post(
        f"{BASE_URL}/api/v1/items/{item['ident']}/exception",
        json={"lock_id": item["lock_id"], "worker_id": "script-worker-01", "reason": str(exc)},
        headers=HEADERS,
        timeout=30,
    )
    raise
```

## Operational Endpoints for Monitoring

- `GET /api/v1/queues/{queue_id}/aggregate`: cached queue counters (pending/completed/exception/deferred/locked)
- `GET /api/v1/queues/{queue_id}/logs`: queue operation log
- `GET /api/v1/items/{item_id}/events`: item audit trail

These are useful for dashboards, worker health checks, and reconciliation scripts.

## Developer Notes

- The schema is currently created at startup with SQLAlchemy `create_all` (good for prototyping, not production migrations).
- Queue behavior changes should update `work_items`, `case_locks`, `work_queue_item_aggregates`, and `work_queue_logs` together.
- Add tests for locking, retries/max attempts, and state transitions before changing queue semantics.

## Recommended Next Steps for Contributors

- Add Alembic migrations
- Add lock renewal/heartbeat endpoint
- Add queue tags/filter support (Blue Prism-style)
- Add integration tests with MariaDB in CI
