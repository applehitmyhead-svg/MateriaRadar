"""CI seed downloads remain pinned, authenticated, and fail closed."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import lzma
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def download_module(monkeypatch, tmp_path):
    scripts = Path(__file__).resolve().parents[1] / "packaging"
    monkeypatch.syspath_prepend(str(scripts))
    spec = importlib.util.spec_from_file_location("feedstock_seed_download", scripts / "fetch_seed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", "test-owner/test-repo")
    monkeypatch.setenv("SEED_RELEASE", "seed-v1")
    monkeypatch.setenv("SEED_RELEASE_ID", "123")
    monkeypatch.setenv("GH_TOKEN", "test-token-never-written-to-files")
    return module


@pytest.fixture
def seed_api(download_module, monkeypatch):
    raw = b"fixture for a pinned archive download"
    archive = lzma.compress(raw)
    filename = "feedstock-" + "a" * 32 + ".db.xz"
    manifest = {
        "manifest_version": 1, "seed_id": "a" * 32,
        "compression": "xz", "filename": filename,
        "raw_included": False, "for_distribution": True,
        "distribution_redactions": {
            "run.host": 0, "run.argv": 0, "run.error": 0, "run_series.error_msg": 0,
            "fetch.error_detail": 0, "parse_result.error_detail": 0,
        },
        "schema_version": 1, "counts": {"observation": 1},
        "raw_sha256": hashlib.sha256(raw).hexdigest(), "raw_size": len(raw),
        "compressed_sha256": hashlib.sha256(archive).hexdigest(), "compressed_size": len(archive),
    }
    manifest_bytes = json.dumps(manifest).encode()
    state = SimpleNamespace(
        calls=[], payloads={456: manifest_bytes, 789: archive}, filename=filename,
        release={"id": 123, "tag_name": "seed-v1", "draft": True, "assets": [
            {"id": 456, "name": "manifest.json", "state": "uploaded", "size": len(manifest_bytes),
             "url": "https://untrusted.invalid/manifest.json"},
            {"id": 789, "name": filename, "state": "uploaded", "size": len(archive),
             "browser_download_url": "https://untrusted.invalid/seed.db.xz"},
        ]},
    )

    def run(command, **kwargs):
        state.calls.append(command)
        assert command[:4] == ["gh", "api", "--method", "GET"]
        assert kwargs["check"] is True
        assert "env" not in kwargs  # gh inherits the step-scoped token; no token argument.
        if command[-1] == "repos/test-owner/test-repo/releases/123":
            return SimpleNamespace(stdout=json.dumps(state.release))
        assert command[4:6] == ["--header", "Accept: application/octet-stream"]
        assert command[-1].startswith("repos/test-owner/test-repo/releases/assets/")
        asset_id = int(command[-1].rsplit("/", 1)[1])
        kwargs["stdout"].write(state.payloads[asset_id])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(download_module.subprocess, "run", run)
    monkeypatch.setenv("SEED_MANIFEST_SHA256", hashlib.sha256(manifest_bytes).hexdigest())
    return state


def test_download_uses_asset_ids_and_verifies_manifest(download_module, seed_api, capsys):
    assert download_module.main() == 0
    output = download_module.ROOT / "build/seed"
    assert (output / seed_api.filename).read_bytes() == seed_api.payloads[789]
    assert [call[-1] for call in seed_api.calls] == [
        "repos/test-owner/test-repo/releases/123",
        "repos/test-owner/test-repo/releases/assets/456",
        "repos/test-owner/test-repo/releases/assets/789",
    ]
    assert "test-token" not in capsys.readouterr().out
    assert all(b"test-token" not in path.read_bytes() for path in output.iterdir())


@pytest.mark.parametrize("field,value", [("id", 124), ("id", "123"), ("tag_name", "different")])
def test_release_id_and_tag_must_both_match(download_module, seed_api, field, value):
    seed_api.release[field] = value
    with pytest.raises(ValueError, match="does not match"):
        download_module.main()
    assert len(seed_api.calls) == 1
    assert not (download_module.ROOT / "build/seed").exists()


def test_boolean_is_not_a_release_id(download_module, seed_api, monkeypatch):
    monkeypatch.setattr(download_module.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout=json.dumps({"id": True, "tag_name": "seed-v1", "assets": []})))
    with pytest.raises(ValueError, match="does not match"):
        download_module.release_assets("test-owner/test-repo", "1", "seed-v1")


def test_wrong_manifest_hash_stops_before_archive(download_module, seed_api, monkeypatch):
    monkeypatch.setenv("SEED_MANIFEST_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="explicitly pinned SHA-256"):
        download_module.main()
    assert len(seed_api.calls) == 2
    assert not (download_module.ROOT / "build/seed" / seed_api.filename).exists()


def test_same_length_corrupt_archive_fails_hash(download_module, seed_api):
    original = seed_api.payloads[789]
    seed_api.payloads[789] = bytes([original[0] ^ 1]) + original[1:]
    with pytest.raises(ValueError, match="archive SHA-256"):
        download_module.main()


def test_truncated_download_fails_size_and_removes_partial(download_module, seed_api):
    seed_api.payloads[789] = seed_api.payloads[789][:-1]
    with pytest.raises(ValueError, match="size differs"):
        download_module.main()
    assert not (download_module.ROOT / "build/seed" / seed_api.filename).exists()


def test_existing_file_is_never_overwritten(download_module, seed_api):
    output = download_module.ROOT / "build/seed"
    output.mkdir(parents=True)
    existing = output / "manifest.json"
    existing.write_bytes(b"keep this reviewed file")
    with pytest.raises(FileExistsError):
        download_module.main()
    assert existing.read_bytes() == b"keep this reviewed file"
    assert len(seed_api.calls) == 1


def test_failed_asset_request_closes_and_removes_its_partial(download_module, seed_api, monkeypatch):
    output = download_module.ROOT

    def fail(command, **kwargs):
        kwargs["stdout"].write(b"partial")
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(download_module.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        download_module.download_asset("test-owner/test-repo", seed_api.release["assets"],
                                       "manifest.json", output)
    assert not (output / "manifest.json").exists()


@pytest.mark.parametrize("change", ["missing", "duplicate", "boolean_id", "boolean_size", "unfinished"])
def test_invalid_asset_metadata_blocks_download(download_module, seed_api, change):
    assets = seed_api.release["assets"]
    if change == "missing":
        assets.pop(0)
    elif change == "duplicate":
        assets.append(assets[0].copy())
    elif change == "boolean_id":
        assets[0]["id"] = True
    elif change == "boolean_size":
        assets[0]["size"] = True
    else:
        assets[0]["state"] = "new"
    with pytest.raises(ValueError):
        download_module.main()
    assert len(seed_api.calls) == 1


@pytest.mark.parametrize("name", ["../manifest.json", "feedstock-../seed.db.xz", "other.db.xz"])
def test_unsafe_asset_name_rejected(download_module, seed_api, name):
    with pytest.raises(ValueError, match="basename"):
        download_module.download_asset("test-owner/test-repo", [], name, download_module.ROOT)
    assert not seed_api.calls
