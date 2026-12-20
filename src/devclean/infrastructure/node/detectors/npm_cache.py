from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class NPMCacheDetector(Detector):
    """Detects npm cache directories."""

    @property
    def name(self) -> str:
        return "npm_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        # npm cache locations per platform
        candidates = []

        npm_cache_env = context.services.env.get("npm_config_cache")
        if npm_cache_env:
            candidates.append(Path(npm_cache_env))

        # Platform defaults
        platform_paths = context.services.paths
        if hasattr(platform_paths, "local_app_data"):
            # Windows
            candidates.append(platform_paths.local_app_data / "npm" / "_cache")
        # macOS/Linux
        candidates.append(Path.home() / ".npm" / "_cacache")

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
                        category=Category.NPM_CACHE,
                        risk_level=RiskLevel.SAFE,
                        description="npm package cache",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "npm"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
