# Held actual official MCP stdio SDK acceptance (CI only)

The existing historical local SDK test records are not proof of the current
checkout's active SDK. On a fresh disposable standard GitHub macOS ARM64
runner, use the official MCP 2.4.0 SDK and its fixed 28-distribution closure.
Lock hashes are from the exact official PyPI version JSON wheel entries:
24 platform-independent py3 wheels, three CPython 3.13 macOS arm64 wheels
and one cp311-abi3 macOS arm64 wheel, total 8,988,857 bytes; metadata only was
read during preparation. No wheel has been downloaded or executed here.
The workflow refuses a different Python ABI or hash, source distribution,
missing dependency or dependency incompatibility. Only the initial PyPI
download phase is online; pip installation, dependency check and real SDK
tests are each in network-denied seatbelt processes with scrubbed env and
private temporary HOME/TMPDIR. No listener required; the test runner checks
loopback bind denial and refuses skipped tests. If host policy interrupts
SDK or child startup, no fallback. No user device, media or secrets.
The workflow is restricted to the exact branch, no merges or deployment,
no artifact upload, no binary redistribution. Checkout action pinned.
Four actual test methods use only synthetic files: SDK initialize/catalog,
reads/guides/revision/split plans, path/redaction refusals and exact scoped
approved split copy preserving original and unrelated project, one-shot
approval and native project revision. No render/undo or all 186 feature
coverage; not evidence until the CI run passes. No release change.
