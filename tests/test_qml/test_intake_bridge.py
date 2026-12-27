from pathlib import Path

from services.paper_market_service import PaperResult
from tests.pdf_factory import write_text_pdf
from ui_qml.bridge import QmlBridge


class _SyncPool:
    def start(self, worker) -> None:
        worker.run()


def _make_bridge(session, monkeypatch):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = _SyncPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    monkeypatch.setattr(bridge.ctx.pdf_files, "start_download", lambda *args: None)
    return bridge


def test_classify_input_recognizes_academic_ids_and_urls(qapp, session, monkeypatch):
    intake = _make_bridge(session, monkeypatch).library.intake
    assert intake.classifyInput("10.1038/s41586-020-2649-2") == "doi"
    assert intake.classifyInput("arXiv:2301.12345") == "arxiv"
    assert intake.classifyInput("978-0-262-03384-8") == "isbn"
    assert intake.classifyInput("PMID:32511420") == "pmid"
    assert intake.classifyInput("https://example.org/page") == "url"
    assert intake.classifyInput("rastgele yazi") == ""


def test_add_by_identifier_creates_and_deduplicates(qapp, session, monkeypatch):
    bridge = _make_bridge(session, monkeypatch)
    fake_paper = PaperResult(
        title="Transformer Paper",
        authors=["Ashish Vaswani"],
        year=2017,
        citation_count=100,
        url="https://arxiv.org/abs/1706.03762",
        abstract="Ozet",
        doi="10.48550/arXiv.1706.03762",
        venue="arXiv",
        is_open_access=True,
        has_pdf=True,
        pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
    )
    monkeypatch.setattr(
        "workers.identifier_resolve_worker.IdentifierResolver.resolve",
        lambda self, raw: fake_paper,
    )
    events = []
    bridge.library.intake.identifierResolved.connect(lambda ok, rid: events.append((ok, rid)))

    bridge.library.intake.addByIdentifier("arXiv:1706.03762", 0, "INBOX", 2)
    bridge.library.intake.addByIdentifier("arXiv:1706.03762", 0, "INBOX", 2)

    all_resources = bridge.controllers.resources.load_resources_with_filters({})
    assert len(all_resources) == 1
    assert all_resources[0].extra_metadata["oa_pdf_url"] == "https://arxiv.org/pdf/1706.03762.pdf"
    assert len(events) == 2 and events[0] == events[1] and events[0][0] is True


def test_attach_pdf_links_to_existing_resource_and_switches_open_reader(qapp, session, monkeypatch, tmp_path: Path):
    bridge = _make_bridge(session, monkeypatch)
    monkeypatch.setattr(bridge.ctx, "auto_metadata_enabled", lambda: False)
    res = bridge.controllers.resources.add_resource(
        {"title": "Mevcut Makale", "url": "https://yayinci.example/m", "category_id": None, "priority": 2}
    )
    bridge.reader.openReader(res.id)
    assert bridge.currentView == "reader"

    pdf_path = tmp_path / "makale.pdf"
    write_text_pdf(pdf_path, ["Sample academic text layer for attachment verification " * 3])
    bridge.library.intake.attachPdf(res.id, pdf_path.as_uri())

    all_resources = bridge.controllers.resources.load_resources_with_filters({})
    assert len(all_resources) == 1  # yeni kopya kaynak olusmadi
    assert all_resources[0].extra_metadata.get("local_pdf")
    assert bridge.currentView == "pdfReader"


def test_import_paths_handles_folder_and_bib(qapp, session, monkeypatch, tmp_path: Path):
    bridge = _make_bridge(session, monkeypatch)
    monkeypatch.setattr(bridge.ctx, "auto_metadata_enabled", lambda: False)
    folder = tmp_path / "papers"
    folder.mkdir()
    write_text_pdf(folder / "one.pdf", ["First paper text layer content " * 3])
    write_text_pdf(folder / "two.pdf", ["Second paper text layer content " * 3])
    bib = tmp_path / "refs.bib"
    bib.write_text('@article{k, title={Bib Paper}, doi={10.1000/bib}, year={2024}}', encoding="utf-8")

    bridge.library.intake.importPaths([folder.as_uri(), bib.as_uri()])

    titles = {r.title for r in bridge.controllers.resources.load_resources_with_filters({})}
    assert "Bib Paper" in titles
    assert len(titles) == 3
    assert bridge.library.intake.isBatchRunning is False
