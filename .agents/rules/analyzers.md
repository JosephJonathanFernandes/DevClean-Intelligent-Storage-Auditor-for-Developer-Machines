---
trigger: glob
globs:
  - "src/devclean/infrastructure/**/analyzer.py"
  - "src/devclean/infrastructure/**/detectors/**/*.py"
  - "src/devclean/domain/services/analyzer.py"
  - "src/devclean/domain/services/detector.py"
---

# Analyzer and Detector Rules

Interfaces:
- `Analyzer` (`domain/services/analyzer.py`): `metadata` property + `scan(context) -> Iterable[AuditItem]`.
- `Detector` (`domain/services/detector.py`): `name` property + `detect(context) -> Iterable[AuditItem]`.

## Always

- Read-only discovery. No deletes, writes, renames, or subprocess calls. Docker/WSL data is read from disk, not from the CLI.
- Resolve locations via `context.services.paths` / `context.services.env` so Windows, macOS, and Linux all work.
- Check `context.cancelled()` inside loops and directory walks.
- Skip missing paths with `if not path.exists() or not path.is_dir(): continue`.
- Catch `PermissionError` / `FileNotFoundError` per candidate and keep scanning.
- Compute sizes with `calculate_directory_size(path, context.cancelled)`; pass the optional cache when scanning the same tree repeatedly.
- Sort in the analyzer's `scan` so output is deterministic: `(category.value, str(path), -size_bytes)`.
- Give every `AuditItem` an accurate `risk_level`, `confidence`, and `is_reclaimable`; only mark reclaimable when a rule can recommend it.

## Registration

Register new analyzers in the three places listed in `AGENTS.md`, then add contract-test coverage in `tests/unit/infrastructure/test_contract_compliance.py`. The `add-analyzer` skill walks through the full sequence.
