import copy
import hashlib
import json
import unittest
from tools.verify_cobra_continuous_trace import verify


def pub(i=1, counter=40, peer=40, seq=12, expected=12, repeated=False, time=0.1):
    source=b'J1'+((peer+1)&65535).to_bytes(2,'big')+bytes([3,13,seq,0,0,0])
    return dict(event='publish',t=time,pcb=i,counter=counter,source_counter=peer,
                source_payload=source.hex(),source_bytes=len(source),source_hash=hashlib.sha256(source).hexdigest(),
                mode=3,state=0x600 if i==1 else 0x700,expected=expected,seq=seq,
                skew=((counter-peer+32768)&65535)-32768,repeated_confirmed_source=repeated)


def receipt(p, counter=None, time=0.2):
    src=bytes.fromhex(p['source_payload']);i=p['pcb'];counter=(p['counter']+1)&65535 if counter is None else counter
    return dict(event='receipt',t=time,pcb=i,counter=counter,advance=(counter-p['counter'])&65535,
                source_counter=int.from_bytes(src[2:4],'big'),ack=src[5],expected=(p['expected']+int(src[6]==p['expected']))&255,
                cursor=len(src)-2,mode=3,state=0x600 if i==1 else 0x700,good=32)


def terminal(pubs,accepted,expired=(0,0)):
    return dict(event='summary',t=3,published=list(pubs),accepted=list(accepted),expired=list(expired))


def audit(rows, **kwargs):
    return verify(map(json.dumps,rows),**kwargs)


class AuditTests(unittest.TestCase):
    def test_verified_with_pending(self):
        p=pub();q=pub(i=2,time=.3)
        r=audit([p,receipt(p),q,terminal((1,1),(1,0))])
        self.assertEqual(r['verified'],[1,0]);self.assertEqual(r['pending'],[2])
    def test_native_follower_rebase_and_wrap(self):
        p=pub(i=2,counter=65534,peer=65535)
        r=audit([p,receipt(p,counter=1),terminal((0,1),(0,1))])
        self.assertEqual(r['native_clock_rebases'],[0,1])
    def test_clock_ambiguous_is_not_verified(self):
        p=pub();rows=[p,receipt(p,counter=42),terminal((1,0),(1,0))]
        with self.assertRaisesRegex(ValueError,'unverified counter'):audit(rows)
        r=audit(rows,allow_ambiguous_clock=True);self.assertEqual(r['verified'],[0,0]);self.assertEqual(r['clock_ambiguous'],[1,0])
    def test_confirmed_repeat_and_limit(self):
        p=pub();q=pub(counter=41,expected=13,repeated=True,time=.3);r=pub(counter=42,expected=13,repeated=True,time=.5)
        rows=[p,receipt(p),q,receipt(q,time=.4),r,receipt(r,time=.6)]
        self.assertEqual(audit(rows+[terminal((3,0),(3,0))])['confirmed_repeat_publications'],[2,0])
        with self.assertRaisesRegex(ValueError,'repeat limit'):audit(rows+[pub(counter=43,expected=13,repeated=True,time=.7)])
    def test_pending_overlap_and_expired_repeat_rejected(self):
        p=pub();q=pub(counter=41,expected=12,repeated=True,time=.3)
        with self.assertRaisesRegex(ValueError,'overlapping'):audit([p,q])
        e=dict(event='expired',t=.2,pcb=1,counter=41,advance=1,source_counter=41,state=0x602)
        with self.assertRaisesRegex(ValueError,'unconfirmed'):audit([p,e,q])
    def test_corruption_detected(self):
        p=pub();r=receipt(p)
        for key,value in [('ack',2),('expected',9),('cursor',0),('mode',2),('state',0x602)]:
            with self.subTest(key=key),self.assertRaises(ValueError):audit([p,dict(r,**{key:value}),terminal((1,0),(1,0))])
        with self.assertRaisesRegex(ValueError,'hash'):audit([dict(p,source_hash='bad')])
    def test_terminal_and_totals(self):
        with self.assertRaisesRegex(ValueError,'missing terminal'):audit([pub()])
        with self.assertRaisesRegex(ValueError,'totals'):audit([pub(),terminal((0,0),(0,0))])
