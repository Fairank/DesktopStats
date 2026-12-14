"""Read one Windows EMI CPU package counter through the native, read-only PDH API.

The Energy Meter ``Power`` counter is expressed in milliwatts. Only the exact
RAPL package-0 channel is used: core channels, ``_Total``, battery discharge and
power limits are not substitutes for package power or whole-system input.
No helper process, administrator privileges or additional driver is required.
Machines without this Windows-provided channel remain unsupported.

References:
https://learn.microsoft.com/windows/win32/api/pdh/nf-pdh-pdhaddenglishcounterw
https://learn.microsoft.com/windows/win32/api/pdh/nf-pdh-pdhgetformattedcountervalue
https://raw.githubusercontent.com/seerge/g-helper/main/app/HardwareControl.cs
"""

import ctypes as c
import logging
import math
import time
from ctypes import wintypes as w

COUNTER_PATH = r"\Energy Meter(RAPL_Package0_PKG)\Power"
SOURCE = "Windows Energy Meter · RAPL package 0"
_LOG = logging.getLogger(__name__)

# PDH function results and counter CStatus values use the same 32-bit codes.
_TRANSIENT_STATUS = {
    0x800007D1: "PDH_CSTATUS_NO_INSTANCE",
    0x800007D4: "PDH_RETRY",
    0x800007D5: "PDH_NO_DATA",
    0x800007D6: "PDH_CALC_NEGATIVE_DENOMINATOR",
    0x800007D7: "PDH_CALC_NEGATIVE_TIMEBASE",
    0x800007D8: "PDH_CALC_NEGATIVE_VALUE",
    0xC0000BBA: "PDH_CSTATUS_INVALID_DATA",
    0xC0000BBC: "PDH_INVALID_HANDLE",
    0xC0000BC6: "PDH_INVALID_DATA",
    0xC0000BFE: "PDH_QUERY_PERF_DATA_TIMEOUT",
}
_OTHER_STATUS = {
    5: "ERROR_ACCESS_DENIED",
    0xC0000BB8: "PDH_CSTATUS_NO_OBJECT",
    0xC0000BB9: "PDH_CSTATUS_NO_COUNTER",
    0xC0000BC8: "PDH_CANNOT_READ_NAME_STRINGS",
    0xC0000BDB: "PDH_ACCESS_DENIED",
}


class PdhCounterError(OSError):
    def __init__(self, api, status):
        self.api = api
        self.code = status & 0xFFFFFFFF
        name = _TRANSIENT_STATUS.get(self.code) or _OTHER_STATUS.get(self.code, "PDH status")
        super().__init__(f"{api}: {name} (0x{self.code:08x})")


class _FormattedValue(c.Structure):
    _fields_ = [("status", w.DWORD), ("value", c.c_double)]


class _Pdh:
    """Small API wrapper; a query owns its counter and always closes on failure."""

    def __init__(self):
        self.lib = c.WinDLL("pdh.dll")
        handle = c.c_void_p
        self.lib.PdhOpenQueryW.argtypes = [w.LPCWSTR, c.c_size_t, c.POINTER(handle)]
        self.lib.PdhAddEnglishCounterW.argtypes = [
            handle,
            w.LPCWSTR,
            c.c_size_t,
            c.POINTER(handle),
        ]
        self.lib.PdhCollectQueryData.argtypes = [handle]
        self.lib.PdhGetFormattedCounterValue.argtypes = [
            handle,
            w.DWORD,
            c.POINTER(w.DWORD),
            c.POINTER(_FormattedValue),
        ]
        self.lib.PdhCloseQuery.argtypes = [handle]
        for name in (
            "PdhOpenQueryW",
            "PdhAddEnglishCounterW",
            "PdhCollectQueryData",
            "PdhGetFormattedCounterValue",
            "PdhCloseQuery",
        ):
            getattr(self.lib, name).restype = w.LONG

    @staticmethod
    def _check(api, status):
        if status:
            raise PdhCounterError(api, status)

    def open(self):
        query, counter = c.c_void_p(), c.c_void_p()
        self._check("PdhOpenQueryW", self.lib.PdhOpenQueryW(None, 0, c.byref(query)))
        try:
            self._check("PdhAddEnglishCounterW",
                        self.lib.PdhAddEnglishCounterW(query, COUNTER_PATH, 0, c.byref(counter)))
        except OSError:
            self.close(query)
            raise
        return query, counter

    def collect(self, query):
        self._check("PdhCollectQueryData", self.lib.PdhCollectQueryData(query))

    def value(self, counter):
        value = _FormattedValue()
        # PDH_FMT_DOUBLE | PDH_FMT_NOCAP100. Counter values are not percentages.
        self._check("PdhGetFormattedCounterValue",
                    self.lib.PdhGetFormattedCounterValue(counter, 0x8200, None, c.byref(value)))
        if value.status not in (0, 1):  # VALID_DATA / NEW_DATA
            raise PdhCounterError("PdhGetFormattedCounterValue.CStatus", value.status)
        return value.value

    def close(self, query):
        self.lib.PdhCloseQuery(query)


class CpuPackagePower:
    """Nonblocking double-sampled package power with bounded retries.

    ``read()`` returns a fresh ``cpu_power`` in watts plus its source, or an empty
    dict while warming up, retrying, unavailable or closed. Temporary read
    failures retry after one second and back off up to ``retry_seconds``.
    A sample interval over 30 seconds starts a new
    baseline so sleep/resume and hidden widgets cannot produce a long average.
    Fast requests may explicitly reuse a successful value for under 50 ms;
    warmup, errors, resets and closure always clear that short-lived cache.
    The object is intended to be owned and called by one sampler thread.
    """

    def __init__(self, *, api=None, clock=None, wall_clock=None, retry_seconds=60):
        self._api = api
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self._retry_seconds = max(1.0, float(retry_seconds))
        self._query = self._counter = None
        self._last_sample = None
        self._last_value = None
        self._sample_time = None
        self._retry_at = 0.0
        self._retry_delay = 1.0
        self._closed = False
        self.state = "warming_up"
        self.last_error = ""

    @property
    def sample_time(self):
        """UTC time of the successful native observation, unchanged by cache hits."""
        return self._sample_time

    def _release(self):
        if self._query is not None:
            try:
                self._api.close(self._query)
            except (OSError, AttributeError):
                pass
        self._query = self._counter = None
        self._last_sample = None
        self._last_value = None
        self._sample_time = None

    def _failed(self, error, now, *, transient=False):
        self._release()
        delay = self._retry_delay if transient else self._retry_seconds
        self._retry_at = now + delay
        self._retry_delay = min(delay * 2, self._retry_seconds)
        self.state = "retrying" if transient else "unavailable"
        if not self.last_error:
            _LOG.warning("CPU package power interrupted: %s", error)
        self.last_error = str(error)
        return {}

    def read(self, *, allow_cached=False):
        if self._closed:
            return {}
        now = self._clock()
        if now < self._retry_at:
            return {}
        try:
            if self._api is None:
                self._api = _Pdh()
            if self._query is None:
                self._query, self._counter = self._api.open()
                self._api.collect(self._query)
                self._last_sample = now
                self.state = "warming_up"
                return {}
            elapsed = now - self._last_sample
            if 0 <= elapsed < 0.05:
                if allow_cached and self.state == "ready" and self._last_value is not None:
                    return dict(self._last_value)
                return {}
            self._api.collect(self._query)
            self._last_sample = now
            if elapsed < 0 or elapsed > 30:
                # A suspend or long scheduler gap invalidates both the baseline
                # and the PDH query. Reopen it on the next bounded read.
                self._release()
                self.state = "warming_up"
                self.last_error = ""
                return {}
            milliwatts = self._api.value(self._counter)
            if not math.isfinite(milliwatts) or not 0 <= milliwatts <= 2_000_000:
                return self._failed("Invalid CPU package power sample", now, transient=True)
            sample_time = self._wall_clock()
            if (type(sample_time) not in (int, float) or not math.isfinite(sample_time)
                    or sample_time < 0):
                raise ValueError("Invalid CPU package observation time")
            self.state = "ready"
            self.last_error = ""
            self._retry_delay = 1.0
            self._sample_time = sample_time
            self._last_value = {"cpu_power": milliwatts / 1000, "cpu_power_source": SOURCE}
            return dict(self._last_value)
        except (OSError, AttributeError, ValueError, TypeError) as error:
            transient = isinstance(error, PdhCounterError) and error.code in _TRANSIENT_STATUS
            return self._failed(error, now, transient=transient)

    def reset(self):
        """Start a fresh PDH query after suspend/resume without closing the owner."""
        if self._closed:
            return False
        self._release()
        self._retry_at = 0.0
        self._retry_delay = 1.0
        self.state = "warming_up"
        self.last_error = ""
        return True

    def close(self):
        """Release the query once; subsequent reads never reopen it."""
        self._closed = True
        self._release()
        self.state = "closed"
