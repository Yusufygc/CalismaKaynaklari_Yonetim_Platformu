from datetime import datetime, timezone

import pytest

from models import ResourceStatus
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema
from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge


@pytest.fixture()
def bridge(qapp, session, monkeypatch):
    b = QmlBridge(session)
    b.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(b.ctx.extractor, "schedule", lambda *args: None)
    return b


@pytest.fixture()
def notes(bridge):
    received = []
    bridge.notificationEmitted.connect(lambda kind, msg: received.append(msg))
    return received


def _urn(year, month):
    ms = int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return f"urn:li:activity:{ms << 22}"


def _add(bridge, url, urn=None, post_only=False):
    meta = {}
    if urn:
        post = f"https://www.linkedin.com/feed/update/{urn}/"
        meta = {"linkedin": {"urn": urn, "post_url": post, "author": "Ayse"}}
        url = post if post_only else url
    return ResourceService(bridge.controllers.session).add_new_resource(
        ResourceCreateSchema(title="t " + url, url=url, status=ResourceStatus.INBOX, extra_metadata=meta,
                             content="satir\n" * 12)
    ).id


def _status(bridge, rid):
    resource = bridge.controllers.resources.get_resource(rid)
    return resource.status if resource else None


def test_keep_and_drop_apply_on_finish(bridge):
    ids = [_add(bridge, f"https://github.com/a/{n}") for n in range(3)]
    t = bridge.triage
    t.start()
    assert t.total == 3
    t.keep()
    t.drop()
    t.keep()
    assert t.done and t.keptCount == 2 and t.deletedCount == 1
    assert _status(bridge, ids[1]) is ResourceStatus.INBOX  # silme bitiste uygulanir
    t.finish()
    assert _status(bridge, ids[0]) is ResourceStatus.PLANNED
    assert _status(bridge, ids[1]) is None
    assert _status(bridge, ids[2]) is ResourceStatus.PLANNED
    assert not t.active


def test_undo_then_other_decision(bridge):
    rid = _add(bridge, "https://github.com/a/b")
    t = bridge.triage
    t.start()
    t.keep()
    assert t.canUndo
    t.undo()
    assert _status(bridge, rid) is ResourceStatus.INBOX and t.position == 0
    t.drop()
    t.finish()
    assert _status(bridge, rid) is None


def test_undo_drop_cancels_deletion(bridge):
    rid = _add(bridge, "https://github.com/a/b")
    t = bridge.triage
    t.start()
    t.drop()
    t.undo()
    assert t.current["id"] == rid and t.deletedCount == 0
    t.finish()
    assert _status(bridge, rid) is ResourceStatus.INBOX


def test_finish_without_decisions_is_silent(bridge, notes):
    rid = _add(bridge, "https://github.com/a/b")
    t = bridge.triage
    t.start()
    t.finish()
    assert notes == [] and _status(bridge, rid) is ResourceStatus.INBOX


def test_single_notification_for_bulk(bridge, notes):
    for n in range(5):
        _add(bridge, f"https://github.com/a/{n}")
    t = bridge.triage
    t.start()
    for _ in range(5):
        t.drop()
    t.finish()
    assert notes == ["0 kaynak tutuldu, 5 kaynak silindi."]


def test_finish_skips_already_deleted(bridge, notes):
    rid = _add(bridge, "https://github.com/a/b")
    t = bridge.triage
    t.start()
    t.drop()
    bridge.controllers.resources.delete_resource(rid)
    t.finish()
    assert notes == ["0 kaynak tutuldu, 0 kaynak silindi."]


def test_dropped_linkedin_urn_dismissed(bridge):
    urn = _urn(2025, 3)
    _add(bridge, "https://github.com/a/b", urn)
    bridge.ctx.user_settings.set("linkedin.dismissed_urns", [urn])
    t = bridge.triage
    t.start()
    t.drop()
    t.finish()
    assert bridge.ctx.user_settings.get("linkedin.dismissed_urns") == [urn]


def test_skip_group_moves_to_next_group(bridge):
    a = _add(bridge, "https://github.com/a/1")
    _add(bridge, "https://github.com/a/2")
    _add(bridge, "https://x.com/a")
    t = bridge.triage
    t.start()
    assert t.groupName == "github.com" and t.groupPosition == 1 and t.groupSize == 2
    t.skipGroup()
    assert t.groupName == "x.com" and t.groupPosition == 1 and t.groupSize == 1
    t.finish()
    assert _status(bridge, a) is ResourceStatus.INBOX


def test_current_has_freshness(bridge):
    urn = _urn(2020, 1)
    _add(bridge, "", urn, post_only=True)
    t = bridge.triage
    t.start()
    current = t.current
    assert current["freshnessBand"] == "stale" and current["freshnessLabel"].endswith("yıl")
    assert current["postUrl"].endswith(f"{urn}/") and current["author"] == "Ayse" and current["site"] == "LinkedIn gönderisi"
    assert current["content"].count("\n") == 7  # ilk 8 satir


def test_bulk_drop_reloads_library_once(bridge, monkeypatch):
    for n in range(5):
        _add(bridge, f"https://github.com/a/{n}")
    reloads = []
    original = bridge.library.reload
    monkeypatch.setattr(bridge.library, "reload", lambda: reloads.append(1) or original())
    t = bridge.triage
    t.start()
    for _ in range(5):
        t.drop()
    t.finish()
    assert len(reloads) == 1


def test_restart_applies_pending_drops(bridge):
    rid = _add(bridge, "https://github.com/a/b")
    _add(bridge, "https://github.com/a/c")
    t = bridge.triage
    t.start()
    t.drop()
    t.start()  # kullanici ayiklamayi bitirmeden ayrilip yeniden girdi
    assert _status(bridge, rid) is None and t.total == 1


def test_pending_drops_applied_when_app_quits(bridge, qapp):
    """Ayiklama acikken uygulama kapanirsa bekleyen silmeler kaybolmamali."""
    ids = [_add(bridge, f"https://github.com/q/{n}") for n in range(2)]
    t = bridge.triage
    t.start()
    t.drop()
    qapp.aboutToQuit.emit()
    assert _status(bridge, ids[0]) is None
    assert not t.active
