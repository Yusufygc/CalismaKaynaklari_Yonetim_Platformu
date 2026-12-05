"""Worker sinyallerini kapanisa dayanikli yayar."""
from typing import Any

from PySide6.QtCore import QObject

from core.logger import log


def emit_safely(signals: QObject, name: str, *args: Any) -> None:
    """`signals.<name>.emit(*args)`; uygulama kapanirken sinyal nesnesi silinmisse (RuntimeError) sonucu atar."""
    try:
        getattr(signals, name).emit(*args)
    except RuntimeError:
        log.debug("Worker sonucu atildi: sinyal nesnesi silinmis (%s)", name)
