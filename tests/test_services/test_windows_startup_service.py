"""`services.windows_startup_service` birim testleri (mock `runner`, gercek schtasks yok)."""
import subprocess
from pathlib import Path

import pytest

from core.exceptions import TelegramError
from services.windows_startup_service import (
    WindowsStartupService,
    build_sync_command,
    build_task_xml,
)


def _completed(rc: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(["schtasks"], rc, stdout, stderr)


def test_build_sync_command_frozen_and_dev(tmp_path):
    exe, args = build_sync_command(frozen=True, executable=str(tmp_path / "PKM.exe"))
    assert exe.endswith("PKM.exe")
    assert args == "--telegram-sync"

    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_bytes(b"")
    exe, args = build_sync_command(frozen=False, executable=str(tmp_path / "python.exe"), project_root=tmp_path)
    assert exe == str(pythonw)
    assert str(tmp_path / "main.py") in args
    assert args.endswith("--telegram-sync")


def test_build_task_xml_escapes_and_uses_least_privilege():
    xml = build_task_xml(r"C:\Apps\A&B\PKM.exe", '"--telegram-sync"', r"PC\Yusuf<1>")
    assert "<RunLevel>LeastPrivilege</RunLevel>" in xml
    assert "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" in xml
    assert "<Delay>PT30S</Delay>" in xml
    assert "<Interval>PT30M</Interval>" in xml
    assert "A&amp;B" in xml
    assert "Yusuf&lt;1&gt;" in xml


def test_windows_startup_service_install_query_uninstall():
    calls = []
    captured_xml = []

    def fake_runner(cmd, **kwargs):
        calls.append(cmd)
        if "/Create" in cmd:
            xml_path = Path(cmd[cmd.index("/XML") + 1])
            captured_xml.append((xml_path, xml_path.read_text(encoding="utf-16")))
            return _completed(0)
        if "/Query" in cmd:
            return _completed(0 if any("/Create" in c for c in calls) else 1)
        if "/Delete" in cmd:
            return _completed(0)
        return _completed(1)

    svc = WindowsStartupService(task_name="TestTask", runner=fake_runner, platform="win32")
    assert svc.is_installed() is False

    svc.install()
    assert len(captured_xml) == 1
    assert not captured_xml[0][0].exists()  # gecici XML silindi
    assert "<RunLevel>LeastPrivilege</RunLevel>" in captured_xml[0][1]

    assert svc.is_installed() is True
    svc.uninstall()
    assert any("/Delete" in c for c in calls)


def test_windows_startup_service_error_and_non_windows():
    svc_posix = WindowsStartupService(platform="linux")
    assert svc_posix.is_supported() is False
    assert svc_posix.is_installed() is False
    with pytest.raises(TelegramError):
        svc_posix.install()

    svc_fail = WindowsStartupService(
        runner=lambda cmd, **kwargs: _completed(1, stderr="Erisim engellendi"),
        platform="win32",
    )
    with pytest.raises(TelegramError, match="Erisim engellendi"):
        svc_fail.install()


def test_windows_startup_service_decodes_oem_bytes_without_text_mode():
    seen_kwargs = []

    def fake_runner(cmd, **kwargs):
        seen_kwargs.append(kwargs)
        return _completed(1, stderr=b"HATA: Sistem belirtilen dosyay\x8d bulam\x8dyor.")

    svc = WindowsStartupService(runner=fake_runner, platform="win32")
    with pytest.raises(TelegramError, match="HATA: Sistem belirtilen dosyay"):
        svc.install()

    assert "text" not in seen_kwargs[0]
    assert seen_kwargs[0].get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0)
