"""Derived period averages, kept separate from reported quotes and stored history."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property

from . import catalogs, market


@dataclass(frozen=True)
class Period:
    frequency: str
    first: date
    last: date

    @property
    def label(self) -> str:
        return f"{self.first.isoformat()} ~ {self.last.isoformat()}"


def completed_periods(frequency: str, today: date) -> tuple[Period, Period]:
    """Previous Monday–Friday week or calendar month, and its comparison period."""
    if frequency == "W":
        first = today - timedelta(days=today.weekday() + 7)
        current = Period(frequency, first, first + timedelta(days=4))
        return current, Period(frequency, first - timedelta(days=7), first - timedelta(days=3))
    if frequency == "M":
        last = today.replace(day=1) - timedelta(days=1)
        first = last.replace(day=1)
        previous_last = first - timedelta(days=1)
        return Period(frequency, first, last), Period(frequency, previous_last.replace(day=1), previous_last)
    raise ValueError("Period averages require W or M")


def _signature(point: market.Point, series: market.Series) -> tuple:
    # Daily/business-day are compatible cadences. A monthly reference is never
    # mixed with daily samples, nor a spot price with a futures/customs series.
    cadence = "daily" if point.frequency in {"B", "D"} else point.frequency
    return (market._quote_basis(point, series), cadence,
            market.quote_type(point.key, point.source_type or series.source, point.price_type))


@dataclass(frozen=True)
class Average:
    period: Period
    points: tuple[market.Point, ...]

    @cached_property
    def value(self) -> Decimal:
        return sum((p.value for p in self.points), Decimal(0)) / len(self.points)

    @property
    def unit(self) -> str:
        return self.points[-1].unit

    @property
    def currency(self) -> str:
        return self.points[-1].currency


@dataclass(frozen=True)
class AverageQuote:
    series: market.Series
    latest: Average
    previous: Average | None
    state: str

    @property
    def source(self) -> str:
        return self.latest.points[-1].source_type or self.series.source

    @property
    def change_pct(self) -> Decimal | None:
        if self.previous is None or not self.previous.value:
            return None
        if _signature(self.latest.points[-1], self.series) != _signature(self.previous.points[-1], self.series):
            return None
        return (self.latest.value / self.previous.value - 1) * 100


def _mean(points: list[market.Point], series: market.Series, period: Period, allowed: set[str]) -> Average | None:
    first, last = period.first.isoformat(), period.last.isoformat()
    selected = tuple(p for p in points if p.frequency in allowed and first <= p.day <= last
                     # SunSirs legacy month boards contain a month-END snapshot,
                     # not a published mean or daily observation on the first day.
                     and not ((p.source_type or series.source) == "ppi_board" and p.point_key == p.day[:7]))
    if not selected or len({_signature(p, series) for p in selected}) != 1:
        return None
    return Average(period, selected)


def average_quotes(quotes: list[market.Quote], histories: dict[str, list[market.Point]],
                   frequency: str, today: date) -> list[AverageQuote]:
    current, previous = completed_periods(frequency, today)
    allowed = {"B", "D", "W"} if frequency == "W" else {"B", "D", "W", "I", "M"}
    result = []
    for quote in quotes:
        series = quote.series
        if not series.active or market._is_exchange_rate(series.key) or quote.state in {"disabled", "key_required"}:
            continue
        points = histories.get(series.key, [])

        # MarketData.history selects one actual observation per date, with
        # current revisions, the existing futures contract rule and approved fills.
        if latest := _mean(points, series, current, allowed):
            result.append(AverageQuote(series, latest, _mean(points, series, previous, allowed), quote.state))
    return result


def groups(quotes: list[AverageQuote]) -> dict[str, tuple[list, list, list]]:
    """Keep averages lacking a comparable previous period visible, with change '—'."""
    result = {}
    for industry in market.INDUSTRY_ORDER:
        shared = catalogs.book(industry).shared
        rows = [q for q in quotes if q.series.active and not market._is_exchange_rate(q.series.key)
                and q.state not in {"disabled", "key_required"}
                and (q.series.industry == industry or q.series.key in shared)]
        gains = sorted((q for q in rows if q.change_pct is not None and q.change_pct > 0),
                       key=lambda q: (-q.change_pct, q.series.key))
        losses = sorted((q for q in rows if q.change_pct is not None and q.change_pct < 0),
                        key=lambda q: (q.change_pct, q.series.key))
        others = [q for q in rows if q.change_pct is None or q.change_pct == 0]
        result[industry] = gains, losses, others
    return result
