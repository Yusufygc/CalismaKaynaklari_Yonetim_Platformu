"""Genel / Akademik calisma alani ayrimi, kaynak tasima, sidebar/triage suzmesi ve QWebChannel uyari temizligi."""
from PySide6.QtCore import QMetaMethod

from models import Resource, ResourceStatus
from services.workspace import (
    SETTING_WORKSPACE,
    WORKSPACE_ACADEMIC,
    WORKSPACE_GENERAL,
    resource_workspace,
)
from tests.test_qml.qml_harness import SyncThreadPool, click, find_named, open_window, pump
from ui_qml.bridge import QmlBridge


def _make_bridge(session, monkeypatch) -> QmlBridge:
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    return bridge


def test_resource_workspace_classification():
    web = Resource(id=1, title="Blog", url="https://example.org/post", extra_metadata={})
    pdf_linked = Resource(id=2, title="PDF", url="https://example.org/a", extra_metadata={})
    doi = Resource(id=3, title="Paper", url="https://example.org/p", extra_metadata={"doi": "10.1/x"})
    explicit_gen = Resource(id=4, title="Move", url="https://example.org/p2", extra_metadata={"doi": "10.1/y", "workspace": "general"})
    explicit_acad = Resource(id=5, title="Essay", url="https://example.org/e", extra_metadata={"workspace": "academic"})

    assert resource_workspace(web, set()) == WORKSPACE_GENERAL
    assert resource_workspace(pdf_linked, {2}) == WORKSPACE_ACADEMIC
    assert resource_workspace(doi, set()) == WORKSPACE_ACADEMIC
    assert resource_workspace(explicit_gen, {4}) == WORKSPACE_GENERAL
    assert resource_workspace(explicit_acad, set()) == WORKSPACE_ACADEMIC


def test_workspaces_filter_library_stats_and_triage_separately(qapp, session, monkeypatch):
    bridge = _make_bridge(session, monkeypatch)
    web = bridge.controllers.resources.add_resource({
        "title": "Genel Blog", "url": "https://example.org/blog", "status": ResourceStatus.INBOX, "priority": 2,
    })
    paper = bridge.controllers.resources.add_resource({
        "title": "Akademik Makale", "url": "https://example.org/paper", "status": ResourceStatus.INBOX, "priority": 2,
        "extra_metadata": {"source": "openalex", "doi": "10.1234/abc"},
    })
    bridge.library.reload()

    assert bridge.workspace.current == WORKSPACE_GENERAL
    assert bridge.library.resourcesModel.count == 1
    assert bridge.library.stats["inbox"] == 1
    bridge.triage.start()
    assert [bridge.triage.current["id"]] == [web.id]
    bridge.triage.finish()

    bridge.workspace.setMode(WORKSPACE_ACADEMIC)
    assert bridge.ctx.user_settings.get(SETTING_WORKSPACE) == WORKSPACE_ACADEMIC
    assert bridge.library.resourcesModel.count == 1
    assert bridge.library.stats["inbox"] == 1
    bridge.triage.start()
    assert [bridge.triage.current["id"]] == [paper.id]
    bridge.triage.finish()


def test_sidebar_hides_academic_tools_in_general_and_moves_resource_via_drawer(qapp, session, monkeypatch):
    bridge = _make_bridge(session, monkeypatch)
    web = bridge.controllers.resources.add_resource({
        "title": "Taşınacak Yazı", "url": "https://example.org/essay", "status": ResourceStatus.PLANNED, "priority": 2,
    })
    bridge.library.reload()
    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)

    assert not find_named(window, "navKnowledge").isVisible()
    assert not find_named(window, "navArticleMarket").isVisible()

    # Akademik'e gecince Bilgi Havuzu ve Makale Market gorunur
    click(qapp, window, find_named(window, "workspaceAcademicButton"))
    assert bridge.workspace.isAcademic
    assert find_named(window, "navKnowledge").isVisible()
    assert find_named(window, "navArticleMarket").isVisible()

    # Akademik bir gorunumdeyken Genel'e donunce showcase'e gecer
    bridge.setCurrentView("knowledge")
    pump(qapp, 10)
    click(qapp, window, find_named(window, "workspaceGeneralButton"))
    assert bridge.currentView == "showcase"
    assert not find_named(window, "navKnowledge").isVisible()

    # Cekmeceden kaynagi Akademik alana tasi
    bridge.library.selectResource(web.id)
    pump(qapp, 20)
    move_btn = find_named(window, "moveWorkspaceButton")
    assert move_btn.property("text") == "Akademik Alana Taşı"
    click(qapp, window, move_btn)
    pump(qapp, 20)

    assert bridge.library.resourcesModel.count == 0
    assert not bridge.library.isDrawerOpen
    bridge.workspace.setMode(WORKSPACE_ACADEMIC)
    assert bridge.library.resourcesModel.count == 1
    assert engine.captured_warnings == []
    del engine


def test_pdf_web_bridge_exposes_profile_as_slot_not_property(qapp, session):
    bridge = QmlBridge(session)
    meta = bridge.pdf.web.metaObject()
    prop_names = {meta.property(i).name() for i in range(meta.propertyCount())}
    slot_names = {
        bytes(meta.method(i).name()).decode()
        for i in range(meta.methodCount())
        if meta.method(i).methodType() != QMetaMethod.MethodType.Signal
    }
    assert "profile" not in prop_names
    assert "webProfile" in slot_names
