import importlib.util
from pathlib import Path
import struct

_ROOT = Path(__file__).resolve().parents[1] / "research" / "gt3"
_SPEC = importlib.util.spec_from_file_location("gt3_core_heap_audit", _ROOT / "core_heap_audit.py")
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)


def make_image():
    blob = bytearray(0x2531E3)
    for address, word in audit.CHECKS.values():
        struct.pack_into("<I", blob, address - audit.BASE, word)
    return blob


def test_expected_heap_geometry_and_signatures():
    report = audit.audit_bytes(make_image())
    assert report["heap_base"] == "0x004B2C10"
    assert report["heap_size_bytes"] == 0x01A4D3F0
    assert report["errors"] == []
    assert all(item["match"] for item in report["checks"].values())


def test_mutated_heap_limit_refused():
    data = make_image()
    struct.pack_into("<I", data, 0x003531D4 - audit.BASE, 0x01E00000)
    report = audit.audit_bytes(data)
    assert any("heap_limit" in error for error in report["errors"])


def test_short_image_refused():
    assert audit.audit_bytes(b"\x00" * 8)["errors"]
