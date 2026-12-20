import os
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

from devclean.domain.services.platform_services import (
    ClockService,
    EnvironmentService,
    FilesystemService,
    PathResolver,
    PlatformServices,
)
from devclean.infrastructure.system.platform import Platform, detect_platform


class DefaultPathResolver(PathResolver):
    """Cross-platform path resolver that returns OS-appropriate special folders."""

    def __init__(self) -> None:
        self._platform = detect_platform()

    @property
    def local_app_data(self) -> Path:
        if self._platform == Platform.WINDOWS:
            return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        elif self._platform == Platform.MACOS:
            return Path.home() / "Library" / "Application Support"
        else:  # Linux
            return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))

    @property
    def roaming_app_data(self) -> Path:
        if self._platform == Platform.WINDOWS:
            return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        elif self._platform == Platform.MACOS:
            return Path.home() / "Library" / "Application Support"
        else:  # Linux
            return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))

    @property
    def user_profile(self) -> Path:
        return Path.home()

    @property
    def program_files(self) -> Path:
        if self._platform == Platform.WINDOWS:
            return Path(os.environ.get("ProgramW6432", "C:\\Program Files"))
        elif self._platform == Platform.MACOS:
            return Path("/Applications")
        else:  # Linux
            return Path("/usr/share")

    @property
    def program_files_x86(self) -> Path | None:
        if self._platform == Platform.WINDOWS:
            return Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
        return None

    @property
    def windows_apps(self) -> Path | None:
        if self._platform == Platform.WINDOWS:
            return self.local_app_data / "Microsoft" / "WindowsApps"
        return None

    def expand_env_vars(self, path: str) -> Path:
        return Path(os.path.expandvars(path))


class DefaultFilesystemService(FilesystemService):
    def exists(self, path: Path) -> bool:
        return path.exists()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def is_dir(self, path: Path) -> bool:
        return path.is_dir()

    def size(self, path: Path) -> int:
        return path.stat().st_size

    def modified_time(self, path: Path) -> datetime:
        return datetime.fromtimestamp(path.stat().st_mtime)

    def read_text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class DefaultClockService(ClockService):
    def now(self) -> datetime:
        return datetime.now()


class DefaultEnvironmentService(EnvironmentService):
    def get(self, key: str, default: str | None = None) -> str | None:
        return os.environ.get(key, default)

    def get_all(self) -> Mapping[str, str]:
        return dict(os.environ)


class DefaultPlatformServices(PlatformServices):
    def __init__(self) -> None:
        self._paths = DefaultPathResolver()
        self._fs = DefaultFilesystemService()
        self._clock = DefaultClockService()
        self._env = DefaultEnvironmentService()

    @property
    def paths(self) -> PathResolver:
        return self._paths

    @property
    def fs(self) -> FilesystemService:
        return self._fs

    @property
    def clock(self) -> ClockService:
        return self._clock

    @property
    def env(self) -> EnvironmentService:
        return self._env
