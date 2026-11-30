import gc
import unittest
import weakref

from timers import Timers


class Owner:
    def __init__(self):
        self.closed = False
        self.timer_entry = None


class TimersTests(unittest.TestCase):
    def test_expired_timers_fire_in_order(self):
        t = Timers()
        a, b = Owner(), Owner()
        t.set(a, 0)
        t.set(b, 0)
        self.assertEqual(list(t.pop_expired()), [a, b])
        self.assertIsNone(a.timer_entry)
        self.assertIsNone(t.next_timeout())

    def test_not_yet_expired_timer_waits(self):
        t = Timers()
        o = Owner()
        t.set(o, 100)
        self.assertEqual(list(t.pop_expired()), [])
        self.assertGreater(t.next_timeout(), 90)

    def test_reset_replaces_previous_timer(self):
        t = Timers()
        o = Owner()
        t.set(o, 0)
        t.set(o, 100)
        self.assertEqual(list(t.pop_expired()), [])
        self.assertGreater(t.next_timeout(), 90)

    def test_cancelled_timer_does_not_fire(self):
        t = Timers()
        o = Owner()
        t.set(o, 0)
        t.cancel(o)
        t.cancel(o)  
        self.assertEqual(list(t.pop_expired()), [])
        self.assertIsNone(t.next_timeout())

    def test_closed_owner_is_skipped(self):
        t = Timers()
        o = Owner()
        t.set(o, 0)
        o.closed = True
        self.assertEqual(list(t.pop_expired()), [])

    def test_cancel_releases_reference_to_owner(self):
        t = Timers()
        o = Owner()
        ref = weakref.ref(o)
        t.set(o, 1000)  
        t.cancel(o)
        del o
        gc.collect()
        self.assertIsNone(ref())  
        self.assertEqual(len(t._heap), 1)

    def test_heap_size_is_bounded_under_churn(self):
        t = Timers()
        for _ in range(10000):
            o = Owner()
            t.set(o, 1000)
            t.cancel(o)
        self.assertLessEqual(len(t._heap), Timers.COMPACT_MIN + 1)

    def test_compaction_keeps_live_timers(self):
        t = Timers()
        live = []
        for i in range(300):
            o = Owner()
            t.set(o, 0)
            if i % 3 == 0:
                live.append(o)
            else:
                t.cancel(o)
        self.assertEqual(list(t.pop_expired()), live)


if __name__ == "__main__":
    unittest.main()
