import json
import unittest
from unittest.mock import patch
from . import automatic_boot as a, fileless_entry as f
from .test_fileless_entry import VM, ORIGINAL, SHIM


class AutomaticBootTests(unittest.TestCase):
    def setUp(self):
        self.v=[VM(1),VM(2)]
        self.events=[];self.disposed=[];self.resumed=[]
        for v in self.v:
            v.m.clear();v.close=lambda:None
        for target in (f,a.entry):
            p=patch.object(target,'process_identity',side_effect=lambda pid:('generation',pid))
            p.start();self.addCleanup(p.stop)
        p=patch('research.tc4.live_rpc_handoff.process_identity',side_effect=lambda pid:('generation',pid))
        p.start();self.addCleanup(p.stop)
        self.relay=patch.object(f,'run',return_value={'ok':True}).start()
        self.addCleanup(patch.stopall)

    def cabinets(self):
        def resume(i,v):
            self.assertTrue(all(x.block(f.ENTRY,len(SHIM))==SHIM for x in self.v))
            self.resumed.append(i);v.status=0
        return [a.Cabinet(v,v.pid,lambda v=v:v.m.update(VM(v.pid).m),
                          lambda i=i,v=v:resume(i,v),lambda i=i:self.disposed.append(i))
                for i,v in enumerate(self.v)]
    def run_pair(self,cabs):
        return a.run_pair(cabs,ORIGINAL,SHIM,1,max_steps=2,settle=.001,
                          emit=lambda s,**_:self.events.append(json.loads(s)))
    def test_full_handoff(self):
        self.assertEqual(self.run_pair(self.cabinets()),{'ok':True})
        self.assertEqual(sorted(self.resumed),[0,1]);self.assertEqual(self.disposed,[0,1])
        peers=self.relay.call_args.args[0]
        self.assertEqual([p.epoch for p in peers],[1,1])
        self.assertTrue(all(len(v.writes)==1 for v in self.v))
        self.assertIn('relay_handoff',[e['event'] for e in self.events])
    def test_missed_window_disposes_without_writes(self):
        cs=self.cabinets();c=cs[1]
        cs[1]=a.Cabinet(c.client,c.pid,lambda:None,c.resume,c.dispose)
        with self.assertRaisesRegex(RuntimeError,'step bound'):self.run_pair(cs)
        self.assertFalse(any(v.writes for v in self.v));self.assertFalse(self.resumed)
        self.assertEqual(self.disposed,[0,1]);self.relay.assert_not_called()
    def test_uncertain_install_never_resumes(self):
        self.v[1].fail=True
        with self.assertRaises(OSError):self.run_pair(self.cabinets())
        self.assertFalse(self.resumed);self.assertEqual(self.disposed,[0,1])
        self.relay.assert_not_called();self.assertEqual(len(self.v[1].writes),1)
    def test_resume_failure_disposes_pair(self):
        cs=self.cabinets();c=cs[1]
        def fail():raise RuntimeError('resume failed')
        cs[1]=a.Cabinet(c.client,c.pid,c.step,fail,c.dispose)
        with self.assertRaisesRegex(RuntimeError,'resume failed'):self.run_pair(cs)
        self.assertEqual(self.disposed,[0,1]);self.relay.assert_not_called()
    def test_relay_failure_disposes_pair(self):
        self.relay.side_effect=OSError('relay lost')
        with self.assertRaisesRegex(OSError,'relay lost'):self.run_pair(self.cabinets())
        self.assertEqual(self.disposed,[0,1]);self.assertEqual(self.events[-2]['phase'],'relay')
    def test_stale_completion_refused(self):
        cs=self.cabinets();c=cs[1]
        def stale():
            c.resume();ctx,_=next(iter(f.CONTEXTS.values()))
            c.client.m[ctx+f.MB_OFFSET+4]=1
        cs[1]=a.Cabinet(c.client,c.pid,c.step,stale,c.dispose)
        with self.assertRaisesRegex(RuntimeError,'fresh handoff'):self.run_pair(cs)
        self.assertEqual(self.disposed,[0,1]);self.relay.assert_not_called()


class QualificationTests(unittest.TestCase):
    def test_healthy_link_sample_requires_both_roles_and_traffic(self):
        from .live_rpc_handoff import linked_sample
        sample={'states':[{'role':0,'link':3,'error':0},{'role':1,'link':3,'error':0}],
                'sent':[1,1],'received':[1,1]}
        self.assertTrue(linked_sample(sample))
        for field,value in [('role',0),('link',2),('error',1)]:
            wrong=dict(sample,states=[sample['states'][0],dict(sample['states'][1],**{field:value})])
            self.assertFalse(linked_sample(wrong))
        self.assertFalse(linked_sample(dict(sample,received=[1,0])))
        self.assertFalse(linked_sample(dict(sample,states=[None,sample['states'][1]])))
