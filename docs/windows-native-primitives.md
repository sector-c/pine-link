# Native Windows primitives (implementation, not runtime qualification)

The Windows backend now supplies a query-only process identity (PID plus absolute Windows creation FILETIME) and exclusive file-handle locking for an already trusted profile directory. Identity is absent if the process cannot be queried or is not running. The lock denies concurrent opens and rejects final-component reparse points, non-disk files and hard links; it does not establish parent-directory trust or ACL isolation. No emulator admission, peer ownership or writable attachment is enabled by these primitives.

Validation on Linux: 534 tests collected, 531 passed, 3 Windows-only integration tests skipped. The native tests exercise identity and exit of a child process, lock contention across processes and hard-link rejection. The platform CI workflow includes these tests. Native Windows results must be obtained before treating the primitives as qualified. Existing managed launch, peer identity and private permission capabilities remain false on Windows.

Remaining: endpoint ownership tied to a verified process, profile ACL and parent-path isolation, emulator-specific TCP/profile launch integration, managed process cleanup qualification, current-main regression and live emulator tests.
