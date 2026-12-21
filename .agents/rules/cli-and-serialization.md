---
trigger: glob
globs:
  - "src/devclean/presentation/**/*.py"
---

# CLI and Serialization Rules

## Exit codes (`presentation/cli/exit_codes.py`)

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Execution failure |
| 2 | Validation failure |
| 3 | Cleanup actions available (used by `cleanup --preview`) |
| 4 | Permission required |

Preserve these; scripts and CI depend on them.

## Output

- Every command supports human output plus machine output where defined (`--json`, `--ndjson`).
- JSON envelopes include `schema_version` and `engine_version` (sourced from `devclean.__version__`).
- Serialize through `DevCleanJSONEncoder` (`presentation/formatters/json_encoder.py`). It must handle dataclasses, `Enum`, `UUID`, `Path`, `datetime`/`date`.
- Nothing but JSON may go to stdout in JSON mode; errors go to the console only in human mode.
- Never print secrets, full config contents, or file contents of user data.

## Typer parameters

- Use `typer.Argument(...)` / `typer.Option(...)` defaults (B008 is ignored for this file in `pyproject.toml`).
- Prefer plain defaults over `X | None` unions; older supported Typer versions cannot parse PEP 604 unions.
- Destructive operations are opt-in: preview/dry-run by default, `--yes` to skip prompts.
- The executor must keep `allowed_roots=(path,)`; never execute actions outside the scanned root.

## Presentation

Use the `ConsolePresenter` facade for tables/panels; keep Rich markup escaped when a literal string contains `[...]` (e.g. `\[scan #1]`).
