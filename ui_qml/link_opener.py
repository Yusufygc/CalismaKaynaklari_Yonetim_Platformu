"""Dis adresleri ve yerel dosyalari varsayilan uygulamada acma politikasi (tek yer).

Kayittaki adresler disaridan gelir (ice alma, senkron, PDF icindeki baglanti): `javascript:`, `ms-msdt:` ya da
`file:///x.exe` gibi adresler acilmaz."""
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from core.constants.strings import AppStrings
from core.logger import log
from utils.url_utils import LOCAL_OPEN_EXTENSIONS, is_safe_external_link


def open_external_link(url: str, notify) -> None:
    """Yalnizca guvenli semalar (http/https/mailto); aksi halde engellenir ve kullaniciya bildirilir."""
    if not is_safe_external_link(url):
        log.warning("Baglanti engellendi (izin verilmeyen sema): %s", url)
        notify.error(AppStrings.NOTIFICATION_LINK_BLOCKED)
        return
    QDesktopServices.openUrl(QUrl(url.strip()))


def open_resource_url(url: str, notify) -> None:
    """Guvenli sema ya da var olan yerel belge/medya dosyasi (LOCAL_OPEN_EXTENSIONS)."""
    target = QUrl((url or "").strip())
    local = target.toLocalFile() if target.isLocalFile() else ""
    if local and Path(local).suffix.lower() in LOCAL_OPEN_EXTENSIONS and Path(local).is_file():
        QDesktopServices.openUrl(target)
        return
    open_external_link(url or "", notify)
