"""The only module that touches the network.

Adapters are pure; the engine owns I/O. That separation is what lets the contract test
run every adapter against archived bytes with no socket available.

Two site-specific behaviours live here rather than in an adapter, because they are about
obtaining bytes, not reading them:
  * 100ppi serves a JS "安全检查" interstitial that sets a static HW_CHECK cookie and
    reloads. Replaying that cookie is exactly what a browser does; we do it in one place.
  * Retry-After (both seconds and HTTP-date forms) controls retries. Long backoffs defer
    the request instead of retrying early or stalling the remaining sources.
"""

from __future__ import annotations

import base64
import json
import math
import random
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from . import clock
from .archive import sha256_of
from .errors import ConfigError, FetchCancelled, FetchError
from .model import Request, Response
from .network import web_opener
from .redaction import redact_text, redact_url

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
_HW_CHECK_TOKEN = re.compile(rb"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")
_WAIT_UPDATE_SECONDS = 10.0
MAX_WIRE_BYTES = 32 * 1024 * 1024
MAX_DECODED_BYTES = 64 * 1024 * 1024
# Comtrade free requests are limited to one per second, across products/periods.
_MIN_REQUEST_INTERVALS = {"comtradeapi.un.org": 1.1}


def _add_public_roots(context: ssl.SSLContext) -> None:
    """Use installed public roots in source runs as well as frozen desktop runs.

    The core CLI can still use the OS store without the optional desktop packages.
    Never replace that store or disable chain/hostname verification.
    """
    try:
        import certifi
    except ImportError:
        from .paths import is_frozen

        if is_frozen():
            raise
        return
    context.load_verify_locations(cafile=certifi.where())


class Headers(Mapping[str, str]):
    """Case-insensitive view of response headers.

    HTTP header names are case-insensitive, and HTTP/2 origins (Yahoo among them) send
    them lowercased. A plain dict lookup for 'Content-Encoding' silently misses
    'content-encoding' — which shows up much later as a gzip magic byte inside a JSON
    parser, so it is worth getting right here.
    """

    __slots__ = ("_data",)

    def __init__(self, pairs: Mapping[str, str] | list[tuple[str, str]]) -> None:
        items = pairs.items() if hasattr(pairs, "items") else pairs
        self._data = {k.lower(): (k, v) for k, v in items}

    def __getitem__(self, key: str) -> str:
        return self._data[key.lower()][1]

    def __iter__(self):
        return (original for original, _ in self._data.values())

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"Headers({{{', '.join(f'{k!r}: {v!r}' for k, v in self.items())}}})"


@dataclass(slots=True)
class Attempt:
    """One HTTP attempt, recorded whether it succeeded or not."""

    attempt: int
    started_utc: str
    finished_utc: str
    latency_ms: int
    status: int | None
    outcome: str
    error_kind: str | None = None
    error_detail: str | None = None


@dataclass(frozen=True, slots=True)
class FetchActivity:
    stage: str
    attempt: int
    max_attempts: int


class Transport:
    """Blocking urllib transport with a cancellable HTTP-only worker per attempt."""

    def __init__(self, *, timeout: float = 30.0, max_attempts: int = 3,
                 user_agent: str = DEFAULT_UA,
                 relaxed_tls_hosts: Iterable[str] = ()) -> None:
        self.timeout = timeout
        self.max_attempts = max_attempts
        if not math.isfinite(timeout) or timeout <= 0 or max_attempts < 1:
            raise ConfigError("HTTP timeout and max_attempts must be positive")
        self.user_agent = user_agent
        # Hosts whose certificate chain fails Python 3.13+'s RFC 5280 conformance checks.
        # Listed explicitly so the exception is auditable rather than global.
        self.relaxed_tls_hosts = {h.lower() for h in relaxed_tls_hosts}
        self._cookies: dict[str, dict[str, str]] = {}  # host -> {name: value}
        self._backoff: dict[str, float] = {}
        self._next_request: dict[str, float] = {}
        self._strict_ctx = ssl.create_default_context()
        _add_public_roots(self._strict_ctx)
        self._relaxed_ctx: ssl.SSLContext | None = None

    def _ssl_context(self, host: str) -> ssl.SSLContext:
        """Full verification everywhere; RFC-conformance strictness relaxed by exception.

        Python 3.13 turned on VERIFY_X509_STRICT by default, which rejects chains missing
        the Subject Key Identifier extension — Taiwan's MOEA is one such site, and curl
        and every browser still accept it. Clearing that one flag keeps certificate
        validity, chain of trust, expiry and hostname checking fully enforced; it only
        stops us policing an extension the CA omitted.
        """
        if host.lower() not in self.relaxed_tls_hosts:
            return self._strict_ctx
        if self._relaxed_ctx is None:
            ctx = ssl.create_default_context()
            _add_public_roots(ctx)
            ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
            assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
            self._relaxed_ctx = ctx
        return self._relaxed_ctx

    # ------------------------------------------------------------------ public
    def fetch(self, request: Request, *, etag: str | None = None,
              last_modified: str | None = None, deadline: float | None = None,
              cancel: Callable[[], bool] | None = None,
              activity: Callable[[FetchActivity], None] | None = None,
              attempt_timeout: float | None = None, max_attempts: int | None = None,
              checkpoint: Callable[[], float] | None = None
              ) -> tuple[Response | None, list[Attempt]]:
        """Fetch with retries. Returns (response, attempts).

        response is None only for a 304 Not Modified, where the caller should reuse the
        archived payload. Any other terminal failure raises FetchError.
        """
        attempts: list[Attempt] = []
        timeout = self.timeout if attempt_timeout is None else attempt_timeout
        limit = self.max_attempts if max_attempts is None else max_attempts
        if not 0 < timeout < float("inf") or limit < 1:
            raise ConfigError("HTTP attempt budget must be positive")
        host = urllib.request.urlparse(request.url).hostname or ""
        delay = 1.0

        def pause_between_attempts():
            nonlocal deadline
            elapsed = checkpoint() if checkpoint is not None else 0.0
            if deadline is not None:
                deadline += elapsed
            return elapsed

        for n in range(1, limit + 1):
            pause_between_attempts()
            self._check_work(cancel, deadline)
            def report(stage, attempt=n):
                if activity is not None:
                    activity(FetchActivity(stage, attempt, limit))

            if (wait := self._backoff.get(host, 0) - time.monotonic()) > 0:
                if wait > 30 or (deadline is not None and time.monotonic() + wait >= deadline):
                    raise FetchError(f"來源要求等待 {wait:g} 秒，本次暫緩，保留既有價格。",
                                     kind="http_429", retryable=False)
                if limit == 1:
                    raise FetchError("來源仍在限流等待，稍後重試。", kind="http_429", retryable=True)
                report("重試等待")
                self._pause(wait, cancel, deadline, checkpoint=pause_between_attempts if checkpoint else None)
            interval = _MIN_REQUEST_INTERVALS.get(host, 0.0)
            if interval:
                wait = self._next_request.get(host, 0.0) - time.monotonic()
                if wait > 0:
                    report("重試等待")
                    self._pause(wait, cancel, deadline,
                                checkpoint=pause_between_attempts if checkpoint else None)
                self._check_work(cancel, deadline)
                self._next_request[host] = time.monotonic() + interval
            report("連線中")
            started = clock.now()
            try:
                response = self._bounded_once(request, etag=etag, last_modified=last_modified,
                                              deadline=deadline, cancel=cancel,
                                              timeout=timeout,
                                              waiting=lambda: report("等待回應"))
            except _HttpStatus as exc:
                finished = clock.now()
                retryable = exc.status in RETRYABLE_STATUS
                attempts.append(Attempt(
                    n, clock.ts(started), clock.ts(finished),
                    int((finished - started).total_seconds() * 1000), exc.status,
                    "rate_limited" if exc.status == 429 else "http_error",
                    error_kind=f"http_{exc.status}", error_detail=redact_text(exc.detail)[:500],
                ))
                wait = self._retry_after(exc.headers) or delay
                if "Retry-After" in exc.headers:
                    self._backoff[host] = time.monotonic() + wait
                if retryable and (wait > 30 or (deadline is not None and time.monotonic() + wait >= deadline)):
                    raise FetchError(f"來源要求等待 {wait:g} 秒，本次暫緩，保留既有價格。",
                                     kind=f"http_{exc.status}", retryable=False) from None
                if not retryable or n == limit:
                    raise FetchError(
                        f"{redact_url(request.url)} -> HTTP {exc.status}", kind=f"http_{exc.status}",
                        retryable=retryable,
                    ) from None
                report("重試等待")
                self._pause(min(wait + random.uniform(0, 0.3), 30.0), cancel, deadline,
                            checkpoint=pause_between_attempts if checkpoint else None)
                delay = min(delay * 2, 30.0)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                finished = clock.now()
                kind = "timeout" if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError) else "network_error"
                attempts.append(Attempt(
                    n, clock.ts(started), clock.ts(finished),
                    int((finished - started).total_seconds() * 1000), None, kind,
                    error_kind=kind, error_detail=redact_text(exc)[:500],
                ))
                if n == limit:
                    raise FetchError(redact_text(f"{redact_url(request.url)}: {exc}"), kind=kind, retryable=True) from None
                report("重試等待")
                self._pause(min(delay + random.uniform(0, 0.3), 30.0), cancel, deadline,
                            checkpoint=pause_between_attempts if checkpoint else None)
                delay = min(delay * 2, 30.0)
            else:
                finished = clock.now()
                latency = int((finished - started).total_seconds() * 1000)
                if response is None:  # 304
                    attempts.append(Attempt(n, clock.ts(started), clock.ts(finished),
                                            latency, 304, "not_modified"))
                    return None, attempts
                attempts.append(Attempt(n, clock.ts(started), clock.ts(response.finished_utc),
                                        latency, response.status, "ok"))
                return response, attempts
        raise FetchError(f"{redact_url(request.url)}: exhausted {limit} attempts", retryable=True)

    # ----------------------------------------------------------------- internal
    @staticmethod
    def _check_work(cancel, deadline) -> None:
        if cancel is not None and cancel():
            raise FetchCancelled("更新已取消")
        if deadline is not None and time.monotonic() >= deadline:
            raise FetchError("來源超過總等待時間，保留既有價格，下次更新重試。",
                             kind="source_timeout", retryable=True)

    @classmethod
    def _pause(cls, seconds, cancel, deadline, *, checkpoint=None) -> None:
        stop = time.monotonic() + seconds
        while stop > time.monotonic():
            if checkpoint is not None:
                elapsed = checkpoint()
                if deadline is not None:
                    deadline += elapsed
            cls._check_work(cancel, deadline)
            # Server cooldown is wall time: a long pause may already satisfy it.
            if (remaining := stop - time.monotonic()) > 0:
                time.sleep(min(0.25, remaining))
        cls._check_work(cancel, deadline)

    @staticmethod
    def _worker_command() -> list[str]:
        from .paths import is_frozen

        if is_frozen():
            executable = Path(sys.executable).with_name(
                "feedstock-cli.exe" if sys.platform == "win32" else "feedstock-cli")
            return [str(executable), "--_http-worker"]
        executable = Path(sys.executable)
        if sys.platform == "win32" and executable.name.lower() == "pythonw.exe":
            executable = executable.with_name("python.exe")
        return [str(executable), "-m", "feedstock", "--_http-worker"]

    def _bounded_once(self, request, *, etag, last_modified, deadline, cancel, waiting, timeout):
        """Bound DNS, connect, TLS and the complete body by one wall-clock deadline.

        urllib's timeout applies separately to sockets, not to the whole operation.
        A private HTTP-only process can be terminated without leaving live network
        threads, releasing an ingest lock early, or letting late bytes reach SQLite.
        Credentials travel through stdin, never process arguments or temporary files.
        """
        stop = time.monotonic() + timeout
        if deadline is not None:
            stop = min(stop, deadline)
        payload = json.dumps({
            "request": {"request_key": request.request_key, "url": request.url,
                        "method": request.method, "headers": dict(request.headers),
                        "body": base64.b64encode(request.body).decode() if request.body is not None else None,
                        "label": request.label, "cacheable": request.cacheable},
            "transport": {"timeout": timeout, "user_agent": self.user_agent,
                          "relaxed_tls_hosts": sorted(self.relaxed_tls_hosts)},
            "cookies": self._cookies, "etag": etag, "last_modified": last_modified,
        }).encode("utf-8")
        with subprocess.Popen(
            self._worker_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        ) as worker:
            next_update = time.monotonic() + _WAIT_UPDATE_SECONDS
            try:
                while True:
                    self._check_work(cancel, deadline)
                    remaining = stop - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(f"完整 HTTP 請求超過 {timeout:g} 秒")
                    try:
                        output, _diagnostic = worker.communicate(payload, timeout=min(0.25, remaining))
                    except subprocess.TimeoutExpired:
                        payload = None
                        if time.monotonic() >= next_update:
                            waiting()
                            next_update = time.monotonic() + _WAIT_UPDATE_SECONDS
                    else:
                        self._check_work(cancel, deadline)
                        if worker.returncode != 0:
                            # Do not print stdin, credentials, or arbitrary child output.
                            raise OSError(f"HTTP worker exited ({worker.returncode})")
                        result = json.loads(output)
                        self._cookies = result["cookies"]
                        if result["kind"] == "http":
                            raise _HttpStatus(result["status"], Headers(result["headers"]), result["detail"])
                        if result["kind"] == "blocked":
                            raise FetchError(redact_text(result["detail"]), kind=result["error_kind"])
                        if result["kind"] == "timeout":
                            raise TimeoutError(result["detail"])
                        if result["kind"] == "error":
                            raise OSError(result["detail"])
                        if result["kind"] == "not_modified":
                            return None
                        body = base64.b64decode(result["body"], validate=True)
                        return Response(request, result["status"], Headers(result["headers"]),
                                        body, sha256_of(body), datetime.fromisoformat(result["finished_utc"]))
            finally:
                if worker.poll() is None:
                    worker.kill()
                worker.communicate()

    def _once(self, request: Request, *, etag: str | None, last_modified: str | None) -> Response | None:
        body = self._raw(request, etag=etag, last_modified=last_modified)
        if body is None:
            return None
        payload, headers, status = body

        # 100ppi (and similar) JS interstitials: extract the token, replay it as a cookie.
        host = (urllib.request.urlparse(request.url).hostname or "").lower()
        is_ppi = host == "100ppi.com" or host.endswith(".100ppi.com")
        if (is_ppi and len(payload) < 4096 and b"HW_CHECK" in payload
                and b"document.cookie" in payload):
            tokens = set(_HW_CHECK_TOKEN.findall(payload))
            if len(tokens) == 1:
                # The public interstitial changed its visible text in November 2026.
                # Read its single static cookie; never evaluate provider JavaScript.
                self._cookies.setdefault(host, {})["HW_CHECK"] = tokens.pop().decode("ascii")
                retried = self._raw(request, etag=None, last_modified=None)
                if retried is not None:
                    payload, headers, status = retried

        return Response(
            request=request, status=status, headers=headers, body=payload,
            sha256=sha256_of(payload), finished_utc=clock.now(), from_cache=False,
        )

    def _raw(self, request: Request, *, etag: str | None,
             last_modified: str | None) -> tuple[bytes, dict[str, str], int] | None:
        headers = {
            "User-Agent": self.user_agent,
            "Accept-Encoding": "gzip, deflate",
            **dict(request.headers),
        }
        host = urllib.request.urlparse(request.url).hostname or ""
        if jar := self._cookies.get(host):
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        req = urllib.request.Request(request.url, data=request.body, headers=headers,
                                     method=request.method)
        try:
            opener = web_opener(context_for_host=self._ssl_context)
            with opener.open(req, timeout=self.timeout) as resp:
                got = Headers(resp.headers.items())
                raw = self._read_limited(resp, got)
                final_host = urllib.request.urlparse(resp.geturl()).hostname or ""
                self._absorb_cookies(final_host, resp.headers.get_all("Set-Cookie") or [])
                return self._decode(raw, got), got, resp.status
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                exc.close()
                return None
            # An arbitrary provider error body may contain credentials or personal data.
            # Preserve the status/Retry-After without retaining or waiting for its body.
            exc.close()
            raise _HttpStatus(exc.code, Headers(exc.headers.items()), f"HTTP {exc.code}") from None

    @staticmethod
    def _read_limited(response, headers):
        length = headers.get("Content-Length")
        if length is not None:
            try:
                length = int(length)
                if length < 0:
                    raise ValueError
            except ValueError:
                raise FetchError("來源回應的大小標頭無效。", kind="invalid_payload") from None
            if length > MAX_WIRE_BYTES:
                raise FetchError("來源回應超過下載大小上限。", kind="payload_too_large")
        chunks, count = [], 0
        while chunk := response.read(min(65536, MAX_WIRE_BYTES - count + 1)):
            count += len(chunk)
            if count > MAX_WIRE_BYTES:
                raise FetchError("來源回應超過下載大小上限。", kind="payload_too_large")
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    def _decode(raw: bytes, headers: Mapping[str, str]) -> bytes:
        """Decompress by declared encoding, falling back to the magic bytes.

        Some origins compress without declaring it; trusting the header alone leaves a
        gzip stream to surface as a decode error deep inside an adapter.
        """
        encoding = (headers.get("Content-Encoding") or "").lower()
        try:
            if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
                return _inflate(raw, 16 + zlib.MAX_WBITS)
            if "deflate" in encoding:
                try:
                    return _inflate(raw, -zlib.MAX_WBITS)
                except zlib.error:
                    return _inflate(raw, zlib.MAX_WBITS)
            if len(raw) > MAX_DECODED_BYTES:
                raise FetchError("來源資料超過解壓縮大小上限。", kind="payload_too_large")
            return raw
        except zlib.error:
            raise FetchError("來源壓縮資料無效。", kind="invalid_payload") from None

    def _absorb_cookies(self, host: str, set_cookies: list[str]) -> None:
        jar = self._cookies.setdefault(host, {})
        for line in set_cookies:
            name, _, rest = line.partition("=")
            value = rest.split(";", 1)[0]
            if name.strip():
                jar[name.strip()] = value.strip()

    @staticmethod
    def _retry_after(headers: Mapping[str, str]) -> float | None:
        """Honour both forms of Retry-After: delta-seconds and HTTP-date."""
        value = headers.get("Retry-After")
        if not value:
            return None
        value = value.strip()
        if value.isdigit():
            return float(value)
        try:
            when = parsedate_to_datetime(value)
            return max(0.0, (when - clock.now()).total_seconds())
        except (TypeError, ValueError):
            return None


def _inflate(raw: bytes, wbits: int) -> bytes:
    parts, count, pending = [], 0, raw
    while pending:
        decoder = zlib.decompressobj(wbits)
        chunk = decoder.decompress(pending, MAX_DECODED_BYTES - count + 1)
        count += len(chunk)
        if count > MAX_DECODED_BYTES or decoder.unconsumed_tail:
            raise FetchError("來源資料超過解壓縮大小上限。", kind="payload_too_large")
        if not decoder.eof:
            raise FetchError("來源壓縮資料不完整。", kind="invalid_payload")
        parts.append(chunk)
        pending = decoder.unused_data
    return b"".join(parts)


class _HttpStatus(Exception):
    def __init__(self, status: int, headers: Mapping[str, str], detail: str) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.headers = headers
        self.detail = detail


def worker_main() -> int:
    """Private binary-stdin/stdout entry point. No database, raw archive or UI I/O."""
    payload = json.loads(sys.stdin.buffer.read())
    data = payload["request"]
    if data["body"] is not None:
        data["body"] = base64.b64decode(data["body"], validate=True)
    transport = Transport(**payload["transport"], max_attempts=1)
    transport._cookies = payload["cookies"]
    try:
        response = transport._once(Request(**data), etag=payload["etag"], last_modified=payload["last_modified"])
        if response is None:
            result = {"kind": "not_modified"}
        else:
            result = {"kind": "ok", "status": response.status, "headers": dict(response.headers),
                      "body": base64.b64encode(response.body).decode(),
                      "finished_utc": response.finished_utc.isoformat()}
    except _HttpStatus as exc:
        result = {"kind": "http", "status": exc.status, "headers": dict(exc.headers), "detail": exc.detail}
    except FetchError as exc:
        result = {"kind": "blocked", "error_kind": exc.kind, "detail": redact_text(exc)}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        timeout = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
        result = {"kind": "timeout" if timeout else "error", "detail": redact_text(exc)[:500]}
    result["cookies"] = transport._cookies
    sys.stdout.buffer.write(json.dumps(result).encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0
