"""The only module that reads wall-clock time.

Every other module takes time as an argument. That is what makes `reparse` able to
reproduce history exactly: on replay, knowledge time comes from the archived fetch row,
never from "now".

Tests use freeze() rather than monkeypatching datetime.datetime.now, which is immutable
on CPython 3.14 and raises TypeError if you try.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

_frozen: datetime | None = None

# 24 chars, milliseconds always present, so lexical order == chronological order.
TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def now() -> datetime:
    """Current instant, timezone-aware UTC."""
    return _frozen if _frozen is not None else datetime.now(UTC)


def ts(moment: datetime | None = None) -> str:
    """Canonical timestamp string: 'YYYY-MM-DDTHH:MM:SS.mmmZ' (exactly 24 chars).

    Every *_utc column in the schema holds this format and nothing else. User-supplied
    --as-of values pass through here too, so a comparison can never mix precisions.
    """
    moment = moment or now()
    if moment.tzinfo is None:
        raise ValueError("refusing to stamp a naive datetime; pass an aware one")
    text = moment.astimezone(UTC).strftime(TS_FORMAT)
    # strftime gives microseconds (6 digits); truncate to milliseconds (3).
    return text[:23] + "Z"


def parse_ts(text: str) -> datetime:
    """Inverse of ts()."""
    return datetime.strptime(text, TS_FORMAT).replace(tzinfo=UTC)


def today_in(tz_name: str) -> date:
    """Today's calendar date in a series' own timezone.

    A Shanghai feed publishing at 15:00 CST is already 'tomorrow' by UTC for part of the
    day; using UTC here would reject perfectly good same-day observations.
    """
    return now().astimezone(ZoneInfo(tz_name)).date()


@contextmanager
def freeze(moment: datetime):
    """Pin now() for the duration of the block. Test-only."""
    global _frozen
    previous = _frozen
    _frozen = moment
    try:
        yield moment
    finally:
        _frozen = previous
