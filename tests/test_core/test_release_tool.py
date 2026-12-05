import os
import subprocess
import sys
from pathlib import Path

from core.version import __version__

ROOT = Path(__file__).resolve().parents[2]


def _check_tag(tag: str) -> subprocess.CompletedProcess:
    # CI'daki gibi betik yolu ile ve runner'ın cp1252 konsoluyla çalıştırılır: sys.path[0] tools/ olur, "Ğ" yazılamaz
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
    env["PYTHONIOENCODING"] = "cp1252"
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "release.py"), "--check-tag", tag],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def test_check_tag_accepts_the_matching_tag_when_run_as_a_script():
    assert _check_tag(f"v{__version__}").returncode == 0


def test_check_tag_rejects_a_mismatching_tag():
    assert _check_tag("v0.0.0").returncode == 1
