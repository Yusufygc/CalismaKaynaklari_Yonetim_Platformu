"""`main.py` icindeki global hata kancalari, faulthandler ve headless Telegram akisi."""
import faulthandler
import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import main as main_mod


def test_install_global_exception_hook_logs_and_delegates(monkeypatch):
    orig_sys = sys.excepthook
    orig_thread = threading.excepthook
    sys_calls = []
    thread_calls = []
    critical_calls = []
    monkeypatch.setattr(sys, "__excepthook__", lambda *a: sys_calls.append(a))
    monkeypatch.setattr(threading, "__excepthook__", lambda a: thread_calls.append(a))
    monkeypatch.setattr(main_mod.log, "critical", lambda *a, **kw: critical_calls.append((a, kw)))
    try:
        main_mod._install_global_exception_hook()
        err = RuntimeError("ana thread hatasi")
        sys.excepthook(RuntimeError, err, None)
        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)

        args = SimpleNamespace(
            exc_type=ValueError,
            exc_value=ValueError("arka plan"),
            exc_traceback=None,
            thread=SimpleNamespace(name="Worker-1"),
        )
        threading.excepthook(args)
        exit_args = SimpleNamespace(
            exc_type=SystemExit,
            exc_value=SystemExit(0),
            exc_traceback=None,
            thread=SimpleNamespace(name="Worker-2"),
        )
        threading.excepthook(exit_args)
    finally:
        sys.excepthook = orig_sys
        threading.excepthook = orig_thread

    assert len(sys_calls) == 2
    assert len(thread_calls) == 2
    assert len(critical_calls) == 2
    assert "Worker-1" in str(critical_calls[1][0])


def test_enable_faulthandler_creates_crash_log_and_handles_oserror(tmp_path, monkeypatch):
    crash_log = tmp_path / "crash.log"
    saved_handle = main_mod._FAULT_LOG_HANDLE
    main_mod._FAULT_LOG_HANDLE = None
    try:
        result = main_mod._enable_faulthandler(crash_log)
        assert result == crash_log
        assert crash_log.exists()
        assert faulthandler.is_enabled()

        warnings = []
        monkeypatch.setattr(main_mod.log, "warning", lambda *a, **kw: warnings.append(a))
        bad_path = tmp_path / "dosya"
        bad_path.write_text("engel", encoding="utf-8")
        assert main_mod._enable_faulthandler(bad_path / "crash.log") is None
        assert len(warnings) == 1
    finally:
        faulthandler.disable()
        if main_mod._FAULT_LOG_HANDLE is not None:
            main_mod._FAULT_LOG_HANDLE.close()
        main_mod._FAULT_LOG_HANDLE = saved_handle


def _patch_headless_deps(monkeypatch, tmp_path, *, send_ok=False, lock_obj=None, sync_exc=None):
    monkeypatch.setattr(main_mod, "_install_runtime_diagnostics", lambda: None)
    monkeypatch.setattr(main_mod, "QCoreApplication", lambda argv: None)
    monkeypatch.setattr(main_mod, "send_message", lambda *a: send_ok)
    monkeypatch.setattr(main_mod, "user_data_dir", lambda: tmp_path)
    monkeypatch.setattr(main_mod, "_acquire_telegram_lock", lambda p: lock_obj)
    released = []
    monkeypatch.setattr(main_mod, "_release_telegram_lock", released.append)
    monkeypatch.setattr(main_mod, "init_db", lambda: None)
    fake_session = MagicMock()
    monkeypatch.setattr(main_mod, "get_session", lambda: fake_session)
    monkeypatch.setattr(main_mod, "default_settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(main_mod, "pdf_storage_dir", lambda: tmp_path / "pdfs")
    if sync_exc is not None:
        monkeypatch.setattr(main_mod, "run_headless_telegram_sync", MagicMock(side_effect=sync_exc))
    else:
        report = MagicMock()
        report.summary_text.return_value = "0 yeni"
        monkeypatch.setattr(main_mod, "run_headless_telegram_sync", MagicMock(return_value=report))
    return fake_session, released


def test_run_headless_telegram_sync_delegates_to_running_instance(monkeypatch, tmp_path):
    fake_session, released = _patch_headless_deps(monkeypatch, tmp_path, send_ok=True)
    assert main_mod._run_headless_telegram_sync() == 0
    fake_session.close.assert_not_called()
    assert released == []


def test_run_headless_telegram_sync_exits_zero_when_locked(monkeypatch, tmp_path):
    fake_session, released = _patch_headless_deps(monkeypatch, tmp_path, lock_obj=None)
    assert main_mod._run_headless_telegram_sync() == 0
    fake_session.close.assert_not_called()
    assert released == []


def test_run_headless_telegram_sync_success_and_failure_cleanup(monkeypatch, tmp_path):
    lock = object()
    fake_session, released = _patch_headless_deps(monkeypatch, tmp_path, lock_obj=lock)
    assert main_mod._run_headless_telegram_sync() == 0
    fake_session.close.assert_called_once()
    assert released == [lock]

    lock2 = object()
    fake_session2, released2 = _patch_headless_deps(
        monkeypatch, tmp_path, lock_obj=lock2, sync_exc=RuntimeError("ag hatasi")
    )
    assert main_mod._run_headless_telegram_sync() == 1
    fake_session2.close.assert_called_once()
    assert released2 == [lock2]
