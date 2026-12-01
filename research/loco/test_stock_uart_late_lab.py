"""Research lab CLI gates, no emulator startup, PINE writes or game media."""
# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import hashlib
import io
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from . import stock_uart_late_lab as lab
from .stock_uart_bridge_probe import BridgeRejected


class LateLabCliTests(unittest.TestCase):
    def arguments(self,root,pine,*,optins=True,pid=123,ticks=900):
        args=[
            '--pine',str(pine),'--profile-id','cobra.jp',
            '--expected-pid',str(pid),
            '--expected-start-ticks',str(ticks),
            '--profile-root',str(root),
        ]
        if optins:
            args+=['--confirm-disposable','--research-late-guest-writes']
        return lab._parser().parse_args(args)

    def fresh_endpoint(self,base):
        endpoint=Path(base)/'pcsx2.sock'
        sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        sock.bind(str(endpoint))
        self.addCleanup(sock.close)
        return endpoint

    def test_cli_requires_explicit_optins_and_never_opens_pine_by_default(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            args=self.arguments(root,endpoint,optins=False)
            with self.assertRaisesRegex(BridgeRejected,'two explicit opt-ins'):
                lab._preflight(args)
            with patch.object(lab,'Pine') as pine:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(lab.main([
                        '--pine',str(endpoint),'--profile-id','cobra.jp',
                        '--expected-pid','123','--expected-start-ticks','900',
                        '--profile-root',td]),2)
                pine.assert_not_called()

    def test_nonpositive_process_ticks_or_pid_fail_before_any_filesystem_write(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            root.joinpath('.pine-late-research-disposable').write_text(
                'I CONFIRM THIS PROFILE IS DISPOSABLE')
            for pid,ticks in ((-1,900),(123,-1),(123,0),(0,900)):
                with self.subTest(pid=pid,ticks=ticks):
                    args=self.arguments(root,endpoint,pid=pid,ticks=ticks)
                    with self.assertRaisesRegex(BridgeRejected,'invalid corroborated'):
                        lab._preflight(args)

    def test_no_disposable_marker_blocks_owner(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            with self.assertRaisesRegex(BridgeRejected,'research marker'):
                lab._preflight(self.arguments(root,endpoint))

    def test_wrong_disposable_marker_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            (root/'.pine-late-research-disposable').write_text('wrong')
            with self.assertRaisesRegex(BridgeRejected,'marker text'):
                lab._preflight(self.arguments(root,endpoint))

    def test_real_marker_and_process_bound_profile_are_required(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            (root/'.pine-late-research-disposable').write_text(
                'I CONFIRM THIS PROFILE IS DISPOSABLE')
            identity=SimpleNamespace(pid=123,start_ticks=900,boot_id='boot')
            with patch.object(lab,'process_identity',return_value=identity),\
                 patch.object(Path,'read_bytes',return_value=(
                     f'XDG_CONFIG_HOME={td}\0'.encode())):
                self.assertEqual(lab._preflight(self.arguments(root,endpoint)),
                                 identity)
            with patch.object(lab,'process_identity',return_value=identity),\
                 patch.object(Path,'read_bytes',return_value=b'XDG_CONFIG_HOME=/wrong\0'):
                with self.assertRaisesRegex(BridgeRejected,'not the PINE peer'):
                    lab._preflight(self.arguments(root,endpoint))

    def test_pine_symlink_is_rejected_even_with_research_marker(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            link=root/'linked.sock'
            try:
                link.symlink_to(endpoint)
            except (OSError,NotImplementedError):
                self.skipTest('symlink privilege unavailable')
            with self.assertRaisesRegex(BridgeRejected,'local socket'):
                lab._preflight(self.arguments(root,link))

    def test_card_evidence_reports_only_numbered_track_hashes(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            (base/'card.bin').write_bytes(b'')
            (base/'card.bin.1').write_bytes(b'A'*69)
            (base/'card.bin.000').write_bytes(b'B'*69)
            (base/'card.1.png').write_bytes(b'png')
            (base/'card.bin.2.bak').write_bytes(b'X'*69)
            result=lab._card_evidence(base)
            self.assertEqual(result,[{
                'file':'card.bin.1','bytes':69,
                'sha256':hashlib.sha256(b'A'*69).hexdigest()
            }])

    def test_existing_output_symlink_is_not_read(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            private=root/'cards'
            private.mkdir()
            outsider=root/'source'
            outsider.write_bytes(b'private')
            try:
                (private/'card.bin.1').symlink_to(outsider)
            except (OSError,NotImplementedError):
                self.skipTest('symlink privilege unavailable')
            self.assertEqual(lab._card_evidence(private),[])

    def test_invalid_runtime_limits_prevent_owner(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            endpoint=self.fresh_endpoint(root)
            for seconds,poll in ((9,1),(181,1),(90,0.2),(90,11)):
                args=self.arguments(root,endpoint)
                args.seconds=seconds
                args.poll_ms=poll
                with self.assertRaisesRegex(BridgeRejected,'bounded research duration'):
                    lab._preflight(args)


if __name__=='__main__':
    unittest.main()
