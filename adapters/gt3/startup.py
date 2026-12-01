"""Persistent, per-slot GT3 boot preparation and late-connection preflight.

Research stage remains ORIGINAL PDI1394.IRX. Until a reviewed replacement IRX
ships, PREPARED IS NOT CONNECTED. Never modify default PCSX2 configurations,
user ISO, a running emulator, or executable code through PINE.
"""
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import shutil

from research.gt3.data_only_iop_loader import (
    GAME_CRC, GAME_SERIAL, MODULES, PATCH_TEXT,
    stage_original_modules, check_original_irx, LoaderRejected,
)
from .hostfs_bridge import HostBridge, TX_NAME, RX_NAME, FILE_BYTES, ensure_mailboxes

SCHEMA = 1
SLOT_MIN, SLOT_MAX = 1, 8
PDI_ORIGINAL_SHA256 = '72036438c02856ee2d3a6d01fbc4149b9be2fc3a52abb435717792193c421f3f'


class SetupRejected(ValueError):
    pass


def slot_directory(workspace, slot):
    if type(slot) is not int or not SLOT_MIN <= slot <= SLOT_MAX:
        raise SetupRejected('GT3 slot must be A1 through A8')
    return Path(workspace).expanduser().resolve() / 'games' / 'GT3-USA-v1.10' / f'A{slot}'


@dataclass(frozen=True)
class PreparedSlot:
    slot: int
    directory: Path
    media: Path
    iso: Path
    patch: Path
    module_mode: str

    @property
    def supports_link(self):
        return self.module_mode == 'verified-hostfs-v1'  # no production stage uses this yet


def prepare_slot(iso, workspace, slot, *, confirm_disposable=False):
    """One-time private staging. Explicit consent; never re-stage existing slot.

    Current path is research-only and stores ORIGINAL PDI1394.IRX. This may
    prepare boot-time external module loading, NOT active multiplayer.
    """
    if confirm_disposable is not True:
        raise SetupRejected('explicit experimental GT3 staging approval required')
    output = slot_directory(workspace, slot)
    if output.exists():
        raise SetupRejected('GT3 slot already exists; will not replace its profile or cards')
    # Avoid placing private stage inside the ISO directory's games subtree.
    if output == Path(iso).resolve() or output in Path(iso).resolve().parents:
        raise SetupRejected('invalid staging destination')
    try:
        report = stage_original_modules(iso, output, confirm_disposable=True)
        media = ensure_mailboxes(output / 'media')
        manifest = {
            'schema': SCHEMA,
            'game': GAME_SERIAL,
            'crc': GAME_CRC,
            'slot': slot,
            'module_mode': 'original-only',
            'bridge_files': [TX_NAME, RX_NAME],
            'io_protocol': 'pine-gt3-hostfs-v1',
            'status': 'adapter-not-implemented',
        }
        (output / 'pine_gt3_setup.json').write_text(json.dumps(manifest, sort_keys=True, indent=2)+'\n')
        return inspect_slot(workspace, slot)
    except BaseException:
        # stage_original_modules handles its own failures. If subsequent
        # mailbox creation fails, remove only the new isolated stage.
        if output.exists():
            shutil.rmtree(output)
        raise


def inspect_slot(workspace, slot):
    output = slot_directory(workspace, slot)
    manifest_path = output / 'pine_gt3_setup.json'
    if not manifest_path.is_file():
        raise SetupRejected('GT3 slot has not been prepared')
    try:
        manifest = json.loads(manifest_path.read_text())
    except (OSError, ValueError) as exc:
        raise SetupRejected('invalid GT3 staging manifest') from exc
    if (type(manifest) is not dict
            or manifest != {'schema': SCHEMA, 'game': GAME_SERIAL,
                            'crc': GAME_CRC, 'slot': slot,
                            'module_mode': 'original-only',
                            'bridge_files': [TX_NAME, RX_NAME],
                            'io_protocol': 'pine-gt3-hostfs-v1',
                            'status': 'adapter-not-implemented'}):
        raise SetupRejected('unrecognized GT3 setup; no automatic admission')
    media = output / 'media'
    source_irx = media / 'PDI1394.IRX'
    try:
        check_original_irx(source_irx.read_bytes())
    except (OSError, LoaderRejected) as exc:
        raise SetupRejected('PDI1394 module changed or missing; refuse to trust it') from exc
    for name in MODULES:
        if not (media / name).is_file():
            raise SetupRejected('missing staged original PDI module')
    for name in (TX_NAME, RX_NAME):
        if not (media / name).is_file() or (media / name).stat().st_size != FILE_BYTES:
            raise SetupRejected('missing or invalid HostFS bridge file')
    iso = media / 'GT3.iso'
    if not iso.is_file() or iso.stat().st_nlink != 1:
        raise SetupRejected('private ISO must not share a writable hardlink')
    patch = output / 'patches' / (GAME_SERIAL+'_'+GAME_CRC+'.pnach')
    if not patch.is_file() or patch.read_text() != PATCH_TEXT:
        raise SetupRejected('data-only original loader patch changed')
    return PreparedSlot(slot, output, media, iso, patch, 'original-only')


@dataclass(frozen=True)
class StartupStatus:
    slot: int
    state: str
    detail: str
    boot_prepared: bool
    host_connected: bool
    guest_running: bool
    game_phase: str = 'not-observed'  # Read-only EE diagnostics, not adapter proof


def startup_status(slot, *, prepared=None, guest_running=False, bridge=None):
    """User-facing decisions for either startup order.

    guest_running is an OBSERVATION from HubManager, not an instruction to
    start or terminate a process. A versioned handshake is still required.
    """
    if type(slot) is not int or not 1 <= slot <= 8 or type(guest_running) is not bool:
        raise SetupRejected('exact slot and observed running flag required')
    if prepared is None:
        return StartupStatus(slot, 'restart-required' if guest_running else 'setup-required',
                             'no prepared GT3 adapter was loaded at boot', False, False, guest_running)
    if type(prepared) is not PreparedSlot or prepared.slot != slot:
        raise SetupRejected('staged game slot mismatch')
    if not prepared.supports_link:
        return StartupStatus(slot, 'adapter-not-ready',
                             'original PDI1394.IRX staged; compatible replacement not built',
                             True, False, guest_running)
    if not guest_running:
        return StartupStatus(slot, 'prepared-awaiting-boot',
                             'GT3 can boot with adapter regardless of PiNE.LINK start order',
                             True, False, False)
    if bridge is None or type(bridge) is not HostBridge:
        return StartupStatus(slot, 'awaiting-host',
                             'running guest adapter; PiNE.LINK file bridge not started',
                             True, False, True)
    state = bridge.poll()
    return StartupStatus(slot, 'connected' if state == 'connected' else state,
                         'verified fresh guest handshake' if state == 'connected' else 'waiting for guest handshake',
                         True, state == 'connected', True)

class Gt3StartupSupervisor:
    """Hub-thread preboot/late-start attachment readiness, not gameplay admission.

    It never starts PCSX2, changes a running VM, modifies a profile, or
    promotes a research-only original IRX into a multiplayer adapter.
    """
    def __init__(self, hub, workspace, slots=(1,2), *, bridge_factory=HostBridge):
        from research.gt3.observe_stock import EXPECTED_IDENTITY
        self.hub = hub
        self.workspace = Path(workspace)
        self.slots = tuple(slots)
        if (not self.slots or len(self.slots) != len(set(self.slots))
                or any(type(slot) is not int or not 1 <= slot <= 8 for slot in self.slots)
                or not callable(bridge_factory)):
            raise SetupRejected('unique GT3 logical slots and bridge factory required')
        self._identity = EXPECTED_IDENTITY
        self._bridges = {}
        self._last = {}
        self._factory = bridge_factory

    def advance(self):
        nodes = {n.slot: n for n in self.hub.snapshot()}
        rows = []
        for slot in self.slots:
            node = nodes.get(slot)
            running = bool(node is not None and node.info is not None
                           and node.info[0] == self._identity
                           and node.info[1] == 0
                           and not node.session and not node.quarantined
                           and not node.discovery_issue
                           and not node.process_owned
                           and node.connection_epoch is not None
                           and node.process is not None)
            try:
                prepared = inspect_slot(self.workspace, slot)
            except (SetupRejected, OSError):
                prepared = None
            bridge = None
            if prepared is not None and prepared.supports_link and running:
                bridge = self._bridges.get(slot)
                if bridge is None:
                    bridge = self._factory(prepared.media)
                    self._bridges[slot] = bridge
            elif slot in self._bridges:
                # Drop host nonce and callback publication on missing VM.
                self._bridges.pop(slot).close()
            row = startup_status(slot, prepared=prepared, guest_running=running,
                                 bridge=bridge)
            # GT3 exposes its own stage independently of whether a replacement
            # IRX is installed. Never confuse that observation with a handshake.
            if running and callable(getattr(self.hub, 'observe_gt3_link_stage', None)):
                try:
                    stage = self.hub.observe_gt3_link_stage(
                        node.endpoint, expected_token=node.token)
                    row = replace(row, game_phase=stage.label)
                except (OSError, EOFError, RuntimeError, ValueError):
                    row = replace(row, game_phase='unverified')
            state_key = (row.state, row.detail, row.guest_running, row.host_connected, row.game_phase)
            if self._last.get(slot) != state_key:
                rows.append(row)
                self._last[slot] = state_key
        return tuple(rows)

    def close(self):
        for bridge in self._bridges.values():
            bridge.close()
        self._bridges.clear()


def prepare_private_pcsx2_profile(prepared, source_profile, *, pine_port):
    """Copy PCSX2 settings/BIOS into a new per-game profile, never edit source.

    source_profile is an existing PCSX2 home containing inis/PCSX2.ini and
    (optionally) bios/. Its files are copied into <slot>/config/PCSX2, so on
    Linux callers may use XDG_CONFIG_HOME=<slot>/config when booting PCSX2.
    No process is started and the experimental patch remains game-specific.
    """
    import configparser
    if (type(prepared) is not PreparedSlot
            or type(pine_port) is not int or not 1 <= pine_port <= 65535):
        raise SetupRejected('valid prepared GT3 slot and PINE TCP port required')
    source = Path(source_profile).expanduser().resolve(strict=True)
    ini = source / 'inis' / 'PCSX2.ini'
    if not ini.is_file():
        raise SetupRejected('source PCSX2 ini must be supplied')
    config = configparser.ConfigParser(interpolation=None, strict=True)
    config.optionxform = str
    try:
        with ini.open('r', encoding='utf-8-sig') as stream:
            config.read_file(stream)
    except (OSError, configparser.Error) as exc:
        raise SetupRejected('invalid PCSX2 source settings') from exc
    if not config.has_section('EmuCore') or not config.has_section('Folders'):
        raise SetupRejected('PCSX2 profile missing EmuCore or Folders section')
    root = prepared.directory / 'config' / 'PCSX2'
    if root.exists():
        raise SetupRejected('existing private PCSX2 profile must not be overwritten')
    # A private profile is essential: HostFs is never enabled globally.
    config.set('EmuCore','HostFs','true')
    config.set('EmuCore','EnablePatches','true')
    config.set('EmuCore','EnablePINE','true')
    config.set('EmuCore','PINESlot',str(pine_port))
    config.set('Folders','Bios','bios')
    config.set('Folders','Patches','patches')
    config.set('Folders','MemoryCards','memcards')
    config.set('UI','SetupWizardIncomplete','false') if config.has_section('UI') else None
    root.mkdir(parents=True, mode=0o700)
    try:
        for name in ('inis','bios','patches','memcards'):
            (root/name).mkdir(mode=0o700)
        with (root/'inis'/'PCSX2.ini').open('x', encoding='utf-8') as f:
            config.write(f)
        # The user-supplied BIOS remains theirs and is copied, never linked.
        bios = source / 'bios'
        if bios.is_dir():
            for member in bios.iterdir():
                if member.is_file() and not member.is_symlink():
                    shutil.copy2(member,root/'bios'/member.name)
        shutil.copy2(prepared.patch,root/'patches'/prepared.patch.name)
        return root.parent   # XDG_CONFIG_HOME root
    except BaseException:
        shutil.rmtree(root.parent)
        raise
