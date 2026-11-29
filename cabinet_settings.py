"""Inventory portable settings without logging values or enabling unreviewed overrides."""
from pathlib import Path

# Only explicitly requested tuning sections. Existing managed settings win.
EXTRA_TUNING = frozenset({'EmuCore/CPU', 'EmuCore/CPU/Recompiler',
                          'EmuCore/Speedhacks', 'EmuCore/Gamefixes', 'SPU2/Mixing'})


def settings_inventory(text, generated, root):
    """Report key names, not raw paths, device IDs, or other setting values.

    Qt list sections may repeat keys; this read-only inventory deliberately
    does not parse or apply unsupported sections.
    """
    source = set()
    section = ''
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1]
        elif section and line and not line.startswith(('#', ';')) and '=' in line:
            source.add((section, line.split('=', 1)[0].strip()))
    effective = {(s.casefold(), k.casefold()) for s in generated.sections() for k in generated[s]}
    omitted = sorted(f'{s}/{k}' for s, k in source if (s.casefold(), k.casefold()) not in effective)
    retained = sorted(f'{s}/{k}' for s, k in source if (s.casefold(), k.casefold()) in effective)
    # These names denote potentially relevant assets, not automatic imports.
    candidates = ('gamesettings', 'inputprofiles', 'textures', 'plugins', 'cheats', 'patches', 'shaders')
    return {'present_in_generated_config': retained, 'not_in_generated_config': omitted,
            'managed_values_may_be_replaced': True,
            'unimported_local_asset_directories': [name for name in candidates
                if (Path(root)/name).exists() or (Path(root)/name).is_symlink()],
            'custom_assets_qualified': False}
