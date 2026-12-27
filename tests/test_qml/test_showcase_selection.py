"""Baglanti Vitrini coklu secim (Ctrl+Tik), yuzen secim cubugu ve sag tik baglam menusu testleri."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from models import ResourceStatus
from tests.test_qml.qml_harness import SyncThreadPool, center, click, find_named, open_window, pump, walk
from ui_qml.bridge import QmlBridge


@pytest.fixture()
def showcase(qapp, session, monkeypatch):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    ids = []
    for i in range(3):
        res = bridge.controllers.resources.add_resource({
            "title": f"Kaynak {i + 1}",
            "url": f"https://example.org/k-{i + 1}",
            "status": ResourceStatus.INBOX,
            "extra_metadata": {"workspace": "general"},
        })
        ids.append(res.id)
    bridge.workspace.setMode("general")
    bridge.library.reload()
    toasts = []
    bridge.notificationEmitted.connect(lambda kind, msg: toasts.append((kind, msg)))
    engine, window = open_window(qapp, bridge, "showcase", width=1280, height=800)
    yield qapp, bridge, window, ids, toasts
    del engine


def _cards(window):
    return [i for i in walk(window.contentItem()) if i.isVisible() and i.property("resourceId") and i.property("cardWidth") is not None]


def _ctrl_click(app, window, item):
    QTest.mouseClick(window, Qt.LeftButton, Qt.ControlModifier, center(item))
    pump(app, 20)


def _right_click(app, window, item):
    QTest.mouseClick(window, Qt.RightButton, Qt.NoModifier, center(item))
    pump(app, 20)


def test_ctrl_click_multi_select_and_bulk_delete_with_confirm(showcase):
    app, bridge, window, _ids, toasts = showcase
    cards = _cards(window)
    assert len(cards) == 3

    _ctrl_click(app, window, cards[0])
    _ctrl_click(app, window, cards[1])

    assert find_named(window, "showcaseSelectionBar").isVisible()
    assert find_named(window, "showcaseSelectionCount").property("text") == "2 kaynak seçili"

    click(app, window, find_named(window, "deleteSelectedButton"))
    confirm_cancel = find_named(window, "confirmCancelButton")
    assert confirm_cancel.isVisible()
    click(app, window, confirm_cancel)
    assert bridge.library.resourcesModel.rowCount() == 3

    click(app, window, find_named(window, "deleteSelectedButton"))
    click(app, window, find_named(window, "confirmAcceptButton"))
    pump(app, 20)

    assert bridge.library.resourcesModel.rowCount() == 1
    assert not find_named(window, "showcaseSelectionBar").isVisible()
    assert ("info", "2 kaynak silindi.") in toasts


def test_normal_click_and_escape_clear_selection(showcase):
    app, bridge, window, _ids, _toasts = showcase
    cards = _cards(window)

    _ctrl_click(app, window, cards[0])
    assert find_named(window, "showcaseSelectionBar").isVisible()

    QTest.keyClick(window, Qt.Key_Escape)
    pump(app, 20)
    assert not find_named(window, "showcaseSelectionBar").isVisible()

    _ctrl_click(app, window, cards[0])
    assert find_named(window, "showcaseSelectionBar").isVisible()
    click(app, window, cards[1])
    assert not find_named(window, "showcaseSelectionBar").isVisible()
    assert bridge.library.isDrawerOpen


def test_right_click_context_menu_deletes_single_and_bulk(showcase):
    app, bridge, window, _ids, toasts = showcase
    cards = _cards(window)
    target_id = cards[0].property("resourceId")

    _right_click(app, window, cards[0])
    del_action = find_named(window, "contextDeleteAction")
    assert del_action is not None and del_action.isVisible()

    click(app, window, del_action)
    click(app, window, find_named(window, "confirmAcceptButton"))
    pump(app, 20)

    assert bridge.controllers.resources.get_resource(target_id) is None
    assert bridge.library.resourcesModel.rowCount() == 2
    assert ("info", "Kaynak silindi.") in toasts

    cards = _cards(window)
    _ctrl_click(app, window, cards[0])
    _ctrl_click(app, window, cards[1])
    _right_click(app, window, cards[0])
    bulk_action = find_named(window, "contextDeleteSelectedAction")
    assert bulk_action is not None and bulk_action.isVisible()
    click(app, window, bulk_action)
    click(app, window, find_named(window, "confirmAcceptButton"))
    pump(app, 20)

    assert bridge.library.resourcesModel.rowCount() == 0
    assert ("info", "2 kaynak silindi.") in toasts


def test_filter_and_workspace_change_clear_selection(showcase):
    app, bridge, window, _ids, _toasts = showcase
    cards = _cards(window)

    _ctrl_click(app, window, cards[0])
    assert find_named(window, "showcaseSelectionBar").isVisible()

    bridge.workspace.setMode("academic")
    pump(app, 20)
    assert not find_named(window, "showcaseSelectionBar").isVisible()
