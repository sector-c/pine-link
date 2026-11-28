"""PiNE_GO retains the former public client API."""
import unittest
import pine_go
import pine_client


class PineGoCompatibilityTests(unittest.TestCase):
    def test_legacy_public_api(self):
        for name in ('Pine', 'P', 'W', 'receive', 'parse_info', 'discover'):
            self.assertIs(getattr(pine_client, name), getattr(pine_go, name))
