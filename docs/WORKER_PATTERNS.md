# Worker Patterns Guide

## Purpose

This guide documents recommended patterns for building script-based automation workers on top of the queue API. The goal is predictable behavior across teams and a single source of truth in the queue database.

## Core Worker Loop

Recommended flow for each worker process:

1. Lock next item from a queue
2. Process business logic
3. Update item state (`COMPLETED`, `EXCEPTION`, `PENDING`, or `DEFERRED`)
4. Repeat

Treat `404` from the lock endpoint as “no work available” (not an error).

## Idempotency First

Workers should be safe to retry.

- Use `key_value` (for example, invoice ID) to represent a business key
- Make downstream operations idempotent when possible
- Check whether external actions already ran before repeating them
- Store external reference IDs in your own system or in queue item payload/result metadata

This reduces duplicate work when a worker crashes after performing business actions but before calling `/complete`.

## Error Classification (Important)

Do not treat all failures the same.

- Permanent/business error: call `/exception` (invalid input, missing required data, unrecoverable validation)
- Temporary/system error: call `/defer` (API outage, rate limit, file lock, downstream timeout)
- Recoverable retry-now scenario: call `/pending` (if you want immediate re-queue without defer)

Use consistent error labels in the `reason` field so dashboards and support scripts can group them.

## Retry and Defer Strategy

Prefer explicit backoff over immediate repeated retries.

Suggested defer schedule (example):

1. 1st temporary failure: defer 1 minute
2. 2nd temporary failure: defer 5 minutes
3. 3rd temporary failure: defer 15 minutes
4. 4th+ failure: defer 60 minutes or move to exception based on policy

Implementation notes:

- The API increments `attempt` on lock, so your worker can use item `attempt` to decide backoff
- Queue-level `max_attempts` can be used to stop locking items after a threshold
- Use `/exception` when the retry budget is exhausted

## Lock Handling

After locking an item, always use the returned `lock_id` for state changes.

- If `/complete`, `/exception`, `/pending`, or `/defer` returns `409`, treat it as a lock conflict/expiry
- Do not continue processing an item after lock expiry
- Keep processing time below `lock_timeout_seconds` until a lock-renew endpoint exists

Current recommendation:

- Choose `lock_timeout_seconds` to be slightly above normal processing time
- For long-running tasks, split work into smaller queue items when possible

## Payload Validation

Validate payloads early and fail fast.

- Validate required fields before calling external services
- Normalize formats (dates, IDs, currency) before processing
- Send permanent validation failures to `/exception` with a structured `details` object

Example:

```json
{
  "reason": "Validation failed",
  "details": {"field":"invoice_id","issue":"missing"}
}
```

## Logging and Observability

Use consistent worker log fields so you can correlate worker logs with queue records.

Recommended log context:

- `queue_ident`
- `item_ident`
- `item_id` (UUID)
- `key_value`
- `worker_id`
- `lock_id`
- `attempt`

Use API monitoring endpoints for reconciliation:

- `GET /api/v1/queues/{queue_id}/aggregate`
- `GET /api/v1/queues/{queue_id}/logs`
- `GET /api/v1/items/{item_id}/events`

## Multi-Worker Concurrency

The lock endpoint uses database row locking semantics to avoid duplicate claims. You can safely run multiple workers against the same queue, but keep these rules:

- Use unique `worker_id` values per process/container
- Avoid long CPU-bound work inside the lock window
- Keep retry/defer policies consistent across workers

If different worker types share a queue, use payload routing logic carefully and document ownership rules.

## Graceful Shutdown

Workers should stop cleanly.

- Catch termination signals
- Finish the current item if possible within lock timeout
- If not possible, call `/defer` or `/pending` before exit (best effort)
- Exit without claiming new items

This prevents items from sitting in limbo until lock expiry.

## Example Decision Policy

A simple production-friendly policy:

- Validation error -> `/exception`
- External timeout / rate limit -> `/defer` with backoff
- Transient internal error -> `/pending` (or `/defer` if noisy)
- Success -> `/complete`

## Future Enhancements (Planned-Friendly)

As the project evolves, worker patterns can be improved with:

- lock renewal / heartbeat endpoint
- dead-letter queue pattern
- retry policy configuration per queue
- worker registration and health tracking
- standardized result/error schemas

