import heapq
import itertools
import time


class Timers:

    COMPACT_MIN = 64

    def __init__(self):
        self._heap = []
        self._seq = itertools.count()
        self._dead = 0

    def set(self, s, delay):
        self.cancel(s)
        entry = [time.monotonic() + delay, next(self._seq), s]
        s.timer_entry = entry
        heapq.heappush(self._heap, entry)

    def cancel(self, s):
        entry = s.timer_entry
        if entry is None:
            return
        s.timer_entry = None
        entry[2] = None
        self._dead += 1
        if self._dead > self.COMPACT_MIN and self._dead * 2 > len(self._heap):
            self._compact()

    def _compact(self):
        self._heap = [e for e in self._heap if e[2] is not None]
        heapq.heapify(self._heap)
        self._dead = 0

    def _discard_dead(self):
        while self._heap and self._heap[0][2] is None:
            heapq.heappop(self._heap)
            self._dead -= 1

    def next_timeout(self):
        self._discard_dead()
        if not self._heap:
            return None
        return max(0.0, self._heap[0][0] - time.monotonic())

    def pop_expired(self):
        now = time.monotonic()
        while self._heap and self._heap[0][0] <= now:
            entry = heapq.heappop(self._heap)
            s = entry[2]
            if s is None:
                self._dead -= 1
                continue
            s.timer_entry = None
            if s.closed:
                continue
            yield s
