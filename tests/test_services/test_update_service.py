import hashlib
import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import UpdateError
from services.update_service import UpdateInfo, UpdateService


class MockResponse:
    def __init__(self, data: bytes) -> None:
        self._bio = io.BytesIO(data)

    def read(self, chunk_size: int = -1) -> bytes:
        return self._bio.read(chunk_size)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def test_check_for_update_newer_version_available():
    release_payload = {
        "tag_name": "v1.1.0",
        "body": "Yeni özellikler eklendi.",
        "html_url": "https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/tag/v1.1.0",
        "assets": [
            {
                "name": "KaynakYonetimPlatformu-Setup-1.1.0.exe",
                "browser_download_url": "https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v1.1.0/KaynakYonetimPlatformu-Setup-1.1.0.exe",
                "size": 1024,
                "digest": "sha256:abc12345def67890abc12345def67890abc12345def67890abc12345def67890",
            }
        ],
    }

    def fake_opener(req, timeout=10):
        return MockResponse(json.dumps(release_payload).encode("utf-8"))

    service = UpdateService(
        current_version="1.0.0",
        repository="Yusufygc/CalismaKaynaklari_Yonetim_Platformu",
        opener=fake_opener,
    )
    info = service.check_for_update(ignore_skipped=True)
    assert info is not None
    assert info.version == "1.1.0"
    assert info.size == 1024
    assert info.sha256 == "abc12345def67890abc12345def67890abc12345def67890abc12345def67890"


def test_check_for_update_same_or_older_version():
    release_payload = {
        "tag_name": "v1.0.0",
        "assets": [{"name": "KaynakYonetimPlatformu-Setup-1.0.0.exe"}],
    }

    def fake_opener(req, timeout=10):
        return MockResponse(json.dumps(release_payload).encode("utf-8"))

    service = UpdateService(
        current_version="1.0.0",
        repository="Yusufygc/CalismaKaynaklari_Yonetim_Platformu",
        opener=fake_opener,
    )
    assert service.check_for_update(ignore_skipped=True) is None


def test_check_for_update_prerelease_ignored():
    release_payload = {
        "tag_name": "v2.0.0-rc1",
        "assets": [{"name": "KaynakYonetimPlatformu-Setup-2.0.0-rc1.exe"}],
    }

    def fake_opener(req, timeout=10):
        return MockResponse(json.dumps(release_payload).encode("utf-8"))

    service = UpdateService(
        current_version="1.0.0",
        repository="Yusufygc/CalismaKaynaklari_Yonetim_Platformu",
        opener=fake_opener,
    )
    assert service.check_for_update(ignore_skipped=True) is None


def test_download_installer_rejects_untrusted_url(tmp_path):
    info = UpdateInfo(
        version="1.1.0",
        notes="Notlar",
        download_url="https://evil.com/releases/download/v1.1.0/KaynakYonetimPlatformu-Setup-1.1.0.exe",
        size=10,
        sha256="abc",
        asset_name="KaynakYonetimPlatformu-Setup-1.1.0.exe",
        html_url="https://github.com",
    )
    service = UpdateService()
    with pytest.raises(UpdateError, match="güvenilir değil"):
        service.download_installer(info)


def test_download_installer_rejects_invalid_filename(tmp_path):
    info = UpdateInfo(
        version="1.1.0",
        notes="Notlar",
        download_url="https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v1.1.0/Setup.exe",
        size=10,
        sha256="abc",
        asset_name="Setup.exe",
        html_url="https://github.com",
    )
    service = UpdateService()
    with pytest.raises(UpdateError, match="desene uymuyor"):
        service.download_installer(info)


def test_download_installer_sha256_verification_success(tmp_path, monkeypatch):
    content = b"Binary installer payload content"
    digest = hashlib.sha256(content).hexdigest().lower()

    info = UpdateInfo(
        version="1.1.0",
        notes="",
        download_url="https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v1.1.0/KaynakYonetimPlatformu-Setup-1.1.0.exe",
        size=len(content),
        sha256=digest,
        asset_name="KaynakYonetimPlatformu-Setup-1.1.0.exe",
        html_url="https://github.com",
    )

    monkeypatch.setattr("services.update_service.update_download_dir", lambda: tmp_path)
    service = UpdateService(opener=lambda req, timeout=10: MockResponse(content))

    downloaded = service.download_installer(info)
    assert downloaded.exists()
    assert downloaded.read_bytes() == content


def test_download_installer_sha256_mismatch_deletes_file(tmp_path, monkeypatch):
    content = b"Binary content"
    wrong_digest = "0000000000000000000000000000000000000000000000000000000000000000"

    info = UpdateInfo(
        version="1.1.0",
        notes="",
        download_url="https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v1.1.0/KaynakYonetimPlatformu-Setup-1.1.0.exe",
        size=len(content),
        sha256=wrong_digest,
        asset_name="KaynakYonetimPlatformu-Setup-1.1.0.exe",
        html_url="https://github.com",
    )

    monkeypatch.setattr("services.update_service.update_download_dir", lambda: tmp_path)
    service = UpdateService(opener=lambda req, timeout=10: MockResponse(content))

    with pytest.raises(UpdateError, match="SHA-256 özeti eşleşmiyor"):
        service.download_installer(info)

    target_file = tmp_path / info.asset_name
    assert not target_file.exists()


def test_download_installer_rejects_missing_sha256(tmp_path, monkeypatch):
    content = b"Binary content"
    info = UpdateInfo(
        version="1.1.0",
        notes="",
        download_url="https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v1.1.0/KaynakYonetimPlatformu-Setup-1.1.0.exe",
        size=len(content),
        sha256=None,  # özet yok
        asset_name="KaynakYonetimPlatformu-Setup-1.1.0.exe",
        html_url="https://github.com",
    )

    monkeypatch.setattr("services.update_service.update_download_dir", lambda: tmp_path)
    service = UpdateService(opener=lambda req, timeout=10: MockResponse(content))

    with pytest.raises(UpdateError, match="SHA-256 doğrulama özeti bulunamadı"):
        service.download_installer(info)


def test_sha256_asset_from_untrusted_host_not_fetched():
    """.sha256 adresi de indirme adresi gibi dogrulanir: baska sunucuya istek gitmez, ozet yok sayilir."""
    requested = []

    def opener(req, timeout=10):
        requested.append(req.full_url)
        return MockResponse(b"abc  x.exe")

    service = UpdateService(current_version="1.0.0", repository="o/r", opener=opener)
    release = {"assets": [{"name": "x.exe.sha256", "browser_download_url": "https://evil.example/x.exe.sha256"}]}
    assert service._fetch_sha256_from_release(release, "x.exe") is None
    assert requested == []

@pytest.fixture(autouse=True)
def _temp_update_settings(tmp_path, monkeypatch):
    """Testler gercek %APPDATA%/PKM/updates.json dosyasina yazmasin."""
    monkeypatch.setattr("services.update_service.updates_file_path", lambda: tmp_path / "updates.json")


def test_failed_check_keeps_last_checked():
    from services.update_service import load_update_settings

    def failing_opener(req, timeout=10):
        raise OSError("ag yok")

    service = UpdateService(current_version="1.0.0", repository="o/r", opener=failing_opener)
    with pytest.raises(UpdateError):
        service.check_for_update()
    assert load_update_settings()["last_checked"] is None


def test_successful_check_records_utc_time():
    from datetime import datetime

    from services.update_service import load_update_settings

    def opener(req, timeout=10):
        return MockResponse(json.dumps({"tag_name": "v1.0.0"}).encode("utf-8"))

    UpdateService(current_version="1.0.0", repository="o/r", opener=opener).check_for_update()
    assert datetime.fromisoformat(load_update_settings()["last_checked"]).utcoffset().total_seconds() == 0

def _touch(directory, *names):
    for name in names:
        (directory / name).write_bytes(b"x")


def test_cleanup_update_dir_keeps_only_a_newer_installer_and_the_install_log(tmp_path):
    from services.update_service import cleanup_update_dir

    _touch(
        tmp_path,
        "KaynakYonetimPlatformu-Setup-1.0.0.exe",  # eski
        "KaynakYonetimPlatformu-Setup-1.0.1.exe",  # calisan surum: zaten kurulu
        "KaynakYonetimPlatformu-Setup-1.0.2.exe.part",  # yarim indirme
        "yabanci.exe",
        "KaynakYonetimPlatformu-Setup-1.1.0.exe",  # indirildi, henuz kurulmadi
        "install.log",
    )

    cleanup_update_dir("1.0.1", tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["KaynakYonetimPlatformu-Setup-1.1.0.exe", "install.log"]


def test_cleanup_update_dir_removes_the_folder_once_empty_and_tolerates_a_missing_one(tmp_path):
    from services.update_service import cleanup_update_dir

    folder = tmp_path / "KaynakYonetimPlatformuUpdate"
    folder.mkdir()
    _touch(folder, "KaynakYonetimPlatformu-Setup-1.0.0.exe")

    cleanup_update_dir("1.0.1", folder)
    assert not folder.exists()
    cleanup_update_dir("1.0.1", folder)  # yok: hata yok


def test_download_installer_clears_old_installers_first(tmp_path, monkeypatch):
    content = b"Binary content"
    info = UpdateInfo(
        version="99.0.0",
        notes="",
        download_url="https://github.com/Yusufygc/CalismaKaynaklari_Yonetim_Platformu/releases/download/v99.0.0/KaynakYonetimPlatformu-Setup-99.0.0.exe",
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        asset_name="KaynakYonetimPlatformu-Setup-99.0.0.exe",
        html_url="https://github.com",
    )
    _touch(tmp_path, "KaynakYonetimPlatformu-Setup-0.9.0.exe")
    monkeypatch.setattr("services.update_service.update_download_dir", lambda: tmp_path)

    UpdateService(opener=lambda req, timeout=10: MockResponse(content)).download_installer(info)

    assert [p.name for p in tmp_path.iterdir()] == ["KaynakYonetimPlatformu-Setup-99.0.0.exe"]
