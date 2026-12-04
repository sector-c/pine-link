"""INI defaults and CLI overrides for PiNE.LINK (standard library only)."""
import argparse
import configparser
import math
import os
from pathlib import Path
from pine_lan import LanSettings
from hub.config import HUB_KEYS

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / 'pine_link.ini'
DEFAULT_PROTOCOLS = ROOT / 'protocols'

def parse_args(argv=None, default_config=DEFAULT_CONFIG):
    p = argparse.ArgumentParser(description='PiNE.LINK: local multiplayer and future PiNE.LAN')
    p.add_argument('a', nargs='?', help='local PINE slot or Unix socket')
    p.add_argument('b', nargs='?', help='second local PINE slot or Unix socket')
    p.add_argument('--config', type=Path, help='INI file (default: beside pine_link.py)')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--local', dest='mode', action='store_const', const='local')
    mode.add_argument('--lan', dest='mode', action='store_const', const='lan', help='planned mode; no connection yet')
    role = p.add_mutually_exclusive_group()
    role.add_argument('--host', action='store_true', help='planned LAN host role')
    role.add_argument('--join', metavar='ADDRESS', help='planned LAN join role')
    p.add_argument('--bind', help='planned LAN listening address')
    p.add_argument('--port', type=int, help='planned LAN port (default 7777)')
    p.add_argument('--pine', help='override first local PINE endpoint')
    p.add_argument('--protocol-dir', type=Path, help='directory of local trusted .protocol files')
    p.add_argument('--list-protocols', action='store_true', help='validate and list profiles; no emulator connection')
    p.add_argument('--check-config', action='store_true', help='print resolved settings; no connections')
    p.add_argument('--scan-interval', type=float)
    cobra = p.add_mutually_exclusive_group()
    cobra.add_argument('--cobra-auto', dest='cobra_auto', action='store_true', default=None,
                       help='opt in to experimental automatic local Cobra EX/JP direct linking')
    cobra.add_argument('--cobra-observe-only', dest='cobra_auto', action='store_false',
                       help='disable automatic Cobra writes')
    p.add_argument('--seconds', type=float, help='optional test runtime limit; default unlimited')
    args = p.parse_args(argv)
    path = args.config if args.config is not None else Path(default_config)
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        if path.exists() or args.config is not None:
            with path.open(encoding='utf-8-sig') as f:
                cfg.read_file(f)
        if cfg.defaults():
            raise ValueError('DEFAULT section is not supported')
        sections = {
            'PiNE.LINK': {'mode', 'pine_slot', 'second_pine_slot', 'protocol_dir', 'scan_interval', 'seconds', 'cobra_auto'},
            'PiNE.LAN': {'role', 'bind', 'peer', 'port', 'auto_connect'},
            'PiNE.HUB': HUB_KEYS,
            # Retired managed GT3 launcher settings. GT3 now pairs automatically;
            # an older INI that still has this section is accepted and ignored.
            'PiNE.GT3': None,
        }
        for section in cfg.sections():
            if section not in sections or (sections[section] is not None and
                                           set(cfg[section]) - sections[section]):
                raise ValueError('Unknown INI section or option: ' + section)
        def get(section, key, default):
            return cfg.get(section, key, fallback=default)
        def endpoint(value):
            if not value:
                raise ValueError('Empty PINE endpoint')
            if value.isdecimal():
                return value
            return str(path.parent / value)
        local = 'PiNE.LINK'
        network = 'PiNE.LAN'
        args.mode = args.mode or ('lan' if args.host or args.join is not None else get(local, 'mode', 'local'))
        if args.cobra_auto is None:
            args.cobra_auto = cfg.getboolean(local, 'cobra_auto', fallback=False)
        if args.mode not in ('local', 'lan'):
            raise ValueError('mode must be local or lan')
        if args.a is not None and args.pine is not None:
            raise ValueError('Use either positional first endpoint or --pine')
        args.a = args.pine if args.pine is not None else args.a
        if args.a is None:
            args.a = endpoint(get(local, 'pine_slot', '28011'))
        if args.mode == 'lan':
            if args.b is not None:
                raise ValueError('LAN mode accepts only one local PINE endpoint')
        else:
            if args.host or args.join is not None or args.bind is not None or args.port is not None:
                raise ValueError('LAN arguments require LAN mode')
            if args.b is None:
                args.b = endpoint(get(local, 'second_pine_slot', '28012'))
        for ep in (args.a, args.b):
            if ep is not None and (not ep or (ep.isdecimal() and not 1 <= int(ep) <= 65535)):
                raise ValueError('Invalid PINE endpoint')
        if args.b is not None:
            def normalized(ep):
                return ('tcp', int(ep)) if ep.isdecimal() else ('unix', os.path.realpath(ep))
            if normalized(args.a) == normalized(args.b):
                raise ValueError('PINE endpoints must differ')
        if args.protocol_dir is None:
            configured = get(local, 'protocol_dir', None)
            args.protocol_dir = path.parent / configured if configured is not None else DEFAULT_PROTOCOLS
        if args.scan_interval is None:
            args.scan_interval = float(get(local, 'scan_interval', '.5'))
        if args.seconds is None:
            seconds = get(local, 'seconds', '')
            args.seconds = float(seconds) if seconds else None
        for val in (args.scan_interval, args.seconds):
            if val is not None and (not math.isfinite(val) or val <= 0):
                raise ValueError('Positive finite intervals required')
        args.lan_settings = LanSettings(
            role='host' if args.host else 'join' if args.join is not None else get(network, 'role', 'host'),
            bind=args.bind if args.bind is not None else get(network, 'bind', '127.0.0.1'),
            peer=args.join if args.join is not None else get(network, 'peer', ''),
            port=args.port if args.port is not None else cfg.getint(network, 'port', fallback=7777),
            auto_connect=cfg.getboolean(network, 'auto_connect', fallback=False),
        )
        if args.mode == 'lan':
            args.lan_settings.validate()
        args.config = path
    except (OSError, UnicodeError, configparser.Error, ValueError) as exc:
        p.error(str(exc))
    return args

def describe(args):
    result = [f'Config: {args.config}', f'Mode: {args.mode}', f'Local PINE: {args.a}',
              f'Protocols: {args.protocol_dir}', f'Scan interval: {args.scan_interval}',
              f'Runtime limit: {args.seconds}']
    if args.mode == 'local':
        result.append(f'Second local PINE: {args.b}')
        result.append(f'Cobra EX/JP automatic direct linking (experimental): {args.cobra_auto}')
    else:
        settings = args.lan_settings
        result.extend([f'LAN role: {settings.role}', f'LAN bind: {settings.bind}',
                       f'LAN peer: {settings.peer}', f'LAN port: {settings.port}',
                       f'Auto-connect (reserved): {settings.auto_connect}',
                       'PiNE.LAN transport: NOT IMPLEMENTED'])
    return '\n'.join(result)
