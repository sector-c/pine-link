"""Synthetic regression tests for GT3 research-only boot reservation pipeline."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "research" / "gt3"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


boot = load("experimental_boot_reservation")
shim = load("experimental_postinit_marker_shim")


def test_boot_stub_fits_original_executable_nop_cave():
    assert len(boot.stub()) == 12
    assert boot.CAVE + 4*len(boot.stub()) <= 0x0101B7C0


def test_correct_boot_handoff_jump_and_original_tail():
    assert boot.jword(3, boot.BOOT_CALL, boot.CAVE) == 0x0C406DE3
    assert boot.stub()[-2] == 0x08405BDC
    assert boot.BOOT_DELAY == 0x24050002


def test_exact_heap_geometry():
    assert boot.RESERVED_END - boot.RESERVED_START == 0x8000
    assert shim.EXPECTED[0x003531C8] == boot.RESERVED_END
    assert shim.EXPECTED[0x003531CC] == 0x01A453F0


def test_original_delay_slot_preserved_in_hook():
    assert shim.EXPECTED[0x001152CC] == boot.jword(3, boot.LINK_JAL, shim.BASE)
    assert shim.EXPECTED[0x001152D0] == 0x0200202D


def test_shim_reaches_original_runilink_and_restores_return():
    assert shim.SHIM_WORDS[7] == 0x0C0453F0
    assert shim.SHIM_WORDS[9] == 0xDFBF0010
    assert shim.SHIM_WORDS[10] == 0x03E00008
    assert shim.SHIM_WORDS[11] == 0x27BD0020


def test_shim_resides_entirely_in_reservation():
    assert boot.RESERVED_START <= shim.BASE
    assert shim.BASE + len(shim.SHIM_WORDS)*4 < shim.MARKER < boot.RESERVED_END


def test_preflight_failure_refuses_any_guest_writes():
    class Fake:
        pass
    # If even the first signature is incorrect the installer must fail
    # before attempting writes. Other signatures cannot make this pass.
    original = shim.read32
    calls = []
    def mismatch(_sock, addr):
        return 0
    def unexpected_write(*args):
        calls.append(args)
        raise AssertionError("guest RAM was modified")
    try:
        shim.read32 = mismatch
        original_write = shim.write32
        shim.write32 = unexpected_write
        try:
            try:
                shim.install(Fake())
            except ValueError as exc:
                assert "refusing to install" in str(exc)
            else:
                assert False, "preflight was accepted incorrectly"
        finally:
            shim.write32 = original_write
    finally:
        shim.read32 = original
    assert calls == []
