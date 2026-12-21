---
name: add-analyzer
description: Add a new analyzer or detector (e.g. a new cache/toolchain) to DevClean. Use when extending discovery with a new storage source, category, or plugin.
---

# Add an Analyzer

Analyzers live in `src/devclean/infrastructure/<name>/analyzer.py` with detectors in `detectors/`.

## Steps

1. Read an existing small pair for the pattern:
   - `src/devclean/infrastructure/python/analyzer.py`
   - `src/devclean/infrastructure/toolchain/detectors/rust_cargo_cache.py`
2. Create `src/devclean/infrastructure/<name>/analyzer.py`:
   - Subclass `Analyzer` and expose a `metadata` property (`AnalyzerMetadata(name=..., category=..., priority=...)`).
   - In `scan(context)`, iterate detectors, skip when `context.cancelled()`, sort each detector's items by
     `(category.value, str(path), -size_bytes)`, and yield them.
   - Isolate detector failures per detector instead of crashing the whole scan.
3. Create detectors under `detectors/`:
   - Subclass `Detector`, implement `name` and `detect(context) -> Iterable[AuditItem]`.
   - Discover paths only through `context.services.paths` / `context.services.env`; never hardcode OS paths or run subprocesses.
   - Size directories with `calculate_directory_size(path, context.cancelled)`.
   - Populate `AuditItem(path, size_bytes, category, risk_level, description, confidence, metadata=...)`.
4. Add a `Category` value in `src/devclean/domain/enums/category.py` if none fits.
5. Register the analyzer:
   - `pyproject.toml` under `[project.entry-points."devclean.analyzers"]`.
   - `main._build_pipeline` in `src/devclean/presentation/cli/main.py`.
   - `_build_use_case` in `src/devclean/__init__.py`.
6. Add a recommendation rule in `src/devclean/application/cleanup/recommendation_rules.py` if the category is new.
7. Add contract coverage: extend `tests/unit/infrastructure/test_contract_compliance.py` (suite in `analyzer_contract.py`).
8. Verify: `pytest tests/unit/infrastructure -q -o addopts=` then the full gates (see `run-quality-gates`).

## Don't

- Don't import `infrastructure` from `domain` or `application`.
- Don't mark an item `is_reclaimable=True` without a matching recommendation rule.
- Don't add platform-specific code without a non-Windows fallback.
