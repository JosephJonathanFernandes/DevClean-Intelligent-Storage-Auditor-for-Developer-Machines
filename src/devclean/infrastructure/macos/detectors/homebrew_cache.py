from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class HomebrewCacheDetector(Detector):
    @property
    def name(self) -> str:
        return "homebrew_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        candidates = [
            context.services.paths.user_profile / "Library" / "Caches" / "Homebrew",
            # Apple Silicon Homebrew prefix
            Path("/opt/homebrew/cache"),
        ]

        try:
            for cache_dir in candidates:
                if context.cancelled():
                    return

                if not cache_dir.exists() or not cache_dir.is_dir():
                    continue

                size = calculate_directory_size(cache_dir, context.cancelled)

                if size > 0:
                    yield AuditItem(
                        path=cache_dir,
                        size_bytes=size,
                        category=Category.SYSTEM_CACHE,
                        risk_level=RiskLevel.SAFE,
                        description=f"Homebrew download cache ({cache_dir})",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                    )
        except (PermissionError, FileNotFoundError):
            return
