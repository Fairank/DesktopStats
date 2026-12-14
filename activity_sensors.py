"""Read-only Windows activity providers and reset-safe monotonic rate sampling."""

import ctypes
import math
import re
import os
import sys
import time

import psutil


class _QueryFailure(RuntimeError):
    """Carry API facts without exception messages, filenames or adapter details."""

    def __init__(self, api, error):
        native_api = getattr(error, "api", None)
        native = isinstance(native_api, str) and native_api in {
            "GetIfTable2",
            "GetAdaptersAddresses",
            "FreeMibTable",
        }
        if native:
            api = native_api
        super().__init__(api)
        kind = next(
            (
                name
                for cls, name in (
                    (PermissionError, "PermissionError"),
                    (FileNotFoundError, "FileNotFoundError"),
                    (OSError, "OSError"),
                    (psutil.Error, "psutil.Error"),
                    (RuntimeError, "RuntimeError"),
                )
                if isinstance(error, cls)
            ),
            "QueryError",
        )
        native_reason = getattr(error, "reason", None)
        if (
            native
            and isinstance(native_reason, str)
            and native_reason
            in {"InterfaceInventoryChanged", "InvalidNativeSnapshot", "UnsupportedNativeABI"}
        ):
            kind = native_reason
        self.facts = dict(api=api, reason=kind)
        for field in ("errno", "winerror"):
            value = getattr(error, field, None)
            if type(value) is int and -(2**31) <= value < 2**32:
                self.facts[field] = value


def _query(api, callback, *args, **kwargs):
    try:
        return callback(*args, **kwargs)
    except (OSError, RuntimeError, psutil.Error) as error:
        raise _QueryFailure(api, error) from None


def _native_network():
    if sys.platform == "win32":
        from network_snapshot import NativeNetworkSnapshot

        return NativeNetworkSnapshot()
    return None


class Rates:
    def __init__(self):
        self.previous = {}

    def sample(self, counters, now):
        result = {}
        for key, values in counters.items():
            prior = self.previous.get(key)
            rates = [None] * len(values)
            if prior:
                elapsed = now - prior[0]
                if (
                    0.005 <= elapsed <= 30
                    and len(values) == len(prior[1])
                    and all(v >= p for v, p in zip(values, prior[1]))
                ):
                    rates = [(v - p) / elapsed for v, p in zip(values, prior[1])]
            result[key] = rates
        self.previous = {key: (now, values) for key, values in counters.items()}
        return result

    def clear(self):
        self.previous.clear()


class DiskResponse:
    """Lazy PDH average per transfer. Only used by the existing activity worker."""

    def __init__(self):
        self.api = self.query = self.counter = None
        self.previous = None
        self.retry_at = 0

    def _open(self):
        from ctypes import wintypes as w
        from memory_sensor import _Pdh, _FormattedValue

        class Item(ctypes.Structure):
            _fields_ = [("instance", w.LPWSTR), ("counter", _FormattedValue)]

        self.api = _Pdh()
        self._item = Item
        self._array = self.api.lib.PdhGetFormattedCounterArrayW
        self._array.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD),
                                ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        self._array.restype = w.LONG
        self.query, self.counter = self.api.open(r"\PhysicalDisk(*)\Avg. Disk sec/Transfer")

    def read(self, now):
        if sys.platform != "win32" or now < self.retry_at:
            return {}
        try:
            if self.previous is not None and not .005 <= now - self.previous <= 30:
                self.clear()
            self.previous = now
            if self.query is None:
                self._open()
                return {}
            self.api._check("PdhCollectQueryData", self.api.lib.PdhCollectQueryData(self.query))
            size, count = ctypes.c_uint32(), ctypes.c_uint32()
            args = self.counter, 0x8200, ctypes.byref(size), ctypes.byref(count)
            result = self._array(*args, None)
            if (result & 0xffffffff) != 0x800007D2 or not 0 < size.value <= 1024**2:
                return {}
            capacity = size.value
            buf = ctypes.create_string_buffer(capacity)
            if self._array(*args, buf) or count.value * ctypes.sizeof(self._item) > capacity:
                return {}
            output = {}
            for item in (self._item * count.value).from_buffer(buf):
                key = item.instance or ""
                number = key.partition(" ")[0]
                if number.isdecimal():
                    key = "PhysicalDrive" + number
                elif key != "_Total":
                    continue
                ms = item.counter.value * 1000
                if item.counter.status in (0, 1) and math.isfinite(ms) and ms > 0:
                    output[key] = ms
            return output
        except (OSError, AttributeError, ValueError, OverflowError):
            self.clear()
            self.retry_at = now + 60
            return {}

    def clear(self):
        if self.query is not None:
            self.api.close(self.query)
        self.query = self.counter = self.previous = None


class Activity:
    def __init__(self):
        self.network_rates = Rates()
        self.disk_rates = Rates()
        self.disk_timings = DiskResponse()
        self.volumes = []
        self.next_volumes = 0
        self._network_source = None
        self._network_initialized = False

    def network(self, now):
        if not self._network_initialized:
            self._network_source = _query("GetIfTable2", _native_network)
            self._network_initialized = True
        if self._network_source is not None:
            rows = _query("GetIfTable2", self._network_source.read)
            amounts = {
                name: (item["bytes_recv"], item["bytes_sent"])
                for name, item in rows.items()
                if item["isup"] and "loopback" not in name.lower()
            }
        else:
            counters = _query(
                "psutil.net_io_counters", psutil.net_io_counters, pernic=True, nowrap=False
            )
            statuses = _query("psutil.net_if_stats", psutil.net_if_stats)
            amounts = {
                name: (item.bytes_recv, item.bytes_sent)
                for name, item in counters.items()
                if name in statuses and statuses[name].isup and "loopback" not in name.lower()
            }
        rates = self.network_rates.sample(amounts, now)
        devices = {}
        for name, item in amounts.items():
            down, up = rates[name]
            devices[name] = dict(
                label=name,
                net_download=None if down is None else down / 1e6,
                net_upload=None if up is None else up / 1e6,
                net_received_gb=item[0] / 1e9,
                net_sent_gb=item[1] / 1e9,
            )
            if self._network_source is not None:
                row = rows[name]
                for field in ("rx_link", "tx_link"):
                    if row.get(field):
                        devices[name]["net_" + field] = row[field] / 1e6
                if "dropin" in row and "dropout" in row:
                    devices[name]["net_discards"] = row["dropin"] + row["dropout"]
            else:
                speed = getattr(statuses[name], "speed", 0)
                if speed and speed > 0:
                    devices[name].update(net_rx_link=speed, net_tx_link=speed)
        # One active adapter avoids double-counting bridged/VPN traffic.
        chosen = max(devices, key=lambda k: sum(v or 0 for v in rates[k]), default=None)
        flat = {k: v for k, v in devices.get(chosen, {}).items() if k != "label"}
        return dict(networks=devices, network_active=chosen, **flat)

    def disk(self, now):
        counters = (
            _query("psutil.disk_io_counters", psutil.disk_io_counters, perdisk=True, nowrap=False)
            or {}
        )
        amounts = {name: (item.read_bytes, item.write_bytes) for name, item in counters.items()}
        rates = self.disk_rates.sample(amounts, now)
        timing = {}
        if any(re.fullmatch(r"PhysicalDrive[0-9]+", key) for key in amounts):
            timing = self.disk_timings.read(now)
        else:
            self.disk_timings.clear()
        disks = {}
        for name in amounts:
            read, write = rates[name]
            disks[name] = dict(
                label=name,
                disk_read=None if read is None else read / 1e6,
                disk_write=None if write is None else write / 1e6,
            )
            if name in timing and read is not None and write is not None:
                disks[name]["disk_latency_ms"] = timing[name]
        flat = {}
        if "_Total" in timing and any("disk_latency_ms" in row for row in disks.values()):
            flat["disk_latency_ms"] = timing["_Total"]
        for metric in ("disk_read", "disk_write"):
            values = [item[metric] for item in disks.values()]
            flat[metric] = sum(values) if values and all(v is not None for v in values) else None
        return dict(disks=disks, **flat)

    def close(self):
        self.disk_timings.clear()
        return True

    def storage(self, now):
        if now >= self.next_volumes:
            drive_type = _query("GetDriveTypeW", lambda: ctypes.windll.kernel32.GetDriveTypeW)
            drive_type.argtypes = [ctypes.c_wchar_p]
            self.volumes = [
                item.mountpoint
                for item in _query("psutil.disk_partitions", psutil.disk_partitions)
                if _query("GetDriveTypeW", drive_type, item.mountpoint) == 3
            ]  # Fixed local disks only.
            self.next_volumes = now + 30
        system = os.environ.get("SystemDrive", "C:") + "\\"
        volumes = {}
        errors = {}
        for path in self.volumes:
            volumes[path] = dict(label=path)
            try:
                item = _query("psutil.disk_usage", psutil.disk_usage, path)
                volumes[path].update(
                    disk_percent=item.percent,
                    disk_used_gb=item.used / 1024**3,
                    disk_free_gb=item.free / 1024**3,
                    disk_total_gb=item.total / 1024**3,
                )
            except _QueryFailure as error:
                errors[path] = error.facts
        flat = {k: v for k, v in volumes.get(system, {}).items() if k != "label"}
        state = (
            ("partial" if len(errors) < len(volumes) else "query_failed")
            if errors
            else ("ready" if volumes else "no_devices")
        )
        status = dict(state=state, requested=True)
        if errors:
            status["device_errors"] = errors
        return dict(
            volumes=volumes, volume_system=system, provider_status={"volumes": status}, **flat
        )

    def read(self, needed, inspecting=False):
        status = {}
        result = dict(provider_status=status)
        now = time.monotonic()
        for source, callback, rates in (
            ("network", self.network, self.network_rates),
            ("disk", self.disk, self.disk_rates),
        ):
            if source in needed or inspecting:
                try:
                    current = callback(now)
                    result.update(current)
                    devices = current["networks" if source == "network" else "disks"]
                    metrics = (
                        ("net_download", "net_upload")
                        if source == "network"
                        else ("disk_read", "disk_write")
                    )
                    state = (
                        "ready"
                        if all(
                            item.get(metric) is not None
                            for item in devices.values()
                            for metric in metrics
                        )
                        else "warming_up"
                    )
                    status[source] = dict(state=state if devices else "no_devices", requested=True)
                except _QueryFailure as error:
                    if source == "disk":
                        self.disk_timings.clear()
                    rates.clear()
                    status[source] = dict(state="query_failed", requested=True, error=error.facts)
                    result["networks" if source == "network" else "disks"] = {}
                    if source == "network":
                        result["network_active"] = None
            else:
                if source == "disk":
                    self.disk_timings.clear()
                rates.clear()
        if "disk" in needed or inspecting:
            try:
                current = self.storage(now)
                status.update(current.pop("provider_status"))
                result.update(current)
            except _QueryFailure as error:
                status["volumes"] = dict(state="query_failed", requested=True, error=error.facts)
                result["volumes"] = {}
        return result
