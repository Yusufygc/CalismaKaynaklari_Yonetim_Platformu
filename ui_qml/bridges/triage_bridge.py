"""QML - Gelen Kutusu ayiklama oturumu: kuyruk, konum, geri alma yigini ve bekleyen silmeler.

Tut karari hemen yazilir; silmeler oturum kapanirken topluca uygulanir (geri alma ve cokme guvenligi).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QObject, Signal, Slot

from core.logger import log
from services.workspace import filter_by_workspace
from ui_qml.bridges.linkedin_bridge import DISMISSED_URNS_SETTING


def _filter_workspace_cards(ctx: Any, library: Any, cards: list[dict]) -> list[dict]:
    pdf_ids = ctx.pdf_library.documents().linked_resource_ids()
    resources = ctx.controllers.resources.load_resources_with_filters({})
    allowed = {r.id for r in filter_by_workspace(resources, pdf_ids, library.workspace_mode)}
    return [card for card in cards if card["id"] in allowed]


class TriageBridge(QObject):
    changed = Signal()
    finished = Signal(int, int)  # tutulan, silinen

    def __init__(self, ctx: Any, library: Any, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._library = library
        self._active = False
        self._reset()
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.finish)  # ayiklama acikken kapanista bekleyen silmeler kaybolmasin

    def _reset(self) -> None:
        self._queue: list[dict] = []
        self._position = 0
        self._history: list[tuple[str, int]] = []  # ("keep" | "drop", id)
        self._pending_drops: set[int] = set()

    # ------------------------------------------------------------------ #
    # Durum
    # ------------------------------------------------------------------ #

    @Property(bool, notify=changed)
    def active(self) -> bool:
        return self._active

    @Property(int, notify=changed)
    def total(self) -> int:
        return len(self._queue)

    @Property(int, notify=changed)
    def position(self) -> int:
        return self._position

    @Property(bool, notify=changed)
    def done(self) -> bool:
        return self._position >= len(self._queue)

    @Property("QVariantMap", notify=changed)
    def current(self) -> dict:
        return self._queue[self._position] if not self.done else {}

    @Property(str, notify=changed)
    def groupName(self) -> str:
        return self.current.get("site", "")

    def _group_bounds(self) -> tuple[int, int]:
        """Gecerli grubun kuyruktaki [bas, son) araligi."""
        name = self.groupName
        start = self._position
        while start > 0 and self._queue[start - 1]["site"] == name:
            start -= 1
        end = self._position
        while end < len(self._queue) and self._queue[end]["site"] == name:
            end += 1
        return start, end

    @Property(int, notify=changed)
    def groupPosition(self) -> int:
        return self._position - self._group_bounds()[0] + 1 if not self.done else 0

    @Property(int, notify=changed)
    def groupSize(self) -> int:
        start, end = self._group_bounds()
        return end - start if not self.done else 0

    @Property(int, notify=changed)
    def keptCount(self) -> int:
        return sum(1 for action, _ in self._history if action == "keep")

    @Property(int, notify=changed)
    def deletedCount(self) -> int:
        return len(self._pending_drops)

    @Property(bool, notify=changed)
    def canUndo(self) -> bool:
        return bool(self._history)

    # ------------------------------------------------------------------ #
    # Oturum
    # ------------------------------------------------------------------ #

    @Slot()
    def start(self) -> None:
        self.finish()  # bitirilmeden ayrilinmis onceki oturumun kararlari kaybolmasin
        self._reset()
        raw = self._ctx.controllers.triage.inbox_cards(datetime.now(timezone.utc))
        self._queue = _filter_workspace_cards(self._ctx, self._library, raw)
        self._active = True
        self.changed.emit()

    @Slot()
    def keep(self) -> None:
        if self.done:
            return
        resource_id = self.current["id"]
        if self._ctx.controllers.triage.keep(resource_id):
            self._history.append(("keep", resource_id))
        self._advance()

    @Slot()
    def drop(self) -> None:
        if self.done:
            return
        resource_id = self.current["id"]
        self._pending_drops.add(resource_id)
        self._history.append(("drop", resource_id))
        self._advance()

    @Slot()
    def undo(self) -> None:
        if not self._history:
            return
        action, resource_id = self._history.pop()
        if action == "keep":
            self._ctx.controllers.triage.return_to_inbox(resource_id)
        else:
            self._pending_drops.discard(resource_id)
        # Grup atlamalari yuzunden karar verilen kart hemen geride olmayabilir: kartin kendisine don.
        self._position = next(i for i, card in enumerate(self._queue) if card["id"] == resource_id)
        self.changed.emit()

    @Slot()
    def skipGroup(self) -> None:
        if self.done:
            return
        self._position = self._group_bounds()[1]
        self.changed.emit()

    @Slot()
    def finish(self) -> None:
        if not self._active:
            return
        kept = self.keptCount
        with self._library.suspend_events():
            deleted = self._apply_drops()
        if self._history:
            self._library.reload()
            self._ctx.notify.info(f"{kept} kaynak tutuldu, {deleted} kaynak silindi.")
        log.info("Ayiklama bitti: tutulan=%d silinen=%d", kept, deleted)
        self._active = False
        self._reset()
        self.changed.emit()
        self.finished.emit(kept, deleted)

    def _advance(self) -> None:
        self._position += 1
        self.changed.emit()

    def _apply_drops(self) -> int:
        triage = self._ctx.controllers.triage
        dismissed = list(self._ctx.user_settings.get(DISMISSED_URNS_SETTING, []) or [])
        deleted = 0
        for resource_id in sorted(self._pending_drops):
            if not triage.exists(resource_id):
                continue  # oturum sirasinda baska yerden silinmis: hata bildirimi cikmasin
            urn = triage.linkedin_urn(resource_id)
            if not self._library.delete_quietly(resource_id):
                continue
            deleted += 1
            if urn and urn not in dismissed:
                dismissed.append(urn)
        if deleted:
            self._ctx.user_settings.set(DISMISSED_URNS_SETTING, dismissed)
        return deleted
