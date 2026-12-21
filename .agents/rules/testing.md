---
trigger: glob
globs:
  - "tests/**/*.py"
---

# Testing Rules

Layout:
- `tests/unit/` - fast, isolated (mirrors `src/devclean` layers)
- `tests/integration/` - executor safety, scan use case, streaming
- `tests/property/` - Hypothesis invariants
- `tests/benchmarks/` - pytest-benchmark (skipped by default via `--benchmark-skip`)

## Conventions

- Mirror the source path: a test for `presentation/cli/main.py` goes in `tests/unit/presentation/`.
- Use `tmp_path`; never touch the real user profile, caches, or trash. When a detector reads `Path.home()`, monkeypatch it.
- Reuse `MockPlatformServices` from `tests/unit/infrastructure/test_python_detectors.py` for `ScanContext.services`.
- Every analyzer must satisfy the contract suite in `tests/unit/infrastructure/analyzer_contract.py`.
- Use Hypothesis for aggregation/size invariants, not for I/O-heavy code.
- Snapshots (`syrupy`) must change intentionally. Inspect the diff, then `pytest <file> --snapshot-update`.
- Keep tests deterministic: no network, no wall-clock dependence, no ordering assumptions beyond the documented `(category, path, size)` sort.

## Verify

`pytest` for the full suite, or `pytest tests/unit -q -p no:cacheprovider -o addopts=` while iterating.
