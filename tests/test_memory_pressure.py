import ctypes as c
import sys
import unittest
from unittest.mock import patch

import memory_pressure as pressure
from memory_pressure import MemorySample, StableMemory, read_memory


class MemoryPressureTests(unittest.TestCase):
    def test_worse_of_physical_and_commit_pressure_wins(self):
        for available, commit, level, recovered in (
            (511, 8192, "critical", False),
            (8192, 1023, "critical", False),
            (512, 1024, "low", False),
            (1535, 8192, "low", False),
            (8192, 2047, "low", False),
            (1536, 2048, "normal", False),
            (2047, 8192, "normal", False),
            (8192, 3071, "normal", False),
            (2048, 3072, "normal", True),
        ):
            with self.subTest(available=available, commit=commit):
                sample = MemorySample(available, commit)
                self.assertEqual(sample.level, level)
                self.assertEqual(sample.recovered, recovered)

    def test_recovery_restarts_after_uncertain_or_marginal_reading(self):
        good = MemorySample(2048, 3072)
        for interruption in (None, MemorySample(1890, 4000), MemorySample(3000, 100)):
            with self.subTest(interruption=interruption):
                gate = StableMemory()
                self.assertFalse(gate.update(good, 0))
                for now in range(1, 30):
                    self.assertFalse(gate.update(good, now))
                self.assertFalse(gate.update(interruption, 30))
                self.assertFalse(gate.update(good, 31))
                for now in range(32, 61):
                    self.assertFalse(gate.update(good, now))
                self.assertTrue(gate.update(good, 61))
                self.assertTrue(gate.update(good, 62))
                self.assertFalse(gate.update(interruption, 63))

    def test_custom_interval_and_clock_reset(self):
        gate = StableMemory(seconds=5)
        good = MemorySample(4096, 4096)
        self.assertFalse(gate.update(good, 100))
        self.assertFalse(gate.update(good, 1))
        self.assertTrue(gate.update(good, 6))

    def test_sleep_does_not_count_towards_continuous_recovery_or_critical_time(self):
        gate = StableMemory()
        good, bad = MemorySample(5000, 6000), MemorySample(200, 9000)
        self.assertFalse(gate.update(good, 1))
        self.assertFalse(gate.update(good, 3601))
        guard = pressure.MemoryGuard()
        self.assertFalse(guard.update(bad, 1))
        self.assertFalse(guard.update(bad, 3601))
        self.assertTrue(guard.active)

    def test_system_commit_and_available_pages_use_reported_page_size(self):
        def probe(ptr, size):
            info = c.cast(ptr, c.POINTER(pressure._PerformanceInformation)).contents
            self.assertEqual(size, c.sizeof(info))
            self.assertEqual(info.cb, size)
            info.PageSize = 8192
            info.PhysicalTotal = 128 * 8192
            info.PhysicalAvailable = 128 * 1490 + 127
            info.CommitLimit = 128 * 16384
            info.CommitTotal = info.CommitLimit - 128 * 900
            return True

        with patch.object(pressure, "_performance_probe", return_value=probe):
            self.assertEqual(read_memory(), MemorySample(1490, 900))

    def test_missing_or_invalid_counter_is_unknown(self):
        with patch.object(pressure, "_performance_probe") as factory:
            factory.return_value.return_value = False
            self.assertIsNone(read_memory())
            factory.return_value.return_value = True
            self.assertIsNone(read_memory())
            factory.side_effect = OSError("probe unavailable")
            self.assertIsNone(read_memory())

    @unittest.skipUnless(sys.platform == "win32", "Windows system counter")
    def test_windows_counter(self):
        sample = read_memory()
        self.assertIsInstance(sample, MemorySample)
        self.assertGreaterEqual(sample.available_mb, 0)
        self.assertGreaterEqual(sample.commit_free_mb, 0)


if __name__ == "__main__":
    unittest.main()
