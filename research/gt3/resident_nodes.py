"""Independently staged, continuously paused, owned GT3 adapters.

Fresh adapters can be grouped once. Running/resident reattachment and native
membership changes remain unsupported. The caller owns the pinned connection
and must maintain continuous emulator pause until a fresh host attaches.
"""
import json
from pathlib import Path
import subprocess

from hub.node import process_identity
from research.gt3 import managed_install as m
from research.gt3.disposable_supervisor import DisposableGt3Supervisor
from research.gt3.staging_transaction import StagingTransaction
from research.gt3.paused_pfim_bridge import verified_pfim_entry


class ResidentNode:
    def __init__(self, peer, process, *, explicitly_disposable=False,
                 builder=m.build_late_guest, identity_provider=process_identity,
                 stop_timeout=5):
        if explicitly_disposable is not True:
            raise m.InstallRejected('explicit disposable ownership required')
        if not 0 < stop_timeout <= 30:
            raise ValueError('invalid stop timeout')
        if not all(callable(getattr(process, n, None)) for n in ('poll','terminate','wait','kill')):
            raise ValueError('owned process handle required')
        self.peer, self.process = peer, process
        self.builder, self.identity_provider, self.timeout = builder, identity_provider, stop_timeout
        self.identity = identity_provider(getattr(process, 'pid', None))
        observed = peer.connection_snapshot()
        if self.identity is None or observed is None or observed[1] != process.pid:
            raise m.InstallRejected('verified local peer process required')
        self.epoch = observed[0]
        self.state, self.plan = 'new', None
        self.transaction = None
        self._check()

    def _check(self, *, paused=True):
        if (self.process.poll() is not None or self.identity_provider(self.process.pid) != self.identity
                or self.peer.connection_snapshot() != (self.epoch, self.process.pid)
                or not self.peer.connection_is_pinned(self.epoch)):
            raise m.InstallRejected('resident ownership or pinned transport lost')
        if paused:
            m._paused(self.peer)
        # Process and socket identity survive a native VM reset. Once staged,
        # the original executable may be restored and our resident code erased
        # without PINE changing its connection epoch or peer PID. Check a
        # bounded code prefix plus all integration sites before any caller
        # treats this node as resident. This detects observed resets, but a
        # reset/restore entirely between reads still requires a real VM epoch.
        if self.state in ('staged', 'bound'):
            x = self.plan
            addresses = tuple(a for a, _, _ in x.hooks)
            expected = tuple(new for _, _, new in x.hooks)
            size = min(len(x.code), 64)
            if (self.peer.words(addresses) != expected or
                    self.peer.block(x.allocation.base, size) != x.code[:size] or
                    self.peer.words(addresses) != expected):
                raise m.InstallRejected('resident guest lost after VM reset or code change')

    def prepare(self):
        if self.state != 'new':
            raise m.InstallRejected('node already prepared or consumed')
        self._check()
        stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
        plan = m._preflight(self.peer, stock, self.builder)
        # Same additional machine-code audit as FullResidentHost, before any write.
        verified_pfim_entry(plan.elf, plan.code, base=plan.allocation.base,
                            mailbox=plan.allocation.base + 0x1000)
        self._check()
        self.plan, self.state = plan, 'prepared'
        return self

    def stage(self):
        if self.state != 'prepared':
            raise m.InstallRejected('prepared node required')
        x = self.plan
        self.state = 'installing'
        try:
            self._check()
            if self.peer.words(tuple(a for a,_ in m.SIGNATURES)) != tuple(w for _,w in m.SIGNATURES):
                raise m.InstallRejected('original executable anchors changed')
            self._fresh_boundary()
            self.transaction = StagingTransaction(x)
            self.transaction.run(disposable_confirmed=True, guard=self._check,
                                 original=m._original, reserve=m.apply_general,
                                 write_block=m._write_block)
            self.state = 'staged'
            self.verify_staged()
        except BaseException:
            self.state = 'faulted'
            self.dispose()
            raise
        return self

    def _fresh_boundary(self):
        state, driver, seq, count, mask = self.peer.words(tuple(a for _,a in m.WATCHES))
        if state != 0 or not driver or seq or count or mask:
            raise m.InstallRejected('no longer at fresh pre-i.LINK boundary')

    def verify_staged(self):
        if self.state != 'staged':
            raise m.InstallRejected('fresh staged node required')
        try:
            return self._verify_staged()
        except BaseException:
            self.state = 'faulted'
            raise

    def _verify_staged(self):
        self._check()
        x = self.plan
        addresses = tuple(a for a,_,_ in x.hooks)
        expected = tuple(new for _,_,new in x.hooks)
        if self.peer.words(addresses) != expected or self.peer.words(addresses) != expected:
            raise m.InstallRejected('resident hooks changed')
        if self.peer.block(x.allocation.base, len(x.code)) != x.code:
            raise m.InstallRejected('resident adapter bytes changed')
        if self.peer.words((x.allocation.base-8, x.allocation.base-4)) != (0xffffffff,0xffffffff):
            raise m.InstallRejected('resident allocator markers changed')
        self._fresh_boundary()
        if self.peer.block(x.allocation.base+0x1000, 0xb40) != bytes(0xb40):
            raise m.InstallRejected('resident mailbox no longer fresh')
        self._check()
        return True

    def dispose(self):
        """Dispose one unbound node only; no guest memory writes or hot free."""
        if self.state == 'disposed':
            return
        if self.state == 'bound':
            raise m.InstallRejected('bound node must be disposed by its cohort')
        try:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=self.timeout)
                except (TimeoutError, subprocess.TimeoutExpired):
                    self.process.kill()
                    self.process.wait(timeout=self.timeout)
            if self.process.poll() is None:
                raise m.InstallRejected('node process disposal unconfirmed')
        except BaseException:
            self.state = 'faulted'
            raise
        self.state = 'disposed'


def _dispose_nodes(nodes):
    errors = []
    for node in nodes:
        try:
            node.dispose()
        except Exception as exc:
            errors.append(exc)
    if errors:
        raise m.InstallRejected('one or more node disposals unconfirmed') from errors[0]


class FreshResidentCohort:
    """One-time host attachment of independently staged fresh nodes."""
    def __init__(self, nodes, *, stop_timeout=5):
        self.nodes = tuple(nodes)
        if (not 2 <= len(self.nodes) <= 8 or
                len({n.identity for n in self.nodes}) != len(self.nodes) or
                len({id(n.peer) for n in self.nodes}) != len(self.nodes) or
                any(n.state != 'staged' for n in self.nodes)):
            raise m.InstallRejected('2..8 distinct fresh staged nodes required')
        if not 0 < stop_timeout <= 30:
            raise ValueError('invalid stop timeout')
        self.timeout = stop_timeout
        self.host = self.supervisor = None
        self.state = 'new'

    def attach(self):
        if self.state != 'new' or any(n.state != 'staged' for n in self.nodes):
            raise m.InstallRejected('cohort attachment is single use')
        try:
            for n in self.nodes:
                n.verify_staged()
            stock = json.loads(Path(__file__).with_name('native-patch-plan.json').read_text())
            self.host = m.FullResidentHost(tuple(n.peer for n in self.nodes),
                        tuple(n.plan.elf for n in self.nodes), stock,
                        explicitly_disposable=True, worker_entry='late-pfim',
                        coalesce_observed_key=True, key_refresh_seconds=1.0)
            self.supervisor = DisposableGt3Supervisor(self.host, tuple(n.process for n in self.nodes),
                                                       stop_timeout=self.timeout)
            self.host.attach_while_paused()
            for n in self.nodes:
                n.state = 'bound'
            self.state = 'resident'
            return self.host.status()
        except BaseException:
            self.state = 'faulted'
            self.dispose()
            raise

    def poll(self):
        if self.state != 'resident':
            raise m.InstallRejected('cohort not resident')
        try:
            for n in self.nodes:
                n._check(paused=False)
            self.supervisor.check()
            transition = getattr(self, '_lobby_transition', None)
            if transition is not None and not transition.acknowledged:
                transition.pre_poll(self)
            result = self.host.poll()
            if transition is not None and not transition.acknowledged:
                transition.check(self)
            return result
        except BaseException:
            self.state = 'faulted'
            self.dispose()
            raise

    def dispose(self):
        if self.state == 'closed':
            return
        try:
            if self.supervisor is not None:
                self.supervisor.dispose()
            else:
                if any(n.state == 'bound' for n in self.nodes):
                    raise m.InstallRejected('node belongs to another cohort')
                _dispose_nodes(self.nodes)
            if any(n.process.poll() is None for n in self.nodes):
                raise m.InstallRejected('cohort disposal unconfirmed')
        except BaseException:
            self.state = 'faulted'
            raise
        for n in self.nodes:
            n.state = 'disposed'
        self.state = 'closed'


class StagedGt3Installation:
    """Gt3Admission factory-compatible path using independent node records.

    All cohort plans are audited before any allocation. The public default
    remains ManagedGt3Installation until this path is qualified further.
    """
    def __init__(self, peers, processes, *, explicitly_disposable=False,
                 builder=m.build_late_guest, identity_provider=process_identity):
        peers, processes = tuple(peers), tuple(processes)
        if (not 2 <= len(peers) <= 8 or len(peers) != len(processes) or
                len({id(p) for p in peers}) != len(peers) or
                len({id(p) for p in processes}) != len(processes)):
            raise m.InstallRejected('2..8 distinct owned pairs required')
        self.nodes = tuple(ResidentNode(p, proc, explicitly_disposable=explicitly_disposable,
                                      builder=builder, identity_provider=identity_provider)
                           for p,proc in zip(peers,processes))
        if len({n.identity for n in self.nodes}) != len(self.nodes):
            raise m.InstallRejected('duplicate owned process')
        self.state, self.cohort, self.host = 'new', None, None

    def install(self):
        if self.state != 'new':
            raise m.InstallRejected('installation is single use')
        try:
            for n in self.nodes:
                n.prepare()
            for n in self.nodes:
                for other in self.nodes:
                    other._check()
                n.stage()
            self.cohort = FreshResidentCohort(self.nodes)
            result = self.cohort.attach()
            self.host = self.cohort.host
            self.state = 'resident'
            return result
        except BaseException:
            self.state = 'faulted'
            self.dispose()
            raise

    def poll(self):
        if self.state != 'resident':
            raise m.InstallRejected('not a resident installation')
        try:
            return self.cohort.poll()
        except BaseException:
            self.state = 'faulted'
            self.dispose()
            raise

    def dispose(self):
        if self.state == 'closed':
            return
        try:
            if self.cohort is not None:
                self.cohort.dispose()
            else:
                if any(n.state == 'bound' for n in self.nodes):
                    raise m.InstallRejected('node belongs to another cohort')
                _dispose_nodes(self.nodes)
            if any(n.process.poll() is None for n in self.nodes):
                raise m.InstallRejected('installation disposal unconfirmed')
        except BaseException:
            self.state = 'faulted'
            raise
        self.state = 'closed'
