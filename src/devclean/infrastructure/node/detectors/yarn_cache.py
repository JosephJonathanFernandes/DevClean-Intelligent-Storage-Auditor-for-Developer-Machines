from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class YarnCacheDetector(Detector):
    """Detects Yarn cache directories."""

    @property
    def name(self) -> str:
        return "yarn_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        candidates = []

        yarn_cache_env = context.services.env.get("YARN_CACHE_FOLDER")
        if yarn_cache_env:
            candidates.append(Path(yarn_cache_env))

        # Platform defaults
        candidates.append(Path.home() / ".cache" / "yarn")
        candidates.append(Path.home() / "AppData" / "Local" / "Yarn" / "cache")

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
                        category=Category.YARN_CACHE,
                        risk_level=RiskLevel.SAFE,
                        description="Yarn package cache",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "yarn"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
