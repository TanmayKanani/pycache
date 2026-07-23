# Release Checklist

## Code and metadata

- [ ] Update `__version__` and `project.version` together.
- [ ] Update `CHANGELOG.md`.
- [ ] Confirm author, repository and issue URLs.
- [ ] Confirm the distribution name is available before the first upload.
- [ ] Remove generated databases, benchmark JSON and local build files.

## Validation

```bash
ruff check src tests benchmarks examples
mypy src/pycache
pytest --cov=pycache --cov-report=term-missing --cov-fail-under=90
python -m build
python -m twine check dist/*
python benchmarks/benchmark.py --quick
```

- [ ] Install the wheel into a fresh virtual environment.
- [ ] Run a cache smoke test from the installed wheel.
- [ ] Confirm source distribution includes `py.typed`, tests and documentation.
- [ ] Confirm GitHub Actions is green on Python 3.10–3.13.

## Publishing

- [ ] Configure a PyPI Trusted Publisher for the GitHub release environment.
- [ ] Create and push tag `vX.Y.Z`.
- [ ] Approve the protected `pypi` environment if configured.
- [ ] Verify `pip install pycache==X.Y.Z` in a fresh environment.
- [ ] Create GitHub release notes from the changelog.
