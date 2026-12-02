"""Deterministic fingerprints of GT3 global allocation-chain snapshots.

Input is a list of [header_address, next_header_address, prev_free, next_free].
Do not mistake a stable fingerprint for a safe adapter-owned allocation.
"""
import hashlib
import json

def fingerprint(blocks):
    return hashlib.sha256(json.dumps(blocks, separators=(",", ":")).encode("ascii")).hexdigest()

def compare(reference, candidate):
    if not reference or not candidate:
        return {"same": False, "error": "missing allocation-chain snapshot"}
    def index(entries):
        return {row[0]: tuple(row[1:]) for row in entries}
    a,b=index(reference),index(candidate)
    return {
        "same": fingerprint(reference) == fingerprint(candidate),
        "reference_fingerprint": fingerprint(reference),
        "candidate_fingerprint": fingerprint(candidate),
        "added_headers": [f"0x{x:08X}" for x in sorted(b.keys()-a.keys())],
        "removed_headers": [f"0x{x:08X}" for x in sorted(a.keys()-b.keys())],
        "changed_headers": [f"0x{x:08X}" for x in sorted(a.keys()&b.keys()) if a[x]!=b[x]],
    }
