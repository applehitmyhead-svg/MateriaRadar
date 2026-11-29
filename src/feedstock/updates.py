"""Anonymous public-channel updates with bounded HTTPS and verified installers.

The independent MateriaRadar-Updates channel publishes a stable manifest and binaries.
No GitHub credentials, account, or authenticated API calls are used.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import __version__, paths
from .errors import FeedstockError, FetchError
from .network import WebRedirects, web_opener

REPOSITORY = "applehitmyhead-svg/MateriaRadar-Updates"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"
CHANNEL_URL = RELEASE_PAGE + "/download/latest.json"
RELEASE_ROOT = f"https://github.com/{REPOSITORY}/releases/download"
MAX_JSON = 2 * 1024 * 1024
MAX_INSTALLER = 2 * 1024 * 1024 * 1024
DOWNLOAD_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
DIGEST = re.compile(r"sha256:([0-9a-f]{64})")
VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


class UpdateError(FeedstockError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class UpdateCancelled(UpdateError):
    def __init__(self):
        super().__init__("cancelled")


def version_number(value: str) -> tuple[int, ...]:
    match = VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise UpdateError("invalid_release")
    return tuple(map(int, match.groups()))


def utc_time(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.tzinfo else None
    except (ValueError, AttributeError):
        return None


def source_fingerprint(root: Path) -> str:
    digest = hashlib.sha256()
    resources = [p for p in (root / "assets").rglob("*") if p.is_file()]
    for p in sorted([*root.rglob("*.py"), *resources]):
        digest.update(p.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(p.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def local_build() -> dict:
    if paths.is_frozen():
        try:
            info = json.loads((paths.resource_root() / "build-info.json").read_text(encoding="utf-8"))
            if isinstance(info, dict) and info.get("version") == __version__:
                return info
        except (OSError, ValueError):
            pass
        return {"version": __version__}
    root = Path(__file__).resolve().parent
    return {"version": __version__, "source_sha256": source_fingerprint(root),
            "built_utc": datetime.fromtimestamp(max(p.stat().st_mtime for p in root.rglob("*.py")), UTC).isoformat(),
            "seed_id": None}


def _https(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        return (parsed.scheme == "https" and parsed.hostname in DOWNLOAD_HOSTS
                and parsed.port in {None, 443} and not parsed.username
                and not parsed.password and not parsed.fragment)
    except ValueError:
        return False


class GitHubRedirects(WebRedirects):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _https(newurl):
            raise UpdateError("unsafe_download")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            for name in list(redirected.headers) + list(redirected.unredirected_hdrs):
                if name.lower() == "authorization":
                    redirected.remove_header(name)
        return redirected


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    size: int
    sha256: str
    updated_utc: str
    url: str


@dataclass(frozen=True)
class Release:
    version: str
    asset: ReleaseAsset
    build: dict = field(default_factory=dict)
    reason: str = "new_version"


@dataclass(frozen=True)
class CheckResult:
    current: str
    latest: str
    state: str
    release: Release | None = None


@dataclass(frozen=True)
class VerifiedDownload:
    path: Path
    release: Release


def _asset(raw, version, tag, built_utc):
    expected = f"MateriaRadar-{version}-windows-x64-setup.exe"
    expected_url = f"{RELEASE_ROOT}/{tag}/{expected}"
    if (not isinstance(raw, dict) or raw.get("name") != expected
            or type(raw.get("size")) is not int or not 0 < raw["size"] <= MAX_INSTALLER
            or raw.get("url") != expected_url):
        raise UpdateError("invalid_release")
    digest = raw.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise UpdateError("missing_checksum")
    return ReleaseAsset(expected, raw["size"], digest, built_utc, expected_url)


class GitHubUpdates:
    """Use the public static channel, avoiding GitHub API authentication and quotas."""

    def __init__(self, *, opener=None):
        self._opener = opener or web_opener(redirects=GitHubRedirects())

    def _open(self, url, *, binary=False):
        if not _https(url):
            raise UpdateError("unsafe_download")
        headers = {"User-Agent": f"MateriaRadar/{__version__}",
                   "Accept": "application/octet-stream" if binary else "application/json",
                   "Cache-Control": "no-cache"}
        try:
            response = self._opener.open(urllib.request.Request(url, headers=headers), timeout=20)
            if not _https(response.geturl()):
                response.close()
                raise UpdateError("unsafe_download")
            return response
        except urllib.error.HTTPError as exc:
            code = "channel_unavailable" if exc.code in {401, 403, 404} else (
                "rate_limit" if exc.code == 429 else "connection")
            raise UpdateError(code) from None
        except (urllib.error.URLError, TimeoutError, OSError, FetchError):
            raise UpdateError("connection") from None

    def _json(self, url):
        with self._open(url) as response:
            raw = response.read(MAX_JSON+1)
        if len(raw) > MAX_JSON:
            raise UpdateError("invalid_release")
        try:
            result = json.loads(raw)
        except (UnicodeError, ValueError):
            raise UpdateError("invalid_release") from None
        if not isinstance(result, dict):
            raise UpdateError("invalid_release")
        return result

    def check(self, *, current=None, system=None, machine=None, cancel=None):
        if cancel is not None and cancel.is_set():
            raise UpdateCancelled()
        current = current if current is not None else local_build()
        current_version = current["version"]
        raw = self._json(CHANNEL_URL)
        if cancel is not None and cancel.is_set():
            raise UpdateCancelled()
        if (type(raw.get("manifest_version")) is not int or raw["manifest_version"] != 1
                or raw.get("channel") != "stable" or raw.get("product") != "MateriaRadar"):
            raise UpdateError("invalid_release")
        latest_number = version_number(raw.get("version"))
        current_number = version_number(current_version)
        latest = ".".join(map(str, latest_number))
        tag = raw.get("release_tag")
        if (not isinstance(tag, str) or not re.fullmatch(
                r"v"+re.escape(latest)+r"(?:-build\.[A-Za-z0-9.-]+)?", tag)):
            raise UpdateError("invalid_release")
        build = raw.get("build")
        if (not isinstance(build, dict) or build.get("version") != latest
                or not utc_time(build.get("built_utc"))
                or not isinstance(build.get("build_id"), str)
                or not re.fullmatch(r"[0-9a-f]{32}", build["build_id"])
                or any(not isinstance(build.get(key), str)
                       or not re.fullmatch(r"[0-9a-f]{64}", build[key])
                       for key in ("source_sha256", "configuration_sha256"))):
            raise UpdateError("invalid_release")
        if latest_number < current_number:
            return CheckResult(current_version, latest, "local_newer")
        system = system or sys.platform
        machine = (machine or platform.machine()).lower()
        if system != "win32" or machine not in {"amd64", "x86_64", "arm64", "aarch64"}:
            return CheckResult(current_version, latest, "platform_unavailable")
        assets = raw.get("assets")
        if not isinstance(assets, dict):
            raise UpdateError("invalid_release")
        if "windows-x64" not in assets:
            return CheckResult(current_version, latest, "platform_unavailable")
        installer = _asset(assets["windows-x64"], latest, tag, build["built_utc"])
        if latest_number == current_number:
            old_time, new_time = utc_time(current.get("built_utc")), utc_time(build["built_utc"])
            same_identity = (bool(current.get("source_sha256"))
                             and current["source_sha256"] == build["source_sha256"]
                             and current.get("seed_id") == build.get("seed_id")
                             and current.get("configuration_sha256") == build["configuration_sha256"]
                             and current.get("build_id") == build["build_id"])
            if same_identity:
                return CheckResult(current_version, latest, "current")
            if old_time and new_time <= old_time:
                return CheckResult(current_version, latest, "local_newer")
            if not old_time:
                return CheckResult(current_version, latest, "unverified_build")
            reason = "new_build"
        else:
            reason = "new_version"
        return CheckResult(current_version, latest, reason, Release(latest, installer, build, reason))

    def download(self, release: Release, *, directory=None, cancel=None, progress=None):
        asset = release.asset
        expected_name = f"MateriaRadar-{release.version}-windows-x64-setup.exe"
        if (asset.name != expected_name or not DIGEST.fullmatch("sha256:" + asset.sha256)
                or not 0 < asset.size <= MAX_INSTALLER):
            raise UpdateError("invalid_release")
        tag = urllib.parse.urlsplit(asset.url).path.split("/")[-2] if _https(asset.url) else ""
        if not re.fullmatch(r"v"+re.escape(release.version)+r"(?:-build\.[A-Za-z0-9.-]+)?", tag):
            raise UpdateError("unsafe_download")
        if asset.url != f"{RELEASE_ROOT}/{tag}/{expected_name}":
            raise UpdateError("unsafe_download")
        target = Path(directory) if directory is not None else paths.data_dir() / "updates"
        target.mkdir(parents=True, exist_ok=True)
        target = target.resolve()
        if shutil.disk_usage(target).free < asset.size + 32 * 1024 * 1024:
            raise UpdateError("disk_space")
        filename = f"{Path(asset.name).stem}-{asset.sha256[:12]}.exe"
        final = target / filename
        if final.is_symlink():
            raise UpdateError("unsafe_download")
        temporary = None
        try:
            digest = hashlib.sha256()
            count = 0
            if cancel is not None and cancel.is_set():
                raise UpdateCancelled()
            with self._open(asset.url, binary=True) as response, tempfile.NamedTemporaryFile(
                    dir=target, prefix=".update-", suffix=".part", delete=False) as handle:
                temporary = Path(handle.name)
                while True:
                    if cancel is not None and cancel.is_set():
                        raise UpdateCancelled()
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    count += len(chunk)
                    if count > asset.size:
                        raise UpdateError("checksum")
                    if count == len(chunk) and not chunk.startswith(b"MZ"):
                        raise UpdateError("invalid_installer")
                    handle.write(chunk)
                    digest.update(chunk)
                    if progress:
                        progress(count, asset.size)
                handle.flush()
                os.fsync(handle.fileno())
            if count != asset.size or digest.hexdigest() != asset.sha256:
                raise UpdateError("checksum")
            if cancel is not None and cancel.is_set():
                raise UpdateCancelled()
            os.replace(temporary, final)
            return VerifiedDownload(final, release)
        except (urllib.error.URLError, TimeoutError, OSError, FetchError):
            raise UpdateError("download") from None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def installer_command(download: VerifiedDownload, *, install_dir=None, language="zh-TW", pid=None):
    if sys.platform != "win32":
        raise UpdateError("platform")
    file = download.path.resolve()
    if not file.is_file() or file.suffix.lower() != ".exe":
        raise UpdateError("invalid_installer")
    digest = hashlib.sha256()
    with file.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != download.release.asset.sha256:
        raise UpdateError("checksum")
    installer_language = {"en": "english", "ja": "japanese", "ko": "korean"}.get(language, "chinesetraditional")
    args = [str(file), "/NORESTART", "/LANG=" + installer_language]
    if install_dir is not None:
        folder = Path(install_dir).resolve()
        if not folder.is_dir() or not (folder / "Feedstock.exe").is_file() or not (folder / "feedstock-cli.exe").is_file():
            raise UpdateError("installation_path")
        if folder == paths.data_dir().resolve() or paths.data_dir().resolve() in folder.parents:
            raise UpdateError("installation_path")
        args.extend(["/SILENT", f"/DIR={folder}", "/MateriaRadarUpdate=1",
                     f"/UpdateProcessId={pid if pid is not None else os.getpid()}"])
    return args


def launch_installer(download, *, language="zh-TW"):
    folder = Path(sys.executable).parent if paths.is_frozen() else None
    args = installer_command(download, install_dir=folder, language=language)
    from .lock import BusyError, IngestLock
    try:
        with IngestLock():
            return subprocess.Popen(args, shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except BusyError:
        raise UpdateError("job_running") from None
    except OSError:
        raise UpdateError("install_start") from None
