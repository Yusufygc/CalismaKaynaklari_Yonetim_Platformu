"""QML gorsel isteklerinde HTTP/1.1 kullanan NetworkAccessManager fabrikasi.

Bazi ag/sunucularda (ornegin `i.ytimg.com`) Qt'nin varsayilan HTTP/2 baglantisi
`RemoteHostClosedError` ile kapanir; HTTP/1.1 ile kapak resimleri sorunsuz yuklenir."""
from __future__ import annotations

from PySide6.QtCore import QIODevice, QObject
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtQml import QQmlApplicationEngine, QQmlNetworkAccessManagerFactory


class Http1NetworkAccessManager(QNetworkAccessManager):
    """Tum QML ag isteklerinde `Http2AllowedAttribute=False` ayarlar."""

    def createRequest(
        self,
        op: QNetworkAccessManager.Operation,
        original_req: QNetworkRequest,
        outgoing_data: QIODevice | None = None,
    ) -> QNetworkReply:
        req = QNetworkRequest(original_req)
        req.setAttribute(QNetworkRequest.Attribute.Http2AllowedAttribute, False)
        return super().createRequest(op, req, outgoing_data)


class Http1NetworkAccessManagerFactory(QQmlNetworkAccessManagerFactory):
    """QML motoru icin HTTP/1.1 `QNetworkAccessManager` ureticisi."""

    def create(self, parent: QObject) -> QNetworkAccessManager:
        return Http1NetworkAccessManager(parent)


def install_http1_network_factory(engine: QQmlApplicationEngine) -> None:
    """Fabrikayi motora baglar ve Python GC'ye karsi referansi motorda tutar."""
    factory = Http1NetworkAccessManagerFactory()
    engine.setNetworkAccessManagerFactory(factory)
    engine._http1_nam_factory = factory  # type: ignore[attr-defined]
