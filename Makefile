.PHONY: setup install test lint format clean

setup:
	python3 -m venv .venv
	. .venv/bin/activate && pip install -e ".[dev]" && pre-commit install

install:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check src tests
	mypy src

format:
	black src tests
	ruff check --fix src tests

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} +
