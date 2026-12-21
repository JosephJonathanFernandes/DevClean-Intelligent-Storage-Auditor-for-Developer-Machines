---
name: run-quality-gates
description: Run and interpret DevClean's CI gates (ruff, mypy, import-linter, pytest). Use when code is ready to verify, when CI fails, or before committing.
---

# Run Quality Gates

Run the same checks CI uses (`.github/workflows/ci.yml`) and `.pre-commit-config.yaml`.

## Steps

1. Install the dev environment if imports fail:
   `python -m pip install -e ".[dev]"`
2. Lint: `ruff check src/ tests/`
   - Auto-fix safe issues with `ruff check --fix .`, then review the diff.
3. Formatting: `ruff format --check src/ tests/`
   - Fix with `ruff format src tests`.
4. Typecheck: `mypy src/`
   - Do not silence errors with `# type: ignore` unless the alternative is unsound.
5. Architecture: `lint-imports`
   - A broken contract means an import points upward. Move logic down a layer or invert the dependency.
6. Tests: `pytest`
   - Fast iteration: `pytest tests/unit -q -p no:cacheprovider -o addopts=`
   - Single file: `pytest tests/unit/presentation/test_cli_commands.py -q -o addopts=`
7. Optional pre-commit run: `pre-commit run --all-files`

## Interpreting failures

- Snapshot mismatch (`syrupy`): inspect the diff before updating. Update only when the change is intended:
  `pytest <file> --snapshot-update`, then rerun the full suite.
- Coverage is reported, not enforced; do not delete tests to make output shorter.
- If a gate passes locally but fails in CI, compare Python version (3.10-3.13 matrix) and OS (Windows/macOS/Linux) behavior.

## Done criteria

All of: ruff check, ruff format --check, mypy, lint-imports, pytest.
