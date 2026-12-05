"""Okuma konumunun kaydi: sik gelen konum guncellemeleri birlestirilip gecikmeli yazilir."""
from PySide6.QtCore import QObject, QTimer

from core.logger import log

_SAVE_DELAY_MS = 1000
_EMPTY_STATE = {"hasState": False, "page": 0, "x": 0.0, "y": 0.0, "zoom": 0.0}


class ReadingStateKeeper:
    """Son konumu bekletir; `timer` dolunca (ya da belge degisirken/kapanista) sahibi `flush` cagirir."""

    def __init__(self, library, parent: QObject) -> None:
        self._library = library
        self._pending: tuple | None = None  # (belge, sayfa, x, y, zoom, gorulen sayfa)
        self.timer = QTimer(parent)
        self.timer.setSingleShot(True)
        self.timer.setInterval(_SAVE_DELAY_MS)

    def schedule(self, document_id: int, page: int, x: float, y: float, zoom: float, *, seen_page: int) -> None:
        self._pending = (document_id, page, x, y, zoom, seen_page)
        if not self.timer.isActive():
            self.timer.start()

    def flush(self, write: bool) -> bool:
        """Bekleyen konumu yazar (`write` False ise atar). Yazildiysa True."""
        self.timer.stop()
        pending, self._pending = self._pending, None
        if pending is None or not write:
            return False
        document_id, page, x, y, zoom, seen_page = pending
        try:
            self._library.reading().save(document_id, page, x, y, zoom, seen_page=seen_page)
        except Exception:
            log.exception("Okuma durumu kaydedilemedi: belge=%s", document_id)
            return False
        return True

    def load(self, document_id: int | None) -> dict:
        """{hasState, page, x, y, zoom}; kayit yoksa hasState=False."""
        state = self._library.reading().get(document_id) if document_id is not None else None
        if not state:
            return dict(_EMPTY_STATE)
        return {"hasState": True, "page": state.last_page, "x": state.loc_x, "y": state.loc_y, "zoom": state.zoom}
