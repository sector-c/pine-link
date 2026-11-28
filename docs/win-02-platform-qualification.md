# WIN-02 follow-up: platform qualification

This follow-up retains the shared backend and does not change game protocol or fingerprinting logic. Windows loopback TCP discovery and terminal handling are independent of managed attachment. A TCP connection is not proof of process ownership.

- Windows extended console key sequences are consumed without treating the scan code as a reset command. Noninteractive input remains inert.
- Private evidence-file permissions are now an explicit capability. Windows rejects the POSIX umask operation instead of pretending it provides ACL isolation. The experimental continuous Cobra command rejects unsupported hosts before creating evidence files or opening IPC.
- Two standalone GT3 native research commands explicitly reject hosts without Linux Unix discovery. Their experimental transport and guest behavior have not been ported.
- The Unix-socket Cobra admission test fixture is explicitly Linux-only; AF_UNIX availability alone does not establish the backend's discovery support. The mocked continuous Cobra launcher test injects a backend rather than depending on native file permissions.

## Verification

Local Linux Python 3.13: `python -m unittest discover` passed 528 tests, including six new qualification tests. These cover terminal key sequences, empty/noninteractive input, private-permission rejection, unsupported discovery without connecting, native-host loopback TCP and capability reporting. Native Windows results are not yet available. The platform qualification workflow is intended to run the focused tests, CLI checks and full suite on both Ubuntu and Windows with Python 3.12.

## Remaining native Windows work

Verified process identity and endpoint ownership, profile ACL isolation and locking, managed launch and confirmed cleanup, real console interaction, and emulator/gameplay qualification remain open. Managed Windows operations must remain disabled until their respective guarantees are verified. No modified emulator or automatic writable attachment is introduced by this follow-up.
