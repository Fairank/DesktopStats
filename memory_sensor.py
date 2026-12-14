r"""Native Windows swap readings without psutil's GIL-holding PDH wrapper.

The values keep psutil's Windows semantics: swap total is commit limit minus
physical memory, and used swap is derived from ``Paging File(_Total)\% Usage``.
ctypes releases the GIL around both Win32 and PDH calls, so a slow first PDH
query cannot prevent the sampler's worker-timeout caller from returning.
"""

import ctypes as c
import math
import time
from ctypes import wintypes as w
from types import SimpleNamespace

COUNTER_PATH = r"\Paging File(_Total)\% Usage"


class _MemoryStatusEx(c.Structure):
    _fields_ = [
        ("length", w.DWORD),
        ("memory_load", w.DWORD),
        ("total_phys", c.c_ulonglong),
        ("avail_phys", c.c_ulonglong),
        ("total_page_file", c.c_ulonglong),
        ("avail_page_file", c.c_ulonglong),
        ("total_virtual", c.c_ulonglong),
        ("avail_virtual", c.c_ulonglong),
        ("avail_extended_virtual", c.c_ulonglong),
    ]


class _FormattedValue(c.Structure):
    _fields_ = [("status", w.DWORD), ("value", c.c_double)]


class _GlobalMemoryStatus:
    def __init__(self):
        self.lib = c.WinDLL("kernel32.dll", use_last_error=True)
        self.lib.GlobalMemoryStatusEx.argtypes = [c.POINTER(_MemoryStatusEx)]
        self.lib.GlobalMemoryStatusEx.restype = w.BOOL

    def read(self):
        status = _MemoryStatusEx()
        status.length = c.sizeof(status)
        if not self.lib.GlobalMemoryStatusEx(c.byref(status)):
            raise c.WinError(c.get_last_error())
        return status.total_phys, status.total_page_file


class _Pdh:
    def __init__(self):
        handle = c.c_void_p
        self.lib = c.WinDLL("pdh.dll")
        self.lib.PdhOpenQueryW.argtypes = [w.LPCWSTR, c.c_size_t, c.POINTER(handle)]
        self.lib.PdhAddEnglishCounterW.argtypes = [
            handle, w.LPCWSTR, c.c_size_t, c.POINTER(handle),
        ]
        self.lib.PdhCollectQueryData.argtypes = [handle]
        self.lib.PdhGetFormattedCounterValue.argtypes = [
            handle, w.DWORD, c.POINTER(w.DWORD), c.POINTER(_FormattedValue),
        ]
        self.lib.PdhCloseQuery.argtypes = [handle]
        for name in (
            "PdhOpenQueryW", "PdhAddEnglishCounterW", "PdhCollectQueryData",
            "PdhGetFormattedCounterValue", "PdhCloseQuery",
        ):
            getattr(self.lib, name).restype = w.LONG

    @staticmethod
    def _check(api, status):
        if status:
            error = OSError(f"{api}: PDH status 0x{status & 0xFFFFFFFF:08x}")
            error.winerror = status & 0xFFFFFFFF
            raise error

    def open(self, path=COUNTER_PATH):
        query, counter = c.c_void_p(), c.c_void_p()
        self._check("PdhOpenQueryW", self.lib.PdhOpenQueryW(None, 0, c.byref(query)))
        try:
            self._check(
                "PdhAddEnglishCounterW",
                self.lib.PdhAddEnglishCounterW(query, path, 0, c.byref(counter)),
            )
            self._check("PdhCollectQueryData.Baseline", self.lib.PdhCollectQueryData(query))
        except OSError:
            self.lib.PdhCloseQuery(query)
            raise
        return query, counter

    def read(self, query, counter):
        self._check("PdhCollectQueryData", self.lib.PdhCollectQueryData(query))
        value = _FormattedValue()
        self._check(
            "PdhGetFormattedCounterValue",
            self.lib.PdhGetFormattedCounterValue(counter, 0x8200, None, c.byref(value)),
        )
        if value.status not in (0, 1):
            self._check("PdhGetFormattedCounterValue.CStatus", value.status)
        return value.value

    def close(self, query):
        self.lib.PdhCloseQuery(query)


class SwapReader:
    """One PDH query per activity worker. Discard and re-prime on failure."""
    def __init__(self):
        self.query = None
        self.memory = self.pdh = None

    def read(self):
        try:
            self.memory = self.memory or _GlobalMemoryStatus()
            physical, system = self.memory.read()
            total = max(0, system - physical)
            if not total:
                return SimpleNamespace(percent=0.0, used=0)
            if self.query is None:
                self.pdh = _Pdh()
                self.query, self.counter = self.pdh.open()
                time.sleep(.05)
            percent = self.pdh.read(self.query, self.counter)
            if not math.isfinite(percent) or not 0 <= percent <= 100:
                raise OSError("Invalid paging-file percentage")
            return SimpleNamespace(percent=round(percent, 1), used=int(.01 * percent * total))
        except Exception:
            self.close()
            raise

    def close(self):
        if self.query is not None:
            self.pdh.close(self.query)
            self.query = None


def swap_memory(*, memory=None, pdh=None):
    """Return ``percent`` and ``used`` with the same units as psutil.swap_memory."""
    memory = memory or _GlobalMemoryStatus()
    total_phys, total_system = memory.read()
    total = max(0, total_system - total_phys)
    if total <= 0:
        return SimpleNamespace(percent=0.0, used=0)
    pdh = pdh or _Pdh()
    query = None
    try:
        query, counter = pdh.open()
        time.sleep(0.05)
        percent = pdh.read(query, counter)
        if not math.isfinite(percent) or not 0 <= percent <= 100:
            raise OSError("Invalid paging-file percentage")
        used = int(0.01 * percent * total)
        return SimpleNamespace(percent=round(percent, 1), used=used)
    finally:
        if query is not None:
            pdh.close(query)
