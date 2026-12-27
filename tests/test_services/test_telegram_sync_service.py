"""`services.telegram_sync_service` uctan uca testleri (in-memory SQLite + sahte kaynak)."""
from pathlib import Path

from core.constants.telegram import TelegramConfig, load_telegram_config, save_telegram_config
from core.exceptions import TelegramError
from core.user_settings import UserSettings
from models import ResourceStatus
from pdfkit.infra.file_store import FileStore
from services.paper_market_service import PaperResult
from services.resource_service import ResourceService
from services.telegram_parser import TelegramDocument, TelegramMessage
from services.telegram_sync_service import (
    apply_telegram_batch,
    fetch_telegram_batch,
    finalize_telegram_batch,
    run_headless_telegram_sync,
)
from tests.pdf_factory import build_text_pdf


class _FakeSource:
    def __init__(self, messages: list[TelegramMessage], files: dict[str, bytes] | None = None, fail_times: int = 0):
        self.messages = list(messages)
        self.files = files or {}
        self.fail_times = fail_times
        self.acked: list[int] = []
        self.replies: list[tuple[int, str, int | None]] = []
        self.fetch_offsets: list[int] = []

    def verify_bot(self) -> dict:
        return {"id": 1, "username": "pkm_bot", "first_name": "PKM"}

    def fetch_pending(self, offset: int) -> list[TelegramMessage]:
        self.fetch_offsets.append(offset)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise TelegramError("gecici ag hatasi")
        return [m for m in self.messages if m.update_id >= offset]

    def acknowledge(self, last_update_id: int) -> None:
        self.acked.append(last_update_id)

    def download_file(self, file_id: str, dest_dir: Path, max_bytes: int) -> Path:
        data = self.files[file_id]
        if len(data) > max_bytes:
            raise TelegramError("too big")
        target = dest_dir / f"{file_id}.pdf"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def send_reply(self, chat_id: int, text: str, reply_to: int | None = None) -> None:
        self.replies.append((chat_id, text, reply_to))


class _FakeScraper:
    def extract_metadata(self, url: str) -> dict:
        return {"og_title": f"Sayfa: {url}", "og_description": "Özet"}


class _FakeResolver:
    def __init__(self, paper: PaperResult | None):
        self._paper = paper

    def resolve(self, raw: str) -> PaperResult | None:
        return self._paper


def test_fetch_apply_finalize_covers_url_identifier_pdf_note_duplicates_and_auth(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    store = FileStore(tmp_path / "pdfs")
    pdf_bytes = build_text_pdf(["Telegram PDF test belgesi."])
    config = TelegramConfig(enabled=True, bot_token="tok", chat_id=100, bot_username="pkm_bot", last_update_id=0)
    save_telegram_config(settings, config)

    messages = [
        TelegramMessage(update_id=1, message_id=1, chat_id=999, text="https://evil.example/spam"),
        TelegramMessage(update_id=2, message_id=2, chat_id=100, text="/start"),
        TelegramMessage(update_id=3, message_id=3, chat_id=100, text="https://example.com/a guzel #mimari"),
        TelegramMessage(update_id=4, message_id=4, chat_id=100, text="https://example.com/a"),
        TelegramMessage(update_id=5, message_id=5, chat_id=100, text="https://doi.org/10.1000/xyz #akademi"),
        TelegramMessage(
            update_id=6,
            message_id=6,
            chat_id=100,
            caption="Ders PDF notu #ders",
            document=TelegramDocument(file_id="pdf1", file_name="ders.pdf", mime_type="application/pdf", file_size=len(pdf_bytes)),
        ),
        TelegramMessage(
            update_id=7,
            message_id=7,
            chat_id=100,
            document=TelegramDocument(file_id="pdf2", file_name="kopya.pdf", mime_type="application/pdf", file_size=len(pdf_bytes)),
        ),
        TelegramMessage(update_id=8, message_id=8, chat_id=100, text="Hızlı fikir\nAyrıntı #fikir"),
    ]
    source = _FakeSource(messages, files={"pdf1": pdf_bytes, "pdf2": pdf_bytes})
    paper = PaperResult(
        title="Çözümlenmiş Makale",
        authors=["A. Yazar"],
        year=2025,
        citation_count=4,
        url="https://doi.org/10.1000/xyz",
        abstract="Kısa özet",
        doi="10.1000/xyz",
    )

    batch = fetch_telegram_batch(source, config, store, scraper=_FakeScraper(), resolver=_FakeResolver(paper))
    assert batch.ignored_count == 1
    assert batch.max_update_id == 8

    added_events: list[int] = []
    report = apply_telegram_batch(session, batch, store, settings, on_resource_added=added_events.append)
    assert len(report.added_resource_ids) == 4  # url + doi + pdf + note
    assert len(added_events) == 4
    assert len(report.added_pdf_document_ids) == 1
    assert report.duplicate_count == 2  # url + pdf kopyasi
    assert report.failed_count == 0

    all_resources = ResourceService(session).query_resources({})
    assert all(r.status == ResourceStatus.INBOX for r in all_resources)
    titles = {r.title for r in all_resources}
    assert "Sayfa: https://example.com/a" in titles
    assert "Çözümlenmiş Makale" in titles
    assert "Ders PDF notu" in titles
    assert "Hızlı fikir" in titles

    saved = load_telegram_config(settings)
    assert saved.last_update_id == 8
    assert saved.last_sync_at != ""
    assert "4 eklendi" in saved.last_summary

    finalize_telegram_batch(source, report)
    assert source.acked == [8]
    assert any("Zaten" in text for _, text, _ in source.replies)
    assert any("Gelen Kutusuna eklendi" in text for _, text, _ in source.replies)
    assert not list(store.temp_dir.glob("*.pdf"))  # gecici dosyalar silindi


def test_headless_sync_skips_when_disabled_and_retries_transient_error(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    assert run_headless_telegram_sync(session, settings, tmp_path / "pdfs") is None

    save_telegram_config(settings, TelegramConfig(enabled=True, bot_token="tok", chat_id=55))
    source = _FakeSource(
        [TelegramMessage(update_id=3, message_id=9, chat_id=55, text="Offline not #test")],
        fail_times=1,
    )
    report = run_headless_telegram_sync(session, settings, tmp_path / "pdfs", source=source, retries=2)
    assert report is not None
    assert len(report.added_resource_ids) == 1
    assert source.acked == [3]
    assert len(source.fetch_offsets) == 2


class _GenericInstagramScraper:
    def extract_metadata(self, url: str) -> dict:
        return {"og_title": "Instagram", "og_description": ""}


def test_instagram_generic_title_card_description_and_reply_update(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    store = FileStore(tmp_path / "pdfs")
    config = TelegramConfig(enabled=True, bot_token="tok", chat_id=100, last_update_id=0)
    save_telegram_config(settings, config)

    # 1) Inline aciklamali Instagram linki -> jenerik baslik yerine aciklamanin ilk satiri + kart aciklamasi
    first_batch = fetch_telegram_batch(
        _FakeSource(
            [
                TelegramMessage(
                    update_id=1,
                    message_id=10,
                    chat_id=100,
                    text="https://www.instagram.com/reel/INLINE1/ Sabah rutini videosu\nDetayli not #spor",
                ),
                TelegramMessage(
                    update_id=2,
                    message_id=20,
                    chat_id=100,
                    text="https://www.instagram.com/reel/SHARE2/",
                ),
            ]
        ),
        config,
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    first_report = apply_telegram_batch(session, first_batch, store, settings)
    assert len(first_report.added_resource_ids) == 2

    svc = ResourceService(session)
    inline_res = svc.find_by_url("https://www.instagram.com/reel/INLINE1/")
    assert inline_res is not None
    assert inline_res.title == "Sabah rutini videosu"
    assert inline_res.extra_metadata["description"] == "Detayli not"  # baslik kartta tekrarlanmaz
    assert "Detayli not" in (inline_res.content or "")

    share_res = svc.find_by_url("https://www.instagram.com/reel/SHARE2/")
    assert share_res is not None
    assert share_res.title == "Instagram"
    assert share_res.extra_metadata["telegram_message_id"] == 20

    # 2) Paylasilan ciplak Instagram mesajina Yanitla (Reply) -> yeni kayit acmaz, mevcudu gunceller
    reply_batch = fetch_telegram_batch(
        _FakeSource(
            [
                TelegramMessage(
                    update_id=3,
                    message_id=21,
                    chat_id=100,
                    text="Süper makarna tarifi #yemek",
                    reply_to_message_id=20,
                    reply_to_text="https://www.instagram.com/reel/SHARE2/",
                )
            ]
        ),
        load_telegram_config(settings),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    reply_report = apply_telegram_batch(session, reply_batch, store, settings)
    assert reply_report.added_resource_ids == []
    assert reply_report.updated_resource_ids == [share_res.id]
    assert "1 güncellendi" in reply_report.summary_text()

    updated = svc.get_by_id(share_res.id)
    assert updated.title == "Süper makarna tarifi"
    assert updated.content == "Süper makarna tarifi"
    assert "description" not in updated.extra_metadata  # tek satirlik baslik kartta tekrarlanmaz
    assert "yemek" in {t.name for t in updated.tags}
    assert any("Açıklama eklendi" in reply.text for reply in reply_report.replies)


def test_duplicate_url_with_note_and_edited_message_update_existing(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    store = FileStore(tmp_path / "pdfs")
    config = TelegramConfig(enabled=True, bot_token="tok", chat_id=100, last_update_id=0)
    save_telegram_config(settings, config)
    svc = ResourceService(session)

    # 1) Ciplak link gelir -> baslik "Instagram"
    batch1 = fetch_telegram_batch(
        _FakeSource([TelegramMessage(update_id=1, message_id=6, chat_id=100, text="https://www.instagram.com/reel/R1/")]),
        config,
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    apply_telegram_batch(session, batch1, store, settings)
    first = svc.find_by_url("https://www.instagram.com/reel/R1/")
    assert first is not None and first.title == "Instagram"

    # 2) Ayni link bu kez aciklama + etiketle gelir -> kopya acmaz, mevcudu gunceller ("repo şov" senaryosu)
    batch2 = fetch_telegram_batch(
        _FakeSource([TelegramMessage(update_id=2, message_id=8, chat_id=100, text="https://www.instagram.com/reel/R1/ repo şov #kod")]),
        load_telegram_config(settings),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    report2 = apply_telegram_batch(session, batch2, store, settings)
    assert report2.added_resource_ids == []
    assert report2.updated_resource_ids == [first.id]
    after_dup = svc.get_by_id(first.id)
    assert after_dup.title == "repo şov"
    assert after_dup.content == "repo şov"
    assert "kod" in {t.name for t in after_dup.tags}

    # 3) Mesaj Telegram'da duzenlenir (edited_message) -> mevcut kayda yeni satir/etiket eklenir
    batch3 = fetch_telegram_batch(
        _FakeSource(
            [
                TelegramMessage(
                    update_id=3,
                    message_id=6,
                    chat_id=100,
                    text="https://www.instagram.com/reel/R1/ repo şov\nÇok iyi kütüphane #python",
                    is_edited=True,
                )
            ]
        ),
        load_telegram_config(settings),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    report3 = apply_telegram_batch(session, batch3, store, settings)
    assert report3.updated_resource_ids == [first.id]
    after_edit = svc.get_by_id(first.id)
    assert "Çok iyi kütüphane" in (after_edit.content or "")
    assert after_edit.extra_metadata["description"] == "Çok iyi kütüphane"
    assert "python" in {t.name for t in after_edit.tags}


def test_reply_update_falls_back_to_url_for_legacy_resource(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    store = FileStore(tmp_path / "pdfs")
    svc = ResourceService(session)
    from services.schemas import ResourceCreateSchema

    legacy = svc.add_new_resource(
        ResourceCreateSchema(title="Log in • Instagram", url="https://www.instagram.com/p/LEGACY/")
    )
    batch = fetch_telegram_batch(
        _FakeSource(
            [
                TelegramMessage(
                    update_id=5,
                    message_id=55,
                    chat_id=100,
                    text="Tasarım ilhamı #ui",
                    reply_to_message_id=999,
                    reply_to_text="https://www.instagram.com/p/LEGACY/",
                )
            ]
        ),
        TelegramConfig(enabled=True, bot_token="tok", chat_id=100),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    report = apply_telegram_batch(session, batch, store, settings)
    assert report.updated_resource_ids == [legacy.id]
    refreshed = svc.get_by_id(legacy.id)
    assert refreshed.title == "Tasarım ilhamı"
    assert "description" not in refreshed.extra_metadata
    assert "ui" in {t.name for t in refreshed.tags}


def test_share_sheet_pair_coalesced_same_batch_and_cross_batch(session, tmp_path):
    settings = UserSettings(tmp_path / "user_settings.json")
    store = FileStore(tmp_path / "pdfs")
    config = TelegramConfig(enabled=True, bot_token="tok", chat_id=100, last_update_id=0)
    save_telegram_config(settings, config)
    svc = ResourceService(session)

    # 1) Ayni batch: Paylas > Telegram'dan arka arkaya dusen 2 mesaj tek kaynak olur
    same_batch = fetch_telegram_batch(
        _FakeSource(
            [
                TelegramMessage(update_id=1, message_id=30, chat_id=100, text="https://www.instagram.com/p/SAME/", date=1000),
                TelegramMessage(update_id=2, message_id=31, chat_id=100, text="Claude repo #ai", date=1001),
            ]
        ),
        config,
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    report1 = apply_telegram_batch(session, same_batch, store, settings)
    assert len(report1.added_resource_ids) == 1
    res_same = svc.find_by_url("https://www.instagram.com/p/SAME/")
    assert res_same is not None
    assert res_same.title == "Claude repo"
    assert "ai" in {t.name for t in res_same.tags}

    # 2) Capraz batch: polling tam araya girerse 2. mesaj onceki ciplak URL kaydini gunceller
    cross_1 = fetch_telegram_batch(
        _FakeSource(
            [TelegramMessage(update_id=3, message_id=40, chat_id=100, text="https://www.instagram.com/p/CROSS/", date=2000)]
        ),
        load_telegram_config(settings),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    apply_telegram_batch(session, cross_1, store, settings)
    res_cross = svc.find_by_url("https://www.instagram.com/p/CROSS/")
    assert res_cross is not None and res_cross.title == "Instagram"

    cross_2 = fetch_telegram_batch(
        _FakeSource(
            [TelegramMessage(update_id=4, message_id=41, chat_id=100, text="İkinci paylaşım notu #tasarim", date=2001)]
        ),
        load_telegram_config(settings),
        store,
        scraper=_GenericInstagramScraper(),
        resolver=_FakeResolver(None),
    )
    report_cross = apply_telegram_batch(session, cross_2, store, settings)
    assert report_cross.added_resource_ids == []
    assert report_cross.updated_resource_ids == [res_cross.id]
    updated_cross = svc.get_by_id(res_cross.id)
    assert updated_cross.title == "İkinci paylaşım notu"
    assert "tasarim" in {t.name for t in updated_cross.tags}
