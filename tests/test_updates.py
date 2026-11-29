"""Anonymous update-channel selection, safe downloads and installer launch."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from feedstock import update_credentials, updates

EXE = b"MZ" + b"verified installer fixture" * 30
SHA = hashlib.sha256(EXE).hexdigest()
OLD = "2026-10-13T00:00:00+00:00"
NEW = "2026-10-14T00:00:00+00:00"
CURRENT = {"version": "0.3.20", "source_sha256": "a"*64,
           "configuration_sha256": "c"*64, "build_id": "d"*32,
           "built_utc": OLD, "seed_id": "one"}


class Response(io.BytesIO):
    def __init__(self, raw, url):
        super().__init__(raw)
        self.url = url

    def geturl(self):
        return self.url


class Opener:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        assert timeout == 20 and request.get_header("Authorization") is None
        raw = self.payloads.pop(0)
        if isinstance(raw, BaseException):
            raise raw
        return Response(raw, request.full_url)


def asset(name, raw=EXE, *, tag="v0.3.21"):
    return {"name": name, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "url": f"{updates.RELEASE_ROOT}/{tag}/{name}"}


def release_payload(*, version="0.3.21", build=None):
    build = {**CURRENT, "version": version, "built_utc": NEW} if build is None else build
    tag = "v"+version
    return {"manifest_version": 1, "channel": "stable", "product": "MateriaRadar",
            "version": version, "release_tag": tag, "build": build,
            "assets": {"windows-x64": asset(f"MateriaRadar-{version}-windows-x64-setup.exe", tag=tag)}}, []


def client(raw, extra=()):
    opener = Opener([json.dumps(raw).encode(), *extra])
    return updates.GitHubUpdates(opener=opener), opener


def check(service):
    return service.check(current=CURRENT, system="win32", machine="AMD64")


def test_public_manifest_and_download_need_no_token_or_github_api(monkeypatch):
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "MATERIARADAR_GITHUB_TOKEN"):
        monkeypatch.setenv(name, "never-send-this")
    monkeypatch.setattr(update_credentials, "load_token", lambda *a, **k: pytest.fail("Legacy access must not be read"))
    raw, extra = release_payload()
    service, opener = client(raw, extra)
    result = check(service)
    assert result.state == "new_version" and result.release.version == "0.3.21"
    assert opener.requests[0].full_url == updates.CHANNEL_URL
    assert result.release.asset.url.startswith(updates.RELEASE_ROOT+"/v0.3.21/")
    assert all(request.get_header("Authorization") is None for request in opener.requests)
    assert "api.github.com" not in updates.CHANNEL_URL
    with pytest.raises(TypeError):
        updates.GitHubUpdates("a-private-token")


@pytest.mark.parametrize("remote,expected", [
    ({**CURRENT}, "current"),
    ({**CURRENT, "built_utc": NEW}, "current"),
    ({**CURRENT, "source_sha256": "b"*64, "built_utc": NEW}, "new_build"),
    ({**CURRENT, "seed_id": "two", "built_utc": NEW}, "new_build"),
    ({**CURRENT, "configuration_sha256": "f"*64, "built_utc": NEW}, "new_build"),
    ({**CURRENT, "build_id": "e"*32, "built_utc": NEW}, "new_build"),
    ({**CURRENT, "source_sha256": "b"*64, "built_utc": OLD}, "local_newer"),
    ({**CURRENT, "source_sha256": "b"*64, "built_utc": "2026-10-12T00:00:00Z"}, "local_newer"),
])
def test_same_version_identity_prevents_reinstall_and_downgrade(remote, expected):
    raw, extra = release_payload(version="0.3.20", build=remote)
    service, _ = client(raw, extra)
    result = check(service)
    assert result.state == expected
    assert bool(result.release) == (expected == "new_build")


def test_older_release_is_not_downloaded():
    raw, extra = release_payload(version="0.3.19")
    service, opener = client(raw, extra)
    assert check(service).state == "local_newer" and len(opener.requests) == 1


def test_missing_remote_build_cannot_be_mistaken_for_current():
    raw, _ = release_payload(version="0.3.20")
    raw["build"] = {}
    service, _ = client(raw)
    with pytest.raises(updates.UpdateError, match="invalid_release"):
        check(service)


def test_unknown_local_build_never_automatically_replaces_same_version():
    raw, _ = release_payload(version="0.3.20")
    service, _ = client(raw)
    assert service.check(current={"version":"0.3.20"}, system="win32").state == "unverified_build"


@pytest.mark.parametrize("change", [
    {"channel":"preview"}, {"manifest_version":True}, {"manifest_version":2}, {"product":"Other"},
    {"version":"0.3.21-beta"}, {"release_tag":"v0.3.21/../elsewhere"}, {"assets":"bad"},
])
def test_invalid_manifests_are_refused(change):
    raw, _ = release_payload()
    raw.update(change)
    service, _ = client(raw)
    with pytest.raises(updates.UpdateError, match="invalid_release"):
        check(service)


@pytest.mark.parametrize("change,code", [
    ({"sha256":None}, "missing_checksum"), ({"size":0}, "invalid_release"),
    ({"size":True}, "invalid_release"), ({"size":updates.MAX_INSTALLER+1}, "invalid_release"),
    ({"url":"https://github.com/another/project/setup.exe"}, "invalid_release"),
    ({"name":"../setup.exe"}, "invalid_release"),
])
def test_invalid_or_other_repository_assets_are_refused(change, code):
    raw, _ = release_payload()
    raw["assets"]["windows-x64"].update(change)
    service, _ = client(raw)
    with pytest.raises(updates.UpdateError, match=code):
        check(service)


@pytest.mark.parametrize("status,code", [
    (401,"channel_unavailable"), (403,"channel_unavailable"), (404,"channel_unavailable"),
    (429,"rate_limit"), (500,"connection"),
])
def test_network_errors_do_not_prompt_for_access_or_echo_sensitive_urls(status, code):
    error = urllib.error.HTTPError("https://github.com/?secret=do-not-log", status, "secret", {}, None)
    service = updates.GitHubUpdates(opener=Opener([error]))
    with pytest.raises(updates.UpdateError, match=code) as caught:
        check(service)
    assert str(caught.value) == code


@pytest.mark.parametrize("target", [
    "http://github.com/download", "https://evil.invalid/download", "https://api.github.com/a",
    "https://user:token@github.com/a", "https://github.com:444/a", "file:///tmp/setup.exe",
])
def test_redirect_allowlist_rejects_unsafe_destinations(target):
    request = urllib.request.Request(updates.CHANNEL_URL)
    with pytest.raises(updates.UpdateError, match="unsafe_download"):
        updates.GitHubRedirects().redirect_request(request, None, 302, "", {}, target)


def test_redirect_defensively_strips_authorization_on_every_host():
    request = urllib.request.Request(updates.CHANNEL_URL, headers={"Authorization":"Bearer never-send"})
    handler = updates.GitHubRedirects()
    for target in ("https://github.com/asset", "https://release-assets.githubusercontent.com/signed"):
        redirected = handler.redirect_request(request, None, 302, "", {}, target)
        assert redirected.get_header("Authorization") is None


def test_platform_and_missing_installer_are_explicit():
    raw, _ = release_payload()
    service, _ = client(raw)
    assert service.check(current=CURRENT, system="darwin", machine="arm64").state == "platform_unavailable"
    raw["assets"].clear()
    service, _ = client(raw)
    assert check(service).state == "platform_unavailable"


def candidate():
    name = "MateriaRadar-0.3.21-windows-x64-setup.exe"
    return updates.Release("0.3.21", updates.ReleaseAsset(
        name, len(EXE), SHA, NEW, updates.RELEASE_ROOT+"/v0.3.21/"+name))


def test_download_digest_progress_atomic_publish_and_no_credentials(tmp_path):
    progress = []
    opener = Opener([EXE])
    downloaded = updates.GitHubUpdates(opener=opener).download(
        candidate(), directory=tmp_path, progress=lambda *a: progress.append(a))
    assert downloaded.path.read_bytes() == EXE and progress[-1] == (len(EXE),len(EXE))
    assert not list(tmp_path.glob("*.part"))
    assert opener.requests[0].full_url == candidate().asset.url


@pytest.mark.parametrize("bad", [b"MZcorrupt",EXE[:-1],EXE+b"extra",b"<!doctype html>"])
def test_bad_download_preserves_previous_files_and_removes_partial(tmp_path, bad):
    original = tmp_path/"existing.exe"
    original.write_bytes(b"keep")
    with pytest.raises(updates.UpdateError):
        updates.GitHubUpdates(opener=Opener([bad])).download(candidate(), directory=tmp_path)
    assert original.read_bytes() == b"keep" and list(tmp_path.iterdir()) == [original]


def test_cancel_on_last_chunk_does_not_publish_installable_file(tmp_path):
    cancel = threading.Event()
    with pytest.raises(updates.UpdateCancelled):
        updates.GitHubUpdates(opener=Opener([EXE])).download(
            candidate(), directory=tmp_path, cancel=cancel, progress=lambda *_: cancel.set())
    assert not list(tmp_path.iterdir())


def test_low_disk_space_prevents_download(tmp_path, monkeypatch):
    monkeypatch.setattr(updates.shutil,"disk_usage",lambda _: SimpleNamespace(free=1))
    opener = Opener([])
    with pytest.raises(updates.UpdateError, match="disk_space"):
        updates.GitHubUpdates(opener=opener).download(candidate(),directory=tmp_path)
    assert not opener.requests


def test_install_rechecks_file_and_uses_an_argument_list_without_touching_user_data(tmp_path, monkeypatch):
    monkeypatch.setattr(updates.sys, "platform", "win32")
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path / "user-data"))
    folder = tmp_path / "installed app"
    folder.mkdir()
    for name in ("Feedstock.exe", "feedstock-cli.exe"):
        (folder / name).write_bytes(b"existing")
    file = tmp_path / "verified setup.exe"
    file.write_bytes(EXE)
    downloaded = updates.VerifiedDownload(file, candidate())
    args = updates.installer_command(downloaded, install_dir=folder, language="en", pid=123)
    assert args == [str(file.resolve()), "/NORESTART", "/LANG=english", "/SILENT",
                    f"/DIR={folder.resolve()}", "/MateriaRadarUpdate=1",
                    "/UpdateProcessId=123"]
    assert not (tmp_path / "user-data").exists()
    file.write_bytes(b"tampered")
    with pytest.raises(updates.UpdateError, match="checksum"):
        updates.installer_command(downloaded, install_dir=folder)


def test_credentials_do_not_enter_preferences_and_non_windows_are_session_only(tmp_path, monkeypatch):
    monkeypatch.setattr(update_credentials.sys, "platform", "darwin")
    monkeypatch.setattr(update_credentials, "_session_token", "")
    path = tmp_path / "github-access.json"
    update_credentials.save_token("fixture-access", path)
    assert update_credentials.load_token(path) == "fixture-access"
    assert not path.exists()
    update_credentials.save_token("", path)
    assert not update_credentials._session_token


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is native Windows")
def test_windows_token_round_trip_is_protected_and_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(update_credentials, "_session_token", "")
    for name in ("MATERIARADAR_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "github-access.json"
    update_credentials.save_token("fixture-private-access", path)
    assert "fixture-private-access" not in path.read_text()
    monkeypatch.setattr(update_credentials, "_session_token", "")
    assert update_credentials.load_token(path) == "fixture-private-access"
    update_credentials.save_token("", path)
    assert not path.exists()


def test_invalid_token_never_saved(tmp_path):
    with pytest.raises(updates.UpdateError, match="invalid_token"):
        update_credentials.save_token("private\r\nheader", tmp_path / "access.json")
    assert not list(tmp_path.iterdir())


def test_build_fingerprint_changes_with_source_without_machine_paths(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    before = updates.source_fingerprint(tmp_path)
    (tmp_path / "app.py").write_text("x = 2\n")
    assert updates.source_fingerprint(tmp_path) != before
    assert len(before) == 64


def test_installer_keeps_data_rules_and_only_restarts_update_installations():
    text = (Path(__file__).parents[1] / "packaging/windows/feedstock.iss").read_text()
    assert "skipifnotsilent; Check: IsMateriaRadarUpdate" in text
    assert "WaitForSingleObject(ProcessHandle, 30000)" in text
    assert "CloseApplications=no" in text
    assert "[UninstallDelete]" not in text.replace("; Deliberately no [UninstallDelete]", "")
    assert "TerminateProcess" not in text


def test_metadata_size_is_bounded():
    service = updates.GitHubUpdates(opener=Opener([b" " * (updates.MAX_JSON + 1)]))
    with pytest.raises(updates.UpdateError, match="invalid_release"):
        check(service)


def test_asset_reference_change_is_part_of_build_identity(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "assets").mkdir()
    reference = tmp_path / "assets" / "identifiers.json"
    reference.write_text('{"identifier":"old"}')
    before = updates.source_fingerprint(tmp_path)
    reference.write_text('{"identifier":"new"}')
    assert updates.source_fingerprint(tmp_path) != before


def test_background_writer_blocks_installation_without_starting_a_process(tmp_path, monkeypatch):
    from feedstock.lock import IngestLock

    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path / "isolated-data"))
    monkeypatch.setattr(updates, "installer_command", lambda *a, **k: ["compile-fixture"])
    calls = []
    monkeypatch.setattr(updates.subprocess, "Popen", lambda *a, **k: calls.append(a))
    with IngestLock(), pytest.raises(updates.UpdateError, match="job_running"):
        updates.launch_installer(None)
    assert not calls


def test_same_installed_build_id_never_repeats_update_after_reupload():
    current = {**CURRENT, "build_id": "e"*32}
    raw, extra = release_payload(version="0.3.20", build={**current, "built_utc": NEW})
    service, _ = client(raw, extra)
    result = service.check(current=current, system="win32", machine="AMD64")
    assert result.state == "current" and result.release is None


@pytest.mark.parametrize("language,name", [("ja", "japanese"), ("ko", "korean")])
def test_update_installer_retains_new_language(tmp_path, monkeypatch, language, name):
    monkeypatch.setattr(updates.sys, "platform", "win32")
    file = tmp_path / "verified setup.exe"
    file.write_bytes(EXE)
    downloaded = updates.VerifiedDownload(file, candidate())
    args = updates.installer_command(downloaded, language=language)
    assert "/LANG=" + name in args
