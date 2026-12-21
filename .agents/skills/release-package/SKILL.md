---
name: release-package
description: Cut a DevClean release (version bump, changelog, build, tag, publish). Use when preparing a new version for PyPI or GitHub.
---

# Release Package

Publishing is automated by `.github/workflows/ci.yml` and `release.yml` on `v*` tags.

## Steps

1. Bump the version in **both** places and keep them equal:
   - `pyproject.toml` -> `[project] version`
   - `src/devclean/__init__.py` -> `__version__`
2. Update `CHANGELOG.md` with the new version and user-visible changes.
3. Run the full gates (see `run-quality-gates`) and confirm `pytest` passes.
4. Build and inspect:
   ```bash
   python -m build
   ```
   Verify both a wheel and sdist land in `dist/`.
5. Update platform artifacts if the release touches them:
   - `Formula/devclean.rb` (Homebrew)
   - `manifests/devclean-cli.yaml` (winget)
   - `devclean.nuspec` (Chocolatey)
6. Commit, then tag and push:
   ```bash
   git tag vX.Y.Z
   git push origin main --tags
   ```
7. CI publishes to PyPI and creates the GitHub release with generated notes.

## Notes

- The PyPI publish requires the `PYPI_API_TOKEN` secret; do not attempt a manual upload unless asked.
- `devclean version` reads `__version__`, so a mismatch with `pyproject.toml` is a release bug.
