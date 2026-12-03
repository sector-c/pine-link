import importlib.util
from pathlib import Path
import struct

path = Path(__file__).resolve().parents[1] / "research" / "gt3" / "live_kernel_memclear_audit.py"
spec = importlib.util.spec_from_file_location("gt3_live_kernel_memclear", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class FakePine:
    def __init__(self, words):
        self.words = words
        self.reply = b""

    def sendall(self, data):
        assert len(data) == 9 and data[4] == 2
        address = struct.unpack("<I", data[5:9])[0]
        self.reply = struct.pack("<I", 9) + b"\x00" + struct.pack("<I", self.words.get(address, 0))

    def recv(self, count):
        result = self.reply[:count]
        self.reply = self.reply[count:]
        return result


def test_signature_recognition():
    assert mod.is_memory_clear_call([0x3C040008, 0x0C0038E8, 0x34842000])
    assert not mod.is_memory_clear_call([0x3C040008, 0x080038E8, 0x34842000])
    assert not mod.is_memory_clear_call([0x3C040008, 0x0C0038E8])


def test_readonly_kernel_scan():
    words = {0x80001004: 0x3C040008, 0x80001008: 0x0C0038E8, 0x8000100C: 0x34842000}
    result = mod.scan(FakePine(words), 0x80001000, 0x80001018)
    assert result["words_read"] == 6
    assert result["matches"] == [{
        "callsite": "0x80001004",
        "words": ["0x3C040008", "0x0C0038E8", "0x34842000"],
        "jal_target_low_28": "0x0000E3A0",
        "clear_start": "0x00082000",
    }]
