from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class XcodeDerivedDataDetector(Detector):
    @property
    def name(self) -> str:
        return "xcode_derived_data"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        derived_data = (
            context.services.paths.user_profile
            / "Library"
            / "Developer"
            / "Xcode"
            / "DerivedData"
        )

        try:
            if not derived_data.exists() or not derived_data.is_dir():
                return

            if context.cancelled():
                return

            size = calculate_directory_size(derived_data, context.cancelled)

            if size > 0:
                yield AuditItem(
                    path=derived_data,
                    size_bytes=size,
                    category=Category.BUILD_ARTIFACT,
                    risk_level=RiskLevel.SAFE,
                    description="Xcode DerivedData build cache",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                )
        except (PermissionError, FileNotFoundError):
            return
