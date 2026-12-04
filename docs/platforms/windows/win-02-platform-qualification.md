# WIN-02 follow-up: platform qualification

This follow-up retains the shared backend and does not change game protocol or fingerprinting logic. Windows loopback TCP discovery and terminal handling are independent of managed attachment. A TCP connection is not proof of process ownership.

- Windows extended console key sequences are consumed without treating the scan code as a reset command. Noninteractive input remains inert.
- Private evidence-file permissions are now an explicit capability. Windows rejects the POSIX umask operation instead of pretending it provides ACL isolation. The experimental continuous Cobra command rejects unsupported hosts before creating evidence files or opening IPC.
- Two standalone GT3 native research commands explicitly reject hosts without Linux Unix discovery. Their experimental transport and guest behavior have not been ported.
- The Unix-socket Cobra admission test fixture is explicitly Linux-only; AF_UNIX availability alone does not establish the backend's discovery support. The mocked continuous Cobra launcher test injects a backend rather than depending on native file permissions.

## Verification

Local Linux Python 3.13: `python -m unittest discover` passed 528 tests, including six new qualification tests. These cover terminal key sequences, empty/noninteractive input, private-permission rejection, unsupported discovery without connecting, native-host loopback TCP and capability reporting. Native Windows results are not yet available. The initial branch contained a proposed automatic workflow; it was removed before integration at the repository owner's request. GitHub Actions remains disabled. Use the local qualification procedure below.

## Remaining native Windows work

Verified process identity and endpoint ownership, profile ACL isolation and locking, managed launch and confirmed cleanup, real console interaction, and emulator/gameplay qualification remain open. Managed Windows operations must remain disabled until their respective guarantees are verified. No modified emulator or automatic writable attachment is introduced by this follow-up.

## Integration checkpoint and local qualification

WIN-02 is an architectural foundation, not an operational Windows release. The last code snapshot before integration (0ae1970) recorded 599 tests collected on Linux, 592 passed and seven native Windows tests skipped. The following commands are intended for local execution from the repository root, using Python 3.12 or newer:

```sh
python -m unittest tests.test_platform_backend tests.test_platform_qualification tests.test_windows_native tests.test_windows_peer tests.test_windows_profile tests.test_windows_job tests.test_windows_launch tests.test_windows_cohort tests.test_win02_qualify tests.test_owned_process_cleanup tests.test_persistent_pine -v
python pine_link.py --list-protocols
python pine_link.py --hub --check-config
python -m unittest discover -v
````

No new automatic GitHub Actions workflow is included in the merge. Existing repository workflows and settings are unchanged. Run the native suite on Windows at the consolidated qualification checkpoint. The experimental qualification launcher remains separate from production admission; managed launch, peer ownership and private-file-permission capabilities remain disabled on the Windows backend. See [native Windows primitives](windows-native-primitives.md) for outstanding requirements.
