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


class GoModuleCacheDetector(Detector):
    """Detects Go module cache and build cache."""

    @property
    def name(self) -> str:
        return "go_module_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        candidates = []

        # GOPATH/pkg/mod
        gopath = context.services.env.get("GOPATH")
        if gopath:
            candidates.append(Path(gopath) / "pkg" / "mod")

        # Default Go module cache locations
        home = Path.home()
        candidates.append(home / "go" / "pkg" / "mod")
        candidates.append(home / ".cache" / "go-build")
        candidates.append(home / "Library" / "Caches" / "go-build")  # macOS
        candidates.append(home / "AppData" / "Local" / "go-build")  # Windows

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
                        category=Category.GO_MODULE_CACHE,
                        risk_level=RiskLevel.SAFE,
                        description="Go module / build cache",
                        confidence=ConfidenceLevel.VERIFIED,
                        is_reclaimable=True,
                        metadata={"cache_type": "go"},
                    )
            except (PermissionError, FileNotFoundError):
                continue
