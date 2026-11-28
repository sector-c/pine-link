"""Offline-only GT3 USA 1.10 complete 14-word i.LINK integration manifest.

Routes seven CallRpc and four CheckStatRpc driver sites to the relocated
adapter; rewrites two original PFWE callback-address words and the
original driver binding JAL through native_bind. This file never writes RAM,
resumes an emulator, or authorizes production installation or native free.
"""
import argparse
import json
from pathlib import Path

from research.gt3.hook_audit import AuditRejected, _jal, _original_word
from research.gt3.reloc_hooks import guest_symbols, proposed_rpc_hooks
from research.gt3.late_worker_plan import audited_late_entry
from research.gt3.paused_pfim_bridge import PFIM_REAL_SITES

INTEGRATION = {
    'native callback ignore hi': (0x0026e4f4, 0x3c060027),
    'native callback ignore lo': (0x0026e50c, 0x24c6e5c0),
    'start native callback worker after binding': (0x00102ac8, 0x0c09b94c),
}


def integration_plan(elf, stock_plan, *, worker_entry='original-bind'):
    if worker_entry not in ('original-bind','late-pfim'):
        raise AuditRejected('unsupported GT3 worker entry strategy')
    report = proposed_rpc_hooks(elf, stock_plan)
    syms = guest_symbols(elf)
    cb, bind = syms['native_ignore'], syms['native_bind']
    if cb % 4 or bind % 4:
        raise AuditRejected('unaligned relocated EE entry')
    high = (cb + 0x8000) >> 16
    if high > 0xffff:
        raise AuditRejected('native callback address unrepresentable')
    replacements = {
        'native callback ignore hi': 0x3c060000 | high,
        'native callback ignore lo': 0x24c60000 | (cb & 0xffff),
        'start native callback worker after binding': _jal(bind, 0x00102ac8),
    }
    hooks = [dict(x, reason=x['symbol']) for x in report['scoped_rpc_hooks']]
    if worker_entry == 'late-pfim':
        base = int(report['guest_base'],16)
        late = audited_late_entry(elf,base=base,mailbox=base+0x1000)
        for row in hooks:
            addr=int(row['address'],16)
            if addr in PFIM_REAL_SITES:
                row['proposed'] = f'0x{_jal(late,addr):08x}'
    for name, (addr, old) in INTEGRATION.items():
        rows = [x for x in stock_plan['changes'] if x.get('reason') == name]
        if len(rows) != 1 or (_original_word(rows[0],'address'),
                              _original_word(rows[0],'original')) != (addr,old):
            raise AuditRejected(f'wrong original GT3 integration site: {name}')
        if replacements[name] == old:
            raise AuditRejected('native binding/callback hook is a no-op')
        hooks.append({'address':f'0x{addr:08x}',
                      'original':f'0x{old:08x}',
                      'proposed':f'0x{replacements[name]:08x}',
                      'reason':name})
    if len(hooks) != 14 or len({h['address'] for h in hooks}) != 14:
        raise AuditRejected('expected exactly fourteen original EE integration words')
    return {'scope':'OFFLINE GT3 USA 1.10 experimental, no writes or hot free',
            'guest_base':report['guest_base'], 'worker_entry':worker_entry,
            'guest_symbols':report['guest_symbols'],
            'hooks':hooks,
            'callrpc_count':7,
            'checkstat_count':4,
            'callback_suppression_count':2,
            'worker_binding_count':1,
            'safe_to_install':False,
            'native_memory_free_authorized':False,
            'verified_in_game':False,
            'actual_multiplayer_verified':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('elf',type=Path)
    p.add_argument('--plan',type=Path,
                   default=Path(__file__).with_name('native-patch-plan.json'))
    a=p.parse_args()
    print(json.dumps(integration_plan(a.elf.read_bytes(),
                                      json.loads(a.plan.read_text())),indent=2))


if __name__=='__main__':
    main()
