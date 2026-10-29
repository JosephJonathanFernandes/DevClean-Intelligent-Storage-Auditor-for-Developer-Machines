from collections.abc import Iterable
from pathlib import Path

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class AptCacheDetector(Detector):
    @property
    def name(self) -> str:
        return "apt_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        apt_archives = Path("/var/cache/apt/archives")

        try:
            if not apt_archives.exists() or not apt_archives.is_dir():
                return

            if context.cancelled():
                return

            size = calculate_directory_size(apt_archives, context.cancelled)

            if size > 0:
                yield AuditItem(
                    path=apt_archives,
                    size_bytes=size,
                    category=Category.SYSTEM_CACHE,
                    risk_level=RiskLevel.SAFE,
                    description="APT package archive cache",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                )
        except (PermissionError, FileNotFoundError):
            return
