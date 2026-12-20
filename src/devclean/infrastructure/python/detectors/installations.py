import re
from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class InstallationDetector(Detector):
    @property
    def name(self) -> str:
        return "python_installations"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        installations = self._find_installations(context)

        # Yield all installations and flag duplicates
        for version, paths in installations.items():
            if context.cancelled():
                break

            # Sort paths to keep standard locations as the "primary" and others as duplicates
            # A simple heuristic: shortest path is primary
            sorted_paths = sorted(paths, key=lambda p: len(str(p)))
            primary = sorted_paths[0]

            for path in sorted_paths:
                yield self._build_item(path, version, primary, context)

    def _candidate_paths(self, context: ScanContext) -> list[Path | None]:
        paths = context.services.paths
        return [
            paths.local_app_data / "Programs" / "Python",
            paths.windows_apps,
            paths.program_files / "Python",
            paths.program_files_x86 / "Python" if paths.program_files_x86 else None,
            paths.user_profile / ".pyenv" / "pyenv-win" / "versions",
            paths.user_profile / ".rye" / "py",
        ]

    def _find_installations(self, context: ScanContext) -> dict[str, list[Path]]:
        # Track versions to find duplicates
        installations: dict[str, list[Path]] = {}

        for base_path in self._candidate_paths(context):
            if not base_path or not base_path.exists() or context.cancelled():
                continue

            try:
                for item in base_path.iterdir():
                    if not item.is_dir():
                        continue

                    # Basic check if it's a python installation
                    if (item / "python.exe").exists() or (item / "python").exists():
                        version = self._guess_version(item)
                        installations.setdefault(version, []).append(item)
            except (PermissionError, FileNotFoundError):
                continue

        return installations

    def _build_item(self, path: Path, version: str, primary: Path, context: ScanContext) -> AuditItem:
        is_duplicate = path != primary
        size = calculate_directory_size(path, context.cancelled)

        explanation = f"Python {version} installation."
        title = "Uninstall Python"
        confidence = ConfidenceLevel.VERIFIED

        if is_duplicate:
            explanation = f"Potential duplicate of Python {version} located at {primary}."
            title = "Remove duplicate Python installation"
            confidence = ConfidenceLevel.PROBABLE

        return AuditItem(
            path=path,
            size_bytes=size,
            category=Category.UNKNOWN,  # No dedicated Python installation category yet
            risk_level=RiskLevel.HIGH,
            description=f"Python {version} Installation",
            confidence=confidence,
            is_reclaimable=is_duplicate,  # Only mark duplicates as reclaimable by default
            metadata={
                "version": version,
                "title": title,
                "explanation": explanation,
                "is_duplicate": is_duplicate,
                "primary_path": str(primary) if is_duplicate else "",
            },
        )

    def _guess_version(self, path: Path) -> str:
        # Very simple heuristic: look at the folder name
        name = path.name.lower()
        # e.g. Python311 -> 3.11
        match = re.search(r"python(\d)(\d+)", name)
        if match:
            return f"{match.group(1)}.{match.group(2)}"

        # e.g. 3.11.2
        match = re.search(r"(\d+\.\d+\.\d+)", name)
        if match:
            return match.group(1)

        return "Unknown Version"
