import os
from datetime import datetime
from pathlib import Path

import pytest

from devclean.domain.enums.platform import Platform
from devclean.infrastructure.system import platform as platform_module
from devclean.infrastructure.system.services import (
    DefaultClockService,
    DefaultEnvironmentService,
    DefaultFilesystemService,
    DefaultPathResolver,
    DefaultPlatformServices,
)


@pytest.mark.parametrize("current", [Platform.WINDOWS, Platform.MACOS, Platform.LINUX])
def test_path_resolver_branches(monkeypatch, current: Platform):
    monkeypatch.setattr("devclean.infrastructure.system.services.detect_platform", lambda: current)
    resolver = DefaultPathResolver()

    assert resolver.local_app_data
    assert resolver.roaming_app_data
    assert resolver.user_profile
    assert resolver.program_files

    if current == Platform.WINDOWS:
        assert resolver.program_files_x86 is not None
        assert resolver.windows_apps is not None
    else:
        assert resolver.program_files_x86 is None
        assert resolver.windows_apps is None


def test_path_resolver_windows_env_fallbacks(monkeypatch):
    monkeypatch.setattr("devclean.infrastructure.system.services.detect_platform", lambda: Platform.WINDOWS)
    for name in ("LOCALAPPDATA", "APPDATA", "ProgramW6432", "ProgramFiles(x86)"):
        monkeypatch.delenv(name, raising=False)

    resolver = DefaultPathResolver()

    assert resolver.local_app_data.name == "Local"
    assert resolver.roaming_app_data.name == "Roaming"
    assert str(resolver.program_files) == "C:\\Program Files"
    assert str(resolver.program_files_x86) == "C:\\Program Files (x86)"


def test_path_resolver_expand_env_vars(monkeypatch):
    monkeypatch.setenv("DEVCLEAN_TEST_VAR", "expanded")
    resolver = DefaultPathResolver()
    assert resolver.expand_env_vars("%DEVCLEAN_TEST_VAR%/x") == Path("expanded") / "x"


def test_filesystem_service(tmp_path):
    fs = DefaultFilesystemService()
    target = tmp_path / "file.txt"
    target.write_text("hello")

    assert fs.exists(target)
    assert fs.is_file(target)
    assert not fs.is_dir(target)
    assert fs.size(target) == 5
    assert isinstance(fs.modified_time(target), datetime)
    assert fs.read_text(target) == "hello"


def test_clock_and_environment_services(monkeypatch):
    monkeypatch.setenv("DEVCLEAN_TEST_ENV", "value")
    assert isinstance(DefaultClockService().now(), datetime)
    env = DefaultEnvironmentService()
    assert env.get("DEVCLEAN_TEST_ENV") == "value"
    assert env.get("DEVCLEAN_TEST_ENV_SET", "fallback") == "fallback"
    assert env.get_all()["DEVCLEAN_TEST_ENV"] == "value"


def test_default_platform_services_exposes_all_services():
    services = DefaultPlatformServices()
    assert services.paths
    assert services.fs
    assert services.clock
    assert services.env


def test_platform_helpers():
    assert isinstance(platform_module.detect_platform(), Platform)
    assert platform_module.is_windows() == (os.name == "nt")
    assert isinstance(platform_module.is_admin(), bool)
    assert platform_module.is_macos() == (platform_module._platform.system().lower() == "darwin")
    assert platform_module.is_linux() == (platform_module._platform.system().lower() == "linux")
