"""Named, reusable Windows cabinet groups for local qualification.

A group lease prevents cooperating supervisors from reusing the same profiles.
A durable run marker blocks reuse after uncertain disposal or supervisor death.
This module does not authorize game relay writes or sandbox the emulator.
"""
import json
import os
from pathlib import Path
import time

from .windows_cohort import QualificationCohort, check_private_profile
from .windows_launch import identify_emulator, prepare_launches
from .windows_native import lock_profile
from .windows_paths import checked_relative, local_directory, overlap, component
from .windows_profile import child_path
from .windows_profiles import GeneratedProfiles

_MANIFEST = '.pinelink-group.json'
_LOCK = '.pinelink-group.lock'
_DIRTY = '.pinelink-run-pending'
_ENV = {'TEMP': 'temp', 'TMP': 'temp', 'APPDATA': 'appdata',
        'LOCALAPPDATA': 'localappdata'}


def _exclusive_json(path, data):
    # An incomplete manifest/marker is also a fail-closed state.
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())


def _present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _record(profile, game):
    if profile in game.parents:
        return {'profile': profile.name, 'game': game.relative_to(profile).as_posix(),
                'private': True}
    if game.suffix.casefold() not in {'.iso', '.chd'}:
        raise ValueError('external game must be retail optical media')
    return {'profile': profile.name, 'game': str(game), 'private': False}


def initialize(parent, name, executable, templates_and_games, *, confirmed=False,
               profiles_factory=GeneratedProfiles, check_profile=check_private_profile,
               seed_files=None):
    """Create a named group once. Never overwrite or adopt an existing group."""
    if confirmed is not True:
        raise ValueError('confirm trusted parent/emulator and inactive templates')
    parent = local_directory(parent)
    expected = child_path(parent, name)
    exe = identify_emulator(executable)
    if overlap(expected, exe.parent):
        raise ValueError('persistent group must not overlap emulator installation')
    if any(_present(p/_MANIFEST) or _present(p/_DIRTY) for p in expected.parents):
        raise ValueError('group nested inside an existing persistent group')
    group = profiles_factory(parent, name=name)
    if group.root != expected:
        raise RuntimeError('unexpected generated profile root')
    pairs = group.provision(templates_and_games, seed_files=seed_files)
    check_profile(group.root)
    for root, _ in pairs:
        check_profile(root)
    plans = prepare_launches(exe, pairs, automatic_ports=True)
    manifest = {'schema': 1, 'emulator': str(exe),
                'cabinets': [_record(plan.profile, Path(plan.argv[-1]))
                             for plan in plans]}
    _exclusive_json(group.root/_MANIFEST, manifest)
    return group.root


def register_existing(parent, name, executable, profiles_and_games, *, confirmed=False,
                      lock=lock_profile, check_profile=check_private_profile):
    """Register existing independent cabinets in their common private root.

    The existing group root and its direct child profiles must already satisfy
    native isolation checks. Only PiNE.LINK metadata is created, not copies
    of emulator files. PINE must already be enabled with distinct fixed slots.
    """
    if confirmed is not True:
        raise ValueError('confirm trusted root/emulator and inactive independent profiles')
    root = local_directory(child_path(local_directory(parent), name))
    check_profile(root)
    exe = identify_emulator(executable)
    if overlap(root, exe.parent):
        raise ValueError('group overlaps emulator installation')
    # A root within another persistent group cannot be registered again.
    if any(_present(p/_MANIFEST) or _present(p/_DIRTY) for p in root.parents):
        raise ValueError('group nested inside an existing persistent group')
    lease = lock(root/_LOCK)
    profile_leases = []
    try:
        if _present(root/_MANIFEST) or _present(root/_DIRTY):
            raise ValueError('group already registered or pending recovery')
        plans = prepare_launches(exe, profiles_and_games)
        for plan in plans:
            profile = plan.profile
            if profile.parent != root:
                raise ValueError('registered profiles must be direct children of the common group root')
            if _present(profile/_MANIFEST) or _present(profile/_DIRTY):
                raise ValueError('profile is itself a persistent group')
            component(profile.name)
            check_profile(profile)
            profile_leases.append(lock(profile/'.pinelink-qualification.lock'))
        pairs = [(p.profile, Path(p.argv[-1])) for p in plans]
        if prepare_launches(exe, pairs) != plans:
            raise RuntimeError('registration plan changed during lease acquisition')
        records = [_record(plan.profile, Path(plan.argv[-1])) for plan in plans]
        if any(not rec['private'] and root in Path(rec['game']).parents for rec in records):
            raise ValueError('shared retail images must be outside the group root')
        _exclusive_json(root/_MANIFEST, {'schema': 2, 'emulator': str(exe),
                                        'cabinets': records})
        return root
    finally:
        try:
            for profile_lease in reversed(profile_leases):
                profile_lease.close()
        finally:
            lease.close()


class PersistentGroup:
    """Open a named group under its exclusive lease; no copying on reopen."""
    def __init__(self, parent, name, *, lock=lock_profile,
                 check_profile=check_private_profile):
        self.root = local_directory(child_path(local_directory(parent), name))
        check_profile(self.root)
        self._check_profile = check_profile
        self._lease = lock(self.root/_LOCK)
        self._active = False
        try:
            if _present(self.root/_DIRTY):
                raise RuntimeError('previous run disposal unconfirmed; do not reuse before recovery')
            manifest_path = checked_relative(self.root, _MANIFEST)
            with manifest_path.open(encoding='utf-8') as f:
                manifest = json.load(f)
            if (not isinstance(manifest, dict) or set(manifest) != {'schema', 'emulator', 'cabinets'}
                    or type(manifest['schema']) is not int or manifest['schema'] not in (1, 2)
                    or not isinstance(manifest['emulator'], str)
                    or not isinstance(manifest['cabinets'], list)
                    or not 2 <= len(manifest['cabinets']) <= 8):
                raise ValueError('invalid persistent group manifest')
            self.registered = manifest['schema'] == 2
            self.automatic_ports = not self.registered
            self.executable = identify_emulator(Path(manifest['emulator']))
            if overlap(self.root, self.executable.parent):
                raise ValueError('persistent group overlaps emulator installation')
            pairs = []
            self.environments = {}
            for index, item in enumerate(manifest['cabinets'], 1):
                if (not isinstance(item, dict) or set(item) != {'profile', 'game', 'private'}
                        or not isinstance(item['profile'], str)
                        or (not self.registered and item['profile'] != f'cabinet-{index}')
                        or not isinstance(item['game'], str)
                        or type(item['private']) is not bool):
                    raise ValueError('invalid persistent cabinet entry')
                component(item['profile'])
                profile = local_directory(self.root/item['profile'])
                if profile.parent != self.root:
                    raise ValueError('cabinet escapes group root')
                check_profile(profile)
                if item['private']:
                    game = checked_relative(profile, item['game'])
                else:
                    game = Path(item['game'])
                    if (not game.is_absolute() or game.suffix.casefold() not in {'.iso', '.chd'}
                            or self.root in game.parents):
                        raise ValueError('external game must be an absolute retail image outside group')
                env = {}
                for key, dirname in _ENV.items():
                    directory = checked_relative(profile, dirname, directory=True)
                    # The registered path is only a runtime directory, not a copied asset.
                    directory.mkdir(exist_ok=True)
                    env[key] = str(directory)
                self.environments[profile] = env
                pairs.append((profile, game))
            self.pairs = tuple(pairs)
            prepare_launches(self.executable, self.pairs, automatic_ports=self.automatic_ports)
        except BaseException:
            self.close()
            raise

    def begin(self):
        if self._lease is None or self._active:
            raise RuntimeError('fresh leased group required')
        _exclusive_json(self.root/_DIRTY, {'schema': 1, 'supervisor_pid': os.getpid()})
        self._active = True

    def finish(self, *, cleanup_confirmed=False):
        if not self._active or self._lease is None or cleanup_confirmed is not True:
            raise RuntimeError('confirmed cohort disposal required')
        marker = checked_relative(self.root, _DIRTY)
        marker.unlink()
        self._active = False

    def close(self):
        # Never clear a marker merely because a Python context exits.
        if self._lease is not None:
            self._lease.close()
            self._lease = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def run_group(parent, name, *, timeout=30, automatic_ports=None,
              group_factory=PersistentGroup, cohort_factory=QualificationCohort,
              clock=time.monotonic, sleep=time.sleep, notify=print,
              observe_hub=False, shutdown=None, hub_runner=None):
    """Start, wait for ownership, then keep cabinets alive until interrupted.

    Returns only after confirmed disposal. Does not attach a relay. Default mode
    does not poll PINE after startup; observe_hub exclusively owns PINE polling.
    """
    if hub_runner is not None and not observe_hub:
        raise ValueError('custom owner runner requires hub mode')
    if observe_hub and shutdown is None:
        raise ValueError('persistent hub requires an owner shutdown event')
    if not 0 < timeout <= 300:
        raise ValueError('timeout must be in (0, 300] seconds')
    with group_factory(parent, name) as group:
        if automatic_ports is None:
            automatic_ports = group.automatic_ports
        if automatic_ports and group.registered:
            raise ValueError('registered profiles require existing fixed PINE slots; no INI edits')
        cohort = cohort_factory(group.executable, group.pairs,
                                automatic_ports=automatic_ports,
                                instance_env=group.environments)
        if shutdown is not None and shutdown.is_set():
            return
        group.begin()
        try:
            cohort.start()
            deadline = clock()+timeout
            for plan in cohort.plans:
                if shutdown is not None and shutdown.is_set():
                    return
                remaining = deadline-clock()
                if remaining <= 0:
                    raise TimeoutError('cohort readiness deadline expired')
                cohort.wait_ready(plan.port, timeout=remaining)
                notify(f'{plan.profile.name}: PINE {plan.port}')
            if shutdown is not None and shutdown.is_set():
                return
            if observe_hub:
                from hub.windows_observer import run_owned_hub
                runner = run_owned_hub if hub_runner is None else hub_runner
                runner(cohort, shutdown, notify=notify)
                return
            notify('Owned cabinets ready. No relay attached. Ctrl+C stops the group.')
            while shutdown is None or not shutdown.is_set():
                status = cohort.instance_status()
                if (set(status) != {plan.port for plan in cohort.plans} or
                        any(state != 'running' for state, _ in status.values())):
                    raise RuntimeError(f'cabinet exited or cleanup uncertain: {status}')
                sleep(.25)
        except KeyboardInterrupt:
            notify('Stopping owned cabinets; keeping persistent data.')
        finally:
            # Any exception or interruption during close leaves the marker.
            cohort.close()
            if cohort.state != 'closed':
                raise RuntimeError('cohort disposal unconfirmed')
            group.finish(cleanup_confirmed=True)


def recover_after_reboot(parent, name, *, confirmed_reboot=False, lock=lock_profile,
                         check_profile=check_private_profile):
    """Explicit operator recovery, not an automated proof of a reboot.

    A full Windows restart (not sleep/hibernate) and no subsequently launched
    emulator using this group must be confirmed by the operator. Never removes
    cabinet data, and never clears a marker while the group lease is held.
    """
    if confirmed_reboot is not True:
        raise ValueError('confirm a full Windows restart since the failed run and no active emulator using this group')
    root = local_directory(child_path(local_directory(parent), name))
    check_profile(root)
    lease = lock(root/_LOCK)
    try:
        if not _present(root/_DIRTY):
            return False
        checked_relative(root, _MANIFEST).stat()
        marker = checked_relative(root, _DIRTY)
        marker.unlink()
        return True
    finally:
        lease.close()
