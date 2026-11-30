"""Guard the Socket Object Localizer module rename against stale imports."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PineSolRenameTests(unittest.TestCase):
    def test_module_and_legacy_client(self):
        self.assertTrue((ROOT / "pine_sol.py").is_file())
        self.assertFalse((ROOT / "pine_go.py").exists())
        from pine_sol import Pine, P, W, discover, parse_info, receive
        from pine_client import Pine as ClientPine, P as ClientP, W as ClientW
        from pine_client import discover as client_discover
        from pine_client import parse_info as client_parse_info
        from pine_client import receive as client_receive
        for new, old in (
            (Pine, ClientPine), (P, ClientP), (W, ClientW),
            (discover, client_discover), (parse_info, client_parse_info),
            (receive, client_receive),
        ):
            self.assertIs(new, old)

    def test_no_stale_python_imports(self):
        for path in ROOT.rglob("*.py"):
            if ".git" in path.parts:
                continue
            with self.subTest(path=str(path.relative_to(ROOT))):
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        self.assertNotIn("pine_go", (alias.name for alias in node.names))
                    elif isinstance(node, ast.ImportFrom):
                        self.assertNotEqual(node.module, "pine_go")


if __name__ == "__main__":
    unittest.main()
