---
description: Run lint, formatting, typecheck, architecture, and tests
---

Run DevClean's quality gates from the repository root and report each one:

1. `ruff check src/ tests/` (fallback: `python -m ruff check src/ tests/`)
2. `ruff format --check src/ tests/` (fallback: `python -m ruff format --check src/ tests/`)
3. `mypy src/` (fallback: `python -m mypy src/`)
4. `lint-imports`
5. `pytest`

For each failure: show the relevant output, diagnose the cause, and fix only issues introduced by the current changes. Never update snapshots unless the behavior change is intended. Finish with a pass/fail table.

Optional additional scope: $ARGUMENTS
