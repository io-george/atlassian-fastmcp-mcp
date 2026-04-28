.PHONY: help install dev test lint build up down logs shell clean

help:
	@echo "Targets:"
	@echo "  install   - install runtime deps into current env"
	@echo "  dev       - install runtime + dev deps"
	@echo "  test      - run pytest"
	@echo "  lint      - run ruff"
	@echo "  build     - docker compose build"
	@echo "  up        - docker compose up -d"
	@echo "  down      - docker compose down"
	@echo "  logs      - tail container logs"
	@echo "  shell     - open a shell in the running container"
	@echo "  clean     - remove caches and build artifacts"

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

shell:
	docker compose exec confluence-mcp /bin/bash

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache .mypy_cache
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
