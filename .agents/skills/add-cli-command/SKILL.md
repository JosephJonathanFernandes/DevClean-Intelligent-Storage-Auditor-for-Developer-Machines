---
name: add-cli-command
description: Add or change a Typer CLI command in DevClean, including JSON/NDJSON output, exit codes, presenter output, and tests. Use when adding a user-facing command, flag, or machine-readable output mode.
---

# Add a CLI Command

All commands live in `src/devclean/presentation/cli/main.py` and are exposed by `app = typer.Typer(...)`.

## Steps

1. Read a nearby command (`scan`, `cleanup`, or `report`) and the supporting modules:
   - `presentation/cli/exit_codes.py`
   - `presentation/cli/presenter.py`
   - `presentation/cli/progress.py`
   - `presentation/formatters/json_encoder.py`
2. Add the command with `@app.command()` and a `-> None` return annotation:
   ```python
   @app.command()
   def my_command(
       path: Path = typer.Argument(Path.home(), help="The root path to scan"),
       json_fmt: bool = typer.Option(False, "--json", help="Output machine-readable JSON"),
   ) -> None:
       try:
           ...
           raise typer.Exit(code=ExitCode.SUCCESS)
       except typer.Exit:
           raise
       except Exception as e:
           presenter.console.print(f"[bold red]My command failed: {e}[/bold red]")
           raise typer.Exit(code=ExitCode.EXECUTION_FAILURE) from e
   ```
3. Reuse the existing plumbing instead of duplicating it:
   - `_install_signal_handlers(cancel_token)` for long scans.
   - `_run_scan(path, event_bus, progress, cancel_token, show_progress)` for scanning.
   - `_handle_json_output(data, json_fmt, ndjson_fmt)` for `--json` / `--ndjson` (it adds `schema_version` and `engine_version`).
   - `_resolve_policy` / `CleanupPlanner` / `RecommendationEngine` for cleanup commands.
   - `_execute_selected_actions(..., assume_yes)` for execution; `--yes` skips prompts.
4. Respect the exit codes: `0` success, `1` execution failure, `2` validation, `3` cleanup actions available, `4` permission required.
5. Typer compatibility (`pyproject.toml` allows `typer>=0.9`):
   - Avoid `X | None` parameter annotations; use plain defaults such as `str = typer.Option("", ...)`.
   - Keep `typer.Argument` / `typer.Option` in defaults (B008 is ignored for this file).
6. Present human output through `ConsolePresenter`; escape literal brackets in Rich markup (`\[scan #1]`).
7. Add tests in `tests/unit/presentation/test_cli_commands.py` using `CliRunner`:
   - Monkeypatch `main._run_scan` to return a fake `ScanResult`.
   - Assert exit codes, plain output, and JSON/NDJSON payloads.
   - For execution paths, monkeypatch `main._execute_selected_actions` or `main.CleanupExecutor`.
8. Document user-facing commands or flags in `README.md`.
9. Run the gates (see `run-quality-gates`), especially `mypy src/` and `pytest tests/unit/presentation`.

## Don't

- Don't print non-JSON text to stdout in `--json` mode.
- Don't add a destructive default; require `--yes` or an interactive confirmation.
- Don't execute cleanup outside `allowed_roots`.
