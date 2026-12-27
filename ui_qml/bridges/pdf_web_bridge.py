"""PDF.js (`QtWebEngine`) okuyucu ile `PdfBridge` arasindaki `QWebChannel` koprusu (`bridge.pdf.web`).

Calisma aninda `models` veya `sqlalchemy` import etmez."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication

from pdfkit.api import effective_color, name_for_label
from pdfkit.ui.commands import add_rich_highlight, add_rich_term, relink_rich
from ui_qml.link_opener import open_external_link
from ui_qml.pdf_web_scheme import PDF_SCHEME, VIEWER_URL, create_pdf_web_profile

if TYPE_CHECKING:
    from pdfkit.api import PdfBridge
    from ui_qml.context import BridgeContext


def _serialize_one_annotation(annotation) -> dict:
    segments = [
        {
            "page": s.page,
            "start": s.start,
            "end": s.end,
            "text": s.text,
            "polygons": [[list(p) for p in poly] for poly in (s.polygons or [])],
        }
        for s in annotation.segments
    ]
    return {
        "id": annotation.id,
        "uid": annotation.uid,
        "kind": getattr(annotation, "kind", "highlight") or "highlight",
        "labelKey": annotation.label_key,
        "label": name_for_label(annotation.label_key),
        "color": effective_color(annotation.label_key, annotation.color),
        "comment": annotation.comment or "",
        "tags": list(annotation.tags),
        "quote": annotation.quote_exact,
        "status": annotation.status,
        "page": annotation.page if annotation.page is not None else -1,
        "segments": segments,
    }


def _serialize_one_note(note) -> dict:
    return {"id": note.id, "uid": note.uid, "page": note.page, "x": note.x, "y": note.y, "text": note.text}


def _serialize_annotations(pdf: "PdfBridge") -> list[dict]:
    return [_serialize_one_annotation(annotation) for annotation, _rect in pdf.annotations.rows_with_rect()]


def _serialize_notes(pdf: "PdfBridge") -> list[dict]:
    return [_serialize_one_note(n) for n in pdf.notes.all_notes()]


def _delta_payload(
    *,
    upsert_annotations: list[dict] = (),
    remove_annotation_ids: list[int] = (),
    upsert_notes: list[dict] = (),
    remove_note_ids: list[int] = (),
) -> dict:
    return {
        "delta": True,
        "upsertAnnotations": list(upsert_annotations),
        "removeAnnotationIds": list(remove_annotation_ids),
        "upsertNotes": list(upsert_notes),
        "removeNoteIds": list(remove_note_ids),
    }


def _model_items_in_range(model, first: int, last: int, kind: str) -> list[dict]:
    items = []
    for row in range(first, last + 1):
        item_id = model.data(model.index(row), model.IdRole)
        if item_id is None:
            continue
        obj = model.annotation(int(item_id)) if kind == "ann" else model.note(int(item_id))
        if obj is not None:
            items.append(_serialize_one_annotation(obj) if kind == "ann" else _serialize_one_note(obj))
    return items


def _model_ids_in_range(model, first: int, last: int) -> list[int]:
    ids = []
    for row in range(first, last + 1):
        item_id = model.data(model.index(row), model.IdRole)
        if item_id is not None:
            ids.append(int(item_id))
    return ids


def _parse_json(raw: str, default):
    try:
        return json.loads(raw) if raw else default
    except (TypeError, ValueError):
        return default


def _document_payload(pdf: "PdfBridge", theme: dict) -> dict:
    header = pdf.currentDocument
    if not header:
        return {"documentId": 0}
    doc_id = header["documentId"]
    return {
        "documentId": doc_id,
        "resourceId": header["resourceId"],
        "pdfUrl": f"{PDF_SCHEME}://doc/{doc_id}.pdf",
        "pageCount": header["pageCount"],
        "hasTextLayer": bool(header["hasTextLayer"]),
        "readingState": dict(pdf.readingState),
        "labels": list(pdf.labels),
        "annotations": _serialize_annotations(pdf),
        "notes": _serialize_notes(pdf),
        "theme": theme,
    }


def _item_key(item: dict) -> tuple[int, str] | None:
    segs = item.get("segments") or []
    page = int(segs[0].get("page", 0)) if segs else 0
    quote = " ".join(str(item.get("quote") or "").split())
    return (page, quote.lower()) if quote else None


def _import_one(pdf: "PdfBridge", item: dict, existing: set[tuple[int, str]]) -> bool:
    key = _item_key(item)
    if key and key in existing:
        return False
    if not add_rich_highlight(pdf._commands, {**item, "silent": True}):
        return False
    if key:
        existing.add(key)
    return True


def _import_embedded(ctx: "BridgeContext", pdf: "PdfBridge", items) -> int:
    existing = {(a.page, " ".join(a.quote_exact.split()).lower()) for a, _ in pdf.annotations.rows_with_rect()}
    dicts = [i for i in (items if isinstance(items, list) else []) if isinstance(i, dict)]
    added = sum(1 for item in dicts if _import_one(pdf, item, existing))
    if added:
        pdf._changed(added)
        ctx.notify.info(f"{added} gömülü alıntı içe aktarıldı.")
    return added


def _update_highlight(pdf: "PdfBridge", data: dict) -> bool:
    ann_id = int(data.get("id") or 0)
    ok = pdf.setLabel(ann_id, str(data.get("labelKey") or "important"))
    ok = pdf.setComment(ann_id, str(data.get("comment") or "")) and ok
    if isinstance(data.get("tags"), list):
        ok = pdf.setTags(ann_id, data["tags"]) and ok
    return bool(ok)


def _add_term(pdf: "PdfBridge", data: dict) -> int:
    term_id = add_rich_term(pdf._commands, data)
    if term_id:
        pdf.termsChanged.emit()
        pdf._changed(term_id)
    return term_id


def _copy_text(ctx: "BridgeContext", text: str) -> bool:
    if text:
        QGuiApplication.clipboard().setText(text)
        ctx.notify.info("Metin panoya kopyalandı.")
    return bool(text)


def _dispatch_action(ctx: "BridgeContext", pdf: "PdfBridge", action: str, data: dict):
    handlers = {
        "addHighlight": lambda: pdf._changed(add_rich_highlight(pdf._commands, data)),
        "updateHighlight": lambda: _update_highlight(pdf, data),
        "deleteHighlight": lambda: pdf.deleteAnnotation(int(data.get("id") or 0)),
        "relinkHighlight": lambda: bool(pdf._changed(relink_rich(pdf._commands, int(data.get("id") or 0), data))),
        "addNote": lambda: pdf.addNote(int(data.get("page", 0)), float(data.get("x", 0)), float(data.get("y", 0)), str(data.get("text") or "")),
        "updateNote": lambda: pdf.updateNote(int(data.get("id") or 0), str(data.get("text") or "")),
        "deleteNote": lambda: pdf.deleteNote(int(data.get("id") or 0)),
        "addTerm": lambda: _add_term(pdf, data),
        "importEmbedded": lambda: _import_embedded(ctx, pdf, data.get("items") or []),
        "copyText": lambda: _copy_text(ctx, str(data.get("text") or "")),
        "openExternalUrl": lambda: (open_external_link(str(data.get("url") or ""), ctx.notify), True)[1],
    }
    handler = handlers.get(action)
    return handler() if handler else None


class PdfWebBridge(QObject):
    """PDF.js okuyucu koprusu: profil, kanal, belge payload'i ve JS <-> Python islemleri."""

    documentPayloadChanged = Signal(str)
    annotationsUpdated = Signal(str)
    commandSent = Signal(str)
    themeUpdated = Signal(str)
    metricsChanged = Signal()

    def __init__(self, ctx: "BridgeContext", pdf: "PdfBridge", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._pdf = pdf
        self._profile = create_pdf_web_profile(ctx.pdf_paths, self)
        self._theme: dict = {}
        self._metrics = {"currentPage": 0, "pageCount": 0, "zoomPercent": 100, "ready": False, "searchActive": -1, "searchTotal": 0}
        self._reset_timer = QTimer(self)
        self._reset_timer.setSingleShot(True)
        self._reset_timer.setInterval(0)
        self._reset_timer.timeout.connect(self._flush_reset)
        pdf.currentDocumentChanged.connect(self._push_document)
        pdf.jumpTargetChanged.connect(self._push_jump)
        pdf.focusedAnnotationChanged.connect(self._push_focus)
        pdf.annotations.rowsInserted.connect(lambda _p, first, last: self._on_rows_changed("ann", first, last))
        pdf.annotations.dataChanged.connect(lambda top, bottom, _r=None: self._on_rows_changed("ann", top.row(), bottom.row()))
        pdf.annotations.rowsAboutToBeRemoved.connect(lambda _p, first, last: self._on_rows_removing("ann", first, last))
        pdf.annotations.modelReset.connect(self._schedule_reset)
        pdf.notes.rowsInserted.connect(lambda _p, first, last: self._on_rows_changed("note", first, last))
        pdf.notes.dataChanged.connect(lambda top, bottom, _r=None: self._on_rows_changed("note", top.row(), bottom.row()))
        pdf.notes.rowsAboutToBeRemoved.connect(lambda _p, first, last: self._on_rows_removing("note", first, last))
        pdf.notes.modelReset.connect(self._schedule_reset)

    @Slot(result=QObject)
    def webProfile(self) -> QObject:
        return self._profile

    @Property(str, constant=True)
    def viewerUrl(self) -> str:
        return VIEWER_URL

    @Property(dict, notify=metricsChanged)
    def metrics(self) -> dict:
        return dict(self._metrics)

    @Slot(str, "QVariantMap")
    def sendCommand(self, cmd: str, args: dict | None = None) -> None:
        self.commandSent.emit(json.dumps({"cmd": cmd, **(args or {})}, ensure_ascii=False))

    @Slot("QVariantMap")
    def syncTheme(self, tokens: dict) -> None:
        self._theme = dict(tokens or {})
        self.themeUpdated.emit(json.dumps(self._theme, ensure_ascii=False))

    @Slot()
    def onViewerReady(self) -> None:
        self._metrics["ready"] = True
        self.metricsChanged.emit()
        if self._theme:
            self.themeUpdated.emit(json.dumps(self._theme, ensure_ascii=False))
        self._push_document()
        self._push_jump()

    @Slot(int, int, float)
    def onPageMetrics(self, page: int, total: int, scale: float) -> None:
        self._metrics = {
            **self._metrics,
            "currentPage": max(0, page),
            "pageCount": max(0, total),
            "zoomPercent": max(10, round(scale * 100)),
        }
        self.metricsChanged.emit()

    @Slot(int, int)
    def onSearchMetrics(self, active: int, total: int) -> None:
        self._metrics = {
            **self._metrics,
            "searchActive": int(active),
            "searchTotal": max(0, int(total)),
        }
        self.metricsChanged.emit()

    @Slot(int, float, float, float, int)
    def onReadingState(self, page: int, x: float, y: float, zoom: float, seen_page: int) -> None:
        self._pdf.saveReadingState(page, x, y, zoom, seen_page)

    @Slot(str, str, result=str)
    def invoke(self, action: str, payload_json: str) -> str:
        result = _dispatch_action(self._ctx, self._pdf, action, _parse_json(payload_json, {}))
        return json.dumps({"result": result}, ensure_ascii=False)

    def _push_document(self) -> None:
        self._reset_timer.stop()
        header = self._pdf.currentDocument
        if header:
            doc = self._ctx.pdf_library.documents().get(int(header["documentId"]))
            if doc is not None:
                self._ctx.pdf_paths.register(doc.id, self._ctx.pdf_library.file_path(doc))
        self._metrics = {
            **self._metrics,
            "currentPage": 0,
            "pageCount": int(header.get("pageCount") or 0) if header else 0,
            "searchActive": -1,
            "searchTotal": 0,
        }
        self.metricsChanged.emit()
        self.documentPayloadChanged.emit(json.dumps(_document_payload(self._pdf, self._theme), ensure_ascii=False))

    def _on_rows_changed(self, kind: str, first: int, last: int) -> None:
        if not self._pdf.currentDocument or self._reset_timer.isActive():
            return
        model = self._pdf.annotations if kind == "ann" else self._pdf.notes
        items = _model_items_in_range(model, first, last, kind)
        if not items:
            return
        payload = _delta_payload(upsert_annotations=items) if kind == "ann" else _delta_payload(upsert_notes=items)
        self.annotationsUpdated.emit(json.dumps(payload, ensure_ascii=False))

    def _on_rows_removing(self, kind: str, first: int, last: int) -> None:
        if not self._pdf.currentDocument or self._reset_timer.isActive():
            return
        model = self._pdf.annotations if kind == "ann" else self._pdf.notes
        ids = _model_ids_in_range(model, first, last)
        if not ids:
            return
        payload = _delta_payload(remove_annotation_ids=ids) if kind == "ann" else _delta_payload(remove_note_ids=ids)
        self.annotationsUpdated.emit(json.dumps(payload, ensure_ascii=False))

    def _schedule_reset(self) -> None:
        if self._pdf.currentDocument:
            self._reset_timer.start()

    def _flush_reset(self) -> None:
        if not self._pdf.currentDocument:
            return
        payload = {"annotations": _serialize_annotations(self._pdf), "notes": _serialize_notes(self._pdf)}
        self.annotationsUpdated.emit(json.dumps(payload, ensure_ascii=False))

    def _push_jump(self) -> None:
        target = self._pdf.jumpTarget
        if target and target.get("token") is not None:
            self.sendCommand("jump", dict(target))

    def _push_focus(self) -> None:
        self.sendCommand("focusAnnotation", {"id": int(self._pdf.focusedAnnotationId or 0)})
