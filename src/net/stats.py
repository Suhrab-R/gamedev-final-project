"""Connection stats for the F3 overlay (see core/game.py).

They show where lag comes from: a host that can't keep up (low FPS, so it
sends fewer updates), updates that arrive late or in bursts (a long gap
between two of them, usually Wi-Fi), lost updates, or a slow round trip
(ping). Nothing here changes how the game plays; it only measures.
"""

import time

STATS_WINDOW = 1.0  # seconds; the numbers shown are for the last whole second
PING_INTERVAL = 0.5  # seconds between a client's pings to the host
PING_HISTORY = 5.0  # seconds of pings to take the worst one from


def now():
    """The clock every stat uses (seconds; only differences between two readings matter)."""
    return time.perf_counter()


class RateCounter:
    """Counts something that should happen steadily (packets arriving,
    frames being drawn). Once a second it publishes how many happened in
    that second (per_second) and the longest gap between two of them
    (longest_gap, in seconds). A steady 60 per second has gaps of about
    17 ms; a gap of 100+ ms is a visible freeze."""

    def __init__(self):
        self.per_second = 0
        self.longest_gap = 0.0
        self._count = 0
        self._worst_gap = 0.0
        self._last = None
        self._window_start = now()

    def add(self, amount=1):
        """Record one event happening now (amount: what it counts as, e.g.
        a packet's size in bytes to count bytes per second)."""
        moment = now()
        self._count += amount
        if self._last is not None:
            self._worst_gap = max(self._worst_gap, moment - self._last)
        self._last = moment
        self._publish_if_due(moment)

    def update(self):
        """Call every frame, so the numbers drop to 0 when nothing arrives at all."""
        moment = now()
        if self._last is not None:
            # Time since the last event also counts as a gap (a freeze still going on).
            self._worst_gap = max(self._worst_gap, moment - self._last)
        self._publish_if_due(moment)

    def _publish_if_due(self, moment):
        elapsed = moment - self._window_start
        if elapsed < STATS_WINDOW:
            return
        self.per_second = round(self._count / elapsed)
        self.longest_gap = self._worst_gap
        self._count = 0
        self._worst_gap = 0.0
        self._window_start = moment


class WorkTimer:
    """Average and worst time some work took per frame, over the last second."""

    def __init__(self):
        self.average = 0.0
        self.worst = 0.0
        self._times = []
        self._window_start = now()

    def add(self, seconds):
        self._times.append(seconds)
        moment = now()
        if moment - self._window_start >= STATS_WINDOW:
            self.average = sum(self._times) / len(self._times)
            self.worst = max(self._times)
            self._times.clear()
            self._window_start = moment


def ms(seconds, decimals=0):
    """Seconds as milliseconds, for display."""
    return f"{seconds * 1000:.{decimals}f} ms"
