"""PiNE.SOL retains the public API used by the legacy pine_client shim."""
import unittest
import pine_sol
import pine_client


class PineSolCompatibilityTests(unittest.TestCase):
    def test_legacy_public_api(self):
        for name in ('Pine', 'P', 'W', 'receive', 'parse_info', 'discover'):
            self.assertIs(getattr(pine_client, name), getattr(pine_sol, name))
