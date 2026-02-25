COMPOSE ?= docker compose

.PHONY: up up-d down logs api-dev

up:
	$(COMPOSE) up --build

up-d:
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f api db

api-dev:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

