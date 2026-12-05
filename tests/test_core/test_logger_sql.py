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


def test_console_stream_writes_turkish_text_on_a_legacy_code_page_without_losing_the_line():
    import io

    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")  # Windows'ta yonlendirilen konsolun varsayilani
    logger_module._console_stream(stream).write("İçerik şöyle: ğüöç ✓\n")
    stream.flush()

    assert raw.getvalue().decode("utf-8") == "İçerik şöyle: ğüöç ✓\n"


def test_console_stream_tolerates_a_missing_stdout(monkeypatch):
    monkeypatch.setattr(logger_module.sys, "stdout", None)  # paketli pencereli uygulama / pythonw

    assert logger_module._console_stream() is None
    plain = object()
    assert logger_module._console_stream(plain) is plain  # reconfigure'u olmayan akis oldugu gibi kalir


def test_tests_never_write_to_the_real_app_log():
    """Testlerin bilerek urettigi hatalar ("ag yok" vb.) kullanicinin gercek %APPDATA%\PKM\app.log'una dusmesin."""
    from pathlib import Path

    from core.paths import user_data_dir

    real_dir = user_data_dir().resolve()
    log_file = Path(logger_module._file_handler.baseFilename).resolve()

    assert real_dir not in log_file.parents
