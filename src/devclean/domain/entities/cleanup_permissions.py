from dataclasses import dataclass, field


@dataclass(frozen=True)
class CleanupPermissions:
    """Permissions and system states required for a cleanup action."""

    requires_admin: bool = False
    requires_process_shutdown: tuple[str, ...] = field(default_factory=tuple)
