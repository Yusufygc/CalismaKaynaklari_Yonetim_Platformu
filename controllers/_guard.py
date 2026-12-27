"""UI sinirindaki ortak hata yakalama kalibi (`guarded` dekoratoru ve `run_guarded` yardimcisi).

Servis hatasi arayuze tasmaz: log'a yazilir, kullaniciya `event_bus.error_occurred` ile bildirilir (toast) ve
cagri `default` dondurur. Basari sinyalleri cagiran metotta kalir."""
from collections.abc import Callable
from functools import wraps
from typing import Any

from core.events import event_bus
from core.exceptions import PKMBaseError
from core.logger import log
from pdfkit.domain.errors import PdfkitError


def run_guarded(fn: Callable[[], Any], message: str, default: Any = None, *, notify: bool = True) -> Any:
    """`fn()`'i UI sinirinda calistirir; hatada log'lar, istenirse toast yayar ve `default` dondurur.
    Degisebilir varsayilan icin fabrika verin (`dict`): her hatada yeni nesne doner, paylasilmaz."""
    try:
        return fn()
    except (PKMBaseError, PdfkitError) as exc:
        log.exception("%s: %s", message, exc)
        if notify:
            event_bus.error_occurred.emit(str(exc))
        return default() if callable(default) else default
    except Exception as exc:
        log.exception("%s: %s", message, exc)
        if notify:
            event_bus.error_occurred.emit(f"{message}: beklenmeyen bir hata oluştu.")
        return default() if callable(default) else default


def guarded(message: str, default: Any = None, *, notify: bool = True) -> Callable:
    """`notify=False`: arka plan bakim islemi; hata yalniz log'a yazilir, kullaniciya gosterilmez."""

    def decorate(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            return run_guarded(lambda: func(*args, **kwargs), message, default, notify=notify)

        return wrapper

    return decorate
