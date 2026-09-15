"""Error taxonomy.

The split that matters: FetchError is about getting bytes, ParseError is about reading
them. The engine isolates failures per series using these — one bad feed never aborts a
run, and a parse failure is recorded against the archived payload rather than losing it.
"""

from __future__ import annotations


class FeedstockError(Exception):
    """Base for everything this package raises deliberately."""


class ConfigError(FeedstockError):
    """feedstock.toml is malformed, or a series references an unknown source type."""


class FetchError(FeedstockError):
    """Could not obtain bytes. Retryable or terminal is decided by the transport."""

    def __init__(self, message: str, *, kind: str = "network_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


class ParseError(FeedstockError):
    """Bytes were obtained but did not have the expected structure.

    Adapters raise this rather than skipping rows: silent skipping is how a price feed
    rots unnoticed for months.
    """


class FetchCancelled(FeedstockError):
    """The user cancelled network work; this is not a provider failure."""


class ValidationError(FeedstockError):
    """A parsed batch violated a hard (Tier-1) rule and must not be written."""
