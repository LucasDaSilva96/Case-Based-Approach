from __future__ import annotations

import logging
import os
import signal
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

try:
    import requests
except ImportError as exc:  # pragma: no cover - runtime dependency message
    raise SystemExit("Install requests to run this example: pip install requests") from exc


LOGGER = logging.getLogger("queue_worker")
SHUTDOWN_REQUESTED = False


class PermanentWorkError(Exception):
    pass


class TemporaryWorkError(Exception):
    pass


@dataclass(frozen=True)
class WorkerSettings:
    base_url: str
    bearer_token: str
    queue_ident: int
    worker_id: str
    poll_interval_seconds: float
    lock_timeout_seconds: int
    request_timeout_seconds: float


def load_settings() -> WorkerSettings:
    token = os.getenv("QUEUE_API_BEARER_TOKEN") or os.getenv("API_BEARER_TOKEN", "")
    if not token:
        raise SystemExit("Set QUEUE_API_BEARER_TOKEN or API_BEARER_TOKEN")

    queue_ident_raw = os.getenv("QUEUE_IDENT")
    if not queue_ident_raw:
        raise SystemExit("Set QUEUE_IDENT to the numeric queue ident (e.g. 1)")

    return WorkerSettings(
        base_url=os.getenv("QUEUE_API_BASE_URL", "http://localhost:8000").rstrip("/"),
        bearer_token=token,
        queue_ident=int(queue_ident_raw),
        worker_id=os.getenv("WORKER_ID", f"python-worker-{os.getpid()}"),
        poll_interval_seconds=float(os.getenv("POLL_INTERVAL_SECONDS", "5")),
        lock_timeout_seconds=int(os.getenv("LOCK_TIMEOUT_SECONDS", "300")),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "30")),
    )


class QueueApiClient:
    def __init__(self, settings: WorkerSettings):
        self.settings = settings
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {settings.bearer_token}",
                "Content-Type": "application/json",
            }
        )

    def _url(self, path: str) -> str:
        return f"{self.settings.base_url}{path}"

    def _request(self, method: str, path: str, *, json_body: dict[str, Any] | None = None) -> requests.Response:
        response = self.session.request(
            method=method,
            url=self._url(path),
            json=json_body,
            timeout=self.settings.request_timeout_seconds,
        )
        return response

    def lock_next_item(self) -> dict[str, Any] | None:
        response = self._request(
            "POST",
            f"/api/v1/queues/{self.settings.queue_ident}/items/lock",
            json_body={
                "worker_id": self.settings.worker_id,
                "lock_timeout_seconds": self.settings.lock_timeout_seconds,
            },
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def complete_item(self, item_ident: int, lock_id: str, result: dict[str, Any], work_time: int | None = None) -> None:
        body: dict[str, Any] = {
            "lock_id": lock_id,
            "worker_id": self.settings.worker_id,
            "result": result,
        }
        if work_time is not None:
            body["work_time"] = work_time
        response = self._request("POST", f"/api/v1/items/{item_ident}/complete", json_body=body)
        response.raise_for_status()

    def exception_item(
        self,
        item_ident: int,
        lock_id: str,
        reason: str,
        details: dict[str, Any] | None = None,
        work_time: int | None = None,
    ) -> None:
        body: dict[str, Any] = {
            "lock_id": lock_id,
            "worker_id": self.settings.worker_id,
            "reason": reason,
        }
        if details is not None:
            body["details"] = details
        if work_time is not None:
            body["work_time"] = work_time
        response = self._request("POST", f"/api/v1/items/{item_ident}/exception", json_body=body)
        response.raise_for_status()

    def defer_item(self, item_ident: int, lock_id: str, defer_until: datetime) -> None:
        response = self._request(
            "POST",
            f"/api/v1/items/{item_ident}/defer",
            json_body={
                "lock_id": lock_id,
                "worker_id": self.settings.worker_id,
                "defer_until": defer_until.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
            },
        )
        response.raise_for_status()


def request_shutdown(signum: int, _: Any) -> None:
    global SHUTDOWN_REQUESTED
    SHUTDOWN_REQUESTED = True
    LOGGER.info("Shutdown requested (signal=%s)", signum)


def install_signal_handlers() -> None:
    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)


def compute_defer_until(attempt: int) -> datetime:
    # Example backoff: 1m, 5m, 15m, then 60m.
    if attempt <= 1:
        delay_minutes = 1
    elif attempt == 2:
        delay_minutes = 5
    elif attempt == 3:
        delay_minutes = 15
    else:
        delay_minutes = 60
    return datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)


def process_item(item: dict[str, Any]) -> dict[str, Any]:
    """
    Replace this function with real business logic.

    Demo behavior for testing:
    - payload.simulate == "permanent" -> exception path
    - payload.simulate == "temporary" -> defer path
    """
    payload = item.get("payload", {})
    simulate = payload.get("simulate")
    if simulate == "permanent":
        raise PermanentWorkError("Simulated permanent validation error")
    if simulate == "temporary":
        raise TemporaryWorkError("Simulated temporary downstream outage")

    # Example: echo payload and mark a timestamp.
    return {
        "status": "processed",
        "processed_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "summary": {"keys": sorted(list(payload.keys()))},
    }


def handle_item(client: QueueApiClient, item: dict[str, Any]) -> None:
    item_ident = item["ident"]
    item_uuid = item["id"]
    lock_id = item["lock_id"]
    key_value = item.get("key_value")
    attempt = int(item.get("attempt", 0))
    start = time.monotonic()

    LOGGER.info(
        "Processing item ident=%s id=%s key_value=%s attempt=%s",
        item_ident,
        item_uuid,
        key_value,
        attempt,
    )

    try:
        result = process_item(item)
        elapsed_seconds = max(0, int(time.monotonic() - start))
        client.complete_item(item_ident, lock_id, result=result, work_time=elapsed_seconds)
        LOGGER.info("Completed item ident=%s", item_ident)
    except PermanentWorkError as exc:
        elapsed_seconds = max(0, int(time.monotonic() - start))
        client.exception_item(
            item_ident,
            lock_id,
            reason=str(exc),
            details={"error_type": "permanent"},
            work_time=elapsed_seconds,
        )
        LOGGER.warning("Marked EXCEPTION ident=%s reason=%s", item_ident, exc)
    except TemporaryWorkError as exc:
        defer_until = compute_defer_until(attempt)
        client.defer_item(item_ident, lock_id, defer_until=defer_until)
        LOGGER.warning("Deferred item ident=%s until=%s reason=%s", item_ident, defer_until.isoformat(), exc)
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else None
        LOGGER.exception("API error while processing item ident=%s status=%s", item_ident, status_code)
        raise
    except Exception as exc:
        # Default policy: unexpected runtime failure is treated as temporary and deferred.
        defer_until = compute_defer_until(attempt)
        try:
            client.defer_item(item_ident, lock_id, defer_until=defer_until)
            LOGGER.exception(
                "Unexpected error. Deferred item ident=%s until=%s",
                item_ident,
                defer_until.isoformat(),
            )
        except Exception:
            LOGGER.exception("Unexpected error and defer failed for item ident=%s", item_ident)
        raise TemporaryWorkError(str(exc)) from exc


def run_worker() -> int:
    settings = load_settings()
    client = QueueApiClient(settings)

    LOGGER.info(
        "Starting worker worker_id=%s queue_ident=%s base_url=%s",
        settings.worker_id,
        settings.queue_ident,
        settings.base_url,
    )

    while not SHUTDOWN_REQUESTED:
        try:
            item = client.lock_next_item()
            if item is None:
                time.sleep(settings.poll_interval_seconds)
                continue

            try:
                handle_item(client, item)
            except TemporaryWorkError:
                # Already deferred (best effort) inside handle_item.
                continue
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            body = exc.response.text if exc.response is not None else ""
            LOGGER.error("HTTP error status=%s body=%s", status_code, body[:500])
            time.sleep(settings.poll_interval_seconds)
        except requests.RequestException as exc:
            LOGGER.error("Network error: %s", exc)
            time.sleep(settings.poll_interval_seconds)
        except Exception:
            LOGGER.exception("Unhandled worker error")
            time.sleep(settings.poll_interval_seconds)

    LOGGER.info("Worker stopped")
    return 0


def main() -> int:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    install_signal_handlers()
    return run_worker()


if __name__ == "__main__":
    sys.exit(main())
