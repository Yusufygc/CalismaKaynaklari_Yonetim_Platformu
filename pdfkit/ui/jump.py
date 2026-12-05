"""Derin baglanti/arama atlamasinin hedefini cozer: once alinti, sonra sayfa notu, sonra kelime; yoksa istenen sayfa.

`PdfBridge` atlama durumunu (jeton, odak zamanlayicisi) tutar; konum hesabi burada, Qt sinyali bilmez."""
from collections.abc import Callable

from core.logger import log
from pdfkit.infra.text import locate_text

JUMP_MARGIN = 40.0  # hedefin ustunde birakilan bosluk (sayfa noktasi)

FindPosition = Callable[[int, str], tuple[float, float] | None]


def locate_target(page: int, ann_uid: str, find: str, *, model, notes, session, find_position: FindPosition) -> dict | None:
    """{page, x, y, annotationId[, find]} ya da None (ne kimlik ne gecerli sayfa)."""
    if ann_uid:
        target = _locate_uid(page, ann_uid, model, notes, session)
        if target is not None:
            return target
    if page >= 0:
        return _page_target(page, find, session, find_position)
    return None


def find_text_position(library, session, page: int, find: str) -> tuple[float, float] | None:
    """`find` metninin sayfadaki ilk konumu; bulunamazsa None (atlama sayfa basina gider, asla patlamaz)."""
    document = session.document
    if document is None:
        return None
    try:
        return locate_text(library.file_path(document), page, find)
    except Exception:
        log.warning("Aranan metnin konumu bulunamadi.", exc_info=True)
        return None


def polygon_bounds(polygons: list) -> dict:
    """QPolygonF listesinin ortak sinir kutusu {x, y, width, height}; cokgen yoksa {}."""
    left = top = float("inf")
    right = bottom = float("-inf")
    for polygon in polygons or []:
        try:
            box = polygon.boundingRect()
        except AttributeError:
            continue
        left, top = min(left, box.left()), min(top, box.top())
        right, bottom = max(right, box.right()), max(bottom, box.bottom())
    if left == float("inf"):
        return {}
    return {"x": left, "y": top, "width": right - left, "height": bottom - top}


def _locate_uid(page: int, ann_uid: str, model, notes, session) -> dict | None:
    return (
        _annotation_target(page, model.find_by_uid(ann_uid))
        or _note_target(next((n for n in notes.all_notes() if n.uid == ann_uid), None))
        or _term_target(next((t for t in session.terms if t.uid == ann_uid and t.segments), None))
    )


def _annotation_target(page: int, found) -> dict | None:
    if not found:
        return None
    annotation, rect = found
    where = annotation.page if annotation.page is not None else max(page, 0)
    y = max(rect[1] - JUMP_MARGIN, 0.0) if rect else 0.0
    return {"page": where, "x": 0.0, "y": y, "annotationId": annotation.id}


def _note_target(note) -> dict | None:
    return {"page": note.page, "x": 0.0, "y": max(note.y - JUMP_MARGIN, 0.0), "annotationId": 0} if note else None


def _term_target(term) -> dict | None:
    return {"page": term.segments[0].page, "x": 0.0, "y": 0.0, "annotationId": 0} if term else None


def _page_target(page: int, find: str, session, find_position: FindPosition) -> dict:
    count = session.document.page_count if session.document else 0
    where = min(page, max(count - 1, 0))
    target = {"page": where, "x": 0.0, "y": 0.0, "annotationId": 0}
    if find:
        target["find"] = find
        found = find_position(where, find)
        if found:
            target["y"] = max(found[1] - JUMP_MARGIN, 0.0)
    return target
