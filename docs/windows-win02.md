# WIN-02: host backend foundation

The shared backend is selected through platforms.get_backend(). Its capabilities
describe host operations, not game identification or writable session admission.
PINE protocol framing, fingerprints, engines, arbitration and lease semantics
remain in their existing modules.

Linux uses its existing /proc process identity, Unix socket inode/device,
SO_PEERCRED PID/UID verification, XDG private runtime configuration, no-follow
nonblocking file lock, owned subprocess launch and reset input. Existing
Pine(endpoint), hub.node.ProcessIdentity and process_identity imports remain
compatible. Socket identity lookup for a missing path now returns no evidence;
Cobra converts that to an explicit session error.

Windows exposes loopback TCP and existing console input only. No TCP owner
identity, writable attachment, private profile setup, lock or managed launch
is advertised. Missing evidence returns None; required unsupported operations
raise UnsupportedCapability. Never substitute a port or PID guess for proof.

This is a draft foundation, not a Windows release. Native Windows ownership
and managed launch belong to subsequent tasks. The existing explicit legacy
GT3 test launcher keeps its prior recursive socket enumeration behavior; no
new authorization path is introduced. Portable owned-Popen cleanup is unchanged.
The backend contract tests and CI matrix are included; actual Linux and Windows
test outcomes must be checked before merge. Research utilities not migrated in
this change still require a separate audit.
