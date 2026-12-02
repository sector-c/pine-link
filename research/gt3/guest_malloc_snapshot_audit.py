"""Read-only validation of GT3 debugger-assisted malloc PINE snapshots.

A newly allocated header does not prove it was the returned pointer.
Only report a full pass when pointer, Arcade reentry and guest health are proven.
"""
import argparse
import json
from pathlib import Path

ALLOCATED = 0xFFFFFFFF


def inspect(snapshots, header, requested_size, observed_v0=None,
            arcade_confirmed=False, clean_execution=False):
    if len(snapshots) < 2:
        raise ValueError("need before and at least one after snapshot")

    def get_block(snap):
        found = [b for b in snap.get("blocks", []) if b[0] == header]
        return found[0] if len(found) == 1 else None

    blocks = [get_block(s) for s in snapshots]

    def allocated(block):
        return (block is not None and block[2] == ALLOCATED and
                block[3] == ALLOCATED and
                block[1] - block[0] - 16 == requested_size)

    after = [allocated(b) for b in blocks[1:]]
    clean = all(s.get("initialized") and not s.get("errors") for s in snapshots)
    candidate = not allocated(blocks[0]) and all(after) and clean
    pointer = header + 16
    matched = observed_v0 == pointer if observed_v0 is not None else False
    return {
        "candidate_allocation_observed": candidate,
        "header": f"0x{header:08X}",
        "candidate_payload": f"0x{pointer:08X}",
        "requested_size": requested_size,
        "before_allocated": allocated(blocks[0]),
        "after_allocated": after,
        "snapshot_counts": [s.get("n") for s in snapshots],
        "observed_return_pointer": f"0x{observed_v0:08X}" if observed_v0 is not None else None,
        "return_pointer_matches_candidate": matched,
        "arcade_reentry_verified": arcade_confirmed,
        "clean_guest_execution_verified": clean_execution,
        "complete_test_passed": candidate and matched and arcade_confirmed and clean_execution,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path, nargs="+")
    parser.add_argument("--header", type=lambda v: int(v, 0), required=True)
    parser.add_argument("--size", type=lambda v: int(v, 0), default=0x8000)
    parser.add_argument("--observed-v0", type=lambda v: int(v, 0))
    args = parser.parse_args()
    snapshots = [json.loads(p.read_text(encoding="utf-8")) for p in args.snapshots]
    result = inspect(snapshots, args.header, args.size, args.observed_v0)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
