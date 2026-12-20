import shutil
import time
from pathlib import Path
from typing import Protocol

from devclean.domain.entities.cleanup_plan import CleanupAction
from devclean.domain.entities.cleanup_result import CleanupResult
from devclean.domain.enums.cleanup import RollbackStrategy


class OperationExecutor(Protocol):
    def execute(self, action: CleanupAction) -> CleanupResult:
        """Executes a specific cleanup action and returns the result."""
        ...


TRASH_ROOT = Path.home() / ".devclean" / "trash"


def _ensure_trash() -> Path:
    TRASH_ROOT.mkdir(parents=True, exist_ok=True)
    return TRASH_ROOT


def _trash_path_for(original: Path) -> Path:
    """Generate a unique trash path for an original path."""
    import uuid

    safe_name = "_".join(original.parts).replace(":", "_").replace("\\", "_").replace("/", "_")
    return TRASH_ROOT / f"{safe_name}_{uuid.uuid4().hex[:8]}"


class DeleteDirectoryExecutor:
    """Deletes directories by moving them to a trash folder for safe rollback."""

    def __init__(self, trash_root: Path | None = None):
        self.trash_root = trash_root or TRASH_ROOT
        self.trash_root.mkdir(parents=True, exist_ok=True)
        # Mapping of trash_path -> original_path for rollback
        self._trash_map: dict[Path, Path] = {}

    def execute(self, action: CleanupAction) -> CleanupResult:
        start_time = time.time()
        freed_bytes = 0
        success = True
        error_msg = None
        trash_path: Path | None = None

        try:
            for path in action.decision.recommendation.files_affected:
                if not path.exists():
                    # Idempotency: missing directory -> success
                    continue

                if not path.is_dir():
                    success = False
                    error_msg = f"Path {path} is not a directory"
                    break

                # Calculate size before moving
                from devclean.infrastructure.filesystem.size import calculate_directory_size

                freed_bytes += calculate_directory_size(path, lambda: False)

                # Move to trash instead of permanent delete
                trash_path = _trash_path_for(path)
                shutil.move(str(path), str(trash_path))
                self._trash_map[trash_path] = path

        except PermissionError as e:
            success = False
            error_msg = f"Permission denied: {e}"
        except OSError as e:
            success = False
            error_msg = f"OS error: {e}"

        duration_ms = (time.time() - start_time) * 1000

        return CleanupResult(
            action_id=action.id,
            success=success,
            freed_bytes=freed_bytes if success else 0,
            duration_ms=duration_ms,
            error=error_msg,
            rollback_available=action.decision.recommendation.rollback != RollbackStrategy.NO_ROLLBACK_AVAILABLE,
        )

    def get_trash_map(self) -> dict[Path, Path]:
        """Returns the mapping of trash paths to original paths."""
        return dict(self._trash_map)
