# SPDX-License-Identifier: GPL-3.0-only
"""Original C1231LR track operations with explicit Cobra hardware lifecycle."""
import pathlib,socket,subprocess,tempfile,time,hashlib,unittest
ROOT=pathlib.Path(__file__).parent

def frame(command,body):
    data=bytearray(b'\x02'+bytes([len(body)+3,command])+body+b'\x03\x00')
    checksum=0
    for v in data[1:-1]:checksum^=v
    data[-1]=checksum
    return bytes(data)

class DeviceCycle(unittest.TestCase):
 def test_two_cobra_cycles_no_hidden_poll_or_status_rewrite(self):
    with tempfile.TemporaryDirectory(prefix='pine-cobra-lr-') as d:
      directory=pathlib.Path(d);sock=directory/'reader.sock'
      with (directory/'model.log').open('w') as log:
       p=subprocess.Popen([str(ROOT/'reader_socket_cobra_lifecycle'),str(sock),d],stdout=log,stderr=subprocess.STDOUT)
       try:
        for _ in range(100):
         if sock.exists():break
         time.sleep(.02)
        self.assertTrue(sock.exists())
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
         s.settimeout(2);s.connect(str(sock))
         def tx(data):
          s.sendall(data)
          out=s.recv(256)
          return out
         self.assertEqual(tx(frame(0x10,b'\x00\x00\x00\x31')),b'\x06')
         self.assertEqual(tx(b'\x05'),frame(0x10,b'\x30\x30\x30'))
         for _ in range(2):
          payload=bytes.fromhex('aa55ff00')*17+b'\xaa'
          for _ in range(2):
           self.assertEqual(tx(frame(0xB0,b'\x00\x00\x00\x31')),b'\x06')
           self.assertEqual(tx(b'\x05'),frame(0xB0,b'\x31\x30\x30'))
          self.assertEqual(tx(frame(0x53,b'\x00\x00\x00\x30\x31\x30'+payload)),b'\x06')
          self.assertEqual(tx(b'\x05'),frame(0x53,b'\x31\x30\x30'))
          self.assertEqual(tx(frame(0x33,b'\x00\x00\x00\x30\x31\x30')),b'\x06')
          self.assertEqual(tx(b'\x05'),frame(0x33,b'\x31\x30\x30'+payload))
          self.assertEqual(tx(frame(0x80,b'\x00\x00\x00')),b'\x06')
          enq=[]
          for _ in range(6):enq.append(tx(b'\x05'))
          self.assertTrue(all(x[0]==2 and x[2]==0x80 for x in enq))
         files=list(directory.glob('card.bin*'))
         cards=[x for x in files if x.is_file()]
         self.assertGreaterEqual(len(cards),2)
         for f in cards[:2]:
          self.assertEqual(f.read_bytes(),payload)
       finally:
        p.terminate();p.wait(timeout=3)
      text=(directory/'model.log').read_text()
      self.assertNotIn('INTERNAL_',text)
      self.assertNotIn('ADAPTED_',text)
      self.assertGreaterEqual(text.count('COBRA_DEVICE_CARD_READ_COMPLETED bytes=69'),2)

if __name__=='__main__':unittest.main()
