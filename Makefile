# Lighthouse — top-level dev targets.
# Usage: `make install`, `make smoke`, `make dev`, `make capture-fixtures`, `make clean`

.PHONY: install smoke dev backend-dev frontend-dev capture-fixtures explore clean test

# Load .env into make's env so backend/frontend processes inherit secrets.
ifneq (,$(wildcard .env))
include .env
export
endif

VENV_PY = backend/.venv/bin/python

install:
	@echo "==> Installing backend deps via uv"
	cd backend && uv sync --extra dev
	cd backend && uv pip install -e . --reinstall-package lighthouse
	@echo "==> Installing frontend deps via pnpm"
	cd frontend && pnpm install
	cd . && pnpm install
	@echo "==> Done."

smoke:
	@echo "==> Backend smoke test (sandbox + OpenAI)"
	cd backend && uv run python scripts/smoke_test.py

explore:
	@echo "==> Exploring sandbox to pick demo entities"
	cd backend && uv run python scripts/explore_sandbox.py

capture-fixtures:
	@echo "==> Capturing demo fixtures from live sandbox"
	cd backend && uv run python scripts/capture_fixtures.py

backend-dev:
	cd backend && uv run uvicorn lighthouse.main:app --port $${LIGHTHOUSE_BACKEND_PORT:-8000} --reload

frontend-dev:
	cd frontend && pnpm dev

dev:
	@echo "==> Starting backend (:$${LIGHTHOUSE_BACKEND_PORT:-8000}) + frontend (:$${LIGHTHOUSE_FRONTEND_PORT:-3000})"
	pnpm dev

test:
	cd backend && uv run pytest

clean:
	rm -rf backend/.venv backend/.cache backend/.pytest_cache
	rm -rf frontend/node_modules frontend/.next
	rm -rf node_modules
