"""Stock PINE must never become a writable GT3 installer by accident."""
import hashlib
import unittest
from dataclasses import replace
from adapters.gt3.install_safety import (
    GT3_IDENTITY, ORIGINAL_HOOKS, PROTOCOL,
    VmIdentity, HookWord, InstallIntent, AtomicCapabilities,
    AtomicInstallReceipt, AtomicEmulatorInstaller,
    InstallationCoordinator, InstallationUnavailable, InstallationUncertain,
)


def vm(pid=120, birth=10, socket_epoch=1, guest_epoch=22):
    return VmIdentity(pid, birth, 778, socket_epoch, guest_epoch)


def intent(identity=None, generation=14):
    payload = b'\x90\x00\x00\x00' * 988
    hooks = tuple(HookWord(addr, original, original ^ 0x0c001000)
                  for addr, original in ORIGINAL_HOOKS)
    return InstallIntent(identity or vm(), generation, payload,
                         hashlib.sha256(payload).hexdigest(), hooks,
                         0x00A24140, 0x00FCF840)


def capability(**changes):
    settings = dict(protocol=PROTOCOL, exclusive_ee_cpu=True,
                    controlled_iop_boundary=True,
                    coherent_ee_instruction_cache=True,
                    authenticated_vm_epoch=True,
                    native_guest_allocation=True,
                    guest_owned_commit=True,
                    compare_original_hooks=True,
                    uncertain_result_quarantine=True)
    settings.update(changes)
    return AtomicCapabilities(**settings)


def receipt(request):
    return AtomicInstallReceipt(request.vm, request.generation,
                                request.expected_sha256, 14,
                                request.arena_base, True, True, True, True, True)


class FakePine:
    def __init__(self):
        self.reads = self.writes = 0

    def info(self):
        self.reads += 1
        return GT3_IDENTITY, 1  # paused status is not a VM lease

    def words(self, *_):
        self.reads += 1
        return ()

    def write32(self, *_):
        self.writes += 1
        raise AssertionError('must never write through ordinary PINE')


class FakeAtomic(AtomicEmulatorInstaller):
    """Simulates a trusted emulator extension; not a real installer."""
    def __init__(self, *, caps=None, reply=None, error=None):
        self.caps = caps if caps is not None else capability()
        self.reply = reply
        self.error = error
        self.calls = 0

    def capabilities(self):
        return self.caps

    def transact(self, request):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return receipt(request) if self.reply is None else self.reply


class NativeInstallSafetyTests(unittest.TestCase):
    def test_ordinary_pine_paused_or_writable_still_cannot_attempt(self):
        pine, gate = FakePine(), InstallationCoordinator()
        with self.assertRaisesRegex(InstallationUnavailable, 'stock PINE'):
            gate.install(intent(), pine, operator_authorized=True)
        self.assertEqual((pine.reads, pine.writes), (0, 0))
        self.assertEqual(gate.status(vm()), 'unattempted')

    def test_explicit_exact_bool_authorization(self):
        gate, provider = InstallationCoordinator(), FakeAtomic()
        for consent in (False, None, 1, 'yes'):
            with self.subTest(consent=consent), self.assertRaises(InstallationUnavailable):
                gate.install(intent(), provider, operator_authorized=consent)
        self.assertEqual(provider.calls, 0)

    def test_every_emulator_side_guarantee_is_mandatory(self):
        flags = (
            'exclusive_ee_cpu', 'controlled_iop_boundary',
            'coherent_ee_instruction_cache', 'authenticated_vm_epoch',
            'native_guest_allocation', 'guest_owned_commit',
            'compare_original_hooks', 'uncertain_result_quarantine',
        )
        for key in flags:
            with self.subTest(key=key):
                provider = FakeAtomic(caps=capability(**{key: False}))
                with self.assertRaises(InstallationUnavailable):
                    InstallationCoordinator().install(intent(), provider, operator_authorized=True)
                self.assertEqual(provider.calls, 0)

    def test_wrong_protocol_and_truthy_nonboolean_rejected(self):
        for props in (dict(protocol='stock-pine'), dict(exclusive_ee_cpu=1)):
            with self.subTest(props=props):
                provider = FakeAtomic(caps=capability(**props))
                with self.assertRaises(InstallationUnavailable):
                    InstallationCoordinator().install(intent(), provider, operator_authorized=True)
                self.assertEqual(provider.calls, 0)

    def test_original_hook_count_address_order_and_payload_checksum(self):
        baseline = intent()
        for changes in (
            dict(hooks=baseline.hooks[:-1]),
            dict(hooks=tuple(reversed(baseline.hooks))),
            dict(hooks=baseline.hooks[:-1] + (baseline.hooks[0],)),
            dict(expected_sha256='0' * 64),
            dict(compiled_payload=b'\0' * 4),
            dict(arena_base=baseline.arena_base+1),
            dict(bootstrap_base=baseline.arena_base),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(baseline, **changes)

    def test_emulator_epoch_cannot_be_inferred_from_pine_connection(self):
        with self.assertRaises(ValueError):
            vm(guest_epoch=0)
        with self.assertRaises(ValueError):
            VmIdentity(120, 10, 778, 1, 22, ('other', 'revision', '1.10'))

    def test_one_atomic_transaction_and_same_process_no_retry(self):
        gate, provider = InstallationCoordinator(), FakeAtomic()
        i = intent()
        self.assertTrue(gate.install(i, provider, operator_authorized=True).proves(i))
        with self.assertRaises(InstallationUnavailable):
            gate.install(intent(generation=15), provider, operator_authorized=True)
        self.assertEqual(gate.status(i.vm), 'attempted-restart-required')
        self.assertEqual(provider.calls, 1)

    def test_reconnect_and_reset_still_same_process_generation(self):
        gate, provider = InstallationCoordinator(), FakeAtomic()
        gate.install(intent(), provider, operator_authorized=True)
        with self.assertRaises(InstallationUnavailable):
            gate.install(intent(vm(socket_epoch=99, guest_epoch=23), 15),
                         provider, operator_authorized=True)
        self.assertEqual(provider.calls, 1)

    def test_reused_guest_generation_rejected_even_on_different_pid(self):
        gate, provider = InstallationCoordinator(), FakeAtomic()
        gate.install(intent(), provider, operator_authorized=True)
        with self.assertRaises(InstallationUnavailable):
            gate.install(intent(vm(pid=121), 14), provider, operator_authorized=True)
        self.assertEqual(provider.calls, 1)

    def test_truly_new_process_and_generation_can_attempt(self):
        gate, provider = InstallationCoordinator(), FakeAtomic()
        gate.install(intent(), provider, operator_authorized=True)
        next_vm = vm(pid=120, birth=11, guest_epoch=1)
        request = intent(next_vm, 15)
        self.assertTrue(gate.install(request, provider, operator_authorized=True).proves(request))
        self.assertEqual(provider.calls, 2)

    def test_timeout_or_exception_is_terminal_unknown(self):
        gate, provider = InstallationCoordinator(), FakeAtomic(error=TimeoutError('VM reset'))
        with self.assertRaises(InstallationUncertain):
            gate.install(intent(), provider, operator_authorized=True)
        self.assertEqual(gate.status(vm()), 'uncertain-restart-required')
        with self.assertRaises(InstallationUnavailable):
            gate.install(intent(vm(socket_epoch=88), 15), provider, operator_authorized=True)
        self.assertEqual(provider.calls, 1)

    def test_invalid_receipt_must_not_trigger_fallback_or_retry(self):
        request = intent()
        bad_receipts = (
            replace(receipt(request), applied_hooks=13),
            replace(receipt(request), vm=vm(guest_epoch=21)),
            replace(receipt(request), guest_arena_base=0x00933580),
            replace(receipt(request), iop_boundary_held=False),
            replace(receipt(request), ee_cache_coherent=False),
            replace(receipt(request), guest_worker_active=False),
            replace(receipt(request), payload_sha256='0' * 64),
        )
        for bad in bad_receipts:
            with self.subTest(bad=bad):
                gate, provider = InstallationCoordinator(), FakeAtomic(reply=bad)
                with self.assertRaises(InstallationUncertain):
                    gate.install(request, provider, operator_authorized=True)
                self.assertEqual(gate.status(vm()), 'uncertain-restart-required')
                self.assertEqual(provider.calls, 1)

    def test_missing_receipt_is_uncertain(self):
        class NoReceipt(FakeAtomic):
            def transact(self, request):
                self.calls += 1
                return None
        gate, provider = InstallationCoordinator(), NoReceipt()
        with self.assertRaises(InstallationUncertain):
            gate.install(intent(), provider, operator_authorized=True)
        self.assertEqual(provider.calls, 1)
        self.assertEqual(gate.status(vm()), 'uncertain-restart-required')


if __name__ == '__main__':
    unittest.main()
