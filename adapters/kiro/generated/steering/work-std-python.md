---
inclusion: fileMatch
fileMatchPattern: ["**/*.py", "**/pyproject.toml"]
---

# Python standards

- Manage projects and dependencies with `uv` (`pyproject.toml` + `uv.lock`), unless the
  repo already uses something else. Single-file scripts may use inline script metadata and `uv run`.
- Lint and format with `ruff` (`uv run ruff check .` and `uv run ruff format --check .`).
- Type hints on public functions; `argparse` for CLIs; `logging`, not `print`, for diagnostics.
- Scripts must be safe to re-run (idempotent) and exit non-zero on failure, so cron,
  schedulers and CI can rely on them.
- Tests with `pytest` under `tests/`; at least a smoke test per script or module.
- AWS from Python: `boto3` with the default credential chain (profile/SSO); never
  hard-code keys, account IDs or regions.
