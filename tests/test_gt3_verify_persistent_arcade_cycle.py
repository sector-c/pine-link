"""Synthetic tests for the captured GT3 persistent allocation lifecycle."""
import importlib.util
from pathlib import Path
P = Path(__file__).resolve().parents[1] / "research" / "gt3" / "verify_persistent_arcade_cycle.py"
spec = importlib.util.spec_from_file_location("gt3_cycle", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def state(menu=False, owned=True):
    start = m.START
    header = m.POINTER - 16
    next_header = header + 16 + m.SIZE
    a = m.ALLOC
    chain = [[start, header, 0, 0],
             [header, next_header, a, a] if owned else [header, next_header, 0, 0]]
    if menu:
        chain.extend([[next_header, next_header + 0x30, 0, 0],
                      [next_header + 0x30, next_header + 0x30 + 16 + m.MENU_SIZE, a, a]])
        next_header = chain[-1][1]
    chain.append([next_header, m.END, 0, 0])
    return {"object": [hex(start), hex(m.END), hex(start), hex(start), "0x0", "0x346098"],
            "blocks": chain, "n": len(chain), "errors": []}

def test_valid():
    assert m.verify(state(True), state(False), state(True))["passed"]

def test_candidate_freed():
    assert not m.verify(state(True), state(False, owned=False), state(True))["passed"]

def test_menu_not_released():
    assert not m.verify(state(True), state(True), state(True))["passed"]

def test_reentry_failed():
    assert not m.verify(state(True), state(False), state(False))["passed"]

def test_bad_link():
    corrupted = state(True)
    corrupted["blocks"][0][1] -= 16
    assert not m.verify(corrupted, state(False), state(True))["passed"]

def test_different_arcade_layout():
    other = state(True)
    other["blocks"][-1][3] = 32
    assert not m.verify(state(True), state(False), other)["passed"]
