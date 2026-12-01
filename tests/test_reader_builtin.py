"""Bundled Python C1231LR socket model: no YACardEmu or compiler is needed."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from adapters.reader.c1231lr import C1231LR, ACK, ENQ, NACK, frame


def request(cmd, extra=b''):
    content = bytes([cmd, 0, 0, 0]) + extra
    count = len(content) + 2
    body = bytes((count,)) + content + b'\x03'
    check = 0
    for b in body:
        check ^= b
    return b'\x02' + body + bytes((check,))


class BuiltinCardModelTests(unittest.TestCase):
    def test_two_cards_original_status_bytes_and_preserve_existing(self):
        with tempfile.TemporaryDirectory() as td:
            directory=Path(td)
            model=C1231LR(directory)
            self.assertEqual(model.request(request(0x10,b'\x31')),bytes([ACK]))
            self.assertEqual(model.request(bytes([ENQ])),bytes.fromhex('0206103030300325'))
            payload=bytes(range(69))
            for card in range(2):
                for _ in range(2):
                    self.assertEqual(model.request(request(0xB0,b'\x31')),bytes([ACK]))
                    self.assertEqual(model.request(b'\x05'),bytes.fromhex('0206b03130300384'))
                self.assertEqual(model.request(request(0x53,b'010'+payload)),bytes([ACK]))
                self.assertEqual(model.request(b'\x05'),frame(0x53,0x31))
                self.assertEqual(model.request(request(0x33,b'010')),bytes([ACK]))
                self.assertEqual(model.request(b'\x05'),frame(0x33,0x31,data=payload))
                self.assertEqual(model.request(request(0x80)),bytes([ACK]))
                self.assertEqual([model.request(b'\x05')[2] for _ in range(6)],[0x80]*6)
                name='card.bin' if card==0 else 'card.bin.1'
                self.assertEqual((directory/name).read_bytes(),payload)
            self.assertEqual(sorted(x.name for x in directory.iterdir()),['card.bin','card.bin.1'])
            model.close()
            self.assertEqual((directory/'card.bin').read_bytes(),payload)

    def test_bad_checksum_never_writes_a_card(self):
        with tempfile.TemporaryDirectory() as td:
            model=C1231LR(td)
            payload=request(0xB0,b'\x31')
            self.assertEqual(model.request(payload[:-1]+bytes([payload[-1]^1])),bytes([NACK]))
            self.assertEqual(model.request(request(0x53,b'010'+bytes(69))),bytes([ACK]))
            self.assertEqual(model.request(b'\x05')[4],0x38)
            model.close()
            self.assertFalse(list(Path(td).glob('card.bin*')))

    def test_unfinished_valid_card_is_saved_on_model_disconnect(self):
        with tempfile.TemporaryDirectory() as td:
            model=C1231LR(td)
            model.request(request(0xB0,b'\x31'))
            model.request(request(0x53,b'010'+bytes([0xaa])*69))
            model.close()
            self.assertEqual((Path(td)/'card.bin').read_bytes(),bytes([0xaa])*69)

    def test_new_card_does_not_overwrite_previous_saved_card(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            (path/'card.bin').write_bytes(b'important old card')
            model=C1231LR(path)
            model.request(request(0xB0,b'\x31'))
            model.request(request(0x53,b'010'+bytes([0xcc])*69))
            model.request(request(0x80))
            for _ in range(5):model.request(b'\x05')
            self.assertEqual((path/'card.bin').read_bytes(),b'important old card')
            self.assertEqual((path/'card.bin.1').read_bytes(),bytes([0xcc])*69)

    def test_real_local_socket_process_card_cycle(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);sock=base/'r.sock';cards=base/'cards'
            project=Path(__file__).resolve().parents[1]
            proc=subprocess.Popen([sys.executable,'-m','adapters.reader.c1231lr',str(sock),str(cards)],
                                  cwd=project,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if sock.exists():break
                    if proc.poll() is not None:
                        self.fail('reader model exited before creating socket')
                    time.sleep(.02)
                self.assertTrue(sock.exists())
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.settimeout(3);client.connect(str(sock))
                    def transfer(packet):
                        client.sendall(packet)
                        return client.recv(1024)
                    self.assertEqual(transfer(request(0x10,b'\x31')),bytes([ACK]))
                    self.assertEqual(transfer(b'\x05'),frame(0x10))
                    self.assertEqual(transfer(request(0xB0,b'\x31')),bytes([ACK]))
                    self.assertEqual(transfer(b'\x05'),frame(0xB0,0x31))
                    data=bytes([0xa5])*69
                    self.assertEqual(transfer(request(0x53,b'010'+data)),bytes([ACK]))
                    self.assertEqual(transfer(request(0x33,b'010')),bytes([ACK]))
                    self.assertEqual(transfer(b'\x05'),frame(0x33,0x31,data=data))
                    self.assertEqual(transfer(request(0x80)),bytes([ACK]))
                    for _ in range(5):transfer(b'\x05')
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode,0)
                self.assertEqual((cards/'card.bin').read_bytes(),data)
            finally:
                if proc.poll() is None:
                    proc.terminate();proc.wait(timeout=5)

if __name__=='__main__':unittest.main()
