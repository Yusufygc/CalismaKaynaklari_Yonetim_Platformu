"""Genel ve Akademik calisma alanlari arasinda gecis ve kaynak tasima koprusu (`bridge.workspace`)."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from services.workspace import (
    SETTING_WORKSPACE,
    VALID_WORKSPACES,
    WORKSPACE_ACADEMIC,
    WORKSPACE_GENERAL,
)
from ui_qml.context import BridgeContext

ACADEMIC_VIEWS = frozenset({"knowledge", "articleMarket", "pdfReader"})


class WorkspaceBridge(QObject):
    """Aktif calisma alanini (general | academic) yonetir, kalici kaydeder ve kaynak tasir."""

    changed = Signal()

    def __init__(
        self,
        ctx: BridgeContext,
        library,
        get_view: Callable[[], str],
        set_view: Callable[[str], None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._library = library
        self._get_view = get_view
        self._set_view = set_view
        saved = ctx.user_settings.get(SETTING_WORKSPACE, WORKSPACE_GENERAL)
        self._current = saved if saved in VALID_WORKSPACES else WORKSPACE_GENERAL
        self._library.workspace_mode = self._current

    @Property(str, notify=changed)
    def current(self) -> str:
        return self._current

    @Property(bool, notify=changed)
    def isAcademic(self) -> bool:
        return self._current == WORKSPACE_ACADEMIC

    def align(self, mode: str, reload: bool = True) -> None:
        """Aktif alani ayar dosyasini ezmeden verilen moda hizalar (ice aktarma/gorunum gecisleri icin)."""
        if mode not in VALID_WORKSPACES or mode == self._current:
            return
        self._current = mode
        self._library.workspace_mode = mode
        if reload:
            self._library.reload()
        self.changed.emit()

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode not in VALID_WORKSPACES:
            return
        self._ctx.user_settings.set(SETTING_WORKSPACE, mode)
        self.align(mode)
        if mode == WORKSPACE_GENERAL and self._get_view() in ACADEMIC_VIEWS:
            self._set_view("showcase")

    @Slot(int, str, result=bool)
    def moveResource(self, resource_id: int, target: str) -> bool:
        if target not in VALID_WORKSPACES:
            return False
        resources = self._ctx.controllers.resources
        resource = resources.get_resource(resource_id)
        if resource is None:
            return False
        meta = {**(resource.extra_metadata or {}), "workspace": target}
        if resources.update_resource(resource_id, {"extra_metadata": meta}) is None:
            return False
        self._library.reload()
        if target != self._current and self._library.selectedResource.get("id") == resource_id:
            self._library.closeDrawer()
        else:
            self._library.update_selected_if_matches(resource_id)
        label = "Akademik" if target == WORKSPACE_ACADEMIC else "Genel"
        self._ctx.notify.info(f"Kaynak {label} alana taşındı.")
        return True
