"""Opt-in, session-scoped Cobra timing evidence; no protocol policy or I/O on hot paths."""
from collections import deque
from contextlib import contextmanager
from functools import wraps
import json
import os
import platform
import sys
import threading
import time

ENABLED = os.environ.get('PINE_COBRA_TIMING') == '1'
LIMIT = 16384
MAX_THREADS = 8
# Keep the first native handshake even when the detailed rolling tail wraps.
STARTUP_RELAY_LIMIT = 65536
STARTUP_READER_LIMIT = 16384
STARTUP_OTHER_LIMIT = 4096
_local = threading.local()
_registry_lock = threading.Lock()
_active = {}


def now():
    return time.perf_counter_ns() if ENABLED else 0


def subsystem(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not ENABLED:
                return fn(*args, **kwargs)
            previous = getattr(_local, 'subsystem', 'unclassified')
            _local.subsystem = name
            try:
                return fn(*args, **kwargs)
            finally:
                _local.subsystem = previous
        return wrapped
    return decorate


class Capture:
    def __init__(self, endpoints):
        self.endpoints = frozenset(str(e) for e in endpoints)
        self.buffers = {}
        self.start_ns = now()
        self.end_ns = None
        self.timer_start = timer_resolution()
        self.lock = threading.Lock()
        self.dropped_threads = 0
        self.startup_end_ns = None

    def record(self, event, fields):
        # Single producer per ring. The mutex is used only for first registration.
        thread = threading.current_thread()
        buffer = self.buffers.get(thread)
        if buffer is None:
            with self.lock:
                if len(self.buffers) >= MAX_THREADS:
                    self.dropped_threads += 1
                    return
                buffer = [deque(maxlen=LIMIT), 0, [], 0]
                self.buffers[thread] = buffer
        row = dict(event=event, t_ns=now(),
                   subsystem=getattr(_local, 'subsystem', 'unclassified'), **fields)
        buffer[0].append(row)
        buffer[1] += 1
        if self.startup_end_ns is None:
            cap = (STARTUP_RELAY_LIMIT if row['subsystem'] == 'relay' else
                   STARTUP_READER_LIMIT if row['subsystem'] == 'reader' else STARTUP_OTHER_LIMIT)
            buffer[3] += 1
            if len(buffer[2]) < cap:
                buffer[2].append(row)
            if (event == 'relay_observation' and row['subsystem'] == 'relay' and
                    fields.get('modes') == [3, 3] and fields.get('good') == [32, 32]):
                # This is diagnostic observation only, not admission evidence.
                self.startup_end_ns = row['t_ns']

    def report(self):
        with self.lock:
            buffers = list(self.buffers.items())
        threads = []
        startup_threads = []
        startup_end = self.startup_end_ns if self.startup_end_ns is not None else self.end_ns
        for thread, buffer in buffers:
            events = [e for e in buffer[0].copy() if e['t_ns'] <= self.end_ns]
            threads.append(dict(name=thread.name, events=events, total=buffer[1],
                                overwritten=max(0, buffer[1]-LIMIT)))
            head = [e for e in buffer[2] if e['t_ns'] <= startup_end]
            startup_threads.append(dict(name=thread.name, events=head, total=buffer[3],
                                        overwritten=0, truncated=max(0, buffer[3]-len(buffer[2]))))
        return dict(schema=2, python=sys.version, platform=platform.platform(),
                    clock='perf_counter_ns', clock_resolution_ns=time.get_clock_info('perf_counter').resolution*1e9,
                    timer_resolution_start=self.timer_start, timer_resolution_end=timer_resolution(),
                    start_ns=self.start_ns, end_ns=self.end_ns, endpoints=sorted(self.endpoints),
                    max_events_per_thread=LIMIT, dropped_thread_events=self.dropped_threads, threads=threads,
                    startup=dict(end_ns=startup_end, native_mode3_observed=self.startup_end_ns is not None,
                                 relay_limit=STARTUP_RELAY_LIMIT, reader_limit=STARTUP_READER_LIMIT,
                                 other_limit=STARTUP_OTHER_LIMIT,
                                 threads=startup_threads))


def record(event, **fields):
    if not ENABLED:
        return
    try:
        endpoint = fields.get('endpoint')
        capture = _active.get(str(endpoint)) if endpoint is not None else getattr(_local, 'capture', None)
        if capture is not None:
            capture.record(event, fields)
    except Exception:
        # Diagnostics never replace a native exception or alter admission.
        pass


@contextmanager
def _timed_lock(lock, endpoint, operation):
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
            record('pine_lock', endpoint=endpoint, operation=operation,
                   start_ns=start, acquired_ns=acquired, released_ns=released,
                   wait_ns=acquired-start, hold_ns=released-acquired)


def timed_lock(lock, endpoint, operation):
    return _timed_lock(lock, endpoint, operation) if ENABLED else lock


def timer_resolution():
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        query = ctypes.WinDLL('ntdll').NtQueryTimerResolution
        minimum, maximum, current = (ctypes.c_ulong() for _ in range(3))
        status = query(ctypes.byref(minimum), ctypes.byref(maximum), ctypes.byref(current))
        if status != 0:
            return {'status': int(status)}
        return {'unit_ns': 100, 'minimum': minimum.value, 'maximum': maximum.value,
                'current': current.value}
    except Exception as exc:
        return {'error': type(exc).__name__}


@contextmanager
def capture_session(root, endpoints):
    """Capture only this relay's two endpoints. Flush after the relay stops."""
    capture = None
    previous = getattr(_local, 'capture', None)
    if ENABLED:
        try:
            candidate = Capture(endpoints)
            with _registry_lock:
                if not any(e in _active for e in candidate.endpoints):
                    for e in candidate.endpoints:
                        _active[e] = candidate
                    capture = candidate
            _local.capture = capture
        except Exception:
            pass
    try:
        yield capture
    finally:
        if capture is not None:
            capture.end_ns = now()
            with _registry_lock:
                for e in capture.endpoints:
                    if _active.get(e) is capture:
                        del _active[e]
            try:
                with (root / 'passive-timing.json').open('x', encoding='utf-8') as out:
                    json.dump(capture.report(), out, separators=(',', ':'))
            except Exception as exc:
                print('COBRA TIMING evidence unavailable:', type(exc).__name__, file=sys.stderr)
        _local.capture = previous


def relay_capture(fn):
    @wraps(fn)
    def wrapped(clients, root, *args, **kwargs):
        if not ENABLED:
            return fn(clients, root, *args, **kwargs)
        with capture_session(root, (getattr(p, 'endpoint', '') for p in clients)):
            return fn(clients, root, *args, **kwargs)
    return wrapped
