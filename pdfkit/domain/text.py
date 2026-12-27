import re


def sanitize_text(text: str | None) -> str:
    """Tek basina UTF-16 surrogate kod noktalarini '?' ile degistirir.

    Bozuk CMap'li subset fontlar bunlari uretebiliyor; gecerli UTF-8 olmadiklari icin SQLite'a yazilirken
    `UnicodeEncodeError` firlatirlar. Her surrogate tek karakterle degistirildigi icin metin indeksleri KAYMAZ."""
    return (text or "").encode("utf-8", errors="replace").decode("utf-8")


def lower_tr(text: str) -> str:
    """Etiket anahtari icin kucuk harf; 'İ' -> 'i' (birlesik noktasiz). utils.text_utils.lower_tr ile ayni kural."""
    return text.replace("İ", "i").lower()


def inline_text(text: str) -> str:
    """Metni tek satira indirger ve fazla bosluklari temizler."""
    return " ".join((text or "").split())


def format_markdown_tag(tag: str) -> str:
    """Serbest etiketi Markdown etiketine cevirir: bosluk '-', yalnizca harf/rakam/_/-//.
    Bos ya da yalniz rakamlardan olusan etiket bos dizge doner."""
    cleaned = re.sub(r"[^\w\-/]", "", re.sub(r"\s+", "-", (tag or "").strip().lstrip("#")), flags=re.UNICODE)
    return "" if not cleaned or cleaned.isdigit() else cleaned
