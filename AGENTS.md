# DevClean

Storage auditor and transactional cleanup engine for developer machines. Python 3.10+, `src/` layout, single package.

## Commands

```bash
python -m pip install -e ".[dev]"   # install (setuptools, not poetry)
ruff check src/ tests/             # lint
ruff format --check src/ tests/     # formatting
mypy src/                          # typecheck
lint-imports                       # architecture boundaries
pytest                             # unit + integration (coverage, benchmarks skipped)
pytest tests                       # also property tests; benchmarks skipped
pytest tests/unit -q -p no:cacheprovider -o addopts=   # fast subset
pre-commit run --all-files          # all configured hooks
python -m build                    # package
```

If a tool isn't on `PATH`, use `python -m ruff` / `python -m mypy`.

CI runs Python 3.10-3.13 on Windows, macOS, and Linux: keep code version- and platform-neutral.

## Architecture

Clean/hexagonal layering, enforced by `import-linter`:

```
presentation  -> CLI, presenter, progress, HTML report
infrastructure-> analyzers/detectors, executor, platform services, config
application   -> pipeline, registry, use cases, recommendation engine, planner
domain        -> entities, enums, events, service interfaces (no I/O)
```

Imports may only point downward (`presentation` -> `infrastructure` -> `application` -> `domain`).

## Invariants

- Analyzers are strictly read-only and filesystem-first. Never shell out to `docker`, `wsl`, `git`, etc. during a scan.
- Use `ScanContext.services` (`PlatformServices`) for paths, filesystem, clock, and environment; never hardcode OS paths.
- Check `context.cancelled()` during long traversals.
- Analyzers must yield deterministically sorted items: `(category.value, str(path), -size_bytes)`.
- Scanning is dry-run by default; only `CleanupExecutor` mutates disk, and it is restricted to `allowed_roots`.
- A new built-in analyzer must be registered in three places: `[project.entry-points."devclean.analyzers"]` in `pyproject.toml`, `main._build_pipeline`, and `_build_use_case` in `src/devclean/__init__.py`.
- The version lives in two places and must stay in sync: `pyproject.toml` and `__version__` in `src/devclean/__init__.py`.

## Gotchas

- `README.md` says `poetry install`; the project is setuptools-based. Use `pip install -e ".[dev]"`.
- `docs/plugins.md` describes an older analyzer interface. The real one is `metadata` + `scan(context)` in `domain/services/analyzer.py`.
- `.env.example` lists variables the code does not read. Actual env vars: `DEVCLEAN_EXCLUDE`, `DEVCLEAN_EXCLUDE_GLOBS`, `DEVCLEAN_POLICY`, `DEVCLEAN_AUTO_EXCLUDE_SYSTEM_DIRS`.
- Config lives at `~/.devclean/config.toml`; generate it with `devclean config-init`.
- Snapshot tests must be updated deliberately (`pytest --snapshot-update`), never blindly.
- CLI exit codes are contractual; see `.agents/rules/cli-and-serialization.md`.
