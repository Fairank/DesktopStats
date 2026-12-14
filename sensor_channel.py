"""Persistent, cancellable-at-shutdown worker lanes for slow hardware providers.

A lane never terminates a foreign driver call. Instead, the UI receives the last
valid value while the daemon worker finishes. Each lane owns provider cleanup so
shutdown never closes a device handle while that provider is still using it.
"""

import copy
import logging
import queue
import threading
import time


class SensorChannel:
    def __init__(self, name):
        self.name = name
        self._requests = queue.SimpleQueue()
        self._done = threading.Event()
        self._close_done = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._running = False
        self._closed = False
        self._close_started = False
        self._close_result = True
        self._result = None
        self._error = None
        self._cache = None
        self._has_cache = False
        self._state = "idle"
        self._last_error = ""
        self._last_duration_ms = 0.0
        self._last_success_at = None

    def _ensure_worker_locked(self):
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._worker,
                name="Stats-" + self.name,
                daemon=True,
            )
            self._thread.start()

    @staticmethod
    def _cleanup(callback):
        try:
            return callback() is not False
        except Exception:
            logging.exception("Sensor channel cleanup failed")
            return False

    def _worker(self):
        while True:
            kind, callback = self._requests.get()
            if kind == "close":
                self._close_result = self._cleanup(callback)
                self._close_done.set()
                return
            started = time.perf_counter()
            result, error = None, None
            try:
                result = callback()
            except Exception as caught:
                error = caught
            with self._lock:
                self._result = result
                self._error = error
                self._last_duration_ms = (time.perf_counter() - started) * 1000
                if error is None:
                    self._last_success_at = time.time()
            self._done.set()

    def _value_locked(self, default):
        return copy.deepcopy(self._cache if self._has_cache else default)

    def call(self, callback, timeout, default):
        """Return a fresh result within budget, otherwise the last valid result."""
        with self._lock:
            if self._closed:
                self._state = "closed"
                return self._value_locked(default)
            if not self._running:
                if timeout <= 0:
                    self._state = "deferred"
                    return self._value_locked(default)
                self._running = True
                self._done.clear()
                self._error = None
                self._ensure_worker_locked()
                self._requests.put(("sample", callback))

        self._done.wait(max(0.0, timeout))
        with self._lock:
            if self._running and self._done.is_set():
                result, error = self._result, self._error
                self._running = False
                self._done.clear()
                if error is None:
                    self._cache = copy.deepcopy(result)
                    self._has_cache = True
                    self._state = "ready"
                    self._last_error = ""
                else:
                    self._state = "failed"
                    self._last_error = type(error).__name__ + ": " + str(error)
                    if not isinstance(error, (OSError, RuntimeError, AttributeError)):
                        # Hardware/API failures are isolated. Programming errors
                        # must remain visible instead of being mislabeled stale data.
                        raise error
            elif self._running:
                self._state = "pending"
            return self._value_locked(default)

    def snapshot(self):
        with self._lock:
            age = None
            if self._last_success_at is not None:
                age = max(0.0, time.time() - self._last_success_at)
            return dict(
                state=self._state,
                last_duration_ms=self._last_duration_ms,
                last_success_at=self._last_success_at,
                cache_age_seconds=age,
                using_last_valid=self._has_cache and self._state in (
                    "pending", "failed", "deferred", "closed"),
                error=self._last_error,
            )

    def close(self, cleanup, timeout=1.0):
        """Queue cleanup behind an in-flight driver call; never race its handles."""
        run_now = False
        with self._lock:
            retry = self._close_started
            if not self._close_started:
                self._closed = True
                self._close_started = True
                self._close_done.clear()
                if self._thread is None:
                    run_now = True
                else:
                    self._requests.put(("close", cleanup))
        if run_now:
            self._close_result = self._cleanup(cleanup)
            self._close_done.set()
        completed = self._close_done.wait(max(0.0, timeout))
        if not completed:
            return False
        if retry:
            # The worker has exited, so an explicit close can safely retry a
            # failed cleanup (or release an owner installed since the last call).
            self._close_result = self._cleanup(cleanup)
        return self._close_result
