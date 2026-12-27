"""`services.telegram_parser` birim testleri."""
from services.telegram_parser import (
    TelegramDocument,
    TelegramMessage,
    coalesce_share_sheet_messages,
    is_bot_command,
    parse_telegram_message,
)


def _msg(text: str = "", caption: str = "", document: TelegramDocument | None = None) -> TelegramMessage:
    return TelegramMessage(
        update_id=1,
        message_id=10,
        chat_id=42,
        text=text,
        caption=caption,
        sender_name="Yusuf",
        document=document,
    )


def test_url_with_note_and_turkish_hashtags_ignores_url_fragment():
    items = parse_telegram_message(
        _msg("https://example.com/makale#bolum-2 3. bölüm çok iyi #Mimari #Okuma #İçgörü #mimari.")
    )
    assert len(items) == 1
    item = items[0]
    assert item.kind == "url"
    assert item.url == "https://example.com/makale#bolum-2"
    assert item.content == "3. bölüm çok iyi"
    assert item.tag_names == ("mimari", "okuma", "içgörü")
    assert "bolum-2" not in item.tag_names


def test_trailing_punctuation_stripped_from_url_preserving_balanced_parens():
    items = parse_telegram_message(
        _msg("Bak: (https://en.wikipedia.org/wiki/Python_(programming_language)).")
    )
    assert len(items) == 1
    assert items[0].url == "https://en.wikipedia.org/wiki/Python_(programming_language)"


def test_multiple_urls_create_multiple_items_sharing_note_and_tags():
    items = parse_telegram_message(_msg("https://a.example/1 ve https://b.example/2 incele #arastirma"))
    assert [i.url for i in items] == ["https://a.example/1", "https://b.example/2"]
    assert all(i.tag_names == ("arastirma",) for i in items)
    assert all(i.content == "ve incele" for i in items)


def test_academic_identifiers_as_url_and_plain_text():
    doi_url = parse_telegram_message(_msg("https://doi.org/10.1038/s41586-020-2649-2 #biyoloji"))
    assert len(doi_url) == 1
    assert doi_url[0].kind == "identifier"
    assert doi_url[0].identifier == "https://doi.org/10.1038/s41586-020-2649-2"
    assert doi_url[0].tag_names == ("biyoloji",)

    arxiv_plain = parse_telegram_message(_msg("arXiv:1706.03762 #llm"))
    assert len(arxiv_plain) == 1
    assert arxiv_plain[0].kind == "identifier"
    assert arxiv_plain[0].url is None
    assert arxiv_plain[0].tag_names == ("llm",)


def test_pdf_document_with_caption_and_non_pdf_rejected():
    pdf_doc = TelegramDocument(file_id="f1", file_name="Attention_Paper.pdf", mime_type="application/pdf", file_size=1024)
    pdf_items = parse_telegram_message(_msg(caption="Çok önemli çalışma #transformer #okuma", document=pdf_doc))
    assert len(pdf_items) == 1
    item = pdf_items[0]
    assert item.kind == "pdf"
    assert item.title == "Çok önemli çalışma"
    assert item.content == "Çok önemli çalışma"
    assert item.tag_names == ("transformer", "okuma")
    assert item.file_id == "f1"
    assert item.file_name == "Attention_Paper.pdf"

    other_doc = TelegramDocument(file_id="f2", file_name="notlar.docx", mime_type="application/msword", file_size=500)
    assert parse_telegram_message(_msg(caption="dosya", document=other_doc)) == []


def test_plain_note_and_bot_commands():
    notes = parse_telegram_message(_msg("İlk satır başlık\nİkinci satır detay #fikir"))
    assert len(notes) == 1
    assert notes[0].kind == "note"
    assert notes[0].title == "İlk satır başlık"
    assert notes[0].content == "İlk satır başlık\nİkinci satır detay"
    assert notes[0].tag_names == ("fikir",)

    assert is_bot_command("/start") == "/start"
    assert is_bot_command("/ping@my_bot") == "/ping"
    assert is_bot_command("normal mesaj") is None
    assert parse_telegram_message(_msg("/start")) == []
    assert parse_telegram_message(_msg("   ")) == []


def test_reply_note_and_tag_only_reply():
    reply_msg = TelegramMessage(
        update_id=2,
        message_id=12,
        chat_id=42,
        text="Hafta sonu denenecek tarif #yemek",
        reply_to_message_id=11,
        reply_to_text="https://www.instagram.com/reel/ABC123/",
    )
    items = parse_telegram_message(reply_msg)
    assert len(items) == 1
    assert items[0].kind == "reply_note"
    assert items[0].content == "Hafta sonu denenecek tarif"
    assert items[0].tag_names == ("yemek",)
    assert items[0].reply_to_message_id == 11
    assert items[0].reply_to_url == "https://www.instagram.com/reel/ABC123/"

    tag_only = TelegramMessage(
        update_id=3,
        message_id=13,
        chat_id=42,
        text="#favori #ilham",
        reply_to_message_id=11,
        reply_to_text="https://www.instagram.com/reel/ABC123/",
    )
    tag_items = parse_telegram_message(tag_only)
    assert len(tag_items) == 1
    assert tag_items[0].kind == "reply_note"
    assert tag_items[0].content is None
    assert tag_items[0].tag_names == ("favori", "ilham")


def test_coalesce_share_sheet_messages():
    # Ayni saniyede (0..5 sn) ardışık çıplak URL + not tek mesaja birleşir
    pair = [
        TelegramMessage(update_id=1, message_id=30, chat_id=42, text="https://www.instagram.com/p/X/", date=1000),
        TelegramMessage(update_id=2, message_id=31, chat_id=42, text="Claude repo #ai", date=1001),
    ]
    coalesced = coalesce_share_sheet_messages(pair)
    assert len(coalesced) == 1
    assert coalesced[0].update_id == 2
    assert coalesced[0].message_id == 30
    assert coalesced[0].text == "https://www.instagram.com/p/X/\nClaude repo #ai"

    # 5 sn'den uzun fark varsa birleşmez
    far = [
        TelegramMessage(update_id=1, message_id=30, chat_id=42, text="https://www.instagram.com/p/X/", date=1000),
        TelegramMessage(update_id=2, message_id=31, chat_id=42, text="Ayrı not", date=1010),
    ]
    assert len(coalesce_share_sheet_messages(far)) == 2

    # Ilk mesajda zaten not varsa birleşmez
    already_noted = [
        TelegramMessage(update_id=1, message_id=30, chat_id=42, text="https://www.instagram.com/p/X/ ilk not", date=1000),
        TelegramMessage(update_id=2, message_id=31, chat_id=42, text="Ayrı not", date=1001),
    ]
    assert len(coalesce_share_sheet_messages(already_noted)) == 2
