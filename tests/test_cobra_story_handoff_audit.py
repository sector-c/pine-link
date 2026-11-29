import json
import unittest
from tools.audit_cobra_story_handoff import audit


def line(event,**rest):
    return json.dumps({'event':event,**rest})


class HandoffTests(unittest.TestCase):
    def test_source_is_opposite_destination_and_no_payload_leak(self):
        original=bytes([0]*7+[0x4c,1,0,0,89,0,0])
        rows=[line('publish',t=9.2,pcb=2,source_payload=original.hex()),
              line('publish',t=9.4,pcb=2,source_payload=original.hex()),
              line('publish',t=9.5,pcb=1,source_payload=bytes([0]*7+[0x4c,1,0,0,86,0,0]).hex())]
        result=audit(rows)
        self.assertEqual(result['phase89_transmitted_by_source'],{'1':9.2,'2':None})
        self.assertNotIn('source_payload',str(result))
        self.assertEqual(result['original_control_phases_by_source'],{'1':[89],'2':[86]})

    def test_game_handoff_mismatch_and_summary(self):
        row=lambda pcb,l,p:{'pcb':pcb,'local':{'phase':l},'peer':{'phase':p}}
        data=audit([line('native_phase',t=90.5,records=[row(1,-1,89),row(2,89,86)]),
                    line('sample',t=90.7,states_now=[0x600,0x302]),
                    line('summary',t=91,accepted=[40,40])])
        self.assertEqual(data['observed_stuck_handoff_samples'],1)
        self.assertEqual(data['stuck_handoff_first'],(90.5,1,2))
        self.assertTrue(data['bounded_summary_present'])
        self.assertEqual(data['transport_states_by_destination']['2'],{'0x300':1})

    def test_incomplete_and_unrelated_samples_not_passed(self):
        data=audit([line('native_phase',t=2,records=[{'pcb':1,'error':'read'},{}]),
                    line('stop',t=3,error='PINE disconnected')])
        self.assertEqual(data['observed_stuck_handoff_samples'],0)
        self.assertFalse(data['bounded_summary_present'])
        self.assertEqual(data['relay_stop_error'],'PINE disconnected')

if __name__=='__main__': unittest.main()
