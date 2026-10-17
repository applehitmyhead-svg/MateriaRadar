"""Public-web egress policy shared by crawling and software downloads.

Every socket resolves once, checks every answer and connects to that exact numeric
address. TLS still verifies the original hostname. Environment/system proxies are
disabled because they would move destination enforcement outside this boundary.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import socket
import ssl
import urllib.parse
import urllib.request

from .errors import FetchError

_TRANSITION_NETWORKS = tuple(map(ipaddress.ip_network, (
    "64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16",
)))


def _blocked() -> FetchError:
    return FetchError("連線已阻擋：僅允許公開網路 HTTP／HTTPS 的 80／443 連接埠。",
                      kind="egress_blocked")


def public_address(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return public_address(str(ip.ipv4_mapped))
        if any(ip in net for net in _TRANSITION_NETWORKS):
            return False
    return (ip.is_global and not ip.is_multicast and not ip.is_reserved
            and not ip.is_unspecified and not ip.is_loopback)


def validate_url(url: str):
    if not isinstance(url, str) or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise _blocked()
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
        host = parts.hostname
        if (parts.scheme not in {"http", "https"} or not host
                or parts.username is not None or parts.password is not None
                or parts.fragment or "%" in host or "\\" in parts.netloc
                or port not in {None, 80 if parts.scheme == "http" else 443}):
            raise _blocked()
        # Reject numeric destinations immediately; DNS names are checked at connect.
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            if not public_address(host):
                raise _blocked()
        return parts
    except ValueError:
        raise _blocked() from None


def public_socket(host, port, timeout, source_address=None):
    """No second DNS lookup can replace an approved answer with a private address."""
    if port not in {80, 443}:
        raise _blocked()
    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM,
                                     proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise OSError("公開來源的 DNS 查詢失敗。") from None
    if not answers or any(family not in {socket.AF_INET, socket.AF_INET6}
                          or not public_address(address[0])
                          for family, _kind, _proto, _name, address in answers):
        raise _blocked()
    last_error = None
    for family, kind, proto, _name, address in answers:
        sock = socket.socket(family, kind, proto)
        try:
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(address)
            return sock
        except OSError as exc:
            last_error = exc
            sock.close()
    raise OSError("公開來源的連線失敗。") from last_error


class PublicHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        if self._tunnel_host:
            raise _blocked()
        self.sock = public_socket(self.host, self.port, self.timeout, self.source_address)


class PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        if self._tunnel_host:
            raise _blocked()
        sock = public_socket(self.host, self.port, self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


class WebPolicy(urllib.request.BaseHandler):
    handler_order = 100

    def http_request(self, request):
        validate_url(request.full_url)
        return request

    https_request = http_request

    def default_open(self, request):
        validate_url(request.full_url)
        return None


class PublicHTTP(urllib.request.HTTPHandler):
    def http_open(self, request):
        return self.do_open(PublicHTTPConnection, request)


class PublicHTTPS(urllib.request.HTTPSHandler):
    def __init__(self, context_for_host):
        super().__init__()
        self.context_for_host = context_for_host

    def https_open(self, request):
        host = urllib.parse.urlsplit(request.full_url).hostname
        return self.do_open(PublicHTTPSConnection, request,
                            context=self.context_for_host(host))


class WebRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def http_error_302(self, request, fp, code, msg, headers):
        # urllib otherwise drains an unbounded intermediate redirect body. HTTP
        # connections here are non-reusable; close it and pass empty diagnostics.
        fp.close()
        return super().http_error_302(request, io.BytesIO(b""), code, msg, headers)

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        old, new = validate_url(request.full_url), validate_url(newurl)
        if old.scheme == "https" and new.scheme != "https":
            raise _blocked()
        redirected = super().redirect_request(request, fp, code, msg, headers, newurl)
        if redirected is not None and (old.scheme, old.hostname, old.port) != (
                new.scheme, new.hostname, new.port):
            for name in list(redirected.headers) + list(redirected.unredirected_hdrs):
                if name.lower() not in {
                        "accept", "accept-language", "accept-encoding", "user-agent",
                        "cache-control", "pragma", "range"}:
                    redirected.remove_header(name)
        return redirected


def web_opener(*, context_for_host=None, redirects=None):
    if context_for_host is None:
        context = ssl.create_default_context()
        from .paths import is_frozen

        if is_frozen():
            import certifi

            context.load_verify_locations(cafile=certifi.where())
        def context_for_host(_host):
            return context
    # An explicit empty ProxyHandler also prevents Windows/macOS proxy autodetection.
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), WebPolicy(), PublicHTTP(),
        PublicHTTPS(context_for_host), redirects or WebRedirects())
