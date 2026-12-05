from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from models import ResourceStatus
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema
from tests.test_qml.qml_harness import SyncThreadPool, click, find_item, open_window, pump
from ui_qml.bridge import QmlBridge


def _bridge(session, monkeypatch, count):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    ids = [
        ResourceService(session).add_new_resource(
            ResourceCreateSchema(title=f"Kayit {n}", url=f"https://github.com/a/{n}", status=ResourceStatus.INBOX)
        ).id
        for n in range(count)
    ]
    bridge.library.reload()
    return bridge, ids


def _status(bridge, rid):
    resource = bridge.controllers.resources.get_resource(rid)
    return resource.status if resource else None


def _button(window):
    return find_item(window, lambda i: i.objectName() == "triageButton")


def _key(app, window, key):
    QTest.keyClick(window, key)
    pump(app, 10)


def test_triage_button_opens_view_and_keys_decide(qapp, session, monkeypatch):
    bridge, ids = _bridge(session, monkeypatch, 2)
    engine, window = open_window(qapp, bridge, "showcase")
    button = _button(window)
    assert button is not None and button.isVisible() and button.property("text") == "Ayıkla (2)"

    click(qapp, window, button)
    assert bridge.currentView == "triage" and bridge.triage.total == 2

    _key(qapp, window, Qt.Key_K)
    assert _status(bridge, ids[0]) is ResourceStatus.PLANNED
    _key(qapp, window, Qt.Key_Z)
    assert _status(bridge, ids[0]) is ResourceStatus.INBOX
    _key(qapp, window, Qt.Key_D)
    _key(qapp, window, Qt.Key_Left)
    assert bridge.triage.done
    summary = find_item(window, lambda i: i.objectName() == "triageSummary")
    assert summary is not None and summary.isVisible()

    _key(qapp, window, Qt.Key_Escape)
    assert bridge.currentView == "showcase"
    assert _status(bridge, ids[0]) is None and _status(bridge, ids[1]) is None
    assert engine.captured_warnings == []


def test_triage_button_hidden_when_inbox_empty(qapp, session, monkeypatch):
    bridge, _ = _bridge(session, monkeypatch, 0)
    engine, window = open_window(qapp, bridge, "showcase")
    button = _button(window)
    assert button is None or not button.isVisible()


def test_leaving_triage_by_navigation_applies_drops(qapp, session, monkeypatch):
    bridge, ids = _bridge(session, monkeypatch, 2)
    engine, window = open_window(qapp, bridge, "showcase")
    click(qapp, window, _button(window))
    _key(qapp, window, Qt.Key_D)
    bridge.setCurrentView("knowledge")  # kenar cubugundan baska sayfaya gecis
    pump(qapp, 10)
    assert _status(bridge, ids[0]) is None and not bridge.triage.active


def test_long_card_keeps_decisions_on_screen(qapp, session, monkeypatch):
    """Uzun icerikli kartta (960x600) Sil/Tut dugmeleri gorunum icinde kalmali."""
    from PySide6.QtCore import QPointF

    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    long_line = "uzun bir paragraf " * 60
    ResourceService(session).add_new_resource(ResourceCreateSchema(
        title="Uzun " * 40, url="https://github.com/a/uzun", status=ResourceStatus.INBOX,
        content="\n".join([long_line] * 8)))
    bridge.library.reload()
    engine, window = open_window(qapp, bridge, "showcase", width=960, height=600)
    bridge.triage.start()
    bridge.setCurrentView("triage")
    pump(qapp, 20)
    assert bridge.currentView == "triage"
    keep = find_item(window, lambda i: i.objectName() == "triageKeepButton")
    bottom = keep.mapToScene(QPointF(0, keep.height())).y()
    assert keep.isVisible() and bottom <= window.height()
    assert engine.captured_warnings == []

def test_triage_button_not_covered_in_small_window(qapp, session, monkeypatch):
    """960x600'de kategori kutusu sagdaki Ayikla dugmesini ortmemeli; tiklayinca ayiklama acilir."""
    bridge, _ids = _bridge(session, monkeypatch, 1)
    engine, window = open_window(qapp, bridge, "showcase", width=960, height=600)
    click(qapp, window, _button(window))
    assert bridge.currentView == "triage"
    assert engine.captured_warnings == []