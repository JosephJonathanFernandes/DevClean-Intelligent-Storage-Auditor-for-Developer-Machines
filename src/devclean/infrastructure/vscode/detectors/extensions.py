from collections.abc import Iterable

from devclean.domain.entities.audit_item import AuditItem
from devclean.domain.entities.scan_context import ScanContext
from devclean.domain.enums.category import Category
from devclean.domain.enums.confidence_level import ConfidenceLevel
from devclean.domain.enums.risk_level import RiskLevel
from devclean.domain.services.detector import Detector
from devclean.infrastructure.filesystem.size import calculate_directory_size


class ExtensionsDetector(Detector):
    @property
    def name(self) -> str:
        return "vscode_extensions"

    def detect(self, context: ScanContext) -> Iterable[AuditItem]:
        extensions_dir = context.services.paths.user_profile / ".vscode" / "extensions"

        try:
            if not extensions_dir.exists() or not extensions_dir.is_dir():
                return

            if context.cancelled():
                return

            size = calculate_directory_size(extensions_dir, context.cancelled)

            if size > 0:
                yield AuditItem(
                    path=extensions_dir,
                    size_bytes=size,
                    category=Category.PROJECT_DEPENDENCY,
                    risk_level=RiskLevel.LOW,
                    description="VS Code extensions (reinstallable from marketplace)",
                    confidence=ConfidenceLevel.VERIFIED,
                    is_reclaimable=True,
                )
        except (PermissionError, FileNotFoundError):
            return
