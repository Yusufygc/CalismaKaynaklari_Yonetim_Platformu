"""Commit mesaji kurallari (CLAUDE.md): baslik en cok 50 karakter, AI araci referansi yok.

`.githooks/commit-msg` kancasi cagirir: `python scripts/check_commit_msg.py <mesaj dosyasi>`.
Birlestirme/fixup/squash/revert mesajlari Git'in urettigi metindir; baslik siniri onlara uygulanmaz.
"""
import re
import sys
from pathlib import Path

MAX_TITLE = 50
_AI_REFERENCE = re.compile(
    r"\b(claude|anthropic|chatgpt|openai|copilot|gpt-\d)\b|generated with|co-authored-by:.*(anthropic|openai)",
    re.IGNORECASE,
)
_GENERATED_TITLE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! )")


def problems(message: str) -> list[str]:
    lines = [line for line in message.splitlines() if not line.startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return []
    found = []
    title = lines[0].rstrip()
    if title.startswith("﻿"):  # PowerShell 5.1 Set-Content -Encoding utf8 BOM ekler
        found.append("Mesaj BOM (U+FEFF) ile basliyor: dosyayi BOM'suz UTF-8 yazin")
    if len(title) > MAX_TITLE and not _GENERATED_TITLE.match(title):
        found.append(f"Baslik {len(title)} karakter (en cok {MAX_TITLE}): {title}")
    for line in lines:
        if _AI_REFERENCE.search(line):
            found.append(f"AI araci referansi: {line.strip()}")
    return found


def main(argv: list[str]) -> int:
    found = problems(Path(argv[1]).read_text(encoding="utf-8"))
    for item in found:
        sys.stderr.write(f"commit-msg: {item}\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
