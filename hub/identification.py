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
    hint: str = ''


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
                        RRVLinkRelay(profile).identify(client)
                    except RuntimeError as exc:
                        return Identification(None, None, 'fingerprint-pending', str(exc))
                    return Identification(IDENTITY, ProtocolChoice.from_profile(profile), 'recognized')
        if info[0][0] in ('nm00012', 'nm00026', 'nm00032'):
            title = explicit_link_title(client, info)
            if title:
                return Identification(None, None, 'explicit-only', hint=title)
            return Identification(None, None, 'fingerprint-pending')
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


def explicit_link_title(client, info):
    """Read-only fingerprint of arcade titles that have an explicit link mode."""
    serial = info[0][0].lower()
    try:
        if serial == 'nm00012':
            from engines.system246_tc3_ring_relay import fingerprint
            region = fingerprint(client)
            if region:
                return f'Time Crisis 3 [{region.upper()}] recognised; link with: pine_link.py --tc3-link A B'
        if serial == 'nm00026':
            # TED1 cab, TED2 export cab and TEDL Live Monitor share one
            # identity; the role comes from instruction words only.
            from engines.system256_t5dr_live_relay import hub_hint
            hint = hub_hint(client)
            if hint:
                return hint
        if serial == 'nm00032':
            from engines.system256_tc4_fingerprint import fingerprint as tc4
            region = tc4(client)
            if region:
                return (f'Time Crisis 4 [{region}] recognised. Close the hub before running the bounded '
                        'two-cabinet trial: python research/tc4/pair_trial.py A B --count 4 '
                        '(substitute the two detected endpoints for A and B).')
    except (OSError, EOFError, RuntimeError, ValueError):
        return None
    return None
