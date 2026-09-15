"""Download one explicitly pinned seed from a private Release for a manual CI build."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from build_support import ROOT, check_manifest, sha256


def release_assets(repo: str, release_id: str, tag: str) -> list[dict]:
    """Resolve an explicitly supplied ID without the draft-by-tag GraphQL lookup."""
    if not re.fullmatch(r"[1-9][0-9]{0,19}", release_id):
        raise ValueError("SEED_RELEASE_ID must be a positive numeric Release ID")
    result = subprocess.run([
        "gh", "api", "--method", "GET", f"repos/{repo}/releases/{release_id}",
    ], check=True, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    release = json.loads(result.stdout)
    if (
        not isinstance(release, dict)
        or type(release.get("id")) is not int
        or release["id"] != int(release_id)
        or release.get("tag_name") != tag
    ):
        raise ValueError("The seed Release ID does not match the explicitly selected tag")
    assets = release.get("assets")
    if not isinstance(assets, list) or not all(isinstance(asset, dict) for asset in assets):
        raise ValueError("The seed Release has no valid asset list")
    return assets


def download_asset(repo: str, assets: list[dict], name: str, output: Path) -> None:
    if name != "manifest.json" and not re.fullmatch(r"feedstock-[a-f0-9]{32}\.db\.xz", name):
        raise ValueError("Invalid seed asset basename")
    matches = [asset for asset in assets if asset.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"The seed Release must have exactly one asset named {name}")
    asset = matches[0]
    asset_id = asset.get("id")
    if type(asset_id) is not int or asset_id <= 0 or asset.get("state") != "uploaded":
        raise ValueError(f"Invalid or unfinished seed asset: {name}")
    expected_size = asset.get("size")
    if type(expected_size) is not int or expected_size <= 0:
        raise ValueError(f"Invalid seed asset size: {name}")
    # Use the authenticated asset API, not a mutable browser-download URL.
    # Exclusive binary output also avoids PowerShell stdout encoding conversions.
    path = output / name
    destination = path.open("xb")  # Outside try: never remove a pre-existing file.
    try:
        with destination:
            subprocess.run([
                "gh", "api", "--method", "GET", "--header", "Accept: application/octet-stream",
                f"repos/{repo}/releases/assets/{asset_id}",
            ], check=True, stdout=destination)
        if path.stat().st_size != expected_size:
            raise ValueError(f"Downloaded seed asset size differs from API metadata: {name}")
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main() -> int:
    tag = os.environ.get("SEED_RELEASE", "")
    expected = os.environ.get("SEED_MANIFEST_SHA256", "").lower()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", tag) or tag.lower() in {
        "latest", "seed-latest",
    }:
        raise ValueError("Choose a versioned seed Release; rolling aliases are not accepted")
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("The expected manifest SHA-256 is required for a seeded CI build")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("GITHUB_REPOSITORY is missing or invalid")
    release_id = os.environ.get("SEED_RELEASE_ID", "")
    assets = release_assets(repo, release_id, tag) if release_id else None
    output = ROOT / "build/seed"
    output.mkdir(parents=True, exist_ok=True)
    # No --clobber: a dirty build directory must be dealt with explicitly.
    def download(name: str) -> None:
        if assets is not None:
            download_asset(repo, assets, name, output)
            return
        subprocess.run([
            "gh", "release", "download", tag, "--repo", repo,
            "--pattern", name, "--dir", str(output),
        ], check=True)

    download("manifest.json")
    manifest_path = output / "manifest.json"
    if sha256(manifest_path) != expected:
        raise ValueError("Downloaded seed manifest differs from the explicitly pinned SHA-256")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Seed manifest must be a JSON object")
    filename = manifest.get("filename", "")
    if not re.fullmatch(r"feedstock-[a-f0-9]{32}\.db\.xz", filename):
        raise ValueError("Invalid archive basename in seed manifest")
    download(filename)
    check_manifest(manifest_path)
    print(f"Verified seed {manifest['seed_id']} from {tag}; no credentials written to assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
