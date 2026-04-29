.PHONY: help install dev test lint build up down logs logs-jira shell shell-jira clean

help:
	@echo "Targets:"
	@echo "  install     - install runtime deps into current env"
	@echo "  dev         - install runtime + dev deps"
	@echo "  test        - run pytest"
	@echo "  lint        - run ruff"
	@echo "  build       - docker compose build"
	@echo "  up          - docker compose up -d (both confluence-mcp and jira-mcp)"
	@echo "  down        - docker compose down"
	@echo "  logs        - tail confluence-mcp container logs"
	@echo "  logs-jira   - tail jira-mcp container logs"
	@echo "  shell       - open a shell in confluence-mcp"
	@echo "  shell-jira  - open a shell in jira-mcp"
	@echo "  clean       - remove caches and build artifacts"

install:
	pip install .

dev:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check .

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f confluence-mcp

logs-jira:
	docker compose logs -f jira-mcp

shell:
	docker compose exec confluence-mcp /bin/bash

shell-jira:
	docker compose exec jira-mcp /bin/bash

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache .mypy_cache
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
