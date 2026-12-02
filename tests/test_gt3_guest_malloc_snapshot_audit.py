import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "research" / "gt3" / "guest_malloc_snapshot_audit.py"
SPEC = importlib.util.spec_from_file_location("gt3_guest_malloc_snapshot_audit", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
inspect = MODULE.inspect

BASE = 0x1000
ALLOC = 0xFFFFFFFF


def snapshot(header, next_header, pf, nf):
    return {"initialized": True, "errors": [], "n": 1,
            "blocks": [[header, next_header, pf, nf]]}


def test_candidate_is_not_full_pass_without_return_pointer():
    before = snapshot(BASE, 0x20000, 0, 0)
    after = snapshot(BASE, BASE + 0x8010, ALLOC, ALLOC)
    result = inspect([before, after, after], BASE, 0x8000, observed_v0=0x9999)
    assert result["candidate_allocation_observed"]
    assert not result["return_pointer_matches_candidate"]
    assert not result["complete_test_passed"]


def test_requires_all_conditions_to_pass():
    before = snapshot(BASE, 0x20000, 0, 0)
    after = snapshot(BASE, BASE + 0x8010, ALLOC, ALLOC)
    assert inspect([before, after], BASE, 0x8000, observed_v0=BASE+16,
                   arcade_confirmed=True, clean_execution=True)["complete_test_passed"]


def test_wrong_size_rejected():
    assert not inspect([snapshot(BASE, 0x20000, 0, 0),
                        snapshot(BASE, BASE + 0x9010, ALLOC, ALLOC)],
                       BASE, 0x8000)["candidate_allocation_observed"]


def test_freed_block_rejected():
    before = snapshot(BASE, 0x20000, 0, 0)
    active = snapshot(BASE, BASE + 0x8010, ALLOC, ALLOC)
    freed = snapshot(BASE, BASE + 0x8010, 0, 0)
    assert not inspect([before, active, freed], BASE, 0x8000)["candidate_allocation_observed"]


def test_corrupt_snapshot_rejected():
    before = snapshot(BASE, 0x20000, 0, 0)
    after = snapshot(BASE, BASE + 0x8010, ALLOC, ALLOC)
    after["errors"] = ["cycle"]
    assert not inspect([before, after], BASE, 0x8000)["candidate_allocation_observed"]
