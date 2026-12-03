"""Opt-in, bounded timing evidence. No PINE operations or policy decisions."""
from collections import deque
from contextlib import contextmanager
from functools import wraps
import json
import os
import platform
import sys
import threading
import time

ENABLED = os.environ.get("PINE_COBRA_TIMING") == "1"
LIMIT = 16384
_local = threading.local()
_buffers = []
_registry_lock = threading.Lock()


def now():
    return time.perf_counter_ns() if ENABLED else 0


def record(event, **fields):
    if not ENABLED:
        return
    try:
        buffer = getattr(_local, "buffer", None)
        if buffer is None:
            buffer = deque(maxlen=LIMIT)
            _local.buffer = buffer
            with _registry_lock:
                _buffers.append((threading.current_thread().name, buffer))
        buffer.append(dict(event=event, t_ns=now(),
                           subsystem=getattr(_local, "subsystem", "unclassified"),
                           **fields))
    except Exception:
        # Diagnostics must not replace a native failure or change admission.
        pass


def subsystem(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not ENABLED:
                return fn(*args, **kwargs)
            previous = getattr(_local, "subsystem", "unclassified")
            _local.subsystem = name
            try:
                return fn(*args, **kwargs)
            finally:
                _local.subsystem = previous
        return wrapped
    return decorate


@contextmanager
def _timed_lock_finally(lock, endpoint, operation):
    start = now()
    acquired = released = None
    try:
        with lock:
            acquired = now()
            try:
                yield
            finally:
                released = now()
    finally:
        if acquired is not None and released is not None:
            record("pine_lock", endpoint=endpoint, operation=operation,
                   wait_ns=acquired-start, hold_ns=released-acquired)


def timed_lock(lock, endpoint, operation):
    return _timed_lock_finally(lock, endpoint, operation) if ENABLED else lock


def timer_resolution():
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        query = ctypes.WinDLL("ntdll").NtQueryTimerResolution
        minimum, maximum, current = (ctypes.c_ulong() for _ in range(3))
        status = query(ctypes.byref(minimum), ctypes.byref(maximum),
                       ctypes.byref(current))
        if status != 0:
            return {"status": int(status)}
        return {"unit_ns": 100, "minimum": minimum.value,
                "maximum": maximum.value, "current": current.value}
    except Exception as exc:
        return {"error": type(exc).__name__}


def write_evidence(root, *, since_ns=0):
    """Snapshot recent events after relay exit; no synchronous hot-path I/O."""
    if not ENABLED:
        return
    try:
        with _registry_lock:
            buffers = list(_buffers)
        # CPython deque.copy snapshots while other threads may still append.
        snapshots = [(name, [event for event in buffer.copy() if event['t_ns'] >= since_ns],
                      len(buffer) == LIMIT) for name, buffer in buffers]
        report = {"schema": 1, "python": sys.version, "platform": platform.platform(),
                  "clock": "perf_counter_ns", "timer_resolution": timer_resolution(),
                  "max_events_per_thread": LIMIT,
                  "threads": [{"name": name, "at_capacity": at_capacity,
                               "events": events} for name, events, at_capacity in snapshots]}
        with (root / "passive-timing.json").open("x", encoding="utf-8") as out:
            json.dump(report, out, separators=(",", ":"))
    except Exception as exc:
        # Evidence failure is reported but cannot override the session outcome.
        print("COBRA TIMING evidence unavailable:", type(exc).__name__, file=sys.stderr)
