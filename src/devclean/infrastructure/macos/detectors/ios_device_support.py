from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class IOSDeviceSupportDetector(Detector):
    @property
    def name(self) -> str:
        return "ios_device_support"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        device_support = (
            context.services.paths.user_profile
            / "Library"
            / "Developer"
            / "CoreSimulator"
            / "Devices"
        )

        try:
            if not device_support.exists() or not device_support.is_dir():
                return

            if context.cancelled():
                return

            size = calculate_directory_size(device_support, context.cancelled)

            if size > 0:
                yield AuditItem(
                    path=device_support,
                    size_bytes=size,
                    category=Category.SYSTEM_CACHE,
                    risk_level=RiskLevel.LOW,
                    description="iOS device support files (re-downloadable from Apple)",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                )
        except (PermissionError, FileNotFoundError):
            return
