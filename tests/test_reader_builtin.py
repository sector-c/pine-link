"""Bundled Python C1231LR socket model: no YACardEmu or compiler is needed."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from adapters.reader.c1231lr import C1231LR, ACK, ENQ, NACK, frame
from adapters.reader.loopback import new_secret, read_port, connect_reader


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
                self.assertEqual(model.request(b'\x05'),frame(0x33,0x31,state=0x33))
                self.assertEqual(model.request(b'\x05'),frame(0x33,0x31,data=payload))
                self.assertEqual(model.request(request(0x80)),bytes([ACK]))
                self.assertEqual([model.request(b'\x05')[2] for _ in range(6)],[0x80]*6)
                name='card.bin.1' if card==0 else 'card.bin.2'
                self.assertEqual((directory/name).read_bytes(),payload)
            self.assertEqual(sorted(x.name for x in directory.iterdir() if x.name.startswith('card.bin')),['card.bin','card.bin.1','card.bin.2'])
            model.close()
            self.assertEqual((directory/'card.bin').read_bytes(),b'')
            self.assertEqual((directory/'card.bin.1').read_bytes(),payload)

    def test_blank_card_insert_reports_running_before_read_error(self):
        # Regression for Cobra EX CHECK CARD DATA / PLEASE INSERT CARD.
        for selected in (None, 'blank'):
            with self.subTest(selected=selected), tempfile.TemporaryDirectory() as td:
                model=C1231LR(td, selected_card=selected)
                self.assertEqual(model.request(request(0x33,b'010')), bytes([ACK]))
                self.assertEqual(model.request(bytes([ENQ])), frame(0x33,0x30,state=0x33))
                for _ in range(4):
                    self.assertEqual(model.request(bytes([ENQ])), frame(0x33,0x30,state=0x34))
                (Path(td)/'insert_card.request').write_text('blank\n', encoding='ascii')
                self.assertEqual(model.request(bytes([ENQ])), frame(0x33,0x31,state=0x33))
                self.assertEqual(model.request(bytes([ENQ])), frame(0x33,0x31,error=0x31,state=0x33))
                self.assertEqual(model.request(bytes([ENQ])), frame(0x33,0x31,error=0x31,state=0x30))
                self.assertEqual((Path(td)/'card.bin').read_bytes(), b'')
                self.assertFalse(list(Path(td).glob('card.bin.[0-9]*')))
                model.close()

    def test_registered_inventory_does_not_auto_insert_blank(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            (path/'card.bin.1').write_bytes(b'R'*69)
            model=C1231LR(path)
            model.request(request(0x33,b'010'))
            self.assertEqual(model.request(bytes([ENQ])),frame(0x33,0x30,state=0x33))
            for _ in range(3):
                self.assertEqual(model.request(bytes([ENQ])),frame(0x33,0x30,state=0x34))
            self.assertTrue(model.insert_existing_card('card.bin.1'))
            self.assertEqual(model.request(bytes([ENQ])),frame(0x33,0x31,state=0x33))
            self.assertEqual(model.request(bytes([ENQ])),frame(0x33,0x31,data=b'R'*69))
            model.close()

    def test_bad_checksum_never_writes_a_card(self):
        with tempfile.TemporaryDirectory() as td:
            model=C1231LR(td)
            payload=request(0xB0,b'\x31')
            self.assertEqual(model.request(payload[:-1]+bytes([payload[-1]^1])),bytes([NACK]))
            self.assertEqual(model.request(request(0x53,b'010'+bytes(69))),bytes([ACK]))
            self.assertEqual(model.request(b'\x05')[4],0x38)
            model.close()
            self.assertFalse(list(Path(td).glob('card.bin.[0-9]*')))

    def test_unfinished_valid_card_is_saved_on_model_disconnect(self):
        with tempfile.TemporaryDirectory() as td:
            model=C1231LR(td)
            model.request(request(0xB0,b'\x31'))
            model.request(request(0x53,b'010'+bytes([0xaa])*69))
            model.close()
            self.assertEqual((Path(td)/'card.bin.1').read_bytes(),bytes([0xaa])*69)

    def test_new_card_does_not_overwrite_previous_saved_card(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)
            (path/'card.bin').write_bytes(b'I'*69)
            model=C1231LR(path)
            model.request(request(0xB0,b'\x31'))
            model.request(request(0x53,b'010'+bytes([0xcc])*69))
            model.request(request(0x80))
            for _ in range(5):model.request(b'\x05')
            self.assertEqual((path/'card.bin').read_bytes(),b'')
            self.assertEqual((path/'card.bin.1').read_bytes(),b'I'*69)
            self.assertEqual((path/'card.bin.2').read_bytes(),bytes([0xcc])*69)

    def test_real_tcp_process_card_cycle_no_afunix(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); sock=base/'unused.sock'; cards=base/'cards'
            portfile=base/'reader.port'; tokenfile=base/'reader.secret'
            new_secret(tokenfile)
            project=Path(__file__).resolve().parents[1]
            proc=subprocess.Popen([sys.executable, '-m', 'adapters.reader.c1231lr',
                                   str(sock), str(cards), '--tcp-ready-file', str(portfile),
                                   '--auth-file', str(tokenfile)],
                                  cwd=project, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if portfile.exists():break
                    if proc.poll() is not None:
                        self.fail('TCP reader died before listening')
                    time.sleep(.02)
                self.assertTrue(portfile.exists())
                with connect_reader(read_port(portfile), tokenfile) as client:
                    client.settimeout(3)
                    def transfer(packet):
                        client.sendall(packet)
                        return client.recv(1024)
                    data=bytes([0x93])*69
                    self.assertEqual(transfer(request(0x10,b'\x31')),bytes([ACK]))
                    self.assertEqual(transfer(b'\x05'),frame(0x10))
                    self.assertEqual(transfer(request(0xB0,b'\x31')),bytes([ACK]))
                    self.assertEqual(transfer(request(0x53,b'010'+data)),bytes([ACK]))
                    self.assertEqual(transfer(request(0x33,b'010')),bytes([ACK]))
                    self.assertEqual(transfer(b'\x05'),frame(0x33,0x31,state=0x33))
                    self.assertEqual(transfer(b'\x05'),frame(0x33,0x31,data=data))
                    self.assertEqual(transfer(request(0x80)),bytes([ACK]))
                    for _ in range(5): transfer(b'\x05')
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode,0)
                self.assertEqual((cards/'card.bin.1').read_bytes(),data)
            finally:
                if proc.poll() is None:
                    proc.terminate(); proc.wait(timeout=5)

    def test_tcp_client_cannot_authenticate_with_wrong_secret(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); portfile=base/'reader.port'; secretfile=base/'reader.secret'
            wrong=base/'wrong.secret'
            new_secret(secretfile);new_secret(wrong)
            project=Path(__file__).resolve().parents[1]
            proc=subprocess.Popen([sys.executable,'-m','adapters.reader.c1231lr',
                                   str(base/'unused.sock'),str(base/'cards'),
                                   '--tcp-ready-file',str(portfile),'--auth-file',str(secretfile)],
                                  cwd=project,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if portfile.exists():break
                    time.sleep(.02)
                self.assertTrue(portfile.exists())
                with self.assertRaises(ConnectionError):
                    connect_reader(read_port(portfile),wrong)
                with connect_reader(read_port(portfile),secretfile) as client:
                    client.settimeout(3)
                    client.sendall(request(0x10,b'\x31'))
                    self.assertEqual(client.recv(1024),bytes([ACK]))
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode,0)
            finally:
                if proc.poll() is None:
                    proc.terminate(); proc.wait(timeout=5)

    @unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'Python build lacks AF_UNIX')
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
                    self.assertEqual(transfer(b'\x05'),frame(0x33,0x31,state=0x33))
                    self.assertEqual(transfer(b'\x05'),frame(0x33,0x31,data=data))
                    self.assertEqual(transfer(request(0x80)),bytes([ACK]))
                    for _ in range(5):transfer(b'\x05')
                proc.wait(timeout=5)
                self.assertEqual(proc.returncode,0)
                self.assertEqual((cards/'card.bin.1').read_bytes(),data)
            finally:
                if proc.poll() is None:
                    proc.terminate();proc.wait(timeout=5)


    def test_reserved_blank_and_selected_player_rewrite_preserve_backup(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            original = bytes(range(69))
            updated = bytes([0x42]) * 69
            (path/'card.bin.1').write_bytes(original)
            model = C1231LR(path, selected_card='card.bin.1')
            self.assertEqual((path/'card.bin').read_bytes(), b'')
            model.request(request(0x33, b'010'))
            self.assertTrue(model.insert_existing_card('card.bin.1'))
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, state=0x33))
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, data=original))
            model.request(request(0x53, b'010'+updated))
            model.request(request(0x80))
            for _ in range(5):
                model.request(b'\x05')
            self.assertEqual((path/'card.bin.1').read_bytes(), updated)
            self.assertEqual((path/'card.bin.1.bak').read_bytes(), original)
            self.assertFalse((path/'card.bin.2').exists())
            model.request(request(0x33, b'010'))
            self.assertTrue(model.insert_existing_card('card.bin.1'))
            model.request(b'\x05')
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, data=updated))
            model.close()

    def test_blank_template_issues_next_number_and_selects_new_player(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            model = C1231LR(path, selected_card='blank')
            self.assertEqual((path/'card.bin').stat().st_size, 0)
            model.request(request(0xB0, b'1'))
            new = bytes([0x29]) * 69
            model.request(request(0x53, b'010' + new))
            model.request(request(0x80))
            for _ in range(5):
                model.request(b'\x05')
            self.assertEqual(model.selected_card, 'card.bin.1')
            self.assertEqual((path/'card.bin.1').read_bytes(), new)
            model.request(request(0x33, b'010'))
            self.assertTrue(model.insert_existing_card('card.bin.1'))
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, state=0x33))
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, data=new))

    def test_runtime_selection_marker_changes_next_card_only_when_safe(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            a, b = b'A'*69, b'B'*69
            (path/'card.bin.1').write_bytes(a)
            (path/'card.bin.2').write_bytes(b)
            model = C1231LR(path, selected_card='card.bin.1')
            (path/'select_card.request').write_text('card.bin.2', encoding='ascii')
            model.request(b'\x05')  # idle ENQ consumes the GUI selection
            self.assertEqual(model.selected_card, 'card.bin.2')
            model.request(request(0x33, b'010'))
            self.assertTrue(model.insert_existing_card('card.bin.2'))
            model.request(b'\x05')
            self.assertEqual(model.request(b'\x05'), frame(0x33, 0x31, data=b))
            (path/'select_card.request').write_text('card.bin.1', encoding='ascii')
            model.request(b'\x05')  # inserted card remains in the head
            self.assertEqual(model.selected_card, 'card.bin.2')
            self.assertTrue((path/'select_card.request').exists())
            model.request(request(0x80))
            for _ in range(5):
                model.request(b'\x05')
            model.request(b'\x05')
            self.assertEqual(model.selected_card, 'card.bin.1')
            self.assertFalse((path/'select_card.request').exists())

    def test_migrate_old_card_bin_without_overwriting_player_files(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            (path/'card.bin').write_bytes(b'L'*69)
            (path/'card.bin.1').write_bytes(b'P'*69)
            model = C1231LR(path)
            self.assertEqual((path/'card.bin').stat().st_size, 0)
            self.assertEqual((path/'card.bin.1').read_bytes(), b'P'*69)
            self.assertEqual((path/'card.bin.2').read_bytes(), b'L'*69)
            model.close()
            another = C1231LR(path)
            another.close()
            self.assertEqual(sorted(p.name for p in path.iterdir()),
                             ['card.bin','card.bin.1','card.bin.2'])


    def test_manual_research_insertion_keeps_source_and_new_write_separate(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            old = b'R'*69
            new = b'S'*69
            (folder/'card.bin.1').write_bytes(old)
            model = C1231LR(folder)  # no opted-in managed player selection
            model.request(request(0x33, b'010'))
            self.assertTrue(model.insert_existing_card('card.bin.1'))
            model.request(b'\x05')
            model.request(b'\x05')
            model.request(request(0x53, b'010'+new))
            model.request(request(0x80))
            for _ in range(5):
                model.request(b'\x05')
            model.close()
            self.assertEqual((folder/'card.bin.1').read_bytes(), old)
            self.assertEqual((folder/'card.bin.2').read_bytes(), new)
            self.assertFalse((folder/'card.bin.1.bak').exists())

    def test_invalid_legacy_card_fails_closed_without_replacement(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            (path/'card.bin').write_bytes(b'corrupt legacy')
            with self.assertRaises(ValueError):
                C1231LR(path)
            self.assertEqual((path/'card.bin').read_bytes(), b'corrupt legacy')

if __name__=='__main__':unittest.main()
