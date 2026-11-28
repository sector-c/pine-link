"""Read-only interpretation of the native Cobra cooperative eligibility predicate.

Records are the original 40-byte local/peer snapshots. This is a diagnostic,
not permission to alter gameplay state. Live reads can span game updates.
"""
import struct


def inspect_eligibility(mode, local, peer):
    if len(local) != 40 or len(peer) != 40:
        raise ValueError('expected two 40-byte native records')
    if type(mode) is not int:
        raise ValueError('expected integer native mode')
    phase = struct.unpack_from('<i', peer, 0)[0]
    status = struct.unpack_from('<i', peer, 16)[0]
    reasons = []
    for offset in (20, 21, 22, 24):
        if local[offset] != peer[offset]:
            reasons.append(f'option_{offset}_mismatch')
    if (local[25] == 2) != (peer[25] == 2):
        reasons.append('option_25_class_mismatch')
    if mode != 3:
        reasons.append('link_not_mode3')
    if phase == -1 and status == -1:
        reasons.append('peer_record_uninitialized')
    if status == 1:
        reasons.append('peer_status_blocks_entry')
    if phase >= 60:
        reasons.append('peer_phase_blocks_entry')
    return {'eligible': not reasons, 'reasons': reasons,
            'peer_phase': phase, 'peer_status': status,
            'local_selection_bits': struct.unpack_from('<I', local, 8)[0],
            'peer_selection_bits': struct.unpack_from('<I', peer, 8)[0]}
