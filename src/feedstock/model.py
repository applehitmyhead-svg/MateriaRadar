"""The entire vocabulary shared between the engine and the adapters.

Everything here is frozen. An adapter cannot mutate what the engine handed it, and the
engine cannot be surprised by an adapter stashing state on a returned object.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class Request:
    """One HTTP request an adapter wants made on its behalf."""

    request_key: str          # STABLE logical id: the conditional-GET / cursor key. Not the URL.
    url: str
    method: str = "GET"
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes | None = None
    label: str = ""           # chunk label; recorded on the fetch row; names the fixture
    cacheable: bool = True


@dataclass(frozen=True, slots=True)
class Response:
    request: Request
    status: int
    headers: Mapping[str, str]
    body: bytes               # already decompressed
    sha256: str
    finished_utc: datetime    # KNOWLEDGE TIME. Comes from the fetch row on replay.
    from_cache: bool = False


@dataclass(frozen=True, slots=True)
class Obs:
    """One observation as the provider asserted it."""

    obs_date: date            # as the provider stated it, in the series tz
    value: Decimal | None
    value_raw: str = ""
    point_key: str = ""       # '' | 'HH:MM' | 'YYYY-MM' | 'YYYY-Qn'
    high: Decimal | None = None
    low: Decimal | None = None
    status: str = "ok"        # 'ok' | 'no_quote'  ('withdrawn' is INFERRED by the fold)
    unit: str = ""            # '' => inherit series_version.unit
    currency: str = ""
    observed_utc: datetime | None = None
    locator: str = ""         # 'line=42:col=3' | '$.rows[11]'


@dataclass(frozen=True, slots=True)
class Coverage:
    """'This payload is authoritative for this window.'

    basis='payload' means the payload itself declares the range; basis='request' means we
    are only echoing what we asked for. Withdrawal inference may only run on 'payload'.
    """

    start: date
    end: date
    basis: str = "payload"    # 'payload' | 'request'


@dataclass(frozen=True, slots=True)
class ParsedBatch:
    observations: Sequence[Obs]
    coverage: Sequence[Coverage] = ()
    warnings: Sequence[str] = ()


@dataclass(frozen=True, slots=True)
class Window:
    start: date               # inclusive, in series tz
    end: date                 # inclusive


class SourceConfig:
    """Read-only view of one [[series]] block, plus secret lookup.

    Adapters receive this in BOTH plan() and parse(); it is a parse input, which is why
    config_hash participates in replay invalidation.
    """

    def __init__(self, data: Mapping[str, Any], secrets: Mapping[str, str] | None = None) -> None:
        self._data = dict(data)
        self._secrets = dict(secrets or {})

    def __getitem__(self, key: str) -> Any:
        try:
            return self._data[key]
        except KeyError:
            raise KeyError(f"series config is missing required key {key!r}") from None

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def secret(self, name: str) -> str:
        """Secrets reach the wire only as headers, never interpolated into a url_template."""
        try:
            return self._secrets[name]
        except KeyError:
            raise KeyError(f"secret {name!r} is not set; add it to secrets.toml") from None

    def as_dict(self) -> dict[str, Any]:
        return dict(self._data)


class Source(Protocol):
    """The adapter contract. Two methods, both pure, both receiving cfg.

    Rules an adapter MUST obey (enforced by the contract test):
      1. plan()/parse() do NO I/O: no network, no filesystem, no sqlite, NO CLOCK.
         All time enters through `window` and `response.finished_utc`.
      2. parse() RAISES ParseError on any structural surprise. It never guesses and never
         silently skips rows.
      3. parse() returns an empty batch only for a genuinely empty payload. The ENGINE
         decides whether zero rows is an error for that series.
      4. Duplicate (obs_date, point_key) within one payload: ParseError, unless the series
         sets on_duplicate='last_wins'.
      5. Coverage must be returned; basis='request' unless the payload states its own range.
      6. follow(), when defined, is PURE like the others: it derives second-hop requests
         from a fetched round-0 response (a listing page naming article pages). The engine
         follows one level by default and bounds the total. Paged archives may set
         max_follow_depth=2; greater depths are rejected.
    """

    name: str                 # registry key, e.g. 'ppi_board'
    parser_version: str       # bump on ANY parse change -> reparse required

    def __init__(self, series_key: str, cfg: SourceConfig) -> None: ...

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        """PURE. Which requests cover `window`? Chunking/pagination lives here."""
        ...

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        """PURE. Bytes -> observations + coverage."""
        ...

    # OPTIONAL — two-hop sources only:
    # def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]:
    #     """PURE. Round-0 response -> second-hop requests (never followed further)."""
