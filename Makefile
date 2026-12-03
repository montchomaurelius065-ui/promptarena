.PHONY: install dev mock test up down logs

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -r requirements-dev.txt

dev:
	.venv/bin/uvicorn app.main:app --reload --reload-include '*.yaml'

mock:
	PROMPTARENA_PROVIDER=mock .venv/bin/uvicorn app.main:app --reload --reload-include '*.yaml'

test:
	.venv/bin/pytest -q

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f arena
