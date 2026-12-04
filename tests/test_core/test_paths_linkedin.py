import sys

from core.paths import linkedin_profile_dir


def test_linkedin_profile_dir_under_localappdata(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))

    path = linkedin_profile_dir()

    assert path == tmp_path / "PKM" / "linkedin_profile"
    assert path.is_dir()
