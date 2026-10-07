"""Job counts and a pause-aware monotonic timer, independent of Tk."""
from __future__ import annotations

from time import monotonic


class JobProgress:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.done = self.total = 0
        self.accumulated = 0.0
        self.since = None
        self.active = False
        self.completed = False

    def start(self):
        self.done = self.total = 0
        self.accumulated = 0.0
        self.since = self.clock()
        self.active, self.completed = True, False

    def update(self, done, total):
        if self.active and total > 0:
            self.total = total
            self.done = max(self.done, min(max(0, done), total))

    def pause(self):
        if self.since is not None:
            self.accumulated += self.clock() - self.since
            self.since = None

    def resume(self):
        if self.active and self.since is None:
            self.since = self.clock()

    def finish(self, *, completed):
        self.pause()
        self.active = False
        self.completed = completed

    @property
    def percent(self):
        if self.completed:
            return 100.0
        return min(99.9, 100*self.done/self.total) if self.total else 0.0

    @property
    def elapsed(self):
        return max(0, int(self.accumulated + (self.clock()-self.since if self.since is not None else 0)))

    @property
    def elapsed_text(self):
        hours, seconds = divmod(self.elapsed, 3600)
        minutes, seconds = divmod(seconds, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}"
