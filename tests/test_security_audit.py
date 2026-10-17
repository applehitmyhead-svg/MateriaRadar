"""Security regressions use only synthetic data and loopback HTTP targets."""
from __future__ import annotations

import contextlib
import gzip
import io
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from feedstock.app.controller import AppController
from feedstock.engine import _redact
from feedstock.errors import FetchError, ParseError
from feedstock.model import Request
from feedstock.sources.worldbank_pinksheet import WorldbankPinksheet
from feedstock.transport import Transport


def test_crawler_rejects_loopback_before_target_receives_a_request():
    hits = []

    class Target(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"isolated-test-target")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Target)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/probe"
        with pytest.raises(FetchError):
            Transport(timeout=5, max_attempts=1).fetch(Request("probe", url))
        assert not hits
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_crawler_does_not_open_local_files(tmp_path):
    harmless = tmp_path / "owned-test-marker.txt"
    harmless.write_text("only-an-audit-test", encoding="utf-8")
    with pytest.raises(FetchError):
        Transport(timeout=5, max_attempts=1)._once(
            Request("file-probe", harmless.as_uri()), etag=None, last_modified=None)


def test_decompression_has_a_limit(monkeypatch):
    import feedstock.transport as module

    monkeypatch.setattr(module, "MAX_DECODED_BYTES", 1024, raising=False)
    with pytest.raises(FetchError):
        Transport._decode(gzip.compress(b"x" * 2048), {"Content-Encoding": "gzip"})


def test_downloaded_workbook_does_not_expand_xml_entities():
    xml = (b'<!DOCTYPE sst [<!ENTITY marker "unexpected-expansion">]>'
           b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           b'<si><t>&marker;</t></si></sst>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", xml)
    with zipfile.ZipFile(io.BytesIO(data.getvalue())) as archive, pytest.raises(ParseError):
        WorldbankPinksheet._shared_strings(archive)


def test_url_lineage_removes_userinfo_fragment_and_encoded_secret_names():
    raw = "https://audit-user:audit-pass@example.org/price?api%5Fkey=synthetic-secret&date=2026-10#hidden-token"
    safe = _redact(raw)
    assert "audit-pass" not in safe and "audit-user" not in safe
    assert "synthetic-secret" not in safe and "hidden-token" not in safe
    assert "date=2026-10" in safe


def test_job_log_and_error_event_redact_sensitive_fields(tmp_path):
    log = tmp_path / "audit.log"
    # Public test-number formats, never a real person's credentials or payment data.
    samples = ("A123456789", "4111111111111111", "synthetic-example-secret")
    text = "id=" + samples[0] + " card=" + samples[1] + " api_key=" + samples[2]
    controller = AppController(log_path=lambda: log)

    def fail(_cancel, emit):
        emit(text)
        raise ValueError(text)

    assert controller.submit("audit", fail) and controller.wait(5)
    events = controller.poll()
    output = log.read_text(encoding="utf-8") + repr([event.value for event in events])
    assert all(sample not in output for sample in samples)


@pytest.fixture
def hostile_web(monkeypatch):
    """Real HTTP on loopback; approved public sockets are mapped ONLY by the test."""
    import socket

    from feedstock import network

    hits = []
    options = {"body": b"safe", "status": 200, "headers": {}}

    class Target(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            hits.append((self.path, dict(self.headers)))
            status = options["status"] if self.path.startswith("/redirect") else 200
            self.send_response(status)
            for name, value in options["headers"].items():
                self.send_header(name, str(value))
            self.end_headers()
            with contextlib.suppress(BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.wfile.write(options["body"])

    server = ThreadingHTTPServer(("127.0.0.1", 0), Target)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_connect = socket.socket.connect
    resolutions, connections = [], []

    def resolve(host, port, **_kwargs):
        resolutions.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "",
                 ("93.184.216.34", port))]

    def connect(sock, address):
        connections.append(address)
        assert address[0] == "93.184.216.34"
        return original_connect(sock, ("127.0.0.1", server.server_port))

    monkeypatch.setattr(network.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(network.socket.socket, "connect", connect)
    try:
        yield options, hits, resolutions, connections
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("location", [
    "http://127.0.0.1/private", "http://10.0.0.1/private",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/private",
    "http://[::ffff:127.0.0.1]/private", "http://100.64.0.1/private",
    "http://[fd00::1]/private", "http://origin.audit.test:22/private",
])
def test_real_http_redirect_cannot_reach_a_private_target(hostile_web, location):
    options, hits, _dns, connections = hostile_web
    options.update(status=302, headers={"Location": location})
    with pytest.raises(FetchError):
        Transport(timeout=3)._once(Request("redirect", "http://origin.audit.test/redirect"),
                                   etag=None, last_modified=None)
    assert len(hits) == len(connections) == 1


def test_http_redirect_removes_cross_origin_credentials(hostile_web):
    options, hits, _dns, connections = hostile_web
    options.update(status=302, headers={"Location": "http://second.audit.test/echo"})
    response = Transport(timeout=3)._once(
        Request("redirect", "http://origin.audit.test/redirect",
                headers={"Authorization": "Bearer synthetic-test", "Cookie": "private=synthetic"}),
        etag=None, last_modified=None)
    assert response.body == b"safe" and len(connections) == 2
    assert hits[0][1]["Authorization"] == "Bearer synthetic-test"
    assert "Authorization" not in hits[1][1] and "Cookie" not in hits[1][1]


def test_dns_answers_are_checked_once_and_the_numeric_address_is_pinned(hostile_web):
    from feedstock import network

    _options, hits, resolutions, connections = hostile_web
    response = Transport(timeout=3)._once(Request("safe", "http://origin.audit.test/price"),
                                         etag=None, last_modified=None)
    assert response.body == b"safe" and len(hits) == 1
    assert resolutions == ["origin.audit.test"]
    assert connections == [("93.184.216.34", 80)]
    assert network.public_address("93.184.216.34")


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fd00::1",
    "::ffff:127.0.0.1", "64:ff9b::a00:1", "2002:7f00:1::", "2001::1",
])
def test_private_or_tunnel_dns_answer_is_rejected_before_socket_creation(monkeypatch, address):
    import socket

    from feedstock import network

    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: [
        (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 80)),
        (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, 80)),
    ])
    monkeypatch.setattr(socket, "socket", lambda *_a, **_k: pytest.fail("socket must not be created"))
    with pytest.raises(FetchError, match="連線已阻擋"):
        network.public_socket("mixed.audit.test", 80, 1)


@pytest.mark.parametrize("url", [
    "file:///owned-test-marker", "ftp://example.org/file", "data:text/plain,marker",
    "http://user:pass@example.org/", "http://example.org:8080/", "https://example.org:80/",
    "http://[fe80::1%25eth0]/", "https://example.org/\nother", "https://example.org/#secret",
])
def test_non_web_credentials_ports_scoped_ipv6_and_control_characters_are_denied(url):
    from feedstock.network import validate_url

    with pytest.raises(FetchError):
        validate_url(url)


def test_tls_keeps_original_hostname_for_sni_and_verification(monkeypatch):
    from feedstock import network

    calls = []
    class FakeContext:
        def wrap_socket(self, sock, *, server_hostname):
            calls.append(server_hostname)
            return sock
    sock = object()
    monkeypatch.setattr(network, "public_socket", lambda *_a: sock)
    connection = network.PublicHTTPSConnection("original.example.org", context=FakeContext())
    connection.connect()
    assert connection.sock is sock and calls == ["original.example.org"]


@pytest.mark.parametrize("encoding", ["gzip", "gzip-magic", "deflate", "zlib", "multi-gzip"])
def test_valid_compression_still_decodes_exact_bytes(encoding):
    import zlib

    payload = b"ordinary public commodity prices" * 3
    header = {"Content-Encoding": "gzip" if encoding in {"gzip", "multi-gzip"} else "deflate"}
    if encoding == "multi-gzip":
        data = gzip.compress(payload[:20]) + gzip.compress(payload[20:])
    elif encoding.startswith("gzip"):
        data = gzip.compress(payload)
        if encoding == "gzip-magic":
            header = {}
    elif encoding == "deflate":
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        data = compressor.compress(payload) + compressor.flush()
    else:
        data = zlib.compress(payload)
    assert Transport._decode(data, header) == payload


@pytest.mark.parametrize("declared", [False, True])
def test_real_http_body_is_bounded_with_or_without_content_length(hostile_web, monkeypatch, declared):
    import feedstock.transport as module

    options, _hits, _dns, _connections = hostile_web
    options["body"] = b"x" * 256
    if declared:
        options["headers"] = {"Content-Length": "256"}
    monkeypatch.setattr(module, "MAX_WIRE_BYTES", 128)
    with pytest.raises(FetchError) as caught:
        Transport(timeout=3)._once(Request("big", "http://origin.audit.test/big"),
                                   etag=None, last_modified=None)
    assert caught.value.kind == "payload_too_large"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-32"])
def test_workbook_dtd_cannot_bypass_checks_with_another_encoding(encoding):
    from feedstock.safe_xml import read_xml

    xml = ('<?xml version="1.0" encoding="' + encoding + '"?>'
           '<!DOCTYPE sst [<!ENTITY x "entity-test">]><sst>&x;</sst>').encode(encoding)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", xml)
    with zipfile.ZipFile(io.BytesIO(data.getvalue())) as archive, pytest.raises(ParseError):
        read_xml(archive, "xl/sharedStrings.xml")


def test_workbook_member_size_and_depth_are_bounded(monkeypatch):
    from feedstock import safe_xml

    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("xl/sheet.xml", "<a>" * 70 + "</a>" * 70)
    with zipfile.ZipFile(io.BytesIO(data.getvalue())) as archive, pytest.raises(ParseError):
        safe_xml.read_xml(archive, "xl/sheet.xml")
    monkeypatch.setattr(safe_xml, "MAX_XML_BYTES", 20)
    with zipfile.ZipFile(io.BytesIO(data.getvalue())) as archive, pytest.raises(ParseError):
        safe_xml.read_xml(archive, "xl/sheet.xml")


def test_arbitrary_error_page_is_not_returned_to_diagnostics(hostile_web):
    from feedstock.transport import _HttpStatus

    options, _hits, _dns, _connections = hostile_web
    options.update(status=500, body=b"id=A123456789 api_key=synthetic-secret")
    with pytest.raises(_HttpStatus) as caught:
        Transport(timeout=3)._once(Request("bad", "http://origin.audit.test/redirect"),
                                   etag=None, last_modified=None)
    assert caught.value.status == 500 and caught.value.detail == "HTTP 500"


def test_engine_error_database_and_ui_outcome_redact_exact_configured_secrets(conn):
    from feedstock.config import Config
    from feedstock.engine import Engine
    from test_engine import _spec

    secret = "syntheticValueWithoutAField"
    class Failing:
        def fetch(self, *_args, **_kwargs):
            raise FetchError("id=A123456789 " + secret)
    spec = _spec()
    result = Engine(conn, Config([spec], {}), transport=Failing(),
                    secrets={"test_secret": secret}).ingest([spec])
    record = conn.execute("SELECT error_msg FROM run_series").fetchone()[0]
    assert secret not in record and "A123456789" not in record
    assert result.failed[0].error == record


def test_headless_log_scrubs_fragmented_prints_argv_and_traceback(tmp_path):
    import sys

    from feedstock.app import _logged_cli
    from feedstock.redaction import RedactingWriter

    output = io.StringIO()
    def cli(_args):
        print("api_key=", end="", flush=True)
        print("synthetic-fragmented-key")
        print("4111111111111111", file=sys.stderr)
        raise RuntimeError("A123456789")
    writer = RedactingWriter(output)
    from contextlib import redirect_stderr, redirect_stdout
    with redirect_stdout(writer), redirect_stderr(writer):
        assert _logged_cli(cli, ["api_key=synthetic-argv-key"], writer) == 1
    text = output.getvalue()
    for secret in ["synthetic-fragmented-key", "synthetic-argv-key", "4111111111111111", "A123456789"]:
        assert secret not in text
    assert "RuntimeError" in text and "exit 1" in text


def test_provider_strings_are_exported_as_text_instead_of_excel_formulas():
    from openpyxl import Workbook

    from feedstock.market_export import _put

    ws = Workbook().active
    cell = _put(ws, 1, 1, '=HYPERLINK("https://invalid.example/","test")')
    assert cell.data_type == "s"


@pytest.mark.parametrize("compression", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_xlsx_rejects_non_excel_compression_before_decompression(compression):
    from feedstock.safe_xml import open_xlsx, read_xml

    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=compression) as archive:
        archive.writestr("xl/test.xml", "<sst/>")
    with open_xlsx(payload.getvalue()) as archive, pytest.raises(ParseError):
        read_xml(archive, "xl/test.xml")


def test_central_directory_size_is_checked_before_zipinfo_allocation(monkeypatch):
    import struct

    from feedstock.safe_xml import open_xlsx

    # Only an EOCD test header; no decompression or huge allocation is performed.
    end = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, 1, 1, 1024 * 1024, 0, 0)
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_a: pytest.fail("must reject before ZipFile"))
    with pytest.raises(ParseError):
        open_xlsx(end)


def test_environment_proxy_cannot_redirect_public_web_to_an_internal_proxy(hostile_web, monkeypatch):
    import urllib.request

    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setattr(urllib.request, "getproxies", lambda: pytest.fail("implicit proxy discovery"))
    response = Transport(timeout=3)._once(Request("safe", "http://origin.audit.test/price"),
                                         etag=None, last_modified=None)
    assert response.body == b"safe"


def test_public_hostname_redirect_with_a_private_dns_answer_is_blocked(hostile_web, monkeypatch):
    import socket

    from feedstock import network

    options, hits, _dns, connections = hostile_web
    options.update(status=302, headers={"Location": "http://private.audit.test/metadata"})
    def resolve(host, port, **_kwargs):
        ip = "10.0.0.1" if host == "private.audit.test" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))]
    monkeypatch.setattr(network.socket, "getaddrinfo", resolve)
    with pytest.raises(FetchError):
        Transport(timeout=3)._once(Request("redirect", "http://origin.audit.test/redirect"),
                                   etag=None, last_modified=None)
    assert len(hits) == len(connections) == 1


@pytest.mark.parametrize("host", ["2130706433", "0x7f000001", "127.1"])
def test_alternate_numeric_loopback_forms_are_blocked_without_a_connection(monkeypatch, host):
    import socket

    from feedstock import network

    monkeypatch.setattr(socket, "socket", lambda *_a, **_k: pytest.fail("must not connect"))
    with pytest.raises((FetchError, OSError)):
        network.public_socket(host, 80, 1)


def test_custom_api_key_header_is_not_forwarded_to_another_origin(hostile_web):
    options, hits, _dns, _connections = hostile_web
    options.update(status=302, headers={"Location": "http://second.audit.test/echo"})
    Transport(timeout=3)._once(
        Request("redirect", "http://origin.audit.test/redirect",
                headers={"Ocp-Apim-Subscription-Key": "synthetic-key",
                         "X-Custom-Secret": "synthetic-secret"}),
        etag=None, last_modified=None)
    assert "Ocp-Apim-Subscription-Key" not in hits[1][1]
    assert "X-Custom-Secret" not in hits[1][1]


def test_log_masking_preserves_normal_prices_dates_and_known_secret_encodings():
    from urllib.parse import quote

    from feedstock.redaction import redact_text

    normal = "2026-10-17; price=9400 CNY/MT; request 1/694; elapsed 30s; CAS 78-93-3"
    assert redact_text(normal) == normal
    secret = "synthetic+value/with=encoding"
    assert secret not in redact_text(secret, secrets=[secret])
    assert quote(secret, safe="") not in redact_text(quote(secret, safe=""), secrets=[secret])


def test_log_writer_drops_an_entire_oversized_fragmented_line():
    from feedstock.redaction import RedactingWriter

    output = io.StringIO()
    writer = RedactingWriter(output)
    writer.write("x" * 65537)
    writer.write("unlabelled-sensitive-tail")
    writer.write("\nordinary progress\n")
    writer.finish()
    assert "unlabelled-sensitive-tail" not in output.getvalue()
    assert "ordinary progress" in output.getvalue()


def test_response_memo_is_bounded_without_changing_price_observations(conn, monkeypatch):
    import feedstock.engine as module
    from feedstock.config import Config
    from test_engine import YAHOO_BODY, FakeTransport, _spec

    monkeypatch.setattr(module, "_MAX_MEMO_BYTES", len(YAHOO_BODY) - 1)
    spec = _spec()
    engine = module.Engine(conn, Config([spec], {}), transport=FakeTransport())
    result = engine.ingest([spec])
    assert result.status == "ok" and result.series[0].stats.new == 1
    assert not engine._memo and engine._memo_bytes == 0


def test_oversized_series_never_commits_partial_prices(conn, monkeypatch):
    import feedstock.engine as module
    from feedstock.config import Config
    from test_engine import FakeTransport, _spec

    monkeypatch.setattr(module, "_MAX_SERIES_BYTES", 1)
    spec = _spec()
    result = module.Engine(conn, Config([spec], {}), transport=FakeTransport()).ingest([spec])
    assert result.failed and "安全上限" in result.failed[0].error
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM fetch").fetchone()[0] == 0


def test_zip64_locator_cannot_override_a_small_ordinary_directory(monkeypatch):
    import struct

    from feedstock.safe_xml import open_xlsx

    # ZipFile honours this locator even when the ordinary EOCD has no ZIP64 sentinels.
    locator = struct.pack("<4sLQL", b"PK\x06\x07", 0, 0, 1)
    end = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, 1, 1, 0, 0, 0)
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_a: pytest.fail("ZIP64 must not be opened"))
    with pytest.raises(ParseError):
        open_xlsx(locator + end)


def test_redirect_never_reads_an_unbounded_intermediate_body():
    import urllib.request
    from types import SimpleNamespace

    from feedstock.network import WebRedirects

    class Body:
        closed = False
        def read(self, *_args):
            pytest.fail("do not read redirect bodies")
        def close(self):
            self.closed = True
    fp = Body()
    expected = object()
    handler = WebRedirects()
    handler.parent = SimpleNamespace(open=lambda *_a, **_k: expected)
    request = urllib.request.Request("https://origin.example.org/old")
    request.timeout = 1
    response = handler.http_error_302(request, fp, 302, "Found",
                                     {"location": "https://next.example.org/new"})
    assert response is expected and fp.closed


@pytest.mark.parametrize("diagnostic,secret", [
    ("Authorization: Bearer eyJsynthetic.header.signature", "eyJsynthetic.header.signature"),
    ("Authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
    ('{"Authorization": "Bearer synthetic_header_value"}', "synthetic_header_value"),
])
def test_authorization_scheme_and_value_are_masked_as_one_field(diagnostic, secret):
    from feedstock.redaction import redact_text

    assert secret not in redact_text(diagnostic)


def test_real_hostile_html_through_engine_never_executes_or_creates_prices(
        hostile_web, conn, tmp_path, monkeypatch):
    from dataclasses import replace

    from feedstock import registry
    from feedstock.config import Config
    from feedstock.engine import Engine
    from feedstock.sources.ppi_board import PpiBoard
    from test_engine import _spec

    marker = tmp_path / "must-not-be-created.txt"
    expression = f"__import__('pathlib').Path({str(marker)!r}).write_text('audit marker')"
    options, hits, _dns, connections = hostile_web
    options["body"] = (
        "<html><script>eval(" + repr(expression) + ");fetch('/secondary');</script>"
        '<img src="http://127.0.0.1/secondary"><p>malformed quotation</p></html>').encode()

    class OwnedAdapter(PpiBoard):
        def plan(self, _window, _cfg):
            return [Request("ppi:day:audit", "http://origin.audit.test/hostile")]

    class OwnedTransport(Transport):
        # The mapping of approved public sockets to loopback belongs to this test
        # process. Worker deadline/cancellation has its own real-process tests.
        def _bounded_once(self, request, *, etag, last_modified, **_work):
            return self._once(request, etag=etag, last_modified=last_modified)

    monkeypatch.setitem(registry.SOURCES, "audit_ppi", OwnedAdapter)
    spec = replace(_spec(), source="audit_ppi", adapter_config={"board": 15, "commodity": "audit"})
    result = Engine(conn, Config([spec], {}), transport=OwnedTransport(timeout=3),
                    request_delay_ms=0).ingest([spec])
    assert result.failed and "ParseError" in result.failed[0].error
    assert len(hits) == len(connections) == 1
    assert not marker.exists()
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM fetch").fetchone()[0] == 0


def test_known_credential_mask_covers_lowercase_percent_encoding_in_url_paths():
    secret = "synthetic/a+b"
    url = "https://example.org/api/synthetic%2fa%2bb/price?date=2026-10"
    masked = _redact(url, secrets=[secret])
    assert "synthetic" not in masked and "%2f" not in masked.lower()
    assert "date=2026-10" in masked
