# Repository Guidelines

## Project Structure & Module Organization
This project is a Python backend + MariaDB queue system (Blue Prism-style work queue behavior).

- `app/` FastAPI application code (`main.py`, `crud.py`, `models.py`, `schemas.py`, `db.py`)
- `db/init/` optional MariaDB bootstrap SQL scripts mounted into the DB container
- `docker-compose.yml` local runtime for API + MariaDB
- `Dockerfile` API image build
- `Makefile` common local commands
- `README.md` quick-start and API examples

Keep queue behavior changes centralized in `app/crud.py` so lock/state transition rules stay consistent. Blue Prism-aligned queue tables (`work_items`, `case_locks`, `work_queue_item_aggregates`, `work_queue_logs`) should be updated together when changing lifecycle behavior.

## Build, Test, and Development Commands
- `make up` starts MariaDB and the API with Docker Compose (foreground)
- `make up-d` starts the stack in detached mode
- `make down` stops the containers
- `make logs` tails API and DB logs
- `make api-dev` runs the API locally with reload (`uvicorn app.main:app --reload`)

Use `cp .env.example .env` before starting the stack.

## Coding Style & Naming Conventions
- Python code uses 4-space indentation and type hints (follow existing `app/*.py` style)
- Modules/files: `snake_case` (`work_queue_service.py`)
- Classes/Pydantic models: `PascalCase`
- Enum values and status constants: uppercase (`PENDING`, `COMPLETED`, `EXCEPTION`)
- Keep endpoint schemas in `app/schemas.py` and persistence models in `app/models.py`

Prefer explicit state transitions (lock validation, status updates, audit events) over implicit side effects.

## Testing Guidelines
Automated tests are not added yet. Add tests with feature changes, especially for queue lifecycle rules:

- lock acquisition ordering / contention
- lock token validation
- defer expiration behavior
- terminal state transitions (`COMPLETED`, `EXCEPTION`)

Recommended naming: `tests/test_queue_locking.py`, `tests/test_item_transitions.py`.

## Commit & Pull Request Guidelines
This repo currently has no commit history; use a consistent convention from the start:

- Commit messages in imperative mood (`Implement lock-next-item endpoint`)
- Keep commits focused (schema/model changes separate from refactors when possible)
- PRs should include: behavior summary, API changes, manual test steps, and sample requests/responses
- Note any MariaDB schema-impacting changes clearly
