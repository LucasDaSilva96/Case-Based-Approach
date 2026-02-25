# API Reference

## Base URL

- Local: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`

## Authentication

- `/healthz` is public
- All `/api/v1/*` endpoints require:

```http
Authorization: Bearer <API_BEARER_TOKEN>
```

Common auth responses:

- `401` missing/invalid token
- `500` token not configured on the server

## Conventions

- Queue path IDs use numeric `ident` (example: `/api/v1/queues/1`)
- Item path IDs use numeric `ident` (example: `/api/v1/items/42/complete`)
- Queue and item responses also include UUID `id`
- Timestamps are returned as ISO-8601 strings

Request field aliases:

- Add item: `payload` or `data`
- Add item key: `key_value` or `business_key`
- Lock validation: `lock_id` or `lock_token`

## Health

### `GET /healthz`

Response:

```json
{"status":"ok"}
```

## Queues

### `POST /api/v1/queues`

Create a queue.

Request body:

```json
{
  "name": "invoices",
  "description": "Invoice processing queue",
  "key_field": "invoice_id",
  "max_attempts": 3,
  "running": true
}
```

Response `201` (example):

```json
{
  "ident": 1,
  "id": "f88e1f65-2bf7-4c9a-9c8d-7ee6fb6221f1",
  "name": "invoices",
  "description": "Invoice processing queue",
  "key_field": "invoice_id",
  "running": true,
  "max_attempts": 3,
  "target_sessions": 0,
  "process_id": null,
  "resource_group_id": null,
  "session_exception_retry": false,
  "is_active": true,
  "created_at": "2026-02-25T12:00:00",
  "updated_at": "2026-02-25T12:00:00"
}
```

### `GET /api/v1/queues`

List queues.

Response `200`: array of queue objects (same shape as create response).

### `GET /api/v1/queues/{queue_id}/aggregate`

Returns cached queue counters (`work_queue_item_aggregates`).

Response `200`:

```json
{
  "queue_ident": 1,
  "completed": 12,
  "pending": 5,
  "exceptioned": 1,
  "deferred": 2,
  "average_work_time": 18,
  "total": 18,
  "total_work_time": 216,
  "locked": 1,
  "date_updated": "2026-02-25T12:10:00"
}
```

### `GET /api/v1/queues/{queue_id}/logs?limit=100`

Returns queue operation log entries (`work_queue_logs`).

`queue_op` codes:

- `1` ADDED
- `2` LOCKED
- `3` COMPLETED
- `4` EXCEPTION
- `5` PENDING
- `6` DEFERRED

Response `200`:

```json
[
  {
    "log_id": 10,
    "event_time": "2026-02-25T12:11:00",
    "queue_ident": 1,
    "queue_op": 2,
    "item_id": "26eaeb72-e140-4d48-b1a1-e816d5533a4b",
    "key_value": "INV-1001",
    "actor": "script-worker-01",
    "details": {"lock_id":"2fc8...","lock_expires_at":"2026-02-25T12:16:00"}
  }
]
```

## Queue Items

### `POST /api/v1/queues/{queue_id}/items`

Add a queue item.

Request body:

```json
{
  "payload": {"invoice_id": "INV-1001", "amount": 120.55},
  "key_value": "INV-1001",
  "priority": 10,
  "deferred_until": null,
  "process_name": "Invoice Processor"
}
```

Minimal request:

```json
{"payload":{"invoice_id":"INV-1001"}}
```

Response `201`: `WorkItemRead` object (see lifecycle endpoints for shape).

### `GET /api/v1/queues/{queue_id}/items?status=PENDING&limit=100`

List queue items.

Query params:

- `status` optional: `PENDING`, `COMPLETED`, `EXCEPTION`
- `limit` optional: `1..500` (default `100`)

Response `200`: array of `WorkItemRead`.

### `POST /api/v1/queues/{queue_id}/items/lock`

Lock the next available item (priority desc, then oldest first).

Request body:

```json
{
  "worker_id": "script-worker-01",
  "lock_timeout_seconds": 300,
  "session_id": "11111111-2222-3333-4444-555555555555",
  "process_name": "Invoice Processor"
}
```

Response `200` (`WorkItemRead`, abbreviated):

```json
{
  "ident": 42,
  "id": "26eaeb72-e140-4d48-b1a1-e816d5533a4b",
  "queue_ident": 1,
  "queue_id": "f88e1f65-2bf7-4c9a-9c8d-7ee6fb6221f1",
  "key_value": "INV-1001",
  "payload": {"invoice_id":"INV-1001"},
  "status": "PENDING",
  "attempt": 1,
  "locked_by": "script-worker-01",
  "lock_id": "2fc8f619-1b17-4a0c-a53f-a6df7f6b19ff",
  "lock_time": "2026-02-25T12:11:00",
  "lock_expires_at": "2026-02-25T12:16:00"
}
```

Possible errors:

- `404` no available work item
- `404` queue not found

## Item Lifecycle Updates

All lifecycle updates require the item numeric `ident` in the path and the current `lock_id` (or `lock_token`) in the body.

### `POST /api/v1/items/{item_id}/complete`

Mark item completed.

Request body:

```json
{
  "lock_id": "2fc8f619-1b17-4a0c-a53f-a6df7f6b19ff",
  "worker_id": "script-worker-01",
  "result": {"status":"processed"},
  "work_time": 12
}
```

Response `200`: `WorkItemRead` with `status="COMPLETED"`, `completed_at`, `finished_at`, and lock fields cleared.

### `POST /api/v1/items/{item_id}/exception`

Mark item exception.

Request body:

```json
{
  "lock_id": "2fc8f619-1b17-4a0c-a53f-a6df7f6b19ff",
  "worker_id": "script-worker-01",
  "reason": "Validation failed",
  "details": {"field":"invoice_id"},
  "work_time": 4
}
```

Response `200`: `WorkItemRead` with `status="EXCEPTION"` and exception fields populated.

### `POST /api/v1/items/{item_id}/pending`

Return item to pending.

Request body:

```json
{
  "lock_id": "2fc8f619-1b17-4a0c-a53f-a6df7f6b19ff",
  "worker_id": "script-worker-01",
  "clear_exception": true
}
```

Response `200`: `WorkItemRead` with `status="PENDING"` and lock cleared.

### `POST /api/v1/items/{item_id}/defer`

Defer item until a future timestamp.

Request body:

```json
{
  "lock_id": "2fc8f619-1b17-4a0c-a53f-a6df7f6b19ff",
  "worker_id": "script-worker-01",
  "defer_until": "2026-02-25T13:00:00"
}
```

Response `200`: `WorkItemRead` with `status="PENDING"`, `deferred_until` set, and lock cleared.

Common lifecycle errors:

- `404` item not found
- `409` invalid lock id / lock expired / case lock mismatch
- `422` request validation error

## Item Events

### `GET /api/v1/items/{item_id}/events?limit=100`

Returns item audit events (`ADDED`, `LOCKED`, `COMPLETED`, `EXCEPTION`, `PENDING`, `DEFERRED`).

Response `200`:

```json
[
  {
    "id": 100,
    "item_ident": 42,
    "event_type": "LOCKED",
    "actor": "script-worker-01",
    "details": {"lock_id":"2fc8...","lock_timeout_seconds":300},
    "created_at": "2026-02-25T12:11:00"
  }
]
```

## `WorkItemRead` Response Shape (Summary)

Key fields returned on item endpoints:

- identity: `ident`, `id`, `queue_ident`, `queue_id`
- payload/key: `payload`, `key_value`
- state: `status`, `attempt`, `priority`, `deferred_until`
- locking: `locked_by`, `lock_id`, `lock_time`, `lock_expires_at`
- processing: `session_id`, `process_name`, `work_time`, `attempt_work_time`
- terminal fields: `completed_at`, `exception_at`, `exception_reason`, `finished_at`
- SLA/metadata: `sla`, `sla_datetime`, `is_suggested`
- audit timestamps: `last_updated`, `created_at`, `updated_at`

