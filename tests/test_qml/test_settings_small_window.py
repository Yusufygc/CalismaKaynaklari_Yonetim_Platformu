"""Ayarlar sekme cubugu kucuk pencerede (960x600) gorunum disina tasmaz; son sekme tiklanabilir."""
from PySide6.QtCore import QPointF

from tests.test_qml.qml_harness import click, find_named, open_window, pump
from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge


def test_last_settings_tab_reachable_in_small_window(qapp, session):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    engine, window = open_window(qapp, bridge, "settings", width=960, height=600)
    tab = find_named(window, "linkedInTab")
    right = tab.mapToScene(QPointF(tab.width(), 0)).x()
    assert right <= window.width()
    click(qapp, window, tab)
    pump(qapp, 20)
    assert engine.captured_warnings == []
