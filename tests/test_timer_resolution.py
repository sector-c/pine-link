import ctypes
import unittest

from platforms import timer_resolution as tr


class FakeWinmm:
    def __init__(self, result=0):
        self.result, self.calls = result, []

    def timeBeginPeriod(self, ms):
        self.calls.append(('begin', ms))
        return self.result

    def timeEndPeriod(self, ms):
        self.calls.append(('end', ms))
        return 0


class FakeKernel32:
    def __init__(self, ok=1):
        self.ok, self.calls = ok, []

    def GetCurrentProcess(self):
        return -1

    def SetProcessInformation(self, handle, cls, ref, size):
        state = ref._obj
        self.calls.append((handle, cls, state.Version, state.ControlMask, state.StateMask, size))
        return self.ok


class FakeCtypes:
    """Real ctypes structures, fake DLLs."""
    Structure, c_uint32, byref, sizeof = ctypes.Structure, ctypes.c_uint32, ctypes.byref, ctypes.sizeof

    def __init__(self, winmm=None, kernel32=None, missing=()):
        self.dlls = {'winmm': winmm or FakeWinmm(), 'kernel32': kernel32 or FakeKernel32()}
        self.missing = missing

    def WinDLL(self, name):
        if name in self.missing:
            raise OSError(f'{name} not found')
        return self.dlls[name]


class TimerResolutionTests(unittest.TestCase):
    def setUp(self):
        tr._state['requested'] = False
        self.exits = []
        self.addCleanup(tr._state.__setitem__, 'requested', False)

    def request(self, platform='win32', fake=None):
        return tr.request_1ms_timer(platform, fake, register=self.exits.append)

    def test_other_platforms_do_nothing(self):
        fake = FakeCtypes()
        for platform in ('linux', 'darwin'):
            self.assertFalse(self.request(platform, fake))
        self.assertEqual(fake.dlls['winmm'].calls, [])
        self.assertEqual(self.exits, [])

    def test_windows_requests_1ms_and_releases_at_exit(self):
        fake = FakeCtypes()
        self.assertTrue(self.request(fake=fake))
        self.assertEqual(fake.dlls['winmm'].calls, [('begin', 1)])
        self.assertEqual(len(self.exits), 1)
        self.exits[0]()
        self.assertEqual(fake.dlls['winmm'].calls, [('begin', 1), ('end', 1)])
        self.exits[0]()                        # a second release does not end twice
        self.assertEqual(fake.dlls['winmm'].calls, [('begin', 1), ('end', 1)])

    def test_requested_once_per_process(self):
        fake = FakeCtypes()
        self.assertTrue(self.request(fake=fake))
        self.assertTrue(self.request(fake=fake))
        self.assertEqual(fake.dlls['winmm'].calls, [('begin', 1)])
        self.assertEqual(len(self.exits), 1)

    def test_opts_out_of_windows11_hidden_window_throttling(self):
        fake = FakeCtypes()
        self.request(fake=fake)
        (handle, cls, version, control, state, size), = fake.dlls['kernel32'].calls
        self.assertEqual((handle, cls, version, control, state, size), (-1, 4, 1, 0x4, 0, 12))

    def test_older_windows_without_the_throttling_policy_still_gets_1ms(self):
        fake = FakeCtypes(kernel32=FakeKernel32(ok=0))
        self.assertTrue(self.request(fake=fake))
        fake = FakeCtypes(missing=('kernel32',))
        tr._state['requested'] = False
        self.assertTrue(self.request(fake=fake))

    def test_refused_or_missing_winmm_reports_false(self):
        self.assertFalse(self.request(fake=FakeCtypes(winmm=FakeWinmm(result=97))))
        self.assertFalse(self.request(fake=FakeCtypes(missing=('winmm',))))
        self.assertEqual(self.exits, [])
        self.assertFalse(tr._state['requested'])


class EntryPointTests(unittest.TestCase):
    def test_pine_link_main_requests_the_timer_first(self):
        from unittest import mock
        import pine_link
        calls = []
        with mock.patch.object(pine_link, 'request_1ms_timer', side_effect=lambda: calls.append(1) or False), \
                mock.patch('hub.card_swap.main', return_value=0):
            self.assertEqual(pine_link.main(['--card-swap']), 0)
        self.assertEqual(calls, [1])


if __name__ == '__main__':
    unittest.main()
