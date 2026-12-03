"""Explicit normal PiNE.LINK configuration for owned PINE-only GT3.

This selects the existing safe managed GT3 hub; it never installs a runtime
hook merely because an independently running GT3 guest was discovered.
"""
import configparser
from pathlib import Path


# Keys of the optional [PiNE.GT3] INI section. pine_config accepts the same set
# so the shipped pine_link.ini works with the ports launcher too.
GT3_KEYS = frozenset({'enabled', 'pcsx2', 'iso', 'disposable', 'auto_start', 'adapter'} |
                     {f'profile_{i}' for i in range(1, 9)})


def _resolve(folder, value):
    result = Path(value).expanduser()
    return result.resolve() if result.is_absolute() else (folder / result).resolve()


def configured_args(path):
    """Return managed GT3 hub args only when explicitly enabled in the INI."""
    path = Path(path)
    if not path.exists():
        return None
    cfg = configparser.ConfigParser(interpolation=None)
    with path.open(encoding='utf-8-sig') as stream:
        cfg.read_file(stream)
    if not cfg.has_section('PiNE.GT3'):
        return None
    section = cfg['PiNE.GT3']
    unknown = set(section) - GT3_KEYS
    if unknown:
        raise ValueError('unknown PiNE.GT3 settings: ' + ', '.join(sorted(unknown)))
    enabled = section.getboolean('enabled', fallback=False)
    if not enabled:
        return None
    if not section.getboolean('disposable', fallback=False):
        raise ValueError('PiNE.GT3 requires disposable=true: GT3 adapters cannot be hot-detached')
    pcsx2, iso = section.get('pcsx2', '').strip(), section.get('iso', '').strip()
    profiles = [section.get(f'profile_{i}', '').strip() for i in range(1, 9)]
    populated = [i for i,p in enumerate(profiles) if p]
    if (not pcsx2 or not iso or not 2 <= len(populated) <= 8
            or populated != list(range(len(populated)))):
        raise ValueError('PiNE.GT3 requires pcsx2, iso and contiguous profile_1..profile_N (N=2..8)')
    adapter = section.get('adapter', '').strip().lower()
    if adapter not in ('', 'legacy-paused', 'native-allocator-test'):
        raise ValueError('unknown PiNE.GT3 adapter: ' + adapter)
    auto_start = section.getboolean('auto_start', fallback=True)
    if adapter == 'native-allocator-test' and (not auto_start or len(populated) != 2):
        raise ValueError('native-allocator-test requires auto_start=true and exactly two profiles')
    root = path.resolve().parent
    return ['--pcsx2', str(_resolve(root, pcsx2)),
            '--iso', str(_resolve(root, iso)),
            '--profiles', *(str(_resolve(root, profiles[i])) for i in populated),
            '--disposable', *(['--auto-start'] if auto_start else []),
            *(['--adapter', adapter] if adapter else [])]
