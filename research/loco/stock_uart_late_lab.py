"""Single disposable Cobra late-join experiment with the INCLUDED card reader.

This is NOT a hub configuration or supported startup feature. It is a
separately authorized one-VM research tool, Linux stock PCSX2x6 v0.2.22
IOP interpreter only. Cannot fence unannounced emulator GUI resets.

It launches only the built-in reader model in a brand-new local card dir;
it never launches, resets or terminates the emulator. No runtime changes
to main's reader lease admission or game profiles.
"""
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

from arcade_profiles import identify
from adapters.reader.card_inventory import valid_saved_name
from pine_sol import Pine
from platforms.linux import process_identity
from research.loco.stock_uart_bridge_probe import BridgeRejected
from research.loco.stock_uart_late_owner import InterpreterLateOwnerBridge


def _parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pine',required=True,
                   help='existing isolated emulator Unix PINE socket')
    p.add_argument('--profile-id',required=True,choices=('cobra.ex','cobra.jp'))
    p.add_argument('--expected-pid',required=True,type=int)
    p.add_argument('--expected-start-ticks',required=True,type=int)
    p.add_argument('--profile-root',required=True,type=Path,
                   help='XDG_CONFIG_HOME for a disposable, independently launched PCSX2')
    p.add_argument('--seconds',type=int,default=90)
    p.add_argument('--poll-ms',type=float,default=1.0)
    p.add_argument('--confirm-disposable',action='store_true')
    p.add_argument('--research-late-guest-writes',action='store_true')
    p.add_argument('--print-capture',action='store_true')
    return p


def _preflight(a):
    if sys.platform!='linux':
        raise BridgeRejected('late research CLI is Linux-only')
    if not a.confirm_disposable or not a.research_late_guest_writes:
        raise BridgeRejected('late research needs two explicit opt-ins')
    if not 10<=a.seconds<=180 or not 0.5<=a.poll_ms<=10:
        raise BridgeRejected('invalid bounded research duration')
    if not (a.expected_pid>0 and a.expected_start_ticks>0):
        raise BridgeRejected('invalid corroborated process identity')
    pine=Path(a.pine)
    if (not pine.is_absolute() or pine.is_symlink() or
            not pine.is_socket()):
        raise BridgeRejected('PINE endpoint must be an existing absolute local socket')
    root=a.profile_root
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise BridgeRejected('an absolute, nonlinked disposable profile is required')
    marker=root/'.pine-late-research-disposable'
    if marker.is_symlink() or not marker.is_file() or marker.stat().st_size>128:
        raise BridgeRejected('disposable profile must have an explicit research marker')
    if marker.read_text(encoding='ascii').strip()!='I CONFIRM THIS PROFILE IS DISPOSABLE':
        raise BridgeRejected('disposable marker text not accepted')
    if root.stat().st_uid!=os.getuid() or marker.stat().st_uid!=os.getuid():
        raise BridgeRejected('disposable profile owner mismatch')
    before=process_identity(a.expected_pid)
    if before is None or before.start_ticks!=a.expected_start_ticks:
        raise BridgeRejected('isolated emulator generation mismatch')
    # The selected profile MUST be the already running process's own
    # XDG config root. Merely supplying any random marker directory
    # cannot authorize writing to a different / live cabinet instance.
    raw=(Path('/proc')/str(a.expected_pid)/'environ').read_bytes()
    if len(raw)>1048576:
        raise BridgeRejected('oversized emulator environment')
    parts=raw.split(b'\0')
    config=next((os.fsdecode(x.split(b'=',1)[1])
                 for x in parts if x.startswith(b'XDG_CONFIG_HOME=')),None)
    if config is None or Path(config).resolve()!=root.resolve():
        raise BridgeRejected('disposable profile is not the PINE peer config root')
    if process_identity(a.expected_pid)!=before:
        raise BridgeRejected('emulator process changed during preflight')
    return before


def _card_evidence(card_dir):
    """Metadata-only evidence after the isolated reader exits normally."""
    result=[]
    if not card_dir.exists():
        return result
    for file in sorted(card_dir.iterdir()):
        if not valid_saved_name(file.name) or file.is_symlink() or not file.is_file():
            continue
        data=file.read_bytes()
        result.append({'file':file.name,'bytes':len(data),
                       'sha256':hashlib.sha256(data).hexdigest()})
    return result


def main(argv=None):
    p=_parser()
    args=p.parse_args(argv)
    peer=None
    reader=None
    model=None
    original_sigterm=None
    private_dir=None
    stop=False

    def request_stop(signum,frame):
        nonlocal stop
        stop=True

    try:
        trusted=_preflight(args)
        original_sigterm=signal.signal(signal.SIGTERM,request_stop)
        private_dir=Path(tempfile.mkdtemp(prefix='pine-late-reader-'))
        private=private_dir
        cards=private/'cards'
        cards.mkdir(mode=0o700)
        sock=private/'reader.sock'
        command=[sys.executable,'-m','adapters.reader.c1231lr',
                 str(sock),str(cards),'--selected-card','blank']
        if args.print_capture:
            command.append('--print-capture')
        # The model writes only disposable cards. Its process and private
        # socket are distinct from all mainline users and prior research.
        model=subprocess.Popen(command,cwd=str(Path(__file__).resolve().parents[2]),
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              close_fds=True,start_new_session=True)
        deadline=time.monotonic()+4
        while not sock.is_socket():
            if model.poll() is not None:
                raise BridgeRejected('bundled reader model did not start')
            if time.monotonic()>deadline:
                raise BridgeRejected('bundled reader socket startup timed out')
            time.sleep(0.01)
        reader=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        reader.connect(str(sock))
        reader.setblocking(False)
        peer=Pine(args.pine)
        identity=identify(peer)
        if identity.id!=args.profile_id:
            raise BridgeRejected('unrecognized or incorrect Cobra revision')
        observed=peer.connection_snapshot()
        if observed is None or observed[1]!=args.expected_pid:
            raise BridgeRejected('PINE SO_PEERCRED does not match expected emulator')
        if process_identity(args.expected_pid)!=trusted:
            raise BridgeRejected('PINE process generation drifted')
        peer.pin_connection(observed[0])
        bridge=InterpreterLateOwnerBridge(
            peer,reader,observed[0],profile_id=args.profile_id,
            expected_process_identity=trusted)
        deadline=time.monotonic()+args.seconds
        print('LATE_RESEARCH_READY',
              f'profile={args.profile_id}',f'pid={args.expected_pid}',
              'reader=bundled',flush=True)
        while time.monotonic()<deadline and not stop:
            bridge.step()
            time.sleep(args.poll_ms/1000)
        print('LATE_RESEARCH_FINISHED',json.dumps({
            'attached':bridge.accepted,
            'handshake':bridge.initial_handshake_logged,
            'commands':dict(bridge.sent_packets),
            'reader_reply_counts':dict(bridge.delivered),
            'card_dir':str(cards),
            'boundary':'disposable-only; unqualified late card lifecycle',
        },sort_keys=True),flush=True)
        # Actual card-track proof is emitted AFTER model shutdown below.
        return 0 if bridge.initial_handshake_logged else 3
    except (OSError,EOFError,RuntimeError,ValueError,UnicodeError) as exc:
        print('LATE_RESEARCH_FAIL_CLOSED',type(exc).__name__,str(exc),flush=True)
        return 2
    finally:
        # Disconnect bridge before reader model teardown. Never stop the
        # emulator; do not reset it while any PINE writer is active.
        if reader is not None:
            reader.close()
        # The model may finish a magnetic-card commit upon disconnect.
        # Never delete its private directory before that exit is proven.
        model_stopped=model is None or model.poll() is not None
        if model is not None and not model_stopped:
            try:
                model.wait(timeout=5)
                model_stopped=True
            except subprocess.TimeoutExpired:
                print('LATE_RESEARCH_MODEL_UNQUIESCED: do not reset emulator',
                      file=sys.stderr,flush=True)
        if peer is not None:
            peer.close()
        if private_dir is not None:
            if model_stopped:
                # Report hashes/lengths only, not original card payloads.
                print('LATE_RESEARCH_CARD_EVIDENCE',
                      json.dumps(_card_evidence(private_dir/'cards')),flush=True)
                shutil.rmtree(private_dir)
            else:
                print('LATE_RESEARCH_QUARANTINED_DIR',
                      str(private_dir),file=sys.stderr,flush=True)
        if original_sigterm is not None:
            signal.signal(signal.SIGTERM,original_sigterm)


if __name__=='__main__':
    raise SystemExit(main())
