"""Small, independent system memory probe for startup, sampling and crash recovery."""

import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True, slots=True)
class MemorySample:
    """Immediately reusable physical memory and system commit headroom, in MiB."""

    available_mb: int
    commit_free_mb: int

    @property
    def level(self) -> str:
        if self.available_mb < 512 or self.commit_free_mb < 1024:
            return "critical"
        if self.available_mb < 1536 or self.commit_free_mb < 2048:
            return "low"
        return "normal"

    @property
    def recovered(self) -> bool:
        # Leave room to start Qt and the sensor workers without immediately relapsing.
        return self.available_mb >= 2048 and self.commit_free_mb >= 3072


class StableMemory:
    """Wait for consecutive healthy readings over a monotonic time interval."""

    def __init__(self, seconds: float = 30, *, max_gap: float = 7):
        self.seconds = seconds
        self.max_gap = max_gap
        self._last = None
        self._since = None

    def update(self, sample: MemorySample | None, now: float) -> bool:
        if self._last is not None and not 0 <= now - self._last <= self.max_gap:
            self._since = None
        self._last = now
        if sample is None or not sample.recovered:
            self._since = None
            return False
        if self._since is None or now < self._since:
            self._since = now
        return now - self._since >= self.seconds


class MemoryGuard:
    """Reduce work immediately. Only sustained critical readings permit hibernation."""

    def __init__(self):
        self.active = False
        self.level = "unknown"
        self._stable = StableMemory(max_gap=2.5)
        self._last = None
        self._critical_since = None

    def update(self, sample, now):
        if self._last is not None and not 0 <= now - self._last <= 2.5:
            self._critical_since = None
        self._last = now
        self.level = sample.level if sample else "unknown"
        if self.level in ("low", "critical"):
            self.active = True
        if self._stable.update(sample, now):
            self.active = False
        if self.level != "critical":
            self._critical_since = None
        elif self._critical_since is None:
            self._critical_since = now
        return self._critical_since is not None and now - self._critical_since >= 3


class _PerformanceInformation(c.Structure):
    # PERFORMANCE_INFORMATION in psapi.h. SIZE_T fields count pages except PageSize.
    _fields_ = [
        ("cb", w.DWORD),
        ("CommitTotal", c.c_size_t),
        ("CommitLimit", c.c_size_t),
        ("CommitPeak", c.c_size_t),
        ("PhysicalTotal", c.c_size_t),
        ("PhysicalAvailable", c.c_size_t),
        ("SystemCache", c.c_size_t),
        ("KernelTotal", c.c_size_t),
        ("KernelPaged", c.c_size_t),
        ("KernelNonpaged", c.c_size_t),
        ("PageSize", c.c_size_t),
        ("HandleCount", w.DWORD),
        ("ProcessCount", w.DWORD),
        ("ThreadCount", w.DWORD),
    ]


@cache
def _performance_probe():
    probe = c.WinDLL("kernel32.dll").K32GetPerformanceInfo
    probe.argtypes = [c.POINTER(_PerformanceInformation), w.DWORD]
    probe.restype = w.BOOL
    return probe


def read_memory() -> MemorySample | None:
    """Read both limits in one Windows call, without Qt, PDH or a worker process."""
    try:
        info = _PerformanceInformation()
        info.cb = c.sizeof(info)
        if not _performance_probe()(c.byref(info), info.cb):
            return None
        if not info.PageSize or not info.PhysicalTotal or not info.CommitLimit:
            return None
        free_pages = max(0, info.CommitLimit - info.CommitTotal)
        return MemorySample(
            available_mb=info.PhysicalAvailable * info.PageSize // (1 << 20),
            commit_free_mb=free_pages * info.PageSize // (1 << 20),
        )
    except (AttributeError, OSError, MemoryError):
        return None
