"""HTML makale metninde kayitli alintilari boyar (metin okuyucusu).

Alinti metni (`selectedText`) kayitli HTML'in gorunen metnidir. Burada HTML etiketlere ve metin parcalarina bolunur,
metin parcalari birlestirilip alintinin ilk eslesmesi aranir (etiketler gorunmez sayilir, yani baglanti/ust simge/vurgu
etiketleri araya girse de eslesir) ve eslesmenin kapsadigi her metin parcasinin ilgili kismi
`<span style="background-color:...">` ile sarilir. Birden cok paragrafa yayilan alinti paragraf basina ayri aranir.
Daha once boyanmis bolgeler engeldir: ayni metin tekrar secilirse siradaki eslesme boyanir. Eslesmeyen alinti (metin
sonradan degistiyse) sessizce atlanir; kayit silinmez. Renk yalnizca `#RRGGBB` kabul edilir (HTML'e baska bir sey sizmaz)."""
import html as html_lib
import re

_TAG = re.compile(r"(<[^>]*>)")
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_PARAGRAPH_BREAKS = re.compile(r"[  \n\r]+")
_MIN_FRAGMENT = 3  # bundan kisa parcalar boyanmaz (tek harf/rakam yanlis yerde eslesir)
_MARK_TEXT_COLOR = "#14213D"  # sari/yesil zeminde koyu tema metni de okunsun

_TEXT, _TAG_KIND = "text", "tag"


def _fragments(content: str) -> list[str]:
    return [part.strip() for part in _PARAGRAPH_BREAKS.split(content or "") if len(part.strip()) >= _MIN_FRAGMENT]


def _pattern(fragment: str) -> re.Pattern[str]:
    escaped = html_lib.escape(fragment, quote=False)
    return re.compile(r"\s+".join(re.escape(word) for word in escaped.split()))


def _tokenize(html: str) -> tuple[list[tuple[str, str]], str]:
    """HTML'i (tur, parca) listesine ve tum metin parcalarinin birlestirilmis haline tek geciste cevirir."""
    tokens: list[tuple[str, str]] = []
    text_parts: list[str] = []
    for piece in _TAG.split(html):
        if not piece:
            continue
        if piece.startswith("<"):
            tokens.append((_TAG_KIND, piece))
        else:
            tokens.append((_TEXT, piece))
            text_parts.append(piece)
    return tokens, "".join(text_parts)


def _find_free_span(plain: str, occupied: bytearray, pattern: re.Pattern[str]) -> tuple[int, int] | None:
    """`occupied` icinde hic isaretlenmemis ilk `pattern` eslesmesini doner; yoksa None."""
    pos = 0
    while True:
        match = pattern.search(plain, pos)
        if match is None:
            return None
        start, end = match.span()
        blocked = occupied.find(1, start, end)
        if blocked == -1:
            return start, end
        pos = blocked + 1


def _collect_ranges(plain: str, highlights: list[dict]) -> list[tuple[int, int, str]]:
    """Tum gecerli alinti parcalarini tek geciste cakisimsiz (start, end, opening) araligina cevirir."""
    occupied = bytearray(len(plain))
    ranges: list[tuple[int, int, str]] = []
    for item in highlights:
        color = str(item.get("color") or "")
        if not _COLOR.match(color):
            continue
        opening = f'<span style="background-color:{color}; color:{_MARK_TEXT_COLOR};">'
        for fragment in _fragments(str(item.get("content") or "")):
            span = _find_free_span(plain, occupied, _pattern(fragment))
            if span is None:
                continue
            start, end = span
            occupied[start:end] = b"\x01" * (end - start)
            ranges.append((start, end, opening))
    ranges.sort(key=lambda r: r[0])
    return ranges


def _emit_text_token(piece: str, begin: int, ranges: list[tuple[int, int, str]], r_idx: int, out: list[str]) -> int:
    finish = begin + len(piece)
    cursor = begin
    while r_idx < len(ranges) and ranges[r_idx][1] <= begin:
        r_idx += 1
    while r_idx < len(ranges) and ranges[r_idx][0] < finish:
        r_start, r_end, opening = ranges[r_idx]
        ov_start, ov_end = max(begin, r_start), min(finish, r_end)
        if ov_start > cursor:
            out.append(piece[cursor - begin:ov_start - begin])
        out.append(opening)
        out.append(piece[ov_start - begin:ov_end - begin])
        out.append("</span>")
        cursor = ov_end
        if r_end <= finish:
            r_idx += 1
        else:
            break
    if cursor < finish:
        out.append(piece[cursor - begin:])
    return r_idx


def _render_tokens(tokens: list[tuple[str, str]], ranges: list[tuple[int, int, str]]) -> str:
    out: list[str] = []
    cursor = 0
    r_idx = 0
    for kind, piece in tokens:
        if kind == _TAG_KIND:
            out.append(piece)
        else:
            r_idx = _emit_text_token(piece, cursor, ranges, r_idx, out)
            cursor += len(piece)
    return "".join(out)


def apply_highlights(html: str, highlights: list[dict]) -> str:
    """`highlights`: [{content, color}]. Boyanmis HTML'i doner; boyanacak bir sey yoksa girdiyi degistirmez."""
    if not html or not highlights:
        return html
    tokens, plain = _tokenize(html)
    ranges = _collect_ranges(plain, highlights)
    return _render_tokens(tokens, ranges) if ranges else html
