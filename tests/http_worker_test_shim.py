"""Only tests launch this worker: no runtime setting can disable the web policy."""
from __future__ import annotations

import socket
from urllib.parse import urlsplit

from feedstock import network
from feedstock.transport import worker_main

_original_validate = network.validate_url
_original_socket = network.public_socket


def _test_url(url):
    parts = urlsplit(url)
    if parts.scheme == "http" and parts.hostname == "127.0.0.1" and parts.port:
        return parts
    return _original_validate(url)


def _test_socket(host, port, timeout, source_address=None):
    if host == "127.0.0.1":
        return socket.create_connection((host, port), timeout, source_address)
    return _original_socket(host, port, timeout, source_address)


network.validate_url = _test_url
network.public_socket = _test_socket

if __name__ == "__main__":
    raise SystemExit(worker_main())
