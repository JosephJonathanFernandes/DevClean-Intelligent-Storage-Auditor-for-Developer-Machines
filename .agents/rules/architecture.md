---
trigger: glob
globs:
  - "src/devclean/**/*.py"
---

# Architecture Rules

Layer order (top imports bottom only):

1. `presentation` - Typer CLI, presenter, progress, HTML report
2. `infrastructure` - analyzers/detectors, cleanup executor, platform services, config, logging
3. `application` - analyzer pipeline/registry, scan use case, recommendation engine, planner, event bus, reporting
4. `domain` - entities, enums, events, repository/service interfaces

Enforced by `lint-imports` (`[tool.importlinter]` in `pyproject.toml`).

## Placement

- New filesystem discovery -> `infrastructure/<tool>/` (analyzer + detectors).
- New policy or orchestration -> `application/`.
- New data shape or interface -> `domain/entities`, `domain/enums`, or `domain/services`.
- New user-facing output -> `presentation/`.

## Never

- Never import `infrastructure` from `application` or `domain`, or `application` from `domain`.
- Never do filesystem, network, or subprocess I/O in `domain`; depend on interfaces such as `PlatformServices` and `Detector`.
- Never reach from a detector into the CLI or config globals; everything arrives through `ScanContext`.

Run `lint-imports` after moving or adding imports.
