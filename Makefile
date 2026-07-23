.PHONY: install test coverage lint typecheck build benchmark clean validate

install:
	python -m pip install -e ".[dev,benchmark]"

test:
	python -m pytest

coverage:
	python -m pytest --cov=pycache --cov-report=term-missing --cov-fail-under=90

lint:
	ruff check src tests benchmarks examples

typecheck:
	mypy src/pycache

build:
	python -m build

benchmark:
	python benchmarks/benchmark.py

validate: lint typecheck coverage build

clean:
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage*
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
