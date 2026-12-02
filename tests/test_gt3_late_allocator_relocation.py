"""Synthetic and original-metadata regression for the fileless late-bootstrap path."""
import unittest

from research.gt3.late_allocator_relocation import (
    HEAP_START, HEAP_END, GLOBAL_VPTR, ALLOCATED, SIZE,
    LateAllocationRejected, audit_native_snapshot, audit_arcade_cycle,
    build_relocated_adapter)

POINTER = 0x009C4100
ARCADE = POINTER+SIZE+0x40


def fixture(arcade=True):
    # Synthetic complete address-ordered chain; no copied game executable/data.
    hdr = POINTER-16
    end = POINTER+SIZE
    rows = [[HEAP_START, hdr, 0, 0], [hdr,end,ALLOCATED,ALLOCATED]]
    allocations = [[POINTER,SIZE]]
    if arcade:
        rows += [[end,ARCADE-16,0,0],
                 [ARCADE-16,ARCADE+0x380000,ALLOCATED,ALLOCATED]]
        allocations += [[ARCADE,0x380000]]
        tail=ARCADE+0x380000
    else:
        tail=end
    rows += [[tail,HEAP_END,0,0]]
    return {'object':[hex(HEAP_START),hex(HEAP_END),hex(HEAP_START),hex(tail),
                      '0x0',hex(GLOBAL_VPTR)],'blocks':rows,'n':len(rows),
            'alloc':[[hex(ptr),n] for ptr,n in allocations],
            'free':[[hex(a+16),b-a-16] for a,b,pf,nf in rows if pf!=ALLOCATED],
            '32k':[[hex(POINTER),SIZE]],'errors':[]}


class LateAllocatorRelocationTests(unittest.TestCase):
    def test_owned_native_header_verified(self):
        report=audit_native_snapshot(fixture(),POINTER)
        self.assertEqual(report['bytes'],SIZE)
        self.assertFalse(report['safe_to_install'])
        self.assertEqual(report['header'],f'0x{POINTER-16:08x}')

    def test_arcade_reentry_not_menu_owned(self):
        result=audit_arcade_cycle(fixture(),fixture(False),fixture(),pointer=POINTER,
                                  arcade_backing=ARCADE)
        self.assertTrue(result['persistent_native_block_survives_one_arcade_cycle'])
        self.assertFalse(result['no_pnach_bootstrap_qualified'])

    def test_disallow_using_arcade_menu_subheap(self):
        with self.assertRaises(LateAllocationRejected):
            audit_arcade_cycle(fixture(),fixture(False),fixture(),pointer=POINTER,
                                arcade_backing=POINTER)

    def test_all_wrong_native_headers_rejected(self):
        variants=[]
        x=fixture();x['blocks'][1][2]=0;variants.append(x)
        x=fixture();x['blocks'][1][3]=0;variants.append(x)
        x=fixture();x['blocks'][1][1]-=16;variants.append(x)
        x=fixture();x['object'][0]=hex(HEAP_START+16);variants.append(x)
        x=fixture();x['errors']=['torn snapshot'];variants.append(x)
        x=fixture();x['alloc']=[];variants.append(x)
        x=fixture();x['32k']=[];variants.append(x)
        x=fixture();x['n']+=1;variants.append(x)
        for x in variants:
            with self.subTest(mutant=x),self.assertRaises(LateAllocationRejected):
                audit_native_snapshot(x,POINTER)

    def test_invalid_pointer_rejected(self):
        for ptr in (POINTER+4,0x004B2C00,HEAP_END,HEAP_END-SIZE+4):
            with self.subTest(ptr=hex(ptr)),self.assertRaises(LateAllocationRejected):
                audit_native_snapshot(fixture(),ptr)

    def test_bad_arcade_cycle_rejected(self):
        with self.assertRaises(LateAllocationRejected):
            audit_arcade_cycle(fixture(),fixture(),fixture(),pointer=POINTER,
                                arcade_backing=ARCADE)

    def test_relocated_adapter_builds_two_distinct_native_owned_addresses(self):
        plans=[build_relocated_adapter(ptr) for ptr in (POINTER,0x0098EF00)]
        self.assertEqual([len(p['hooks']) for p in plans],[13,13])
        self.assertTrue(all(p['adapter_bytes']==1792 for p in plans))
        self.assertNotEqual(plans[0]['adapter_sha256'],plans[1]['adapter_sha256'])
        for p in plans:
            self.assertFalse(p['safe_to_install'] or p['guest_transaction_relocated'])
            self.assertEqual(p['preserved_early_binding'],'0x00102ac8')
            self.assertEqual(int(p['mailbox'],16),int(p['arena_base'],16)+0x1000)
            self.assertEqual(int(p['stack'],16),int(p['arena_base'],16)+0x3000)
            self.assertNotIn(0x00102ac8,{a for a,_,_ in p['hooks']})

    def test_relocated_invalid_pointer_rejected(self):
        for ptr in (POINTER+16,0x00100000,HEAP_END):
            with self.subTest(ptr=hex(ptr)),self.assertRaises(LateAllocationRejected):
                build_relocated_adapter(ptr)

if __name__=='__main__':unittest.main()
