"""Katman ratchet'i (denetim bulgusu 16): QML koprusu ORM'e ve veritabani kutuphanesine dogrudan uzanmaz.

Listedekiler bilincli istisnalar (oturum kuran baglam, ORM nesnesini sozluge ceviren serilestiriciler); yeni dosya
eklenemez, listeden dusen dosya listeden de silinmelidir. Yalnizca tip icin gereken importlar `TYPE_CHECKING` altina.
"""

ALLOWED_UI_IMPORTS = {
    "ui_qml/bridge.py": {"sqlalchemy"},
    "ui_qml/bridges/library_bridge.py": {"models"},
    "ui_qml/bridges/triage_bridge.py": {"models"},
    "ui_qml/context.py": {"sqlalchemy"},
    "ui_qml/export_view.py": {"models"},
    "ui_qml/market_saver.py": {"models"},
    "ui_qml/models/resource_list_model.py": {"models"},
    "ui_qml/pdf_catalog.py": {"models"},
    "ui_qml/pdf_files.py": {"models"},
    "ui_qml/resource_form.py": {"models"},
    "ui_qml/serializers.py": {"models"},
}


def test_ui_layer_does_not_grow_orm_imports(code_metrics):
    actual = code_metrics.layer_imports("ui_qml", ("models", "sqlalchemy"))
    grown = {path: mods - ALLOWED_UI_IMPORTS.get(path, set()) for path, mods in actual.items()}
    assert not {p: m for p, m in grown.items() if m}, f"ui_qml'de yeni ORM/sqlalchemy importu: {grown}"


def test_ui_layer_allowlist_tracks_improvements(code_metrics):
    actual = code_metrics.layer_imports("ui_qml", ("models", "sqlalchemy"))
    stale = {p: m - actual.get(p, set()) for p, m in ALLOWED_UI_IMPORTS.items() if m - actual.get(p, set())}
    assert not stale, f"Iyilesme var, ALLOWED_UI_IMPORTS'u guncelleyin: {stale}"
