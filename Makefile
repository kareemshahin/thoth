.DEFAULT_GOAL := help
IMAGE ?= thoth:dev
# Ollama models behind the gateway aliases. Keep in sync with litellm/config.yaml.
CHAT_MODEL ?= qwen3:8b
EMBED_MODEL ?= nomic-embed-text
DOCS ?= examples/platform-engineering/docs
QUESTIONS ?= examples/platform-engineering/questions.toml
GATEWAY ?= http://localhost:4000
LITELLM_MASTER_KEY ?= sk-thoth-dev

.PHONY: help install run lint fmt test docker-build docker-run models up down logs gateway-check psql ingest eval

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

docker-run: ## Run thoth's container on :8000 in the foreground, with the gateway behind it
	docker compose run --rm --build --service-ports thoth

models: ## Pull the Ollama models (Ollama runs on the host)
	ollama pull $(CHAT_MODEL)
	ollama pull $(EMBED_MODEL)

up: ## Start the stack (LiteLLM gateway, thoth, Postgres, and Open WebUI) in the background
	docker compose up -d --build --wait

down: ## Stop the stack
	docker compose down

logs: ## Follow logs from the stack
	docker compose logs -f

gateway-check: ## Send one chat and one embedding request through the gateway
	curl -fsS $(GATEWAY)/v1/chat/completions -H "Authorization: Bearer $(LITELLM_MASTER_KEY)" \
	  -H "Content-Type: application/json" \
	  -d '{"model": "chat-default", "messages": [{"role": "user", "content": "Say hello in five words."}]}'
	@echo
	curl -fsS $(GATEWAY)/v1/embeddings -H "Authorization: Bearer $(LITELLM_MASTER_KEY)" \
	  -H "Content-Type: application/json" \
	  -d '{"model": "embed-default", "input": "hello"}' | head -c 200
	@echo

psql: ## Open a SQL prompt on the database
	docker compose exec postgres psql -U thoth

ingest: ## Load the docs in DOCS into the database (needs the stack up)
	uv run thoth ingest $(DOCS)

eval: ## Ask the QUESTIONS and score the answers (needs the stack up and the docs loaded)
	uv run thoth eval $(QUESTIONS)
