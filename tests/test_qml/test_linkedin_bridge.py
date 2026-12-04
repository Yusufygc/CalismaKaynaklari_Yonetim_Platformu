import pytest

from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge


@pytest.fixture()
def bridge(qapp, session, monkeypatch, tmp_path):
    monkeypatch.setattr("ui_qml.bridges.linkedin_bridge.linkedin_profile_dir", lambda: tmp_path / "profile")
    monkeypatch.setattr("ui_qml.bridges.linkedin_bridge.resolve_short_link", lambda url: url)
    b = QmlBridge(session)
    b.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(b.ctx.extractor, "schedule", lambda *args: None)
    return b


@pytest.fixture()
def scheduled(bridge, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge.linkedin._scraper, "schedule", lambda rid, url: calls.append(url))
    return calls


def _stops(li):
    stops = []
    li.batchProcessed.connect(stops.append)
    return stops


def _post(n, links=()):
    return {"urn": f"urn:li:activity:{n}", "text": f"gonderi {n}", "links": list(links)}


def test_submit_batch_imports_valid_posts(bridge, scheduled):
    li = bridge.linkedin
    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(1, ["https://github.com/a/b"]), _post(2), {"text": "urn yok"}])

    assert stops == [False]
    assert li.addedCount == 2 and li.processedCount == 2
    assert scheduled == ["https://github.com/a/b"]  # gonderi-adresi kaynagi icin metadata cekilmez


def test_known_urn_stops_after_full_scan(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)])
    li.finishSync(True)
    assert bridge.ctx.user_settings.get("linkedin.full_scan_done") is True

    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(5), _post(1)])
    assert stops == [True]
    assert li.addedCount == 1


def test_known_urn_does_not_stop_before_full_scan(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)])
    li.finishSync(False)
    assert not bridge.ctx.user_settings.get("linkedin.full_scan_done", False)

    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(1)])
    assert stops == [False]


def test_same_urn_in_two_batches_processed_once(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)])
    li.submitBatch([_post(1), _post(2)])
    assert li.processedCount == 2 and li.addedCount == 2


def test_finish_sync_reports_counts(bridge, scheduled):
    li = bridge.linkedin
    finished, notes = [], []
    li.syncFinished.connect(lambda a, m, s: finished.append((a, m, s)))
    bridge.notificationEmitted.connect(lambda kind, msg: notes.append(kind))
    li.startSync()
    li.submitBatch([_post(1)])
    li.finishSync(False)
    assert finished == [(1, 0, 0)]
    assert li.syncing is False
    assert notes == ["info"]


def test_session_expired_disconnects(bridge):
    li = bridge.linkedin
    li.markConnected()
    assert li.connected is True
    li.startSync()
    li.sessionExpired()
    assert li.connected is False and li.syncing is False


def test_disconnect_without_live_profile_removes_dir(bridge, tmp_path):
    li = bridge.linkedin
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "Cookies").write_text("x")
    li.markConnected()
    bridge.ctx.user_settings.set("linkedin.full_scan_done", True)

    li.disconnectAccount()

    assert li.connected is False
    assert not profile.exists()
    assert not bridge.ctx.user_settings.get("linkedin.full_scan_done")


@pytest.mark.parametrize(
    ("mode", "url", "action"),
    [
        ("login", "https://www.linkedin.com/login", ""),
        ("login", "https://www.linkedin.com/feed/", "connected"),
        ("login", "https://www.linkedin.com/checkpoint/challenge/x", ""),
        ("sync", "https://www.linkedin.com/my-items/saved-posts/", "saved"),
        ("sync", "https://www.linkedin.com/login?session_redirect=x", "expired"),
        ("sync", "https://www.linkedin.com/uas/login", "expired"),
        ("sync", "https://www.linkedin.com/authwall?trk=x", "expired"),
        ("sync", "https://www.linkedin.com/checkpoint/challenge/x", "challenge"),
        ("sync", "https://www.linkedin.com/feed/", "goto_saved"),
        ("sync", "https://evil.example/linkedin.com/feed/", ""),
        ("sync", "about:blank", ""),
    ],
)
def test_url_action(bridge, mode, url, action):
    assert bridge.linkedin.urlAction(mode, url) == action


def test_extract_script_is_valid_javascript(bridge):
    from PySide6.QtQml import QJSEngine

    script = bridge.linkedin.extractScript
    assert "SELECTORS" in script
    engine = QJSEngine()  # degisken olarak tutulmali; gecici motor hemen silinirse sonuc bos doner
    result = engine.evaluate(script)
    # Belge (document) yokken calisma hatasi beklenir; sozdizimi hatasi olmamali.
    assert result.toString().startswith("ReferenceError: document")
