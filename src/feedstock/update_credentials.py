"""Per-user GitHub download access, protected by Windows DPAPI when remembered."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import tempfile
from pathlib import Path

from . import paths
from .updates import UpdateError

_session_token = ""


def _crypt(data: bytes, *, decrypt=False) -> bytes:
    if sys.platform != "win32":
        raise UpdateError("credentials")
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = Blob()
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    try:
        # No CRYPTPROTECT_LOCAL_MACHINE: another Windows user cannot decrypt this.
        if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise UpdateError("credentials")
        return ctypes.string_at(result.data, result.size)
    finally:
        if result.data:
            ctypes.memset(result.data, 0, result.size)
            kernel.LocalFree(result.data)
        ctypes.memset(buffer, 0, len(data))


def credential_path() -> Path:
    return paths.data_dir() / "github-access.json"


def load_token(path=None):
    if _session_token:
        return _session_token
    if value := os.environ.get("MATERIARADAR_GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return value.strip()
    file = Path(path) if path is not None else credential_path()
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
        if raw.get("protection") != "windows-dpapi-v1":
            raise UpdateError("credentials")
        return _crypt(base64.b64decode(raw["value"], validate=True), decrypt=True).decode("utf-8")
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, KeyError, AttributeError):
        raise UpdateError("credentials") from None


def save_token(token: str, path=None):
    global _session_token
    if not isinstance(token, str) or any(c in token for c in "\r\n\x00"):
        raise UpdateError("invalid_token")
    token = token.strip()
    file = Path(path) if path is not None else credential_path()
    if not token:
        try:
            file.unlink(missing_ok=True)
        except OSError:
            raise UpdateError("credentials") from None
        _session_token = ""
        return
    if sys.platform != "win32":
        _session_token = token
        return
    protected = base64.b64encode(_crypt(token.encode("utf-8"))).decode("ascii")
    temporary = None
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=file.parent,
                                         prefix=".github-access-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump({"protection": "windows-dpapi-v1", "value": protected}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, file)
        _session_token = token
    except OSError:
        raise UpdateError("credentials") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
