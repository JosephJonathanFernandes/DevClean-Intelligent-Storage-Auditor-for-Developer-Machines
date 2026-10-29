from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class ThumbnailCacheDetector(Detector):
    @property
    def name(self) -> str:
        return "thumbnail_cache"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        thumbnails = context.services.paths.user_profile / ".cache" / "thumbnails"

        try:
            if not thumbnails.exists() or not thumbnails.is_dir():
                return

            if context.cancelled():
                return

            size = calculate_directory_size(thumbnails, context.cancelled)

            if size > 0:
                yield AuditItem(
                    path=thumbnails,
                    size_bytes=size,
                    category=Category.SYSTEM_CACHE,
                    risk_level=RiskLevel.SAFE,
                    description="Thumbnail cache",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                )
        except (PermissionError, FileNotFoundError):
            return
