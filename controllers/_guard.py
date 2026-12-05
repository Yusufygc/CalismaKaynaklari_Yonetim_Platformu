"""Controller'larin ortak UI siniri hata kalibi (denetim bulgusu 16, DRY).

Servis hatasi arayuze tasmaz: log'a yazilir, kullaniciya `event_bus.error_occurred` ile bildirilir (toast) ve
metot `default` dondurur. Basari sinyalleri (`resource_added` vb.) metot govdesinde kalir."""
from collections.abc import Callable
from functools import wraps
from typing import Any

from core.events import event_bus
from core.logger import log


def guarded(message: str, default: Any = None, *, notify: bool = True) -> Callable:
    """`notify=False`: arka plan bakim islemi; hata yalniz log'a yazilir, kullaniciya gosterilmez.
    Degisebilir varsayilan icin fabrika verin (`dict`): her hatada yeni nesne doner, paylasilmaz."""

    def decorate(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                log.exception("%s: %s", message, exc)
                if notify:
                    event_bus.error_occurred.emit(str(exc))
                return default() if callable(default) else default

        return wrapper

    return decorate
