import tempfile
import unittest
from pathlib import Path

from loco.cards import CardStore
from loco.sanwa import ACK, ENQ, Event, FrameError, Packet, SanwaStream, decode_packet, encode_packet
from tools.loco_trace import inspect, parse_hex

INIT = bytes.fromhex("02 07 10 00 00 00 31 03 25")
EJECT = bytes.fromhex("02 06 80 00 00 00 03 85")


class SanwaTests(unittest.TestCase):
    def test_cobra_ex_captured_frames(self):
        init, eject = decode_packet(INIT), decode_packet(EJECT)
        self.assertEqual((init.command, init.data), (0x10, b"\x31"))
        self.assertEqual((eject.command, eject.data), (0x80, b""))
        self.assertEqual(encode_packet(init), INIT)
        self.assertEqual(encode_packet(eject), EJECT)

    def test_split_serial_reads_and_controls(self):
        reader = SanwaStream()
        self.assertEqual(reader.feed(INIT[:3]), [])
        self.assertEqual(reader.feed(INIT[3:8]), [])
        self.assertEqual(reader.pending, 8)
        self.assertEqual([e.packet.name for e in reader.feed(INIT[8:])], ["initialize"])
        events = reader.feed(bytes((ACK, ENQ)) + EJECT)
        self.assertEqual([e.kind for e in events], ["ACK", "ENQ", "PACKET"])
        self.assertEqual(events[-1].packet.name, "eject")

    def test_rejects_bad_checksum_and_resynchronizes(self):
        bad = INIT[:-1] + b"\x00"
        self.assertRaises(FrameError, decode_packet, bad)
        reader = SanwaStream()
        events = reader.feed(bad + EJECT)
        self.assertEqual([e.packet.name for e in events if e.packet], ["eject"])
        self.assertEqual(reader.rejected, 1)

    def test_rejects_invalid_packet_sizes(self):
        for b in (b"", b"\x02", b"\x02\x05" + b"\x00"*6,
                  INIT[:-2] + b"\x00" + INIT[-1:]):
            with self.subTest(b=b), self.assertRaises(FrameError):
                decode_packet(b)
        self.assertRaises(FrameError, encode_packet, Packet(0x100, 0, 0, 0))
        self.assertRaises(FrameError, encode_packet, Packet(0x10, 0, 0, 0, bytes(251)))

    def test_cli_diagnostic(self):
        r = inspect(["TX: 02 07 10 00 00 00 31 03 25",
                     "RX: 06", "TX: 02 06 80 00 00 00 03 85"])
        self.assertEqual([x.get("name", x["type"]) for x in r["events"]],
                         ["initialize", "ACK", "eject"])
        self.assertEqual(r["rejected"], 0)
        with self.assertRaises(ValueError):
            parse_hex("some unrelated UART log")


class StorageTests(unittest.TestCase):
    def test_isolated_slots_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CardStore(tmp)
            first = b"A" * 207
            second = b"B" * 207
            self.assertIsNone(store.read(1))
            store.write(1, first)
            store.write(2, second)
            self.assertEqual(store.read(1), first)
            self.assertEqual(store.read(2), second)
            store.write(1, second)
            self.assertEqual(store.read(1), second)
            self.assertEqual((Path(tmp)/"slot-01"/"card.bin.bak").read_bytes(), first)
            self.assertFalse((Path(tmp)/"slot-02"/"card.bin.bak").exists())

    def test_invalid_data_or_slot_must_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CardStore(tmp)
            for slot in (0, 9, True, "1"):
                with self.assertRaises(ValueError):
                    store.write(slot, b"A" * 207)
            for data in (b"", b"A"*206, b"A"*208, bytearray(207)):
                with self.assertRaises(ValueError):
                    store.write(1, data)
            self.assertFalse(list(Path(tmp).rglob("card.bin")))

    def test_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root/"outside"
            outside.write_bytes(b"X"*207)
            directory = root/"cards"/"slot-01"
            directory.mkdir(parents=True)
            try:
                (directory/"card.bin").symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            store = CardStore(root/"cards")
            with self.assertRaises(ValueError):
                store.write(1, b"A"*207)
            self.assertEqual(outside.read_bytes(), b"X"*207)


if __name__ == "__main__":
    unittest.main()
