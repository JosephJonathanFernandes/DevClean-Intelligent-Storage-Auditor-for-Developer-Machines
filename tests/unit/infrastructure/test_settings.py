from devclean.infrastructure.config.settings import Settings


def test_apply_toml_reads_auto_exclude_system_dirs():
    settings = Settings()

    Settings._apply_toml(settings, {"scan": {"auto_exclude_system_dirs": False}})

    assert settings.scan.auto_exclude_system_dirs is False


def test_apply_toml_defaults_auto_exclude_to_true():
    settings = Settings()

    Settings._apply_toml(settings, {"scan": {"exclude": [".git"]}})

    assert settings.scan.auto_exclude_system_dirs is True
    assert settings.scan.exclude == [".git"]
