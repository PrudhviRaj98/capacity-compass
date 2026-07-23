PYTHON_BOOTSTRAP ?= python3
VENV ?= .venv
PYTHON := $(VENV)/bin/python

.PHONY: help install data api web test lint audit build clean

help:
	@grep -E '^[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install:  ## Install backend and frontend dependencies
	$(PYTHON_BOOTSTRAP) -m venv $(VENV)
	$(PYTHON) -m pip install --upgrade "pip==26.1.2"
	$(PYTHON) -m pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

data:  ## Build the read model from the CSV extracts
	$(PYTHON) -m etl.build_db

api:  ## Run the API on :8000
	$(PYTHON) -m uvicorn backend.app.main:app --reload --port 8000

web:  ## Run the frontend on :5173
	cd frontend && npm run dev

test:  ## Run every test
	$(PYTHON) -m pytest
	cd frontend && npm run test

lint:  ## Lint and type-check
	$(PYTHON) -m ruff check .
	cd frontend && npm run lint
	cd frontend && npm run typecheck

audit:  ## Check dependencies against vulnerability databases
	$(PYTHON) -m pip_audit --local
	cd frontend && npm audit

build:  ## Produce the production frontend bundle
	cd frontend && npm run build

clean:  ## Remove build artifacts
	rm -rf backend/capacity.db frontend/dist .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
