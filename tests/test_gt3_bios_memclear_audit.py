import importlib.util
from pathlib import Path
import struct

_MODULE = Path(__file__).resolve().parents[1] / "research" / "gt3" / "bios_memclear_audit.py"
_SPEC = importlib.util.spec_from_file_location("gt3_bios_memclear", _MODULE)
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)


def test_positive_nonzero_offset():
    blob = b"\x00" * 16 + struct.pack("<III", 0x3C040008, 0x0C0038E8, 0x34842000)
    assert mod.find_sites(blob) == [{
        "rom_offset": "0x00000010",
        "instructions": ["0x3C040008", "0x0C0038E8", "0x34842000"],
        "jal_target_low_28": "0x0000E3A0",
        "clear_start": "0x00082000",
    }]


def test_invalid_opcodes_rejected():
    for words in [
        (0x3C040009, 0x0C0038E8, 0x34842000),
        (0x3C040008, 0x080038E8, 0x34842000),
        (0x3C040008, 0x0C0038E8, 0x34842004),
    ]:
        assert mod.find_sites(struct.pack("<III", *words)) == []


def test_short_input():
    assert mod.find_sites(bytes(11)) == []
