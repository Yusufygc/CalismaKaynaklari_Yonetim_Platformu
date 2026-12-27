"""Ayarlar > Telegram sekmesi: TelegramBridge ve offscreen QML gercek etkilesim testi."""
from PySide6.QtCore import QPointF

from core.user_settings import UserSettings
from services.telegram_parser import TelegramMessage
from tests.test_qml.qml_harness import SyncThreadPool, click, find_named, focus, open_window, pump, type_text, walk
from ui_qml.bridge import QmlBridge
from ui_qml.bridges.telegram_bridge import TelegramBridge


class _FakeSource:
    def __init__(self, messages: list[TelegramMessage]):
        self._messages = messages
        self.acked: list[int] = []
        self.replies: list[tuple[int, str, int | None]] = []

    def verify_bot(self) -> dict:
        return {"id": 1, "username": "test_pkm_bot", "first_name": "PKM"}

    def detect_latest_chat(self) -> tuple[int, str] | None:
        return (12345, "Yusuf")

    def fetch_pending(self, offset: int) -> list[TelegramMessage]:
        return [m for m in self._messages if m.update_id >= offset]

    def acknowledge(self, last_update_id: int) -> None:
        self.acked.append(last_update_id)

    def download_file(self, file_id, dest_dir, max_bytes):
        raise AssertionError("PDF beklenmiyor")

    def send_reply(self, chat_id: int, text: str, reply_to: int | None = None) -> None:
        self.replies.append((chat_id, text, reply_to))


class _FakeStartup:
    def __init__(self):
        self.installed = False
        self.query_count = 0

    def is_supported(self) -> bool:
        return True

    def is_installed(self) -> bool:
        self.query_count += 1
        return self.installed

    def install(self) -> None:
        self.installed = True

    def uninstall(self) -> None:
        self.installed = False


def test_telegram_settings_tab_save_detect_sync_and_small_window(qapp, session, tmp_path, monkeypatch):
    monkeypatch.setenv("PKM_NO_TELEGRAM_SYNC", "1")
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    bridge.ctx.user_settings = UserSettings(tmp_path / "user_settings.json")

    fake_source = _FakeSource(
        [TelegramMessage(update_id=4, message_id=7, chat_id=12345, text="Telegramdan gelen not #telegram")]
    )
    fake_startup = _FakeStartup()
    tg = TelegramBridge(
        bridge.ctx,
        bridge.settings,
        source_factory=lambda _token: fake_source,
        startup_service=fake_startup,
    )
    bridge.settings._telegram = tg

    engine, window = open_window(qapp, bridge, "settings", width=960, height=600)
    tab = find_named(window, "telegramTab")
    update_tab = find_named(window, "updateTab")
    assert update_tab.mapToScene(QPointF(update_tab.width(), 0)).x() <= window.width()

    click(qapp, window, tab)
    pump(qapp, 20)

    token_field = focus(qapp, window, "telegramTokenInput")
    type_text(qapp, window, "123:abc")
    click(qapp, window, find_named(window, "telegramDetectButton"))
    pump(qapp, 20)
    assert find_named(window, "telegramChatIdInput").property("text") == "12345"

    click(qapp, window, find_named(window, "telegramAutoToggle"))
    click(qapp, window, find_named(window, "telegramSaveButton"))
    pump(qapp, 20)
    assert tg.state["configured"] is True
    assert tg.state["enabled"] is True
    assert "botToken" not in tg.state
    assert tg.state["hasBotToken"] is True
    assert "****" in tg.state["tokenHint"]
    assert find_named(window, "telegramTokenInput").isVisible() is False
    assert find_named(window, "telegramChangeTokenButton").isVisible() is True

    # Bos token ile kaydetmek mevcut kayitli token'i korur
    tg.saveConfig("", "12345", True)
    assert tg.state["configured"] is True
    assert tg.state["hasBotToken"] is True

    click(qapp, window, find_named(window, "telegramSyncButton"))
    pump(qapp, 30)
    resources = bridge.controllers.resources.load_resources_with_filters({})
    assert len(resources) == 1
    assert resources[0].title == "Telegramdan gelen not"
    assert fake_source.acked == [4]

    # Birden fazla state okumasinda schtasks /Query onbellekten gelir
    queries_before = fake_startup.query_count
    _ = tg.state
    _ = tg.state
    assert fake_startup.query_count == queries_before

    startup_btn = find_named(window, "telegramStartupTaskButton")
    for item in walk(window.contentItem()):
        if item.property("contentHeight") is not None and item.metaObject().className().startswith("QQuickFlickable"):
            max_y = max(0.0, float(item.property("contentHeight")) - float(item.height()))
            item.setProperty("contentY", max_y)
    pump(qapp, 15)
    click(qapp, window, startup_btn)
    pump(qapp, 20)
    assert fake_startup.installed is True
    assert tg.state["startupTaskInstalled"] is True
    assert fake_startup.query_count == queries_before + 1

    tg.clearConfig()
    assert tg.state["hasBotToken"] is False
    assert tg.state["configured"] is False

    assert engine.captured_warnings == []
    assert token_field is not None
