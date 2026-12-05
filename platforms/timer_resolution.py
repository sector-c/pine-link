"""Ask Windows for a 1 ms timer while PiNE.LINK runs.

By default a Windows process's timed waits wake on the system timer tick of
about 15.6 ms. ``threading.Event.wait`` (every Python version) and
``time.sleep`` (before Python 3.11) both round up to that tick. A game frame
is 16.7 ms, so a relay that waits "1 ms" between PINE polls actually waits
about one frame. It misses guest data that the game overwrites every frame.
Ridge Racer V desynced this way, and the same waits are in the TC2/TC3, SS2,
TC3 arcade, Cobra, GT3 lobby and T5DR loops.

``timeBeginPeriod(1)`` lowers the tick to 1 ms for this process. Since
Windows 10 2004 the setting is per process, so it does not change other
programs, and Windows drops it when the process exits; ``timeEndPeriod`` is
also called at exit. Windows 11 may ignore the request while the process's
window is minimized or hidden, so the process also opts out of that
("ignore timer resolution" power throttling). Elsewhere this does nothing.
"""
import atexit
import sys

TIMERR_NOERROR = 0
PROCESS_POWER_THROTTLING = 4                 # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
POWER_THROTTLING_VERSION = 1                 # PROCESS_POWER_THROTTLING_CURRENT_VERSION
IGNORE_TIMER_RESOLUTION = 0x4                # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION

_state = {'requested': False}


def _keep_resolution_when_hidden(ctypes_module):
    """Windows 11: keep the 1 ms timer while the console is minimized.

    ControlMask names the policy; StateMask 0 turns "ignore timer resolution"
    off. Earlier Windows versions reject the call; that is harmless."""
    class State(ctypes_module.Structure):
        _fields_ = [('Version', ctypes_module.c_uint32), ('ControlMask', ctypes_module.c_uint32),
                    ('StateMask', ctypes_module.c_uint32)]
    try:
        kernel32 = ctypes_module.WinDLL('kernel32')
        state = State(POWER_THROTTLING_VERSION, IGNORE_TIMER_RESOLUTION, 0)
        return bool(kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), PROCESS_POWER_THROTTLING,
                                                   ctypes_module.byref(state), ctypes_module.sizeof(state)))
    except (OSError, AttributeError):
        return False


def request_1ms_timer(platform=None, ctypes_module=None, register=atexit.register):
    """Request a 1 ms timer on Windows, once per process. True if granted."""
    platform = sys.platform if platform is None else platform
    if platform != 'win32':
        return False
    if _state['requested']:
        return True
    try:
        if ctypes_module is None:
            import ctypes as ctypes_module
        winmm = ctypes_module.WinDLL('winmm')
        if winmm.timeBeginPeriod(1) != TIMERR_NOERROR:
            return False
    except (OSError, AttributeError, ImportError):
        return False
    _state['requested'] = True
    _keep_resolution_when_hidden(ctypes_module)

    def release():
        if _state['requested']:
            _state['requested'] = False
            try:
                winmm.timeEndPeriod(1)
            except OSError:
                pass
    register(release)
    return True
