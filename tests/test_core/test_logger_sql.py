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
    r"""Testlerin bilerek urettigi hatalar ("ag yok" vb.) kullanicinin gercek %APPDATA%\PKM\app.log'una dusmesin."""
    from pathlib import Path

    from core.paths import user_data_dir

    real_dir = user_data_dir().resolve()
    log_file = Path(logger_module._file_handler.baseFilename).resolve()

    assert real_dir not in log_file.parents


def test_build_logger_skips_console_handler_when_stdout_is_none(monkeypatch, tmp_path):
    target_logger = logging.getLogger("pkm")
    saved_handlers = list(target_logger.handlers)
    saved_level = target_logger.level
    target_logger.handlers.clear()
    log_path = tmp_path / "windowed.log"
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(logger_module._FORMATTER)
    try:
        monkeypatch.setattr(logger_module.sys, "stdout", None)
        built = logger_module._build_logger(file_handler)
        assert not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in built.handlers)
        built.warning("pencere modu uyari")
        file_handler.flush()
    finally:
        file_handler.close()
        target_logger.handlers[:] = saved_handlers
        target_logger.setLevel(saved_level)

    assert "pencere modu uyari" in log_path.read_text(encoding="utf-8")


def test_redacting_formatter_masks_telegram_token_in_message_and_traceback():
    token = "bot123456789:AAFakeSecretTokenValue1234567890"
    formatter = logger_module._RedactingFormatter("%(levelname)s | %(message)s")
    try:
        raise RuntimeError(f"istek basarisiz: https://api.telegram.org/{token}/getUpdates")
    except RuntimeError:
        import sys

        record = logging.LogRecord(
            "pkm",
            logging.ERROR,
            "test.py",
            1,
            "hata olustu: https://api.telegram.org/%s/sendMessage",
            (token,),
            sys.exc_info(),
        )

    formatted = formatter.format(record)
    assert token not in formatted
    assert "bot***" in formatted
    assert "Traceback" in formatted


def test_install_qt_message_handler_forwards_qt_messages_to_pkm_logger(qapp):
    from PySide6.QtCore import qCritical, qDebug, qInstallMessageHandler, qWarning

    records: list[logging.LogRecord] = []

    class _ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    capture = _ListHandler()
    logger_module.log.addHandler(capture)
    previous = logger_module.install_qt_message_handler()
    try:
        qDebug("qt_debug_probe")
        qWarning("qt_warn_probe")
        qCritical("qt_crit_probe")
    finally:
        qInstallMessageHandler(previous)
        logger_module.log.removeHandler(capture)

    matched = {(r.levelno, r.getMessage()) for r in records if "[Qt]" in r.getMessage()}
    assert any(lvl == logging.DEBUG and "qt_debug_probe" in msg for lvl, msg in matched)
    assert any(lvl == logging.WARNING and "qt_warn_probe" in msg for lvl, msg in matched)
    assert any(lvl == logging.ERROR and "qt_crit_probe" in msg for lvl, msg in matched)
