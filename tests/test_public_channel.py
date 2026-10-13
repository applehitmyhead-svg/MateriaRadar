"""Public manifest publication rejects mixed or unverified full-data assets."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from test_updates import CURRENT, EXE

path = Path(__file__).parents[1]/"packaging/public_channel.py"
spec = importlib.util.spec_from_file_location("public_channel", path)
channel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(channel)


def release(directory):
    version = "0.3.20"
    names = {
        "setup":f"MateriaRadar-{version}-windows-x64-setup.exe",
        "portable":f"MateriaRadar-{version}-windows-x64-full-seed.zip",
        "database":f"MateriaRadar-{version}-database.db.xz",
        "manifest":f"MateriaRadar-{version}-database-manifest.json",
        "report":f"MateriaRadar-{version}-windows-x64-full-seed-smoke.json",
    }
    for key in ("setup","portable","database","manifest"):
        (directory/names[key]).write_bytes(EXE if key=="setup" else key.encode())
    report = {"build":CURRENT,"verification":{
        "ok":True,"version":version,"installer_sha256":channel.digest(directory/names["setup"]),
        "portable_sha256":channel.digest(directory/names["portable"]),
        "snapshot_id":"123","observations":500000,"latest_successful_fetch":"2026-10-13T07:44:00Z",
        "price_workbooks":{"files":[{}]*8}}}
    (directory/names["report"]).write_text(json.dumps(report))
    checks = directory/f"MateriaRadar-{version}-SHA256SUMS.txt"
    checks.write_text("".join(f"{channel.digest(directory/name)}  {name}\n" for name in names.values()))
    return names, report


def test_public_manifest_matches_verified_binaries_and_snapshot(tmp_path):
    names, _ = release(tmp_path)
    result = channel.build_manifest(tmp_path)
    assert result["version"]=="0.3.20" and result["excel_workbooks"]==8
    assert result["historical_records"]==500000
    assert result["assets"]["windows-x64"]["sha256"]==channel.digest(tmp_path/names["setup"])
    assert "/MateriaRadar-Updates/releases/download/v0.3.20/" in result["assets"]["windows-x64"]["url"]
    assert "token" not in json.dumps(result).lower()


def test_tampered_asset_prevents_manifest_publication(tmp_path):
    names, _ = release(tmp_path)
    (tmp_path/names["setup"]).write_bytes(b"changed")
    with pytest.raises(ValueError,match="checksum"):
        channel.build_manifest(tmp_path)


def test_unverified_build_prevents_publication(tmp_path):
    names, report = release(tmp_path)
    report["verification"]["ok"]=False
    (tmp_path/names["report"]).write_text(json.dumps(report))
    with pytest.raises(ValueError,match="verified"):
        channel.build_manifest(tmp_path)


@pytest.mark.parametrize("tag",["v0.3.21","v0.3.20/../x","http://wrong"])
def test_wrong_version_or_unsafe_release_tag_is_refused(tmp_path,tag):
    release(tmp_path)
    with pytest.raises(ValueError,match="tag"):
        channel.build_manifest(tmp_path,tag=tag)


def test_same_version_rebuild_tag_keeps_product_version(tmp_path):
    release(tmp_path)
    manifest=channel.build_manifest(tmp_path,tag="v0.3.20-build.20261013.abc")
    assert manifest["version"]=="0.3.20"
    assert "/v0.3.20-build.20261013.abc/" in manifest["assets"]["windows-x64"]["url"]
