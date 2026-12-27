"""Windows Gorev Zamanlayici (Task Scheduler) ile headless Telegram senkronizasyonu yonetimi.

Testlerde `runner` ve `platform` enjekte edilerek gercek `schtasks.exe` cagrilmadan dogrulanir."""
from __future__ import annotations

import getpass
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape

from core.constants.telegram import TELEGRAM_TASK_NAME
from core.exceptions import TelegramError
from core.logger import log
from core.paths import is_frozen


def build_sync_command(
    *,
    frozen: bool | None = None,
    executable: str | None = None,
    project_root: Path | None = None,
) -> tuple[str, str]:
    """Windows gorevinde calistirilacak `(program, argumanlar)` ciftini uretir."""
    use_frozen = is_frozen() if frozen is None else frozen
    exe_path = Path(executable or sys.executable)
    if use_frozen:
        return str(exe_path), "--telegram-sync"
    pythonw = exe_path.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe_path
    root = project_root or Path(__file__).resolve().parent.parent
    main_script = root / "main.py"
    return str(runner), f'"{main_script}" --telegram-sync'


def build_task_xml(command: str, arguments: str, user_id: str) -> str:
    """LeastPrivilege, pille calisan, acilistan 30 sn sonra ve 30 dk'da bir tetiklenen Task XML."""
    safe_command = escape(command)
    safe_args = escape(arguments)
    safe_user = escape(user_id)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Kaynak Yonetim Platformu Telegram Gelen Kutusu senkronizasyonu.</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{safe_user}</UserId>
      <Delay>PT30S</Delay>
      <Repetition>
        <Interval>PT30M</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{safe_user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{safe_command}</Command>
      <Arguments>{safe_args}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def _default_user_id() -> str:
    return getpass.getuser()


def _create_temp_xml(content: str) -> Path:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".xml", encoding="utf-16", delete=False) as handle:
        handle.write(content)
        return Path(handle.name)


def _decode_console_output(data: bytes | str | None, platform: str) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    encoding = "oem" if platform == "win32" else "utf-8"
    return data.decode(encoding, errors="replace")


class WindowsStartupService:
    """`schtasks.exe` uzerinden kullanici duzeyinde Telegram senkron gorevini kurar/siler."""

    def __init__(
        self,
        *,
        task_name: str = TELEGRAM_TASK_NAME,
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        platform: str = sys.platform,
    ) -> None:
        self._task_name = task_name
        self._runner = runner
        self._platform = platform

    def _run_schtasks(self, args: list[str]) -> subprocess.CompletedProcess:
        kwargs: dict = {"capture_output": True, "check": False}
        if self._platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return self._runner(["schtasks", *args], **kwargs)

    def is_supported(self) -> bool:
        return self._platform == "win32"

    def is_installed(self) -> bool:
        if not self.is_supported():
            return False
        try:
            result = self._run_schtasks(["/Query", "/TN", self._task_name])
            return result.returncode == 0
        except OSError as exc:
            log.warning("Windows gorevi sorgulanamadi: %s", exc)
            return False

    def install(self) -> None:
        if not self.is_supported():
            raise TelegramError("Windows baslangic gorevi yalnizca Windows'ta desteklenir.")
        command, arguments = build_sync_command()
        xml_content = build_task_xml(command, arguments, _default_user_id())
        xml_path = _create_temp_xml(xml_content)
        try:
            result = self._run_schtasks(["/Create", "/TN", self._task_name, "/XML", str(xml_path), "/F"])
        except OSError as exc:
            raise TelegramError(f"Windows baslangic gorevi olusturulamadi: {exc}") from exc
        finally:
            xml_path.unlink(missing_ok=True)
        if result.returncode != 0:
            detail = _decode_console_output(result.stderr or result.stdout, self._platform).strip()
            raise TelegramError(f"Windows baslangic gorevi olusturulamadi: {detail or 'bilinmeyen hata'}")

    def uninstall(self) -> None:
        if not self.is_supported():
            return
        if not self.is_installed():
            return
        try:
            result = self._run_schtasks(["/Delete", "/TN", self._task_name, "/F"])
        except OSError as exc:
            raise TelegramError(f"Windows baslangic gorevi kaldirilamadi: {exc}") from exc
        if result.returncode != 0:
            detail = _decode_console_output(result.stderr or result.stdout, self._platform).strip()
            raise TelegramError(f"Windows baslangic gorevi kaldirilamadi: {detail or 'bilinmeyen hata'}")
