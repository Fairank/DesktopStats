import unittest
from unittest.mock import Mock

from memory_sensor import _Pdh, swap_memory


class SwapMemoryTests(unittest.TestCase):
    def test_psutil_compatible_total_percent_and_used_bytes(self):
        memory = Mock()
        memory.read.return_value = (16 * 2**30, 20 * 2**30)
        pdh = Mock()
        pdh.open.return_value = (object(), object())
        pdh.read.return_value = 25.55
        result = swap_memory(memory=memory, pdh=pdh)
        self.assertEqual(result.percent, 25.6)
        self.assertEqual(result.used, int(0.2555 * 4 * 2**30))
        pdh.close.assert_called_once_with(pdh.open.return_value[0])

    def test_no_page_file_never_opens_a_counter(self):
        memory = Mock()
        memory.read.return_value = (16 * 2**30, 16 * 2**30)
        pdh = Mock()
        result = swap_memory(memory=memory, pdh=pdh)
        self.assertEqual((result.percent, result.used), (0.0, 0))
        pdh.open.assert_not_called()

    def test_invalid_counter_is_an_error_and_closes_the_query(self):
        memory = Mock()
        memory.read.return_value = (16 * 2**30, 20 * 2**30)
        pdh = Mock()
        pdh.open.return_value = ("query", "counter")
        pdh.read.return_value = float("nan")
        with self.assertRaisesRegex(OSError, "Invalid paging-file"):
            swap_memory(memory=memory, pdh=pdh)
        pdh.close.assert_called_once_with("query")

    def test_read_failure_still_closes_the_query(self):
        memory = Mock()
        memory.read.return_value = (16 * 2**30, 20 * 2**30)
        pdh = Mock()
        pdh.open.return_value = ("query", "counter")
        pdh.read.side_effect = OSError("PDH unavailable")
        with self.assertRaisesRegex(OSError, "PDH unavailable"):
            swap_memory(memory=memory, pdh=pdh)
        pdh.close.assert_called_once_with("query")
    def test_pdh_formats_the_counter_handle_not_the_query_handle(self):
        pdh = _Pdh.__new__(_Pdh)
        pdh.lib = Mock()
        pdh.lib.PdhCollectQueryData.return_value = 0
        pdh.lib.PdhGetFormattedCounterValue.return_value = 0
        self.assertEqual(pdh.read("query", "counter"), 0.0)
        pdh.lib.PdhCollectQueryData.assert_called_once_with("query")
        arguments = pdh.lib.PdhGetFormattedCounterValue.call_args.args
        self.assertEqual(arguments[:3], ("counter", 0x8200, None))


if __name__ == "__main__":
    unittest.main()
