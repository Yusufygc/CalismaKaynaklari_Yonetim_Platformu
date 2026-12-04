"""Kaydin yasi: kisa Turkce etiket ve renk bandi (fresh / normal / stale)."""
from datetime import datetime, timezone

_FRESH_DAYS = 30
_STALE_DAYS = 365


def freshness(published: datetime, now: datetime) -> tuple[str, str]:
    """(etiket, bant); saat dilimsiz tarih UTC sayilir, gelecekteki tarih 'bugün'dur."""
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    days = max((now - published).days, 0)
    if days < 1:
        return "bugün", "fresh"
    if days < _FRESH_DAYS:
        return f"{days} gün", "fresh"
    if days < _STALE_DAYS:
        return f"{days // 30} ay", "normal"
    return f"{days // 365} yıl", "stale"
