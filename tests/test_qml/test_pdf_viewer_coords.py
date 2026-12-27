"""PDF.js dondurme koordinat donusumu (`coords.js`), cift sayfa CSS Grid ve sema testi."""
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QJSEngine

from ui_qml.pdf_web_scheme import PdfPathRegistry, PdfSchemeHandler

VIEWER_DIR = Path(__file__).resolve().parents[2] / "assets" / "pdfviewer"


def _load_coords_engine() -> QJSEngine:
    engine = QJSEngine()
    source = (VIEWER_DIR / "coords.js").read_text(encoding="utf-8")
    stripped = re.sub(r"^export\s+", "", source, flags=re.MULTILINE)
    result = engine.evaluate(stripped)
    assert not result.isError(), result.toString()
    return engine


class _FakeJob(QObject):
    def __init__(self, url: str) -> None:
        super().__init__()
        self._url = QUrl(url)
        self.content_type = None
        self.data = None
        self.error = None

    def requestUrl(self) -> QUrl:
        return self._url

    def reply(self, content_type, buf) -> None:
        self.content_type = bytes(content_type)
        self.data = bytes(buf.readAll()) if hasattr(buf, "readAll") else bytes(buf.data())

    def fail(self, error) -> None:
        self.error = error


@pytest.mark.parametrize(
    ("rot", "expected_pt", "expected_dim"),
    [
        (0, [100, 50], {"w": 600, "h": 800}),
        (90, [750, 100], {"w": 800, "h": 600}),
        (180, [500, 750], {"w": 600, "h": 800}),
        (270, [50, 500], {"w": 800, "h": 600}),
        (450, [750, 100], {"w": 800, "h": 600}),
    ],
)
def test_coords_js_transforms_and_roundtrips_all_rotations(qapp, rot, expected_pt, expected_dim):
    engine = _load_coords_engine()
    pt = engine.evaluate(f"toViewPoint(100, 50, 600, 800, {rot})").toVariant()
    dim = engine.evaluate(f"viewDimensions(600, 800, {rot})").toVariant()
    back = engine.evaluate(f"toBasePoint({pt[0]}, {pt[1]}, 600, 800, {rot})").toVariant()
    poly_back = engine.evaluate(
        f"transformPolygon(transformPolygon([[10,20],[50,20],[50,35],[10,35]], 600, 800, {rot}, false), 600, 800, {rot}, true)"
    ).toVariant()

    assert pt == expected_pt
    assert dim == expected_dim
    assert back == [100, 50]
    assert poly_back == [[10, 20], [50, 20], [50, 35], [10, 35]]


def test_spread_css_uses_two_column_grid_and_app_resets_fit_and_rotates_in_place():
    css = (VIEWER_DIR / "viewer.css").read_text(encoding="utf-8")
    js = (VIEWER_DIR / "app.js").read_text(encoding="utf-8")

    assert "display: grid;" in css
    assert "grid-template-columns: repeat(2, max-content);" in css
    assert "margin-left: 10%" not in css
    assert "function applyRotation()" in js
    assert re.search(r'case "rotate":\s+applyRotation\(\);', js)
    assert re.search(r'case "setSpread":[\s\S]*?fitMode = "width";[\s\S]*?layoutPages\(\);', js)


def test_scheme_handler_serves_coords_js(qapp):
    handler = PdfSchemeHandler(PdfPathRegistry())
    job = _FakeJob("pkm-pdf://viewer/coords.js")
    handler.requestStarted(job)

    assert job.error is None
    assert job.content_type == b"application/javascript; charset=utf-8"
    assert b"toViewPoint" in job.data


def test_app_js_uses_detached_canvas_cancellation_and_debounced_wheel_zoom():
    js = (VIEWER_DIR / "app.js").read_text(encoding="utf-8")

    assert "function cancelAllRenders()" in js
    assert "renderTasks" in js
    assert "RenderingCancelledException" in js
    assert "oldCanvas.replaceWith(canvas)" in js
    assert "oldTl.replaceWith(tlDiv)" in js
    assert "zoomRenderTimer" in js
