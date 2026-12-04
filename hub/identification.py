"""Shared read-only identification for retail and System 2x6 endpoints."""
from dataclasses import dataclass

import arcade_profiles
from .arbitration import ProtocolChoice


@dataclass(frozen=True)
class Identification:
    identity: tuple | None
    choice: ProtocolChoice | None
    match: str
    issue: str = ''


def identify_protocol(client, info, registry, *, enabled=True, beta=False):
    """Return an observed identity independently of session admission.

    Retail keys retain their original three-field API. Arcade keys are
    tagged four-field tuples, disjoint from any retail metadata tuple.
    The digest labels the existing fingerprint profile, not a live hash.
    """
    if info is None:
        return Identification(None, None, 'offline' if enabled else 'not-checked')
    if arcade_profiles.is_arcade(info):
        if not enabled:
            return Identification(None, None, 'not-checked')
        if info[1] not in (0, 1):
            return Identification(None, None, 'fingerprint-pending')
        if beta:
            from engines.system246_ilsock_relay import ENGINE, IDENTITY, RRVLinkRelay
            if info[0] == IDENTITY and registry is not None:
                profile = registry.entries.get(IDENTITY)
                if profile and profile.engine == ENGINE:
                    try:
                        RRVLinkRelay(profile).guard(client)
                    except RuntimeError as exc:
                        return Identification(None, None, 'fingerprint-pending', str(exc))
                    return Identification(IDENTITY, ProtocolChoice.from_profile(profile), 'recognized')
            if info[0][0] == 'nm00012':
                from engines.system2x6_tc3 import inspect
                try:
                    build, _, _ = inspect(client)
                except RuntimeError as exc:
                    return Identification(None, None, 'probe-pending', str(exc))
                return Identification(info[0], None, f'TC3 arcade {build.region}: probe ready')
            if info[0][0] == 'nm00032':
                return Identification(info[0], None, 'TC4 arcade: diagnostic foundation only')
        try:
            profile = arcade_profiles.identify(client, info)
        except RuntimeError as exc:
            return Identification(None, None, 'fingerprint-pending', str(exc))
        # The immutable executable fingerprint and the optional .protocol
        # permission are separate checks. Absence of the declaration grants
        # zero guest-write authority, even for a recognized Cobra EX/JP guest.
        bare = ProtocolChoice.from_arcade(profile)
        declaration = registry.entries.get(bare.identity) if registry is not None else None
        choice = ProtocolChoice.from_arcade(profile, reader=(
            declaration.reader if declaration is not None and
            declaration.id == bare.id and declaration.engine == bare.engine else None))
        return Identification(choice.identity, choice, 'observation-only')
    identity = info[0]
    if not enabled:
        return Identification(identity, None, 'not-checked')
    if registry is None:
        return Identification(identity, None, 'registry-unavailable')
    profile = registry.entries.get(identity)
    if profile is None:
        return Identification(identity, None, 'unmatched')
    choice = ProtocolChoice.from_profile(profile)
    return Identification(identity, choice,
                          'managed-only' if choice.capabilities.attachment == 'managed-only' else 'recognized')
