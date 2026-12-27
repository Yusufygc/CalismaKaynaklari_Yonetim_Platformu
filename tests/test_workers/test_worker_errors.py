"""Her worker'in hata yolu: servis patlayinca istisna thread havuzuna sizmaz, sonuc sinyali bos/hata bilgisiyle yine yayilir
(yayilmazsa arayuz "yukleniyor" durumunda takilir)."""
from unittest.mock import MagicMock, patch

import pytest

from workers.extract_worker import ExtractWorker
from workers.identifier_resolve_worker import IdentifierResolveWorker
from workers.open_access_worker import OpenAccessWorker
from workers.paper_metadata_worker import PaperMetadataWorker
from workers.reading_suggestion_worker import ReadingSuggestionWorker
from workers.related_papers_worker import RelatedPapersWorker
from workers.scrape_worker import ScrapeWorker
from workers.update_worker import CheckUpdateWorker, DownloadWorker

BOOM = RuntimeError("ag yok")

CASES = [
    ("workers.scrape_worker.ScraperService", "extract_metadata", lambda: ScrapeWorker(7, "https://x.org"), (7, {})),
    ("workers.extract_worker.ArticleExtractionService", "extract_full_text", lambda: ExtractWorker(7, "https://x.org"), (7, None)),
    ("workers.open_access_worker.OpenAccessService", "find_pdf_url", lambda: OpenAccessWorker(7, "10.1/x"), (7, None)),
    ("workers.paper_metadata_worker.PaperMarketService", "find_paper_strict", lambda: PaperMetadataWorker(7, "10.1/x", "T"), (7, None, "ag yok")),
    ("workers.identifier_resolve_worker.IdentifierResolver", "resolve", lambda: IdentifierResolveWorker("10.1/x", {"status": "INBOX"}), (None, {"status": "INBOX"}, "ag yok")),
    ("workers.reading_suggestion_worker.ReadingSuggestionService", "suggest", lambda: ReadingSuggestionWorker(["W1"]), ([], "ag yok")),
    ("workers.related_papers_worker.PaperMarketService", "related_papers", lambda: RelatedPapersWorker("W1", "cited"), ("W1", "cited", [], "ag yok")),
]


@pytest.mark.parametrize("service_path, method, make_worker, expected", CASES, ids=[c[0].split(".")[1] for c in CASES])
def test_a_failing_service_still_emits_finished_with_an_empty_result(qapp, service_path, method, make_worker, expected):
    with patch(service_path) as service_cls:
        getattr(service_cls.return_value, method).side_effect = BOOM
        worker = make_worker()
        received = []
        worker.signals.finished.connect(lambda *args: received.append(args))

        worker.run()  # istisna disari sizarsa test burada kirilir

    assert received == [expected]


@pytest.mark.parametrize("make_worker", [
    lambda service: CheckUpdateWorker(service),
    lambda service: DownloadWorker(service, MagicMock()),
], ids=["check_update", "download"])
def test_update_workers_report_failure_on_the_failed_signal(qapp, make_worker):
    service = MagicMock()
    service.check_for_update.side_effect = BOOM
    service.download_installer.side_effect = BOOM
    worker = make_worker(service)
    failed, finished = [], []
    worker.signals.failed.connect(failed.append)
    worker.signals.finished.connect(finished.append)

    worker.run()

    assert failed == ["ag yok"] and finished == []


def test_saved_search_worker_catches_unexpected_exception_and_still_finishes(qapp):
    from workers.saved_search_worker import SavedSearchCheckWorker

    with patch("workers.saved_search_worker.PaperMarketService") as service_cls:
        service_cls.return_value.search_page.side_effect = BOOM
        worker = SavedSearchCheckWorker([{"id": 42, "topic": "llm", "filters": {}, "seenIds": []}])
        received = []
        worker.signals.finished.connect(received.append)
        worker.run()

    assert received == [[{"id": 42, "newCount": 0, "error": "ag yok"}]]


def test_pdf_outline_worker_catches_oserror_and_emits_empty_outline(qapp, tmp_path):
    from workers.pdf_outline_worker import PdfOutlineWorker

    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    with patch("workers.pdf_outline_worker.read_outline", side_effect=OSError("kilitli")):
        worker = PdfOutlineWorker("file:///doc.pdf", pdf_path)
        received = []
        worker.signals.finished.connect(lambda *args: received.append(args))
        worker.run()

    assert received == [("file:///doc.pdf", [])]


def test_telegram_workers_mask_tokens_and_contain_exceptions(qapp, tmp_path):
    from core.constants.telegram import TelegramConfig
    from core.exceptions import TelegramError
    from workers.telegram_worker import TelegramFinalizeWorker, TelegramSyncWorker, TelegramVerifyWorker

    token = "123456789:AAFakeSecretTokenValue1234567890"
    cfg = TelegramConfig(enabled=True, bot_token=token, chat_id=1)

    with patch("workers.telegram_worker.fetch_telegram_batch", side_effect=TelegramError(f"api {token}")):
        sync_worker = TelegramSyncWorker(MagicMock(), cfg, MagicMock())
        failed = []
        sync_worker.signals.failed.connect(failed.append)
        sync_worker.run()
    assert failed == ["api ***"]

    with patch("workers.telegram_worker.fetch_telegram_batch", side_effect=RuntimeError(f"boom {token}")):
        sync_worker = TelegramSyncWorker(MagicMock(), cfg, MagicMock())
        failed = []
        sync_worker.signals.failed.connect(failed.append)
        sync_worker.run()
    assert failed == ["Beklenmeyen hata: boom ***"]

    with patch("workers.telegram_worker.finalize_telegram_batch", side_effect=BOOM):
        TelegramFinalizeWorker(MagicMock(), MagicMock()).run()

    source = MagicMock()
    source.verify_bot.side_effect = TelegramError(f"bad {token}")
    verify_worker = TelegramVerifyWorker(token, source=source)
    failed = []
    verify_worker.signals.failed.connect(failed.append)
    verify_worker.run()
    assert failed == ["bad ***"]

    source.verify_bot.side_effect = RuntimeError(f"err {token}")
    verify_worker = TelegramVerifyWorker(token, source=source)
    failed = []
    verify_worker.signals.failed.connect(failed.append)
    verify_worker.run()
    assert failed == ["err ***"]
