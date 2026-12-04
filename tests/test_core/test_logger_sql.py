import logging

import core.logger as logger_module


def _configure(monkeypatch, **overrides):
    for key, value in overrides.items():
        monkeypatch.setattr(logger_module.settings, key, value)
    logger_module._configure_sqlalchemy_logging(logging.NullHandler())
    return logging.getLogger("sqlalchemy.engine").level


def test_sql_parameters_not_logged_by_default_even_in_development(monkeypatch):
    """SQL INSERT parametreleri kaynak icerigini (LinkedIn gonderi metni dahil) app.log'a yazar."""
    assert _configure(monkeypatch, APP_ENV="development", SQL_LOG=False) == logging.WARNING


def test_sql_logging_only_when_explicitly_enabled(monkeypatch):
    assert _configure(monkeypatch, APP_ENV="production", SQL_LOG=True) == logging.INFO
