import hashlib
import json
import unittest
from tools.verify_cobra_startup_trace import verify


def publish(pcb=1, mode=2, t=.1):
    source=b'J1\x00\x29'+bytes([mode,13,12,0,0,0])
    return dict(event='publish',t=t,pcb=pcb,counter=40,source_counter=40,
                source_payload=source.hex(),source_bytes=len(source),source_hash=hashlib.sha256(source).hexdigest(),
                mode=mode,state=0x200 if pcb==1 else 0x300,expected=12,seq=12,
                skew=0,repeated_confirmed_source=False)


def receipt(pcb=1,mode=2,t=.2):
    return dict(event='receipt',phase='handshake' if mode==2 else 'dispatch',t=t,pcb=pcb,
                counter=41,source_counter=41,advance=1,ack=13,expected=13,
                cursor=7 if mode==2 else 8,mode=mode,state=0x200 if pcb==1 else 0x300,
                good=1 if mode==2 else 32)


def audit(rows,accepted=(1,0),published=(1,0)):
    rows=rows+[dict(event='summary',t=1,published=list(published),accepted=list(accepted),expired=[0,0])]
    return verify(map(json.dumps,rows),'jp')


class StartupTraceTests(unittest.TestCase):
    def test_mode2_header_is_not_dispatch(self):
        r=audit([publish(),receipt()]);self.assertEqual(r['handshake'],[1,0]);self.assertEqual(r['dispatch'],[0,0])
    def test_transition_dispatch(self):
        r=audit([publish(),receipt(mode=3)]);self.assertEqual(r['dispatch'],[1,0])
    def test_both_roles(self):
        r=audit([publish(),receipt(),publish(pcb=2,t=.3),receipt(pcb=2,t=.4)],(1,1),(1,1));self.assertEqual(r['verified'],[1,1])
    def test_bad_cursor_and_good_count(self):
        for field,value in [('cursor',8),('good',32),('ack',0)]:
            with self.assertRaises(ValueError):audit([publish(),dict(receipt(),**{field:value})])
    def test_pending_excluded(self):
        r=audit([publish()],(0,0));self.assertEqual(r['verified'],[0,0]);self.assertEqual(r['pending'],[1])
