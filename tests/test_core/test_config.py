from core import config


def test_frozen_build_defaults_to_production(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    settings = config.Settings(_env_file=None)
    assert settings.APP_ENV == "production"
    assert settings.LOG_LEVEL == "INFO"


def test_source_run_defaults_to_development(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    assert config.Settings(_env_file=None).LOG_LEVEL == "DEBUG"
