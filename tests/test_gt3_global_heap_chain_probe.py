"""Synthetic heap-chain regressions for the read-only GT3 allocator probe."""
import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "research" / "gt3" / "global_heap_chain_probe.py"
SPEC = importlib.util.spec_from_file_location("gt3_heap_chain_probe", PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def fake_read(objects):
    def reader(address):
        return objects.get(address, 0)
    return reader


def sample_blocks():
    base = mod.START
    mid = base + 0x30
    obj = [base, mod.END, base, mid, 0, mod.VPTR]
    data = {mod.OBJ + i * 4: value for i, value in enumerate(obj)}
    # Allocated first block, payload 0x20 bytes, followed by a single free block.
    for i, value in enumerate((0, mid, mod.ALLOCATED, mod.ALLOCATED)):
        data[base + i * 4] = value
    for i, value in enumerate((base, mod.END, 0, 0)):
        data[mid + i * 4] = value
    return data


def test_valid_allocated_and_free_blocks():
    result = mod.inspect_chain(fake_read(sample_blocks()))
    assert result["blocks"] == 2
    assert result["allocated_count"] == 1
    assert result["free_count"] == 1
    assert result["errors"] == []


def test_invalid_pointer_detected():
    data = sample_blocks()
    data[mod.START + 4] = mod.START
    result = mod.inspect_chain(fake_read(data))
    assert result["errors"]


def test_uninitialized_object():
    result = mod.inspect_chain(fake_read({}))
    assert result["initialized"] is False


def test_rejects_mixed_allocation_markers():
    data = sample_blocks()
    data[mod.START + 12] = 0
    result = mod.inspect_chain(fake_read(data))
    assert any("marker" in error for error in result["errors"])
