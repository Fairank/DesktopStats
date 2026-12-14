"""Slow-provider isolation without real hardware or desktop activity."""

import threading
import time
import unittest

from sensor_channel import SensorChannel


class SensorChannelTests(unittest.TestCase):
    def setUp(self):
        self.channels = []

    def channel(self, name="test"):
        channel = SensorChannel(name)
        self.channels.append(channel)
        return channel

    def tearDown(self):
        for channel in self.channels:
            channel.close(lambda: True, timeout=2)

    def test_fast_calls_reuse_one_persistent_worker(self):
        channel = self.channel()
        self.assertEqual(channel.call(lambda: {"value": 1}, 1, {}), {"value": 1})
        worker = channel._thread
        self.assertEqual(channel.call(lambda: {"value": 2}, 1, {}), {"value": 2})
        self.assertIs(channel._thread, worker)
        self.assertEqual(channel.snapshot()["state"], "ready")
        self.assertFalse(channel.snapshot()["using_last_valid"])

    def test_slow_call_returns_last_valid_and_never_queues_duplicates(self):
        channel = self.channel()
        self.assertEqual(channel.call(lambda: {"value": 1}, 1, {}), {"value": 1})
        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow():
            calls.append(1)
            started.set()
            release.wait(2)
            return {"value": 2}

        self.assertEqual(channel.call(slow, 0.01, {}), {"value": 1})
        self.assertTrue(started.is_set())
        for _ in range(3):
            self.assertEqual(channel.call(lambda: {"value": 99}, 0, {}), {"value": 1})
        self.assertEqual(len(calls), 1)
        self.assertEqual(channel.snapshot()["state"], "pending")
        self.assertTrue(channel.snapshot()["using_last_valid"])
        release.set()
        deadline = time.monotonic() + 2
        while channel.snapshot()["state"] == "pending" and time.monotonic() < deadline:
            value = channel.call(lambda: {"value": 99}, 0.1, {})
        self.assertEqual(value, {"value": 2})
        self.assertEqual(channel.snapshot()["state"], "ready")

    def test_provider_failure_is_contained_and_preserves_last_valid(self):
        channel = self.channel()
        self.assertEqual(channel.call(lambda: {"value": 7}, 1, {}), {"value": 7})

        def fail():
            raise OSError("driver unavailable")

        self.assertEqual(channel.call(fail, 1, {}), {"value": 7})
        state = channel.snapshot()
        self.assertEqual(state["state"], "failed")
        self.assertTrue(state["using_last_valid"])
        self.assertIn("driver unavailable", state["error"])

    def test_close_waits_behind_inflight_call_before_releasing_handle(self):
        channel = self.channel()
        started = threading.Event()
        release = threading.Event()
        cleaned = threading.Event()

        def slow():
            started.set()
            release.wait(2)
            return {"value": 1}

        # Prime the persistent worker, then leave one driver call in flight.
        channel.call(lambda: {}, 1, {})
        self.assertEqual(channel.call(slow, 0.01, {}), {})
        self.assertTrue(started.is_set())
        self.assertFalse(channel.close(cleaned.set, timeout=0.01))
        self.assertFalse(cleaned.is_set())
        release.set()
        self.assertTrue(channel._close_done.wait(2))
        self.assertTrue(cleaned.is_set())
        self.assertTrue(channel.close(cleaned.set, timeout=1))


if __name__ == "__main__":
    unittest.main()
