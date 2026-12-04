import json
import os
import subprocess
import sys
from pathlib import Path

PROBE = Path(__file__).parent / "scripts" / "linkedin_window_probe.py"


def test_linkedin_window_loads_and_routes(tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "LOCALAPPDATA": str(tmp_path),
           "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu"}
    proc = subprocess.run([sys.executable, str(PROBE), str(tmp_path)], capture_output=True, text=True,
                          env=env, timeout=120)
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line, proc.stdout + proc.stderr
    result = json.loads(line[len("RESULT "):])

    assert result["errors"] == []
    assert result["created"] is True
    assert result["connected_after_login"] is True
    assert result["syncing_on_saved"] is True
    assert result["connected_after_expired"] is False
    assert result["syncing_after_expired"] is False
    assert result["timer_on_saved"] is True
    assert result["timer_after_challenge_batch"] is False
    assert result["timer_while_pending"] is False
    assert result["pending_after_watchdog"] is False
    assert result["timer_after_watchdog"] is True
    assert result["opener_errors"] == []
    assert result["single_window"] is True
    assert result["qml_errors"] == [], result["qml_errors"]
    assert result["popup_count"] == 1


    first, second = result["rounds"]
    assert first["clicked"] == 1 and [p["urn"] for p in first["posts"]] == [
        "urn:li:activity:7000000000000000002", "urn:li:activity:7000000000000000003"]
    posts = {p["urn"]: p for p in second["posts"]}
    company = posts["urn:li:activity:7000000000000000003"]
    assert company["author"] == "Borsa Ornek"
    assert company["author_url"] == "https://www.linkedin.com/company/borsa-ornek/"
    one = posts["urn:li:activity:7000000000000000001"]
    assert one["author"] == "Ayse Yilmaz"
    assert one["author_url"].startswith("https://www.linkedin.com/in/")
    assert "uzun devami" in one["text"] and "https://lnkd.in/dAbc123" in one["text"]
    assert posts["urn:li:activity:7000000000000000002"]["author"] == "Ornek Sirket"
    assert second["clicked"] == 0
    assert second["canLoadMore"] is True and second["atBottom"] is False
