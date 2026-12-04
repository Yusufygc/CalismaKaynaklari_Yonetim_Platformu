"""LinkedInWindow'u gercek WebEngine ile yukler ve URL yonlendirmesini dener (ayri surecte calisir:
WebEngine, uygulama nesnesinden once baslatilmali; pytest'in ortak QApplication'i bunu saglayamaz)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QMetaObject, Q_ARG, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlApplicationEngine  # noqa: E402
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


def make(mode):
    return component.createWithInitialProperties({"mode": mode, "startUrl": QUrl("about:blank")})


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

print("RESULT " + json.dumps(result))
sys.stdout.flush()
app.processEvents()
