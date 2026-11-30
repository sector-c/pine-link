"""Configuration for the persistent discovery hub; legacy mode is independent."""
import configparser
from dataclasses import dataclass
import math
from pathlib import Path

from .discovery import DIR_PREFIX, normalize_endpoint

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / 'pine_link.ini'
SLOT_KEYS = tuple(f'node_{i}' for i in range(1, 9))
DEFAULT_BASE_SLOT = 7651
MAX_NODES = 8
HUB_KEYS = frozenset((*SLOT_KEYS, 'base_slot', 'scan_interval', 'retry_initial', 'retry_max', 'protocol_dir', 'protocol_grace', 'cobra_auto'))


@dataclass(frozen=True)
class HubSettings:
    endpoints: tuple
    interval: float
    retry_initial: float
    retry_max: float
    protocol_dir: Path
    slot_ids: tuple
    protocol_grace: float
    cobra_auto: bool = False


def sequential_slots(base):
    """Eight consecutive numeric PINE ports; never wrap at the TCP boundary."""
    if type(base) is not int or not 1 <= base <= 65536 - MAX_NODES:
        raise ValueError('base PINE slot must be in 1..65528')
    return tuple(str(base + i) for i in range(MAX_NODES))


def read_settings(path=DEFAULT_CONFIG, *, endpoints=(), base_slot=None, interval=None, retry_initial=None,
                  retry_max=None, protocol_dir=None, required=False, protocol_grace=None, cobra_auto=None):
    path = Path(path)
    cfg = configparser.ConfigParser(interpolation=None)
    if path.exists() or required:
        with path.open(encoding='utf-8-sig') as f:
            cfg.read_file(f)
    if cfg.defaults():
        raise ValueError('DEFAULT section is not supported')
    section = 'PiNE.HUB'
    if cfg.has_section(section) and set(cfg[section]) - HUB_KEYS:
        raise ValueError('unknown PiNE.HUB option')

    def get(key, fallback):
        return cfg.get(section, key, fallback=fallback)

    def configured_endpoint(value):
        if value.isdecimal():
            return value
        if value.startswith(DIR_PREFIX):
            root = value[len(DIR_PREFIX):]
            if not root:
                raise ValueError('empty Unix socket directory')
            return DIR_PREFIX + str(path.parent / root)
        return str(path.parent / value)

    endpoints = tuple(endpoints)
    if endpoints and base_slot is not None:
        raise ValueError('use either explicit endpoints or a base slot')
    slot_ids = tuple(range(1, len(endpoints) + 1))
    if not endpoints:
        configured_base = get('base_slot', str(DEFAULT_BASE_SLOT)).strip()
        base = int(configured_base) if base_slot is None else base_slot
        defaults = sequential_slots(base)
        if base_slot is not None:
            # Explicit CLI --slot overrides legacy node_N entries.
            values = list(defaults)
        else:
            values = [get(key, defaults[i]).strip() for i, key in enumerate(SLOT_KEYS)]
        endpoints = tuple(configured_endpoint(v) for v in values if v)
        slot_ids = tuple(i for i, v in enumerate(values, 1) if v)
    names = tuple(normalize_endpoint(v) for v in endpoints)
    if len(names) > 8 or len(set(names)) != len(names):
        raise ValueError('at most eight distinct local endpoints required')
    interval = float(get('scan_interval', '.5')) if interval is None else interval
    retry_initial = float(get('retry_initial', '1')) if retry_initial is None else retry_initial
    retry_max = float(get('retry_max', '8')) if retry_max is None else retry_max
    if (not all(math.isfinite(v) for v in (interval, retry_initial, retry_max))
            or interval <= 0 or not 0 < retry_initial <= retry_max):
        raise ValueError('invalid hub discovery intervals')
    protocol_grace = float(get('protocol_grace', '5')) if protocol_grace is None else protocol_grace
    if not math.isfinite(protocol_grace) or protocol_grace < 0:
        raise ValueError('finite nonnegative protocol release grace required')
    if protocol_dir is None:
        configured = get('protocol_dir', cfg.get('PiNE.LINK', 'protocol_dir', fallback=None))
        protocol_dir = ROOT / 'protocols' if configured is None else path.parent / configured
    if cobra_auto is None:
        cobra_auto = cfg.getboolean(section, 'cobra_auto', fallback=False)
    return HubSettings(names, interval, retry_initial, retry_max, Path(protocol_dir).resolve(), slot_ids, protocol_grace, cobra_auto)
