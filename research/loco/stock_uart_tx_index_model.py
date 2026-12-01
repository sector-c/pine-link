"""Research-only model of the original Cobra IOP UART TX-drain routine.

Source: a read-only original JP CBR1 resident IOP code snapshot, disassembled
at 0x05EF84..0x05F064 (original register-value paths, not a game patch).

The model deliberately excludes concurrent game writes, interrupt races,
recompiler invalidation, UART MMIO side effects and IOP thread preemption.
It does NOT authorize overriding or normalizing invalid live ring cursors.
"""
# SPDX-License-Identifier: GPL-3.0-only

CAPACITY = 256


def model_tx_drain(writer, drain, budget, *, capacity=CAPACITY):
    """Return (new drain, bytes sent) for one source-level serial output call.

    Original struct: writer=global +0x18, drain=global +0x1C,
    backing=global +0x10 and capacity=global +0x14.

    0x05EF94: slt $2,$9,$6  (writer < drain selects wrapped segment)
    0x05EFAC: addiu $8,0,B (original B=16, research B=82/96/128/255)
    0x05EFB0..0x05F058: send from tail, wrap if needed, then send head.
    """
    if not isinstance(writer,int) or not isinstance(drain,int) or not isinstance(budget,int):
        raise TypeError('integer ring values required')
    if not 2 <= capacity <= 65536 or not 0 <= writer < capacity or not 0 <= drain < capacity:
        raise ValueError('invalid original UART queue state')
    if not 1 <= budget < capacity:
        raise ValueError('invalid source/patch send budget')
    if writer == drain:
        return drain, 0
    remaining = budget
    sent = 0
    if writer < drain:
        # 0x05EFB0..0x05EFC8: bytes available before the end of buffer.
        at_end = capacity - drain
        first = min(remaining, at_end)
        sent += first
        remaining -= first
        # 0x05EFC4 reset index when the tail is exhausted.
        drain = 0 if first == at_end else drain + first
    if remaining and drain < writer:
        # 0x05F00C..0x05F028: optionally send the wrapped head.
        second = min(remaining, writer-drain)
        sent += second
        drain += second
    return drain, sent
