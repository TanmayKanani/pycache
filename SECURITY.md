# Security Policy

## Supported version

The latest released version receives security fixes.

## Reporting

Do not open a public issue for a vulnerability. Use GitHub's private security
advisory feature for the repository.

Include:

- Affected version and Python version.
- Reproduction steps or a minimal test.
- Expected impact.
- Whether untrusted input is required.

## Important boundaries

- `SQLiteStore` defaults to Python pickle. Never open a pickle-backed cache
  database supplied by an untrusted party. Select `JsonSerializer` for
  JSON-compatible untrusted data.
- Cache keys can invoke arbitrary user-defined `__hash__` and `__eq__` methods.
- Removal listeners and loader functions are application code and execute with
  the application's privileges.
- PyCache does not encrypt persisted values.
- Write-behind is not durable across process termination.
