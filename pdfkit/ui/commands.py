from collections.abc import Callable

from core.logger import log
from pdfkit.domain.anchoring import context_around
from pdfkit.domain.annotations import KIND_HIGHLIGHT, VALID_KINDS, Segment
from pdfkit.domain.errors import PdfkitError
from pdfkit.domain.sentences import extract_sentence
from pdfkit.domain.text import sanitize_text
from pdfkit.ui import messages
from pdfkit.ui.library import PdfLibrary
from pdfkit.ui.pdf_text import current_engine_fp, segment_from_selection
from pdfkit.ui.session import DocumentSession

_CONTEXT_STORED = 128  # veritabaninda tutulan onceki/sonraki baglam uzunlugu
_PDFJS_ENGINE_FP = "pdfjs"


def _clean_polygon(raw_poly) -> list[tuple[float, float]] | None:
    if not isinstance(raw_poly, (list, tuple)) or len(raw_poly) < 3:
        return None
    pts = [(float(pt[0]), float(pt[1])) for pt in raw_poly if isinstance(pt, (list, tuple)) and len(pt) >= 2]
    return pts if len(pts) >= 3 else None


def _parse_rich_segments(raw_segments: list | None) -> list[Segment]:
    """PDF.js'den gelen segment listesini dogrular ve `Segment` nesnelerine cevirir."""
    segments: list[Segment] = []
    for item in raw_segments or []:
        if not isinstance(item, dict):
            continue
        page = max(0, int(item.get("page", 0)))
        start = max(0, int(item.get("start", 0)))
        end = max(start, int(item.get("end", start)))
        text = sanitize_text(str(item.get("text") or ""))
        polys = [p for p in (_clean_polygon(rp) for rp in (item.get("polygons") or [])) if p]
        segments.append(Segment(page=page, start=start, end=end, text=text, polygons=polys or None))
    return segments


def _rich_kind(raw: object) -> str:
    kind = str(raw or KIND_HIGHLIGHT)
    return kind if kind in VALID_KINDS else KIND_HIGHLIGHT


def _rich_quote(payload: dict, segments: list[Segment], kind: str) -> str:
    quote = sanitize_text(str(payload.get("quote") or " ".join(s.text for s in segments))).strip()
    return quote or ("[Seçili alan]" if kind == "area" else "")


def _context_pair(payload: dict) -> tuple[str | None, str | None, str | None]:
    prefix = sanitize_text(str(payload.get("prefix") or ""))[-_CONTEXT_STORED:] or None
    suffix = sanitize_text(str(payload.get("suffix") or ""))[:_CONTEXT_STORED] or None
    comment = sanitize_text(str(payload.get("comment") or "")).strip() or None
    return prefix, suffix, comment


def add_rich_highlight(commands: "AnnotationCommands", payload: dict) -> int:
    """PDF.js'den gelen tek/cok parcali, highlight/underline/area alintisini kaydeder."""
    document = commands._session.document
    segments = _parse_rich_segments(payload.get("segments"))
    if document is None or not segments:
        commands._notify("error", messages.NO_SELECTION)
        return 0
    kind = _rich_kind(payload.get("kind"))
    quote = _rich_quote(payload, segments, kind)
    label_key = str(payload.get("labelKey") or "important")
    existing = commands._existing_at(segments[0]) if len(segments) == 1 and kind != "area" else None
    if existing is not None:
        return commands._relabel(existing.id, label_key)
    prefix, suffix, comment = _context_pair(payload)

    def create() -> int:
        service = commands._library.annotations()
        created = service.create_highlight(
            document.id, quote, segments, label_key,
            comment=comment, prefix=prefix, suffix=suffix, engine_fp=_PDFJS_ENGINE_FP,
        )
        if kind != KIND_HIGHLIGHT:
            created = service.set_kind(created.id, kind)
        commands._session.annotations_model.upsert(created)
        if not payload.get("silent"):
            commands._notify("info", messages.HIGHLIGHT_SAVED)
        return created.id

    return commands._guard(create, 0)


def relink_rich(commands: "AnnotationCommands", annotation_id: int, payload: dict) -> bool:
    """Yetim alintiyi PDF.js secimine (tek/cok parcali) yeniden baglar."""
    segments = _parse_rich_segments(payload.get("segments"))
    if not segments:
        commands._notify("error", messages.NO_SELECTION)
        return False
    quote = _rich_quote(payload, segments, KIND_HIGHLIGHT)
    prefix = sanitize_text(str(payload.get("prefix") or ""))[-_CONTEXT_STORED:] or None
    suffix = sanitize_text(str(payload.get("suffix") or ""))[:_CONTEXT_STORED] or None

    def run() -> bool:
        updated = commands._library.annotations().relink(
            annotation_id, segments, quote, prefix=prefix, suffix=suffix, engine_fp=_PDFJS_ENGINE_FP,
        )
        commands._session.annotations_model.upsert(updated)
        commands._notify("info", messages.HIGHLIGHT_RELINKED)
        return True

    return commands._guard(run, False)


def add_rich_term(commands: "AnnotationCommands", payload: dict) -> int:
    """PDF.js seciminden kelime kaydeder."""
    document = commands._session.document
    word = " ".join(sanitize_text(str(payload.get("word") or "")).split())
    translation = sanitize_text(str(payload.get("translation") or "")).strip()
    if document is None or not word or not translation:
        commands._notify("error", messages.NO_SELECTION)
        return 0
    segments = _parse_rich_segments(payload.get("segments"))
    sentence = sanitize_text(str(payload.get("contextSentence") or "")).strip() or None

    def run() -> int:
        term = commands._library.annotations().create_term(
            document.id, word, translation,
            context_sentence=sentence, segments=segments, engine_fp=_PDFJS_ENGINE_FP,
        )
        commands._session.reload_terms()
        commands._notify("info", messages.TERM_SAVED_FMT.format(word=word))
        return term.id

    return commands._guard(run, 0)


class AnnotationCommands:
    """Acik belgede yazma islemleri: alinti, sayfa notu, kelime. Servise yazar, modeli artimli gunceller
    (yalniz etkilenen satir), kullaniciya bildirim gonderir. Hata UI sinirinda yakalanir: islem basarisizsa
    0 / False doner ve hata bildirimi gonderilir.

    Alinti eklemede geometri secimden hazir gelir (`segment_from_selection`), ek hesap yapilmaz."""

    def __init__(
        self, session: DocumentSession, library: PdfLibrary, notify: Callable[[str, str], None]
    ) -> None:
        self._session = session
        self._library = library
        self._notify = notify

    # ------------------------------------------------------------------ #
    # Alintilar
    # ------------------------------------------------------------------ #

    def add_highlight(self, selection: dict, label_key: str) -> int:
        resolved = self._session.resolve_selection(selection)
        document = self._session.document
        if resolved is None or document is None:
            self._notify("error", messages.NO_SELECTION)
            return 0
        page, qt_selection = resolved
        segment = segment_from_selection(page, qt_selection)
        quote = segment.text.strip()
        existing = self._existing_at(segment)
        if existing is not None:  # Ayni metin tekrar alintilaniyor: yeni kayit yerine anlam etiketini guncelle.
            relabeled = self._relabel(existing.id, label_key)
            if relabeled:
                self._notify("info", messages.HIGHLIGHT_RELABELED)
            return relabeled

        before, after = context_around(self._session.provider.text_of(page), segment.start, segment.end)

        def create() -> int:
            created = self._library.annotations().create_highlight(
                document.id, quote, [segment], label_key,
                prefix=before[-_CONTEXT_STORED:] or None, suffix=after[:_CONTEXT_STORED] or None,
                engine_fp=current_engine_fp(),
            )
            self._session.annotations_model.upsert(created)
            self._notify("info", messages.HIGHLIGHT_SAVED)
            return created.id

        return self._guard(create, 0)

    def relink(self, annotation_id: int, selection: dict) -> bool:
        """Konumu bulunamayan (yetim) alintiyi kullanicinin yeni sectigi metne baglar: metin, baglam ve geometri
        yeni secimden alinir; anlam etiketi, yorum ve etiketler korunur."""
        resolved = self._session.resolve_selection(selection)
        if resolved is None:
            self._notify("error", messages.NO_SELECTION)
            return False
        page, qt_selection = resolved
        segment = segment_from_selection(page, qt_selection)
        before, after = context_around(self._session.provider.text_of(page), segment.start, segment.end)

        def run() -> bool:
            updated = self._library.annotations().relink(
                annotation_id, [segment], segment.text,
                prefix=before[-_CONTEXT_STORED:] or None, suffix=after[:_CONTEXT_STORED] or None,
                engine_fp=current_engine_fp(),
            )
            self._session.annotations_model.upsert(updated)
            self._notify("info", messages.HIGHLIGHT_RELINKED)
            return True

        return self._guard(run, False)

    def set_label(self, annotation_id: int, label_key: str) -> bool:
        return self._relabel(annotation_id, label_key) != 0

    def set_comment(self, annotation_id: int, comment: str) -> bool:
        return self._update(lambda: self._library.annotations().set_comment(annotation_id, comment))

    def set_tags(self, annotation_id: int, tags: list[str]) -> bool:
        return self._update(lambda: self._library.annotations().set_tags(annotation_id, tags))

    def delete(self, annotation_id: int) -> bool:
        def run() -> bool:
            self._library.annotations().delete_highlight(annotation_id)
            self._session.annotations_model.remove(annotation_id)
            self._notify("info", messages.HIGHLIGHT_DELETED)
            return True

        return self._guard(run, False)

    def delete_many(self, annotation_ids: list[int]) -> int:
        def run() -> int:
            count = self._library.annotations().delete_highlights(annotation_ids)
            self._session.annotations_model.remove_many(annotation_ids)
            if count:
                self._notify("info", messages.HIGHLIGHTS_DELETED_FMT.format(count=count))
            return count

        return self._guard(run, 0)

    # ------------------------------------------------------------------ #
    # Sayfa notlari
    # ------------------------------------------------------------------ #

    def add_note(self, page: int, x: float, y: float, text: str) -> int:
        document = self._session.document
        if document is None:
            return 0

        def run() -> int:
            note = self._library.annotations().create_note(document.id, page, x, y, text)
            self._session.notes_model.upsert(note)
            return note.id

        return self._guard(run, 0)

    def update_note(self, note_id: int, text: str) -> bool:
        def run() -> bool:
            self._session.notes_model.upsert(self._library.annotations().update_note(note_id, text))
            return True

        return self._guard(run, False)

    def delete_note(self, note_id: int) -> bool:
        def run() -> bool:
            self._library.annotations().delete_note(note_id)
            self._session.notes_model.remove(note_id)
            return True

        return self._guard(run, False)

    # ------------------------------------------------------------------ #
    # Kelimeler
    # ------------------------------------------------------------------ #

    def add_term(self, selection: dict, translation: str) -> int:
        resolved = self._session.resolve_selection(selection)
        document = self._session.document
        if resolved is None or document is None:
            self._notify("error", messages.NO_SELECTION)
            return 0
        page, qt_selection = resolved
        segment = segment_from_selection(page, qt_selection)
        word = " ".join(sanitize_text(segment.text).split())
        sentence = extract_sentence(self._session.provider.text_of(page), segment.start, segment.end - segment.start)

        def run() -> int:
            term = self._library.annotations().create_term(
                document.id, word, translation,
                context_sentence=sentence, segments=[segment], engine_fp=current_engine_fp(),
            )
            self._session.reload_terms()
            self._notify("info", messages.TERM_SAVED_FMT.format(word=word))
            return term.id

        return self._guard(run, 0)

    def delete_term(self, term_id: int) -> bool:
        def run() -> bool:
            self._library.annotations().delete_term(term_id)
            self._session.reload_terms()
            self._notify("info", messages.TERM_DELETED)
            return True

        return self._guard(run, False)

    # ------------------------------------------------------------------ #
    # Yardimcilar
    # ------------------------------------------------------------------ #

    def _existing_at(self, segment: Segment):
        for annotation in self._session.annotations_model.annotations_on_page(segment.page):
            only = annotation.segments[0] if len(annotation.segments) == 1 else None
            if only and (only.page, only.start, only.end) == (segment.page, segment.start, segment.end):
                return annotation
        return None

    def _relabel(self, annotation_id: int, label_key: str) -> int:
        def run() -> int:
            # Etiket degisince acik renk gecersiz olur; renk etiketten turetilir.
            updated = self._library.annotations().set_label(annotation_id, label_key, None)
            self._session.annotations_model.upsert(updated)
            return updated.id

        return self._guard(run, 0)

    def _update(self, change: Callable[[], object]) -> bool:
        def run() -> bool:
            self._session.annotations_model.upsert(change())
            return True

        return self._guard(run, False)

    def _guard(self, run: Callable[[], object], failure):
        try:
            return run()
        except PdfkitError as exc:
            self._notify("error", str(exc))
        except Exception:
            log.exception("pdfkit islemi basarisiz")
            self._notify("error", messages.OPERATION_FAILED)
        return failure
