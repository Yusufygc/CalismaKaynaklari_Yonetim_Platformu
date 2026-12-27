"""Yan paneldeki 'Notlarim' listesi: alintilar (suzgecli) + sayfa notlari, sayfa/konum sirali."""
from pdfkit.domain.annotations import STATUS_ORPHANED
from pdfkit.domain.labels import effective_color, name_for_label


def notebook_items(rows_with_rect, load_notes, label_key: str, tag: str, only_orphaned: bool) -> list[dict]:
    """Suzgec (anlam etiketi, serbest etiket ya da yalniz yetimler) varken sayfa notlari gizlenir; `load_notes` o
    durumda hic cagrilmaz (gereksiz veritabani okumasi yok)."""
    items = [
        _highlight_item(annotation, rect)
        for annotation, rect in rows_with_rect
        if _passes(annotation, label_key, tag, only_orphaned)
    ]
    if not (label_key or tag or only_orphaned):
        items += [_note_item(note) for note in load_notes()]
    items.sort(key=lambda item: (item["page"], item["y"]))
    return items


def _passes(annotation, label_key: str, tag: str, only_orphaned: bool) -> bool:
    return (
        (not label_key or annotation.label_key == label_key)
        and (not tag or tag in annotation.tags)
        and (not only_orphaned or annotation.status == STATUS_ORPHANED)
    )


def _highlight_item(annotation, rect) -> dict:
    return {
        "kind": "highlight", "annotationKind": annotation.kind, "id": annotation.id,
        "page": annotation.page if annotation.page is not None else -1,
        "color": effective_color(annotation.label_key, annotation.color),
        "label": name_for_label(annotation.label_key), "text": annotation.quote_exact,
        "comment": annotation.comment or "", "status": annotation.status, "tags": annotation.tags,
        "x": rect[0] if rect else -1, "y": rect[1] if rect else -1,
    }


def term_item(term) -> dict:
    """Kelime havuzu satiri; `page` ilk parcanin sayfasi (konumsuz kelimede -1)."""
    return {
        "id": term.id, "uid": term.uid, "word": term.word, "translation": term.translation,
        "context": term.context_sentence or "", "page": term.segments[0].page if term.segments else -1,
        "mastery": term.mastery_level,
    }


def _note_item(note) -> dict:
    return {"kind": "note", "id": note.id, "page": note.page, "color": "", "label": "Not", "text": note.text,
            "comment": "", "status": "ok", "tags": [], "x": note.x, "y": note.y}
