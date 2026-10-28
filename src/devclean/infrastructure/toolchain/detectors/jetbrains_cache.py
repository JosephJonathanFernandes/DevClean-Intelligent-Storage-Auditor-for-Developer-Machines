from typing import Iterable
from pathlib import Path

from devclean.domain.services.detector import Detector
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.entities.audit_item import AuditItem

from devclean.domain.enums.category import Category
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.cleanup import RollbackStrategy, CleanupOperation
from devclean.infrastructure.filesystem.size import calculate_directory_size


class JetBrainsCacheDetector(Detector):
    """Detects JetBrains IDE caches and indexes."""

    @property
    def name(self) -> str:
        return "jetbrains_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        home = Path.home()

        # Platform-specific JetBrains cache locations
        candidates = []

        # macOS: ~/Library/Caches/JetBrains
        candidates.append(home / "Library" / "Caches" / "JetBrains")

        # Linux/Windows: ~/.cache/JetBrains or %LOCALAPPDATA%\JetBrains
        candidates.append(home / ".cache" / "JetBrains")
        candidates.append(context.services.paths.local_app_data / "JetBrains")

        for cache_path in candidates:
            if context.cancelled():
                break

            if not cache_path.exists() or not cache_path.is_dir():
                continue

            try:
                size = calculate_directory_size(cache_path, context.cancelled)

                if size > 0:
                    yield AuditItem(
                        path=cache_path,
                        size_bytes=size,
                        category=Category.JETBRAINS_CACHE,
                        risk_level=RiskLevel.LOW,
                        description="JetBrains IDE cache",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "jetbrains"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
