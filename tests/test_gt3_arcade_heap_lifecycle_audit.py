import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'research' / 'gt3' / 'arcade_heap_lifecycle_audit.py'
SPEC = importlib.util.spec_from_file_location('gt3_arcade_heap_lifecycle', PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
audit, backing_blocks = MODULE.audit, MODULE.backing_blocks


def snap(has_backing, sha='abc'):
    blocks = [[0x1000, 0x1030, 0xFFFFFFFF, 0xFFFFFFFF]]
    if has_backing:
        blocks.append([0x2000, 0x2000 + 16 + 0x380000, 0xFFFFFFFF, 0xFFFFFFFF])
    return {'blocks': blocks, 'errors': [], 'sha256': sha}


def test_valid_enter_exit_reenter():
    r = audit(snap(True), snap(False, 'xyz'), snap(True))
    assert r['passed']
    assert r['same_entry_reentry_heap_fingerprint']
    assert r['arcade_entry_backing'][0]['payload'] == '0x00002010'


def test_reject_retained_backing_after_exit():
    assert not audit(snap(True), snap(True), snap(True))['passed']


def test_reject_missing_backing_at_reentry():
    assert not audit(snap(True), snap(False), snap(False))['passed']


def test_reject_corrupted_snapshot():
    bad = snap(True)
    bad['errors'] = ['cycle']
    assert not audit(bad, snap(False), snap(True))['passed']


def test_free_block_not_mistaken_as_owned():
    data = snap(True)
    data['blocks'][1][2:] = [0, 0]
    assert not backing_blocks(data)
