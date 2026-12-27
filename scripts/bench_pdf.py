"""PDF okuyucu performans olcumu (tekrarlanabilir; harici PDF gerekmez).

Kullanim (proje kokunden):
    .venv/Scripts/python.exe scripts/bench_pdf.py [--pages 15] [--annotations 25,100,300] [--pdf gercek.pdf] [--json cikti.json]

Olcer:
  - tam metin cikarimi (pypdfium2)
  - pdfkit: belge acma, tek alinti ekleme (add_rich_highlight), toplu silme
"""
import argparse
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_WORDS = (
    "arastirma yontem bulgu sonuc model veri analiz deney hipotez degisken ornek kuram "
    "literatur siniflandirma ogrenme sinir agi katman egitim dogruluk hata kayip optimizasyon "
    "dikkat mekanizmasi temsil vektor gomme dizi cumle belge kume ozellik cikarim"
).split()


def build_pdf(pages: int, lines_per_page: int = 46, seed: int = 7) -> bytes:
    """Cok sayfali (612x792), Helvetica 10pt, yogun metinli gecerli PDF."""
    rng = random.Random(seed)
    objects: list[bytes] = [b"", b""]
    kids = []
    page_bodies = []
    for _ in range(pages):
        content = ["BT", "/F1 10 Tf", "50 750 Td", "15 TL"]
        for i in range(lines_per_page):
            line = " ".join(rng.choice(_WORDS) for _ in range(14)).capitalize() + "."
            content.append(f"({line}) Tj" if i == 0 else f"T* ({line}) Tj")
        content.append("ET")
        page_bodies.append("\n".join(content).encode("latin-1"))
    first_page_obj = 4
    font_ref = 3
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for index, stream in enumerate(page_bodies):
        page_obj = first_page_obj + index * 2
        kids.append(f"{page_obj} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {page_obj + 1} 0 R "
            f"/Resources << /Font << /F1 {font_ref} 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {pages} >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


def best_ms(fn, repeat: int = 3) -> float:
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best * 1000


def run(pages: int, source_pdf: Path | None = None) -> dict:
    """Taban olcum: pypdfium2 tam metin cikarimi."""
    from pdfkit.api import extract_page_texts

    results: dict = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        pdf = Path(tmp) / "bench.pdf"
        data = source_pdf.read_bytes() if source_pdf else build_pdf(pages)
        pdf.write_bytes(data)
        results["pdf_kb"] = round(pdf.stat().st_size / 1024)
        results["source"] = "gercek" if source_pdf else "sentetik"
        start = time.perf_counter()
        extracted = extract_page_texts(pdf)
        elapsed = time.perf_counter() - start
        results["pages"] = len(extracted)
        results["extract_ms_per_page"] = round(1000 * elapsed / max(1, results["pages"]), 1)
    return results


def run_pdfkit(pages: int, annotation_counts: list[int], source_pdf: Path | None = None) -> list[dict]:
    """pdfkit yolu: belge acma, tek alinti ekleme ve toplu silme."""
    from PySide6.QtWidgets import QApplication
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import pdfkit.infra.orm  # noqa: F401
    from models import Base, Resource
    from pdfkit.api import PdfBridge, PdfLibrary, extract_page_texts
    from pdfkit.app.documents import DocumentService
    from pdfkit.app.importing import prepare_pdf
    from pdfkit.domain.annotations import Segment
    from pdfkit.infra.file_store import FileStore
    from pdfkit.ui.commands import add_rich_highlight
    from pdfkit.ui.models import AnnotationListModel
    from pdfkit.ui.session import DocumentSession

    class _NoCatalog:
        def create_pdf_resource(self, *args):
            return None

        def legacy_pdfs(self):
            return []

        def repoint(self, *args):
            return False

    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        pdf = root / "bench.pdf"
        pdf.write_bytes(source_pdf.read_bytes() if source_pdf else build_pdf(pages))
        _app = QApplication.instance() or QApplication([])
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        store = FileStore(root / "pdfs")
        prepared = prepare_pdf(pdf, store)
        resource = Resource(title="Bench", url=store.absolute(prepared.stored.rel_path).as_uri())
        db.add(resource)
        db.commit()
        document = DocumentService(db, store).register(prepared, resource.id, "local")
        library = PdfLibrary(db, lambda: store.root, _NoCatalog(), lambda: None, lambda url: None)
        service = library.annotations()
        texts = extract_page_texts(store.absolute(prepared.stored.rel_path))
        page_count = max(1, len(texts))

        def seed(count: int) -> None:
            for i in range(count):
                page = i % page_count
                text = texts[page] if texts else "x"
                start = (i // page_count * 150) % max(1, len(text) - 120)
                snippet = text[start:start + 120] or "x"
                service.create_highlight(
                    document.id, snippet, [Segment(page, start, start + len(snippet), snippet)], "finding", engine_fp="pdfjs"
                )

        for count in annotation_counts:
            for existing in service.list_highlights(document.id):
                service.delete_highlight(existing.id)
            seed(count)
            session = DocumentSession(library, AnnotationListModel())
            open_ms = best_ms(lambda: (session.open(resource.id), session.close())[0], repeat=3)

            bridge = PdfBridge(library)
            bridge.openDocument(resource.id)
            timings = []
            for offset in range(5):
                start = (len(texts[0]) // 3 + offset * 40) if texts else offset * 20
                payload = {
                    "labelKey": "finding",
                    "quote": f"ornek alinti {offset}",
                    "silent": True,
                    "segments": [{"page": 0, "start": start, "end": start + 12, "text": f"ornek alinti {offset}"}],
                }
                begun = time.perf_counter()
                add_rich_highlight(bridge._commands, payload)
                timings.append((time.perf_counter() - begun) * 1000)
            add_ms = sorted(timings)[len(timings) // 2]
            doomed = [existing.id for existing in service.list_highlights(document.id)][::2]
            begun = time.perf_counter()
            bridge.deleteAnnotations(doomed)
            delete_ms = (time.perf_counter() - begun) * 1000
            bridge.closeDocument()

            results.append(
                {
                    "annotations": count,
                    "open_ms": round(open_ms, 1),
                    "add_ms": round(add_ms, 1),
                    "bulk_delete": len(doomed),
                    "bulk_delete_ms": round(delete_ms, 1),
                }
            )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pages", type=int, default=15)
    parser.add_argument("--annotations", default="25,100,300")
    parser.add_argument("--pdf", type=Path, help="Sentetik yerine bu PDF ile olc")
    parser.add_argument("--json", help="Sonucu bu dosyaya JSON olarak yaz")
    args = parser.parse_args()

    results = run(args.pages, args.pdf)
    print(f"PDF ({results['source']}): {results['pages']} sayfa, {results['pdf_kb']} KB")
    print(f"tam metin cikarimi (pypdfium2): {results['extract_ms_per_page']} ms/sayfa")
    pdfkit_results = run_pdfkit(args.pages, [int(x) for x in args.annotations.split(",")], args.pdf)
    results["pdfkit"] = pdfkit_results
    print(f"{'pdfkit':>8} {'acilis ms':>12} {'ekleme ms':>11} {'toplu silme ms':>16}")
    for item in pdfkit_results:
        print(
            f"{item['annotations']:>8} {item['open_ms']:>12} {item['add_ms']:>11} "
            f"{item['bulk_delete_ms']:>10} ({item['bulk_delete']})"
        )
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
