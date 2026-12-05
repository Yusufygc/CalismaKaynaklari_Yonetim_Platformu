"""UpdateBridge: arka plan denetim sonucu ana thread'de islenir, ayarlar gecici dizinde."""
import threading
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThreadPool

from ui_qml.bridges.update_bridge import UpdateBridge


class _Notify:
    def __init__(self):
        self.infos, self.errors = [], []

    def info(self, message):
        self.infos.append(message)

    def error(self, message):
        self.errors.append(message)


class _Service:
    _repository = "owner/repo"

    def __init__(self, result=None, error=None):
        self._result, self._error = result, error

    def check_for_update(self, ignore_skipped=False):
        if self._error:
            raise self._error
        return self._result


@pytest.fixture(autouse=True)
def _temp_update_settings(tmp_path, monkeypatch):
    monkeypatch.setattr("services.update_service.updates_file_path", lambda: tmp_path / "updates.json")


@pytest.fixture()
def bridge(qapp):
    ctx = SimpleNamespace(notify=_Notify(), thread_pool=QThreadPool())
    return UpdateBridge(ctx)


def _wait(qapp, condition, timeout=5):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


@pytest.mark.parametrize("service", [_Service(result=None), _Service(error=RuntimeError("ag yok"))])
def test_check_result_handled_on_main_thread(bridge, qapp, service):
    """Gercek havuzda sonuc isleyicisi ana thread'de calismali (bildirim/QML durum degisikligi orada guvenli)."""
    bridge._service = service
    threads = []
    bridge.isCheckingChanged.connect(lambda value: value or threads.append(threading.current_thread()))
    bridge.checkForUpdates(True)
    _wait(qapp, lambda: threads)
    assert threads == [threading.main_thread()]
    assert bridge._ctx.notify.infos or bridge._ctx.notify.errors


def test_release_page_with_unsafe_scheme_not_opened(bridge, monkeypatch):
    from services.update_service import UpdateInfo

    opened = []
    monkeypatch.setattr("ui_qml.bridges.update_bridge.webbrowser.open", opened.append)
    bridge._current_update = UpdateInfo("9.0.0", "", "", 0, None, "x.exe", "file:///C:/Windows/notepad.exe")
    bridge.openReleasePage()
    assert opened == []
    bridge._current_update = UpdateInfo("9.0.0", "", "", 0, None, "x.exe", "https://github.com/o/r/releases/tag/v9")
    bridge.openReleasePage()
    assert opened == ["https://github.com/o/r/releases/tag/v9"]