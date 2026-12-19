.DEFAULT_GOAL := help
IMAGE ?= thoth:dev

.PHONY: help install run lint fmt test docker-build docker-run

help: ## Show targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

install: ## Create .venv and install deps from uv.lock
	uv sync

run: ## Run the API with auto-reload on :8000
	uv run uvicorn thoth.main:create_app --factory --reload --port 8000

lint: ## Lint and check formatting
	uv run ruff check
	uv run ruff format --check

fmt: ## Auto-fix lint issues and format
	uv run ruff check --fix
	uv run ruff format

test: ## Run tests
	uv run pytest

docker-build: ## Build the container image
	docker build -t $(IMAGE) .

docker-run: docker-build ## Run the container on :8000
	docker run --rm -p 8000:8000 --env-file .env.example $(IMAGE)
