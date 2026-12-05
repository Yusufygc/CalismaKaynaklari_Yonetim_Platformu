import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_commit_msg", Path(__file__).resolve().parents[2] / "scripts" / "check_commit_msg.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def test_valid_turkish_message_passes():
    assert check.problems("Türkçe İ etiketlerde görünmez kopya üretmiyor\n\nGövde açıklaması.\n") == []


def test_long_title_rejected():
    assert check.problems("x" * 51 + "\n")


def test_ai_reference_rejected():
    message = "Düzeltme\n\nCo-Authored-By: Claude Opus <noreply@anthropic.com>\n"
    assert any("AI" in p for p in check.problems(message))


def test_git_generated_and_comment_lines_ignored():
    assert check.problems("Merge branch 'fix/denetim-2026-12' into main with a very long generated title\n") == []
    assert check.problems("Kısa başlık\n# Please enter the commit message for Claude\n") == []


def test_bom_rejected():
    assert check.problems('\ufeffBaslik\n')
