"""LinkedInWindow'u gercek WebEngine ile yukler ve URL yonlendirmesini dener (ayri surecte calisir:
WebEngine, uygulama nesnesinden once baslatilmali; pytest'in ortak QApplication'i bunu saglayamaz)."""
import json
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QMetaObject, QObject, Q_ARG, QUrl, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtWebEngineQuick import QtWebEngineQuick  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import pdfkit.infra.orm  # noqa: E402,F401
import ui_qml.context as context  # noqa: E402
from models import Base  # noqa: E402
from utils.db_utils import register_sqlite_functions  # noqa: E402

tmp = Path(sys.argv[1])
context.default_settings_path = lambda: tmp / "user_settings.json"
context.AUTO_INDEX = False

from ui_qml.bridge import QmlBridge  # noqa: E402

qml_errors = []
qInstallMessageHandler(lambda mode, ctx, msg: qml_errors.append(msg) if "Error" in msg else None)
QQuickStyle.setStyle("Basic")
QtWebEngineQuick.initialize()
app = QGuiApplication([])
db = create_engine("sqlite:///:memory:")
register_sqlite_functions(db)
Base.metadata.create_all(db)
bridge = QmlBridge(sessionmaker(bind=db)())

engine = QQmlApplicationEngine()
engine.addImportPath(str(ROOT / "qml"))
engine.rootContext().setContextProperty("bridge", bridge)
component = QQmlComponent(engine, QUrl.fromLocalFile(str(ROOT / "qml" / "linkedin" / "LinkedInWindow.qml")))
result = {"errors": [e.toString() for e in component.errors()]}


def make(mode, start="about:blank"):
    # Uretimdeki gibi (launcher.js createObject) JS sahipli: pencere kapaninca kendini destroy() edebilsin.
    window = component.createWithInitialProperties({"mode": mode, "startUrl": QUrl(start)})
    QQmlEngine.setObjectOwnership(window, QQmlEngine.ObjectOwnership.JavaScriptOwnership)
    return window


if not result["errors"]:
    login = make("login")
    result["created"] = login is not None and login.objectName() == "linkedInWindow"
    QMetaObject.invokeMethod(login, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/feed/"))
    result["connected_after_login"] = bridge.linkedin.connected

    sync = make("sync")
    QMetaObject.invokeMethod(sync, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/my-items/saved-posts/"))
    result["syncing_on_saved"] = bridge.linkedin.syncing
    QMetaObject.invokeMethod(sync, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/login"))
    result["connected_after_expired"] = bridge.linkedin.connected
    result["syncing_after_expired"] = bridge.linkedin.syncing

    # Sayfanin actigi acilir pencere (ornegin "Google ile giris") karsilanmali.
    opener_page = "data:text/html,<script>window.open('about:blank', '_blank')</script>"
    popup_host = make("login", opener_page)
    deadline = time.monotonic() + 15
    while popup_host.property("popupCount") == 0 and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.05)
    result["popup_count"] = popup_host.property("popupCount")

    # Dogrulama ekranindayken bekleyen bir partinin sonucu zamanlayiciyi yeniden kurmamali.
    sync2 = make("sync")
    bridge.linkedin.markConnected()
    QMetaObject.invokeMethod(sync2, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/my-items/saved-posts/"))
    result["timer_on_saved"] = sync2.property("timerRunning")
    QMetaObject.invokeMethod(sync2, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/checkpoint/challenge/x"))
    bridge.linkedin.batchProcessed.emit("continue")
    result["timer_after_challenge_batch"] = sync2.property("timerRunning")
    # Parti islenirken ayni sayfada adres degisirse ikinci bir okuma baslatilmamali.
    QMetaObject.invokeMethod(sync2, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/my-items/saved-posts/"))
    sync2.setProperty("pending", True)
    sync2.setProperty("timerRunning", False)
    QMetaObject.invokeMethod(sync2, "handleUrl", Q_ARG("QVariant", "https://www.linkedin.com/my-items/saved-posts/?page=2"))
    result["timer_while_pending"] = sync2.property("timerRunning")
    # Okuma yaniti hic donmezse (sayfa yeniden yuklendi) zaman asimi bekleyisi cozup yeni tur kurmali.
    sync2.findChild(QObject, "readWatchdog").triggered.emit()
    result["pending_after_watchdog"] = sync2.property("pending")
    result["timer_after_watchdog"] = sync2.property("timerRunning")
    # Kurulan tur about:blank'te calisip sonraki olcumlere karismasin.
    QMetaObject.invokeMethod(sync2, "finish", Q_ARG("QVariant", False))

    # Ayni anda tek senkron penceresi.
    opener = QQmlComponent(engine)
    launcher = QUrl.fromLocalFile(str(ROOT / "qml" / "linkedin" / "launcher.js")).toString()
    opener.setData(
        (
            "import QtQuick\n"
            f'import "{launcher}" as L\n'
            "QtObject { property bool ok: false; Component.onCompleted: {"
            ' var a = L.openWindow("sync", {startUrl: "about:blank"});'
            ' var b = L.openWindow("sync", {startUrl: "about:blank"});'
            " ok = a !== null && a === b } }"
        ).encode(),
        # Gercek kullanim yerindeki gibi baska bir dizinden (views/) cagrilsin: goreli yol cozumu de sinanir.
        QUrl.fromLocalFile(str(ROOT / "qml" / "views" / "probe.qml")),
    )
    result["opener_errors"] = [e.toString() for e in opener.errors()]
    if not result["opener_errors"]:
        holder = opener.create()
        result["single_window"] = holder.property("ok")

    # saved_posts.js gercek sayfa yapisini taklit eden ornekte: 1. tur "daha fazla"yi acar, 2. tur okur.
    reader = QQmlComponent(engine)
    reader.setData(
        (
            "import QtQuick\n"
            "import QtQuick.Window\n"
            "import QtWebEngine\n"
            "Window {\n"
            "    property var rounds: []\n"
            "    property string script: ''\n"
            "    property url page\n"
            "    visible: true; width: 900; height: 700\n"
            "    function step() { v.runJavaScript(script, function (res) {\n"
            "        rounds = rounds.concat([res]); if (rounds.length < 2) step() }) }\n"
            "    WebEngineView { id: v; anchors.fill: parent; url: page\n"
            "        onLoadingChanged: function (r) { if (r.status === WebEngineView.LoadSucceededStatus) step() } }\n"
            "}\n"
        ).encode(),
        QUrl.fromLocalFile(str(ROOT / "qml" / "linkedin" / "reader_probe.qml")),
    )
    result["reader_errors"] = [e.toString() for e in reader.errors()]
    fixture = QUrl.fromLocalFile(str(ROOT / "tests" / "test_qml" / "fixtures" / "linkedin_saved_posts.html"))
    page_reader = reader.createWithInitialProperties({"script": bridge.linkedin.extractScript, "page": fixture})

    def rounds():
        value = page_reader.property("rounds") if page_reader is not None else []
        return value.toVariant() if hasattr(value, "toVariant") else (value or [])

    deadline = time.monotonic() + 20
    while len(rounds()) < 2 and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.05)
    result["rounds"] = rounds()

result["qml_errors"] = list(qml_errors)
print("RESULT " + json.dumps(result))
sys.stdout.flush()
app.processEvents()
