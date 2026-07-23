# Contributing

## Setup

```bash
git clone https://github.com/TanmayKanani/pycache.git
cd pycache
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,benchmark]"
```

## Before opening a pull request

```bash
ruff check src tests benchmarks examples
mypy src/pycache
pytest --cov=pycache --cov-report=term-missing --cov-fail-under=90
python -m build
```

## Design requirements

- Preserve the lock order: maintenance before stripe.
- Do not run user callbacks while cache locks are held.
- Keep policy objects independent of values and TTL metadata.
- Add a regression test for every concurrency or invariant fix.
- Benchmark policy changes on hit rate as well as operation throughput.
- State durability and consistency boundaries explicitly.

## Commit style

Examples:

```text
feat: add weighted capacity policy
fix: ignore stale generation read events
test: cover write-behind in-flight flush race
docs: explain store-before-memory ordering
```
