"""Strict data-only protocol registry. No guest-directed imports or execution."""
import json
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from engines.contract import capabilities_for, validate_declaration
from reader_permissions import parse_reader_permission

EE_SIZE = 0x02000000
MAX_FILE = 128 * 1024
SUPPORTED_ENGINES = frozenset({'ee-ring-relay-v1'})


def require(ok, message):
    if not ok:
        raise ValueError(message)


def keys(obj, expected, where):
    require(isinstance(obj, dict) and set(obj) == set(expected.split()), f'{where}: missing or unknown fields')


def integer(v, lo, hi, where):
    require(type(v) is int and lo <= v <= hi, f'{where}: expected integer {lo}..{hi}')
    return v


def word(v, where):
    require(isinstance(v, str) and re.fullmatch(r'0x[0-9a-fA-F]{1,8}', v), f'{where}: expected hexadecimal word')
    return int(v, 16)


def address(v, where):
    a = word(v, where)
    require(a % 4 == 0 and 0 <= a <= EE_SIZE - 4, f'{where}: aligned physical EE RAM address required')
    return a


def number(v, lo, hi, where):
    require(type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi, f'{where}: invalid timing')
    return float(v)


def string(v, regex, where):
    require(isinstance(v, str) and re.fullmatch(regex, v), f'{where}: invalid string')
    return v


def no_duplicate_keys(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f'duplicate JSON key: {k}')
        result[k] = v
    return result


@dataclass(frozen=True)
class Protocol:
    path: Path
    id: str
    title: str
    identity: tuple
    engine: str
    nodes: int
    signatures: tuple
    memory: object
    packet: object
    node: object
    timing: object
    notes: object
    reader: object = None

    @property
    def capabilities(self):
        return capabilities_for(self.engine, self.nodes)


def load(path):
    path = Path(path)
    with path.open('rb') as f:
        raw = f.read(MAX_FILE + 1)
    require(len(raw) <= MAX_FILE, 'protocol file too large')
    d = json.loads(raw.decode('utf-8'), object_pairs_hook=no_duplicate_keys)
    if isinstance(d, dict) and 'capabilities' in d:
        validate_declaration(d.get('engine'), d.get('nodes'), d.pop('capabilities'))
    # This is a dedicated immutable arcade reader permission document. The
    # built-in observer still performs the actual executable fingerprinting.
    if isinstance(d, dict) and d.get('schema_version') == 5:
        keys(d, 'schema_version id title revision engine nodes peripherals', 'arcade reader protocol')
        integer(d['schema_version'], 5, 5, 'schema_version')
        title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
        require(d['engine'] == 'system2x6-observe-v1' and d['nodes'] == 2,
                'unsupported arcade reader engine')
        revision = d['revision']
        keys(revision, 'serial elf_sha256', 'arcade revision')
        from arcade_profiles import PROFILES
        serial = string(revision['serial'], r'[A-Za-z0-9]{7}', 'arcade serial').lower()
        digest = string(revision['elf_sha256'], r'[0-9a-fA-F]{64}', 'arcade digest').lower()
        protocol_id = string(d['id'], r'[a-z0-9][a-z0-9._-]{0,127}', 'id')
        matches = [a for a in PROFILES if a.id == protocol_id and
                   a.serial == serial and a.elf_sha256 == digest]
        require(len(matches) == 1, 'arcade reader must match one trusted executable fingerprint')
        identity = ('arcade', serial, protocol_id, digest)
        reader = parse_reader_permission(d['peripherals'], identity=identity, engine=d['engine'])
        empty = MappingProxyType({})
        return Protocol(path, protocol_id, title, identity, d['engine'], 2,
                        (), empty, empty, empty, empty, empty, reader)
    peripheral_declaration = d.pop('peripherals', None) if isinstance(d, dict) else None
    if isinstance(d,dict) and d.get('schema_version') == 3:
        from engines.ee_ss2_ring_relay import load_profile
        profile = load_profile(path,d)
        return replace(profile, reader=parse_reader_permission(peripheral_declaration,
                       identity=profile.identity, engine=profile.engine))
    if isinstance(d, dict) and d.get('schema_version') == 6:
        require(peripheral_declaration is None, 'RRV link profile has no peripherals')
        from engines.system246_ilsock_relay import load_profile as load_rrv
        return load_rrv(path, d)
    if isinstance(d, dict) and d.get('schema_version') == 4:
        keys(d, 'schema_version id title revision engine nodes activation', 'managed protocol')
        require(type(d['schema_version']) is int and d['engine'] == 'gt3-managed-v1'
                and d['id'] == 'polyphony.gt3.usa.1.10'
                and d['activation'] == 'explicit-managed-only', 'unsupported managed protocol')
        nodes = integer(d['nodes'], 2, 8, 'nodes')
        rev = d['revision']; keys(rev, 'serial crc version', 'revision')
        require(rev == {'serial': 'PBPX-95503', 'crc': '8AA991B0', 'version': '1.10'},
                'unsupported managed revision')
        title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
        empty = MappingProxyType({})
        return Protocol(path, d['id'], title, ('pbpx-95503','8aa991b0','1.10'),
                        d['engine'], nodes, (), empty, empty, empty, empty,
                        MappingProxyType({'activation': d['activation']}),
                        parse_reader_permission(peripheral_declaration,
                                                identity=('pbpx-95503','8aa991b0','1.10'),
                                                engine=d['engine']))
    keys(d, 'schema_version id title revision engine nodes signatures memory packet node_assignment timing notes', 'protocol')
    schema = integer(d['schema_version'], 1, 2, 'schema_version')
    pid = string(d['id'], r'[a-z0-9][a-z0-9._-]{0,127}', 'id')
    title = string(d['title'], r'[^\x00-\x1f\x7f]{1,160}', 'title')
    require(isinstance(d['engine'], str) and d['engine'] in SUPPORTED_ENGINES, 'unsupported engine')
    integer(d['nodes'], 2, 2, 'nodes')
    rev = d['revision']; keys(rev, 'serial crc version', 'revision')
    identity = (string(rev['serial'], r'[A-Za-z0-9_-]{1,32}', 'serial').lower(),
                string(rev['crc'], r'[0-9a-fA-F]{8}', 'crc').lower(),
                string(rev['version'], r'[A-Za-z0-9._-]{1,32}', 'version').lower())
    m = d['memory']; keys(m, 'transmit_buffer receive_ring producer_index consumer_index queued_count readiness_state published_node', 'memory')
    mem = {k: address(v, k) for k, v in m.items()}
    p = d['packet']; keys(p, 'record_bytes records_per_group ring_entries sequence_offset sequence_values checksum', 'packet')
    size = integer(p['record_bytes'], 4, 4096, 'record_bytes')
    require(size % 4 == 0, 'record size must be word aligned')
    groups = integer(p['records_per_group'], 1, 64, 'records_per_group')
    ring = integer(p['ring_entries'], groups, 4096, 'ring_entries')
    # PINE response and request framing limit; largest write batch includes two index words.
    require(size * groups <= 16384 and (size * groups // 4 + 2) * 9 + 4 <= 65536, 'group exceeds safe PINE batch size')
    seq = integer(p['sequence_offset'], 0, size - 1, 'sequence_offset')
    require(isinstance(p['sequence_values'], list) and len(p['sequence_values']) == groups, 'sequence_values length mismatch')
    vals = tuple(integer(v, 0, 255, 'sequence_value') for v in p['sequence_values'])
    cs = p['checksum']; keys(cs, 'algorithm seed start end_exclusive offset', 'checksum')
    require(cs['algorithm'] == 'sum8', 'unsupported checksum algorithm')
    seed = integer(cs['seed'], 0, 255, 'seed')
    start = integer(cs['start'], 0, size - 1, 'checksum start')
    end = integer(cs['end_exclusive'], start+1, size, 'checksum end')
    off = integer(cs['offset'], 0, size-1, 'checksum offset')
    require(not start <= off < end and off != seq, 'checksum overlaps itself or sequence field')
    packet = dict(record_bytes=size, records_per_group=groups, ring_entries=ring, sequence_offset=seq, sequence_values=vals,
                  checksum=MappingProxyType(dict(seed=seed,start=start,end_exclusive=end,offset=off)))
    node = d['node_assignment']
    if schema == 1:
        # Legacy two-peer explicit assignment, normalized into the new binding.
        keys(node, 'primary_id secondary_id secondary_patch', 'node_assignment')
        native = integer(node['primary_id'], 0, 62, 'primary_id')
        secondary = integer(node['secondary_id'], 0, 62, 'secondary_id')
        ids = (native, secondary)
        patch = node['secondary_patch']; keys(patch, 'address original replacement', 'secondary_patch')
        replacements = {secondary: word(patch['replacement'], 'replacement')}
    else:
        keys(node, 'strategy first_node binding', 'node_assignment')
        require(node['strategy'] == 'sequential', 'unsupported node allocation strategy')
        first = integer(node['first_node'], 0, 62, 'first_node')
        ids = tuple(range(first, first + d['nodes']))
        patch = node['binding']; keys(patch, 'type unpatched_id address original replacements', 'binding')
        require(patch['type'] == 'ee-instruction-patch-v1', 'unsupported node binding')
        native = integer(patch['unpatched_id'], 0, 62, 'unpatched_id')
        require(isinstance(patch['replacements'], dict), 'replacements must be an object')
        replacements = {int(string(k, r'0|[1-9][0-9]?', 'replacement node')): word(v, 'replacement') for k,v in patch['replacements'].items()}
    require(len(set(ids)) == len(ids) and all(0 <= i <= 62 for i in ids), 'invalid physical node allocation')
    require(native in ids and set(replacements) == set(ids) - {native}, 'binding must cover every nonnative node exactly')
    pa = address(patch['address'], 'patch address'); orig = word(patch['original'], 'original')
    require(orig not in replacements.values() and len(set(replacements.values())) == len(replacements), 'replacement words must be distinct and nonoriginal')
    sigs = d['signatures']; require(isinstance(sigs,list) and 1 <= len(sigs) <= 64, 'at least one signature required')
    signatures = []
    for s in sigs:
        keys(s, 'address word', 'signature'); signatures.append((address(s['address'],'signature address'),word(s['word'],'signature word')))
    ranges = [(v, v + (size*groups if k=='transmit_buffer' else size*ring if k=='receive_ring' else 4), k) for k,v in mem.items()]
    ranges += [(pa,pa+4,'patch')] + [(s,s+4,'signature') for s,_ in signatures]
    ranges.sort()
    require(all(e <= EE_SIZE for _,e,_ in ranges), 'memory range outside EE RAM')
    require(all(x[1] <= y[0] for x,y in zip(ranges,ranges[1:])), 'overlapping memory ranges')
    t = d['timing']; keys(t, 'activity_sample_seconds node_publish_timeout_seconds idle_poll_seconds relay_delay_seconds signature_check_seconds', 'timing')
    timing = {k:number(v,.0001,60,k) for k,v in t.items()}
    notes = d['notes']; keys(notes, 'scope source commands evidence limitations', 'notes')
    for key in ('scope','source','evidence','limitations'):
        require(isinstance(notes[key],str), f'notes.{key}: expected text')
    require(isinstance(notes['commands'],list) and all(isinstance(v,str) for v in notes['commands']), 'notes.commands: expected text list')
    notes = dict(notes,commands=tuple(notes['commands']))
    # Notes are metadata only, never executable.
    return Protocol(path,pid,title,identity,d['engine'],2,tuple(signatures),MappingProxyType(mem),MappingProxyType(packet),
                    MappingProxyType(dict(ids=ids,native_id=native,address=pa,original=orig,replacements=MappingProxyType(replacements))),MappingProxyType(timing),MappingProxyType(notes),
                    parse_reader_permission(peripheral_declaration, identity=identity, engine=d['engine']))


@dataclass(frozen=True)
class Registry:
    entries: object
    issues: tuple


def scan(directory):
    directory = Path(directory)
    issues = []; profiles = []
    try:
        if not directory.is_dir():
            raise OSError('not a directory')
        paths = sorted(directory.glob('*.protocol'))
    except OSError as e:
        return Registry(MappingProxyType({}),(f'{directory}: {e}',))
    for path in paths:
        try:
            profiles.append(load(path))
        except (OSError,ValueError,TypeError,RecursionError,OverflowError) as e:
            issues.append(f'{path.name}: {e}')
    identities = {}; ids = {}
    for p in profiles:
        identities.setdefault(p.identity,[]).append(p)
        ids.setdefault(p.id,[]).append(p)
    entries = {}
    for p in profiles:
        if len(identities[p.identity]) != 1 or len(ids[p.id]) != 1:
            issues.append(f'{p.path.name}: conflicting identity or protocol ID; disabled')
        else:
            entries[p.identity] = p
    return Registry(MappingProxyType(entries),tuple(issues))
