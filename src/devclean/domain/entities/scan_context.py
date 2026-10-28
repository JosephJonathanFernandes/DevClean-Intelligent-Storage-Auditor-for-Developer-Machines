from collections.abc import Callable
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from devclean.domain.enums.platform import Platform
from devclean.domain.services.platform_services import PlatformServices


@dataclass(frozen=True)
class ScanSettings:
    """Configuration for the scan operation."""
    exclude_patterns: tuple[str, ...] = ()
    include_hidden: bool = False
    follow_symlinks: bool = False

    def is_excluded(self, path: Path) -> bool:
        """Check if a path matches any exclude glob pattern."""
        if not self.exclude_patterns:
            return False
        name = path.name
        for pattern in self.exclude_patterns:
            if fnmatch(name, pattern):
                return True
            # Also match against the full relative path if pattern contains separators
            if "/" in pattern or "\\" in pattern:
                try:
                    rel = str(path)
                    if fnmatch(rel, pattern):
                        return True
                except Exception:
                    pass
        return False

    def is_excluded_dir(self, path: Path) -> bool:
        """Check if a directory should be excluded (pruned from traversal)."""
        return self.is_excluded(path)

@dataclass(frozen=True)
class ScanContext:
    """Explicit context provided to analyzers to avoid global state dependencies."""
    root_paths: tuple[Path, ...]
    settings: ScanSettings
    platform: Platform
    services: PlatformServices

    # Cancellation token: analyzers should check this periodically and return if True.
    cancelled: Callable[[], bool]
