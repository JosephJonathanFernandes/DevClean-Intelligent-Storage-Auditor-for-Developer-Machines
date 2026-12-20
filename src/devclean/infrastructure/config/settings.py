import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib  # type: ignore[import-not-found]


class ValidationError(Exception):
    """Raised when configuration validation fails."""


VALID_POLICIES = ("conservative", "balanced", "aggressive")
VALID_FORMATS = ("html", "json")


@dataclass
class ScanSettings:
    exclude: list[str] = field(default_factory=list)
    exclude_globs: list[str] = field(default_factory=list)
    auto_exclude_system_dirs: bool = True


@dataclass
class CleanupSettings:
    policy: str = "balanced"


@dataclass
class ReportSettings:
    default_format: str = "html"


@dataclass
class Settings:
    scan: ScanSettings = field(default_factory=ScanSettings)
    cleanup: CleanupSettings = field(default_factory=CleanupSettings)
    reports: ReportSettings = field(default_factory=ReportSettings)
    config_path: Path | None = None
    profiles: dict[str, dict] = field(default_factory=dict)

    def validate(self) -> None:
        """Validate the current settings.

        Raises:
            ValidationError: If any setting is invalid, with a clear message
                describing each problem found.
        """
        errors: list[str] = []

        for index, pattern in enumerate(self.scan.exclude):
            if not isinstance(pattern, str) or not pattern.strip():
                errors.append(f"scan.exclude[{index}] must be a non-empty string, got {pattern!r}")

        policy = self.cleanup.policy
        if policy not in VALID_POLICIES:
            errors.append(f"cleanup.policy must be one of {VALID_POLICIES}, got {policy!r}")

        default_format = self.reports.default_format
        if default_format not in VALID_FORMATS:
            errors.append(f"reports.default_format must be one of {VALID_FORMATS}, got {default_format!r}")

        if errors:
            raise ValidationError("; ".join(errors))

    def get_profile(self, name: str) -> dict:
        """Return the profile data for ``name``.

        Returns an empty dict when no profile with that name exists. Profiles
        are loaded from ``[profile.<name>]`` sections in ``config.toml``.
        """
        return dict(self.profiles.get(name, {}))

    @classmethod
    def load(cls, config_file: Path | None = None) -> "Settings":
        """
        Layered configuration parsing:
        1. Built-in defaults (via dataclass fields)
        2. `~/.devclean/config.toml` (if exists, or custom `config_file`)
        3. Environment variables
        """
        settings = cls()
        settings.config_path = cls._resolve_config_path(config_file)

        if settings.config_path and settings.config_path.exists():
            try:
                data = cls._read_toml(settings.config_path)
            except Exception:
                # In a real app we'd log this, but we'll let it fail soft for now
                data = {}
            cls._apply_toml(settings, data)

        cls._apply_env(settings)

        settings.validate()
        return settings

    @staticmethod
    def _resolve_config_path(config_file: Path | None) -> Path | None:
        if config_file is not None:
            return config_file
        default_config = Path.home() / ".devclean" / "config.toml"
        if default_config.exists():
            return default_config
        return None

    @staticmethod
    def _read_toml(config_path: Path) -> dict[str, Any]:
        with config_path.open("rb") as f:
            data: dict[str, Any] = tomllib.load(f)
            return data

    @classmethod
    def _apply_toml(cls, settings: "Settings", data: dict) -> None:
        if "scan" in data:
            settings.scan.exclude = data["scan"].get("exclude", settings.scan.exclude)
            settings.scan.exclude_globs = data["scan"].get("exclude_globs", settings.scan.exclude_globs)
            settings.scan.auto_exclude_system_dirs = data["scan"].get(
                "auto_exclude_system_dirs", settings.scan.auto_exclude_system_dirs
            )
        if "cleanup" in data:
            settings.cleanup.policy = data["cleanup"].get("policy", settings.cleanup.policy)
        if "reports" in data:
            settings.reports.default_format = data["reports"].get("default_format", settings.reports.default_format)
        if "profile" in data and isinstance(data["profile"], dict):
            # [profile.<name>] sections in config.toml
            settings.profiles = dict(data["profile"])

    @classmethod
    def _apply_env(cls, settings: "Settings") -> None:
        # Load from Environment Variables
        env_exclude = os.getenv("DEVCLEAN_EXCLUDE")
        if env_exclude is not None:
            # e.g. "node_modules,.git"
            settings.scan.exclude = [x.strip() for x in env_exclude.split(",") if x.strip()]

        env_exclude_globs = os.getenv("DEVCLEAN_EXCLUDE_GLOBS")
        if env_exclude_globs is not None:
            # e.g. "*.log,*.tmp,temp/*"
            settings.scan.exclude_globs = [x.strip() for x in env_exclude_globs.split(",") if x.strip()]

        env_auto_exclude = os.getenv("DEVCLEAN_AUTO_EXCLUDE_SYSTEM_DIRS")
        if env_auto_exclude is not None:
            settings.scan.auto_exclude_system_dirs = env_auto_exclude.strip().lower() not in ("0", "false", "no")

        env_policy = os.getenv("DEVCLEAN_POLICY")
        if env_policy:
            settings.cleanup.policy = env_policy
