"""Owner-thread shutdown, including bounded native Windows console-close handling."""
import signal
import sys
import threading


class ShutdownController:
    """Callbacks only request shutdown. The owner performs all resource cleanup.

    Windows may terminate a closing console before cleanup completes. Never
    treat the native callback's return as proof of successful disposal.
    """
    def __init__(self, shutdown, *, close_timeout=4.0):
        self.shutdown = shutdown
        self.finished = threading.Event()
        self.close_timeout = close_timeout
        self._previous = {}
        self._native = None

    def _request(self, *_):
        self.shutdown.set()

    def _console_event(self, event):
        # Ctrl+C/Break are handled by Python's installed signal handlers.
        if event not in (2, 5, 6):
            return False
        self.shutdown.set()
        self.finished.wait(self.close_timeout)
        return True

    def _register_windows(self):
        import ctypes
        from ctypes import wintypes
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        register = kernel.SetConsoleCtrlHandler
        register.argtypes = [callback_type, wintypes.BOOL]
        register.restype = wintypes.BOOL
        callback = callback_type(self._console_event)
        if not register(callback, True):
            raise ctypes.WinError(ctypes.get_last_error())
        self._native = (register, callback)

    def __enter__(self):
        try:
            signals = [signal.SIGINT, signal.SIGTERM]
            if sys.platform == 'win32' and hasattr(signal, 'SIGBREAK'):
                signals.append(signal.SIGBREAK)
            for sig in signals:
                self._previous[sig] = signal.signal(sig, self._request)
            if sys.platform == 'win32':
                self._register_windows()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        self.finished.set()
        try:
            if self._native is not None:
                register, callback = self._native
                if not register(callback, False):
                    # Keep the callback alive if removal fails.
                    _retained_callbacks.append(self._native)
                    raise OSError('could not unregister Windows console handler')
                self._native = None
        finally:
            for sig, handler in self._previous.items():
                signal.signal(sig, handler)
            self._previous.clear()


_retained_callbacks = []


class WindowsKeys:
    """Nonblocking decoding across polls, including split extended key sequences."""
    def __init__(self):
        self._extended = False

    def poll(self, *, stream=None, console=None, limit=32):
        stream = sys.stdin if stream is None else stream
        if not stream.isatty():
            self._extended = False
            return ()
        if console is None:
            import msvcrt as console
        keys = []
        for _ in range(limit):
            if not console.kbhit():
                break
            key = console.getwch()
            if self._extended:
                self._extended = False
            elif key in ('\x00', '\xe0'):
                self._extended = True
            else:
                keys.append(key.lower())
        return tuple(keys)
