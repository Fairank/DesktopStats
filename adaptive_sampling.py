"""Select a background cadence using only the readings already collected."""

def _percent(value):
    return type(value) in (int, float) and 0 <= value <= 100


class SamplingPolicy:
    """Sustained load changes cadence, never the user's configured refresh rate."""

    def __init__(self):
        self.mode = "normal"
        self._candidate = None
        self._since = self._last = None

    def _enter(self, mode):
        self.mode = mode
        self._candidate = None

    def _after(self, mode, now, seconds):
        if self._candidate != mode:
            self._candidate, self._since = mode, now
        elif now - self._since >= seconds:
            self._enter(mode)

    def select(self, data, now, requested, *, enabled, interactive, reduced, experiment=False):
        # An idle machine that sleeps for hours has not provided hours of readings.
        if self._last is not None and not 0 <= now - self._last <= max(8, requested * 2.5):
            self._enter("normal")
        self._last = now
        if reduced:
            self._enter("low_memory")
            return self.mode, 5.0
        if self.mode == "low_memory":
            self._enter("normal")
        if experiment and not interactive and data:
            self._enter("busy")
            return self.mode, max(requested, 2.0)
        if not enabled or interactive or not data:
            self._enter("normal")
            return self.mode, requested

        cpu, gpu = data.get("cpu_usage"), data.get("gpu_usage")
        ram, vram = data.get("ram_percent"), data.get("vram_percent")
        # Missing CPU or explicitly unavailable GPU readings cannot prove idleness.
        valid = _percent(cpu) and ("gpu_usage" not in data or _percent(gpu))
        load = max((v for v in (cpu, gpu) if _percent(v)), default=0)
        memory = max((v for v in (ram, vram) if _percent(v)), default=0)
        if self.mode == "busy":
            if valid and load < 70 and memory < 85:
                self._after("normal", now, 10)
            elif not valid and load < 85 and memory < 90:
                self._enter("normal")
            else:
                self._candidate = None
        elif load >= 85 or memory >= 90:
            if self.mode == "idle":
                self._enter("normal")
            self._after("busy", now, 4)
        elif valid and load < (30 if self.mode == "idle" else 20) and memory < 85:
            if self.mode != "idle":
                self._after("idle", now, 30)
        else:
            self._enter("normal")
        if self.mode == "busy":
            return self.mode, max(requested, 2.0)
        if self.mode == "idle":
            return self.mode, max(requested, 3.0)
        return self.mode, requested


# Neither trend rendering nor retry fallback needs these potentially large trees.
# Per-device tables, external bindings, source IDs and timestamps remain intact.
_LIVE_ONLY = (
    "runtime_status", "provider_status", "external_status", "battery_status", "storage_status",
    "cpu_per_core", "cpu_per_core_timestamp", "cpu_per_core_status", "channel_status", "device_status",
)


def trend_frame(data):
    """Keep diagnostics in the current reading, outside the 40-frame QML history."""
    frame = data.copy()
    for key in _LIVE_ONLY:
        frame.pop(key, None)
    return frame
