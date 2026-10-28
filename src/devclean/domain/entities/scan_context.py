from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from devclean.domain.enums.platform import Platform
from devclean.domain.services.platform_services import PlatformServices


@dataclass(frozen=True)
class ScanSettings:
    """Configuration for the scan operation."""
    exclude_patterns: tuple[str, ...] = ()
    include_hidden: bool = False
    follow_symlinks: bool = False

@dataclass(frozen=True)
class ScanContext:
    """Explicit context provided to analyzers to avoid global state dependencies."""
    root_paths: tuple[Path, ...]
    settings: ScanSettings
    platform: Platform
    services: PlatformServices

    # Cancellation token: analyzers should check this periodically and return if True.
    cancelled: Callable[[], bool]
