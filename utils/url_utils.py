import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import url2pathname

# Guvenilmeyen kaynaktan (PDF baglanti aciklamalari) gelen URL'lerin isletim sistemine
# acilmasina izin verilen semalar; file:, smb: ve ozel protokol isleyicileri disarida kalir.
EXTERNAL_LINK_SCHEMES = frozenset({"http", "https", "mailto"})
# Yerel kaynak dosyasi varsayilan uygulamada acilabilir mi: belge/medya izinli; calistirilabilir, betik ve
# kisayol (.exe, .bat, .lnk, .html ...) kayittan acilmaz.
LOCAL_OPEN_EXTENSIONS = frozenset({
    ".pdf", ".epub", ".txt", ".md", ".rtf", ".doc", ".docx", ".odt", ".ppt", ".pptx", ".odp", ".xls", ".xlsx",
    ".ods", ".csv", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp3", ".wav", ".m4a", ".mp4", ".mkv",
    ".webm", ".mov",
})

# Depoya kopyalanirken eklenen benzersiz on ek (uuid8_) kullaniciya gosterilmez.
_STORAGE_PREFIX = re.compile(r"^[0-9a-f]{8}_")

# Bilinen platform host'lari -> kisa platform adi. Hem etiketleme
# (services/resource_service.py::_url_tag_names) hem de kart/detay
# panelindeki alan adi rozeti (format_display_url) bu tek listeyi kullanir.
PLATFORM_NAMES = {
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "linkedin.com": "linkedin",
    "instagram.com": "instagram",
    "github.com": "github",
    "x.com": "twitter",
    "twitter.com": "twitter",
    "medium.com": "medium",
    "substack.com": "substack",
    "reddit.com": "reddit",
}


def is_safe_external_link(url: str | None) -> bool:
    """URL'nin sema'si dis uygulamada acilmasina izin verilenlerden mi (bkz. EXTERNAL_LINK_SCHEMES)."""
    return bool(url) and urlparse(url.strip()).scheme.lower() in EXTERNAL_LINK_SCHEMES


def youtube_video_id(url: str | None) -> str | None:
    """YouTube video kimligi (`watch?v=`, `youtu.be/`, `/shorts/`, `/embed/`); YouTube video adresi degilse None.
    Kanal/ana sayfa/oynatma listesi adresleri video sayilmaz."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host == "youtu.be":
        return parsed.path.strip("/").split("/")[0] or None
    if host == "youtube.com" or host.endswith(".youtube.com"):
        query_id = parse_qs(parsed.query).get("v", [None])[0]
        if query_id:
            return query_id
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] in {"shorts", "embed"}:
            return parts[1]
    return None


_TRACKING_PARAM = re.compile(r"^(utm_[a-z]+|fbclid|gclid|igshid|mc_cid|mc_eid)$", re.IGNORECASE)


def normalize_url(url: str | None) -> str:
    """Ayni kaynagi gosteren adresleri esitlemek icin anahtar: sema/alan adi kucuk harf, `www.`, parca (#...), sondaki
    `/` ve izleme parametreleri (utm_*, fbclid...) atilir; YouTube video adresleri video kimligine indirgenir.
    Bos ya da anlamsiz giris icin bos dizge doner."""
    text = (url or "").strip()
    if not text:
        return ""
    video_id = youtube_video_id(text)
    if video_id:
        return f"youtube:{video_id}"
    parsed = urlparse(text)
    if parsed.scheme.lower() == "file":
        return f"file:{unquote(parsed.path)}"
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host:
        return text.lower()
    query = "&".join(
        sorted(part for part in parsed.query.split("&") if part and not _TRACKING_PARAM.match(part.split("=")[0]))
    )
    path = parsed.path.rstrip("/")
    port = f":{parsed.port}" if parsed.port and parsed.port not in (80, 443) else ""
    return f"{host}{port}{path}" + (f"?{query}" if query else "")


def is_video_url(url: str | None) -> bool:
    """Kaynak bir video mu? Yalnizca YouTube video adresleri otomatik tanınır; diger video siteleri elle yonetilir
    (okuyucuda acilir)."""
    return youtube_video_id(url) is not None


def _match_platform_name(host: str) -> str | None:
    for suffix, platform_name in PLATFORM_NAMES.items():
        if host == suffix or host.endswith(f".{suffix}"):
            return platform_name
    return None


# Otomatik kategori tespitinde platform adinin gorunen (baslik harfli) hali.
_AUTO_CATEGORY_DISPLAY_NAMES = {
    "youtube": "YouTube",
    "instagram": "Instagram",
    "linkedin": "LinkedIn",
    "github": "GitHub",
    "twitter": "Twitter",
    "medium": "Medium",
    "substack": "Substack",
    "reddit": "Reddit",
}

# Akademik/makale barindiran bilinen host'lar -> "Makale" kategorisi.
_ACADEMIC_HOSTS = {
    "doi.org",
    "arxiv.org",
    "scholar.google.com",
    "researchgate.net",
    "ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "sciencedirect.com",
    "springer.com",
    "ieee.org",
    "ieeexplore.ieee.org",
    "jstor.org",
    "dl.acm.org",
    "acm.org",
    "openalex.org",
    "dergipark.org.tr",
    "mdpi.com",
    "plos.org",
    "nature.com",
    "wiley.com",
    "tandfonline.com",
    "sagepub.com",
    "frontiersin.org",
    "biorxiv.org",
    "medrxiv.org",
    "ssrn.com",
    "semanticscholar.org",
    "elsevier.com",
}

# Universite/akademik kurum uzantilari: bu uzantilarla biten host'lar da "Makale" sayilir.
_ACADEMIC_SUFFIXES = (".edu", ".edu.tr", ".ac.uk")

# Ulke kodlu alan adlarinda (`.tr`, `.uk`, `.pk`) tescilli adin onundeki ikinci duzey uzantilar (`org.tr`, `co.uk`).
_SECOND_LEVEL_LABELS = frozenset({"org", "com", "net", "edu", "gov", "ac", "co", "k12", "gen", "web", "info", "biz", "bel", "av"})


def _is_academic_host(host: str) -> bool:
    return (
        any(host == known or host.endswith(f".{known}") for known in _ACADEMIC_HOSTS)
        or host.endswith(_ACADEMIC_SUFFIXES)
    )


def site_name(host: str) -> str | None:
    """Host'un siteyi tanitan etiketi: `dergipark.org.tr` -> 'dergipark', `earsiv.hitit.edu.tr` -> 'hitit',
    `bbc.co.uk` -> 'bbc', `example.org` -> 'example'. Ikinci duzey uzantilar (`org.tr`, `edu.tr`, `co.uk`) siteyi
    tanitmaz, atlanir. Tek parcali host (`localhost`) oldugu gibi doner; bos host None."""
    parts = [part for part in host.lower().split(".") if part]
    if len(parts) < 2:
        return parts[0] if parts else None
    registered_depth = 3 if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL_LABELS else 2
    return parts[-registered_depth] if len(parts) >= registered_depth else parts[0]


def detect_category_name(url: str | None) -> str | None:
    """URL'den otomatik kategori adi cikarir: 'YouTube', 'Instagram',
    'LinkedIn', 'Makale' (PDF/akademik kaynaklar), veya genel siteler icin
    'Web'. Kullanici formda elle kategori secmediyse (`category_id` bos)
    kaynak eklenirken kullanilir -- kullanicinin elle sectigi kategoriyi
    hicbir zaman ezmez (bkz. services/resource_service.py::add_new_resource).
    """
    if not url:
        return None

    parsed = urlparse(url)
    if parsed.scheme == "file":
        return "Makale" if parsed.path.lower().endswith(".pdf") else None
    if parsed.scheme not in ("http", "https"):
        return None
    return _web_category_name(parsed)


def _web_category_name(parsed) -> str | None:
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host:
        return None
    if _is_academic_host(host) or parsed.path.lower().endswith(".pdf"):
        return "Makale"
    platform = _match_platform_name(host)
    if platform:
        return _AUTO_CATEGORY_DISPLAY_NAMES.get(platform, platform.capitalize())
    return "Web"


def format_display_url(url: str) -> str:
    """URL'yi kisa/okunur bir bicime cevirir: sema, 'www.' ve yol/sorgu atilir.

    Detay panelindeki URL butonunun uzun ham linki degil, sadece alan adini
    (ornegin 'github.com') gostermesi icin kullanilir; tam URL tooltip'te
    ve tiklandiginda acilan tarayicida korunur.

    `file://` URI'leri (yerel PDF ice aktarimlari) icin hostname yok --
    onun yerine dosya adi gosterilir.

    Bilinen platformlarda (youtube.com/youtu.be gibi ayni platformun
    birden fazla host'u olabildigi durumlarda) ham host yerine kisa
    platform adi gosterilir (orn. 'youtu.be' -> 'youtube').
    """
    parsed = urlparse(url)
    if parsed.scheme == "file":
        return _STORAGE_PREFIX.sub("", Path(url2pathname(unquote(parsed.path))).name)

    host = (parsed.hostname or url).lower()
    if host.startswith("www."):
        host = host[4:]

    return _match_platform_name(host) or host
