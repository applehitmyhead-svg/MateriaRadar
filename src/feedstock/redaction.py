"""Conservative diagnostic redaction; raw provider archives remain unchanged."""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urlsplit

_SECRET_FIELDS = frozenset({
    "apikey", "token", "key", "code", "auth", "secret", "accesstoken",
    "refreshtoken", "servicekey", "appkey", "password", "passwd", "authorization",
    "clientsecret", "subscriptionkey", "signature", "sig",
})
_URL = re.compile(r"\b(?:https?|ftp)://[^\s<>\"']+", re.I)
_FIELD = re.compile(
    r"""(?ix)(?P<prefix>["']?\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|
    client[_-]?secret|service[_-]?key|app[_-]?key|password|passwd|secret|token|
    authorization|subscription[_-]?key)["']?\s*[:=]\s*)
    (?P<value>"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;&\]\)<>]+)""")
_BEARER = re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/\-=]+", re.I)
_TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"
                    r"|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{24,})\b")
_ID = re.compile(r"(?<![A-Za-z0-9])[A-Z][1289]\d{8}(?!\d)")
_CARD = re.compile(r"(?<![\d.])(?:\d[ -]?){12,18}\d(?!\d)")
_LETTER_VALUES = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    10, 11, 12, 13, 14, 15, 16, 17, 34, 18, 19, 20, 21,
    22, 35, 23, 24, 25, 26, 27, 28, 29, 32, 30, 31, 33,
), strict=True))


def _identity(match):
    value = match.group()
    prefix = _LETTER_VALUES[value[0]]
    checksum = prefix // 10 + prefix % 10 * 9 + sum(
        int(digit) * weight for digit, weight in zip(value[1:], (8, 7, 6, 5, 4, 3, 2, 1, 1), strict=True))
    return "[ID REDACTED]" if checksum % 10 == 0 else value


def _card(match):
    value = match.group()
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19 or digits[0] not in {3, 4, 5, 6}:
        return value
    total = sum((n * 2 - 9 if n * 2 > 9 else n * 2) if i % 2 == len(digits) % 2 else n
                for i, n in enumerate(digits))
    return "[CARD REDACTED]" if total % 10 == 0 else value


def _patterns(text):
    text = _BEARER.sub("***", text)
    text = _FIELD.sub(lambda m: m["prefix"] + "***", text)
    text = _TOKEN.sub("[TOKEN REDACTED]", text)
    return _CARD.sub(_card, _ID.sub(_identity, text))


def redact_url(url: str) -> str:
    """Keep useful dates and selectors, never credentials, userinfo or fragments."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        port = parts.port
        if ":" in host:
            host = f"[{host}]"
        if port is not None:
            host += f":{port}"
        values = []
        for key, value in parse_qsl(parts.query, keep_blank_values=True):
            normalized = re.sub(r"[^a-z0-9]", "", key.lower())
            values.append((key, "***" if normalized in _SECRET_FIELDS else _patterns(value)))
        return parts._replace(netloc=host, fragment="",
                              query=urlencode(values, safe="*")).geturl()
    except (TypeError, ValueError):
        return "[INVALID URL REDACTED]"


def redact_text(value, *, secrets=()) -> str:
    text = str(value)
    for secret in sorted({str(s) for s in secrets if s is not None and len(str(s)) >= 4},
                         key=len, reverse=True):
        for spelling in {secret, quote(secret, safe=""), quote_plus(secret, safe="")}:
            if "%" in spelling:
                pieces = re.split(r"(%[0-9A-Fa-f]{2})", spelling)
                pattern = "".join("(?i:" + re.escape(piece) + ")"
                                  if re.fullmatch(r"%[0-9A-Fa-f]{2}", piece)
                                  else re.escape(piece) for piece in pieces)
                text = re.sub(pattern, "***", text)
            else:
                text = text.replace(spelling, "***")
    text = _URL.sub(lambda m: redact_url(m.group()), text)
    text = _patterns(text)
    # Remove terminal escape/control sequences without destroying traceback newlines.
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


class RedactingWriter:
    """Buffer print() fragments so field names and values are scrubbed together."""
    def __init__(self, stream):
        self.stream = stream
        self.pending = ""
        self.discarding = False

    @property
    def encoding(self):
        return self.stream.encoding

    def write(self, text):
        if self.discarding:
            if "\n" not in text:
                return len(text)
            _discarded, remainder = text.split("\n", 1)
            self.discarding = False
        else:
            remainder = text
        self.pending += remainder
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            if len(line) > 65536:
                self.stream.write("[OVERSIZED LOG LINE REDACTED]\n")
            else:
                self.stream.write(redact_text(line) + "\n")
        if len(self.pending) > 65536:
            # Do not leak a split token at a safety boundary of an abnormally long line.
            self.stream.write("[OVERSIZED LOG LINE REDACTED]\n")
            self.pending = ""
            self.discarding = True
        return len(text)

    def flush(self):
        # Retain an incomplete line; print(..., flush=True) must not expose half a key.
        self.stream.flush()

    def finish(self):
        if self.pending:
            self.stream.write(redact_text(self.pending))
            self.pending = ""
        self.stream.flush()
