"""Explicitly select the original EX phase-89 research relay for owned cabinets.

This only configures the relay. Windows process ownership, guest revision,
private profile, admission, cancellation and disposal remain enforced by the
existing QualificationCohort and CobraAdmission layers. Never use this module
to attach a relay to arbitrary running emulator processes.
"""
from arcade_profiles import EX, JP
from research.cobra_continuous_ex_jp_candidate import run


def make_relay(revision, *, phase89=False):
    """Pin an experimental relay policy for a single verified EX/JP cohort.

    Explicit False always wins over the research environment variable, so a
    normal managed launch cannot inadvertently opt in via its parent shell.
    """
    if revision not in ('ex', 'jp') or type(phase89) is not bool:
        raise ValueError('explicit supported Cobra revision and boolean relay policy required')
    if phase89 and revision != 'ex':
        raise ValueError('original phase-89 barrier is qualified for EX only')
    expected = EX if revision == 'ex' else JP

    def controlled_relay(clients, evidence, seconds, *, profile, cold):
        if profile is not expected:
            raise RuntimeError('managed relay revision differs from authorized cabinet pair')
        if cold is not True:
            raise RuntimeError('managed Cobra relay requires verified cold startup')
        return run(clients, evidence, seconds, profile=expected, cold=True,
                   phase89_barrier=phase89)

    return controlled_relay
