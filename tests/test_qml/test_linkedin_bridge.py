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
    li.submitBatch([_post(1, ["https://github.com/a/b"]), _post(2), {"text": "urn yok"}], False)

    assert stops == ["continue"]
    assert li.addedCount == 2 and li.processedCount == 2
    assert scheduled == ["https://github.com/a/b"]  # gonderi-adresi kaynagi icin metadata cekilmez


def test_known_urn_stops_after_full_scan(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)], False)
    li.finishSync(True)
    assert bridge.ctx.user_settings.get("linkedin.full_scan_done") is True

    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(5), _post(1)], False)
    assert stops == ["stop"]
    assert li.addedCount == 1


def test_known_urn_does_not_stop_before_full_scan(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)], False)
    li.finishSync(False)
    assert not bridge.ctx.user_settings.get("linkedin.full_scan_done", False)

    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(1)], False)
    assert stops == ["continue"]


def test_same_urn_in_two_batches_processed_once(bridge, scheduled):
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1)], False)
    li.submitBatch([_post(1), _post(2)], False)
    assert li.processedCount == 2 and li.addedCount == 2


def test_finish_sync_reports_counts(bridge, scheduled):
    li = bridge.linkedin
    finished, notes = [], []
    li.syncFinished.connect(lambda a, m, s, f: finished.append((a, m, s, f)))
    bridge.notificationEmitted.connect(lambda kind, msg: notes.append(kind))
    li.startSync()
    li.submitBatch([_post(1)], False)
    li.finishSync(False)
    assert finished == [(1, 0, 0, 0)]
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



def test_known_posts_do_not_count_toward_limit(bridge, scheduled, monkeypatch):
    """Ilk tarama sinira takildiysa sonraki senkron bilinenleri sayip yine sinirda durmamali."""
    monkeypatch.setattr("ui_qml.bridges.linkedin_bridge.SYNC_LIMIT", 2)
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1), _post(2)], False)
    li.finishSync(False)

    stops = _stops(li)
    li.startSync()
    li.submitBatch([_post(1), _post(2), _post(3)], False)
    assert stops == ["continue"]
    assert li.addedCount == 1


def test_end_detected_only_at_bottom_without_progress(bridge, scheduled):
    li = bridge.linkedin
    actions = _stops(li)
    li.startSync()
    li.submitBatch([_post(1)], False)
    for _ in range(10):
        li.submitBatch([_post(1)], False)  # kaydirilabiliyor: liste sonu degil
    assert "end" not in actions
    for _ in range(4):
        li.submitBatch([_post(1)], True)
    assert actions[-1] == "continue"
    li.submitBatch([_post(1)], True)
    assert actions[-1] == "end"


def test_empty_page_never_counts_as_end(bridge, scheduled):
    """Sayfa yavas yuklenirken / secici bozukken bos partiler gecmisi 'bitti' saydirmamali."""
    li = bridge.linkedin
    actions = _stops(li)
    li.startSync()
    for _ in range(10):
        li.submitBatch([], True)
    assert set(actions) == {"continue"}


def test_real_thread_pool_imports_on_main_thread(bridge, scheduled, qapp):
    """Uretimdeki gibi gercek thread havuzu: ice alma ana thread'de calismali (SQLite oturumu orada)."""
    import threading
    import time

    from PySide6.QtCore import QThreadPool

    li = bridge.linkedin
    bridge.ctx.thread_pool = QThreadPool()
    threads = []
    original = li._import
    li._import = lambda resolved, urns: threads.append(threading.current_thread()) or original(resolved, urns)
    actions = _stops(li)
    li.startSync()
    li.submitBatch([_post(1)], False)
    deadline = time.monotonic() + 5
    while not actions and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert actions == ["continue"]
    assert threads == [threading.main_thread()]
    assert li.addedCount == 1


def test_batch_without_sync_still_answers(bridge, scheduled):
    """Senkron yokken gelen parti de yanitlanmali; yoksa pencere sonsuza dek bekler."""
    li = bridge.linkedin
    actions = _stops(li)
    li.submitBatch([], False)
    assert actions == ["stop"]


def test_failed_import_counted(bridge, scheduled, monkeypatch):
    from services.linkedin_import_service import ImportOutcome

    li = bridge.linkedin
    finished = []
    li.syncFinished.connect(lambda a, m, s, f: finished.append((a, m, s, f)))
    monkeypatch.setattr(bridge.ctx.controllers.linkedin, "import_post", lambda post: (ImportOutcome.ERROR, None))
    li.startSync()
    li.submitBatch([_post(1)], False)
    li.finishSync(False)
    assert finished == [(0, 0, 0, 1)]


def test_short_link_written_in_text_is_resolved(bridge, scheduled, monkeypatch):
    monkeypatch.setattr(
        "ui_qml.bridges.linkedin_bridge.resolve_short_link",
        lambda url: "https://github.com/a/b" if url == "https://lnkd.in/x" else url,
    )
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([{"urn": "urn:li:activity:50", "text": "Repo: https://lnkd.in/x)", "links": []}], False)
    assert scheduled == ["https://github.com/a/b"]


def test_dismissed_urns_are_skipped(bridge, scheduled):
    bridge.ctx.user_settings.set("linkedin.dismissed_urns", ["urn:li:activity:1"])
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([_post(1), _post(2)], False)
    assert li.addedCount == 1


def test_resolved_short_link_is_not_readded_from_text(bridge, scheduled, monkeypatch):
    """Metindeki lnkd.in cozulup LinkedIn gonderisine gidiyorsa, cozulmemis hali kaynak adresi olmamali."""
    target = "https://www.linkedin.com/posts/someone_activity-7074419775312928768-Tuzr"
    monkeypatch.setattr("ui_qml.bridges.linkedin_bridge.resolve_short_link",
                        lambda url: target if "lnkd.in" in url else url)
    li = bridge.linkedin
    li.startSync()
    li.submitBatch([{"urn": "urn:li:activity:60", "text": "Metrikler: https://lnkd.in/eR4hEQmB", "links": []}], False)
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    assert resource.url == "https://www.linkedin.com/feed/update/urn:li:activity:60/"
