"""Fail-closed paired Arcade i.LINK selection for disposable GT3 test cohorts.

The two PCSX2 menu windows must be observed in lockstep. Sequentially
finishing guest A's menu before inspecting guest B can leave B in an
unobserved title/attract transition. This driver sends *only* bounded
Up/Down inputs and returns before Cross; it never initiates a connection.

The caller must own both emulator processes, verify PINE game identity, and
keep the relay polling separately. This code does not provide guest writes,
a pause command, or a production UI automation guarantee.
"""
from research.gt3.arcade_ilink_visual_guard import (
    ArcadeSelection, AmbiguousArcadeFrame, ILINK_INDEX, next_button)


class PairedNavigationRejected(RuntimeError):
    pass


def next_pair_actions(observations):
    """One discrete menu action per guest, only with two current valid frames."""
    if not isinstance(observations, (tuple, list)) or len(observations) != 2:
        raise PairedNavigationRejected('two current Arcade observations required')
    if any(not isinstance(obs, ArcadeSelection) or
           not 0 <= obs.index <= ILINK_INDEX for obs in observations):
        raise PairedNavigationRejected('unknown guest screen: refuse all keypresses')
    try:
        return tuple((idx, action) for idx, obs in enumerate(observations)
                     if (action := next_button(obs)) is not None)
    except AmbiguousArcadeFrame as exc:
        raise PairedNavigationRejected(str(exc)) from exc


def navigate_pair_to_ilink(observe, press, *, sleep, max_rounds=24,
                           stable_frames=2, max_stall_rounds=4):
    """Advance both menus round-robin; do NOT select i.LINK automatically.

    observe(index) must return an ArcadeSelection from a **fresh screenshot**,
    press(index, button) must send exactly one bounded, released keypress.
    An unrecognized frame or stalled guest fails closed, with no speculative
    Cross/Return input. Inputs are fully interleaved, never guest-by-guest.
    """
    if (not 1 <= max_rounds <= 100 or not 1 <= stable_frames <= 8 or
            not 1 <= max_stall_rounds <= 10):
        raise ValueError('invalid bounded navigation policy')
    stable = 0
    last = [None, None]
    stalls = [0, 0]
    history = []
    for _ in range(max_rounds):
        try:
            obs = (observe(0), observe(1))
        except (AmbiguousArcadeFrame, ValueError) as exc:
            raise PairedNavigationRejected('Arcade view lost; refuse blind input') from exc
        actions = next_pair_actions(obs)
        rows = (obs[0].index, obs[1].index)
        history.append(rows)
        if not actions:
            stable += 1
            if stable >= stable_frames:
                return {'selected_rows': rows, 'rounds': len(history),
                        'observed': tuple(history),
                        'ready_for_operator_verified_cross': True}
            sleep()
            continue
        stable = 0
        for i, button in actions:
            if last[i] == obs[i].index:
                stalls[i] += 1
            else:
                stalls[i] = 0
            if stalls[i] >= max_stall_rounds:
                raise PairedNavigationRejected(f'guest {i} menu navigation did not advance')
            last[i] = obs[i].index
            press(i, button)
        sleep()
    raise PairedNavigationRejected('paired Arcade i.LINK navigation exceeded bounded attempts')
