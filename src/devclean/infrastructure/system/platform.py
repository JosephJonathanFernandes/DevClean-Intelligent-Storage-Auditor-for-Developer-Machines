import platform as _platform

from devclean.domain.enums.platform import Platform


def detect_platform() -> Platform:
    """Detect the current operating system and return the corresponding Platform enum."""
    system = _platform.system().lower()
    if system == "windows":
        return Platform.WINDOWS
    elif system == "linux":
        return Platform.LINUX
    elif system == "darwin":
        return Platform.MACOS
    else:
        # Fallback: treat unknown platforms as Linux-like for path resolution
        return Platform.LINUX


def is_admin() -> bool:
    """Check if the current process has administrator/root privileges."""
    try:
        import os

        # Unix-like: root has uid 0
        getuid = getattr(os, "getuid", None)
        if getuid is not None:
            return bool(getuid() == 0)
    except AttributeError:
        pass
    # Windows: check via ctypes
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin() != 0)
    except (AttributeError, OSError):
        return False


def is_windows() -> bool:
    return _platform.system().lower() == "windows"


def is_macos() -> bool:
    return _platform.system().lower() == "darwin"


def is_linux() -> bool:
    return _platform.system().lower() == "linux"
