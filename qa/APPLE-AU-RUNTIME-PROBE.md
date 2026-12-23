# Local self-check for the three fixed Apple audio workers

If the optional app-local worker for the chosen effect is already built,
`python3 -E -s -B apple_au_runtime_probe.py eq` (or `highpass`, `dynamics`)
will exercise it on a half-second generated stereo tone. The app exposes the
same diagnostic at its protected local POST /api/audio/apple-au-self-check
with exactly `{"effect":"eq","approve":true}`. Neither path uses a registered
original, writes a project/media asset, installs a worker, or enumerates other
plug-ins. Outputs are temporary and removed after each test.

The existing receipt check and worker process deadline are reused. A passing
status proves one exact filter recipe, bounded PCM duration and measured tone
gain on this machine; it does not constitute vendor plug-in validation. The
component code and the system manifest version are reported separately from
live unit version (not queried and consequently null). Worker unavailable,
busy/failure, bad output and implausible gain are not readiness outcomes.

The disposable Mac Chrome test uses all three local workers; it confirms
the supported expected gains (−6, −31.038, and −14.201 dB per channel),
a missing receipt isolates only its worker, and saved project/media/export
bytes remain unchanged. It intentionally renames only the disposable
Dynamics receipt and always restores it; explicit
CUT_STUDIO_QA_DISPOSABLE_AU=1 is mandatory. The separate
test_apple_au_worker_failure_browser.cjs tests actual after-output HiPass
nonzero exit and timeout against the project/media write route.

## Optional least-privilege OS policy for the same three offline units

Set `CUT_STUDIO_APPLE_AU_REQUIRE_SEATBELT=1` in the local server's launch
environment (also supported by the local diagnostic command). An unavailable
legacy macOS `sandbox-exec` or rejected policy fails closed. There is no
unsandboxed retry. Unset/0 preserves the previously supported isolated
process behavior; other values are refused. No OS, account, audio-device
or policy configuration is changed by the feature. Optional worker
compilation and registration remain explicit separate steps.

Only the same receipt-verified, already-built app-owned EQ/HiPass/Dynamics
workers are covered. The policy starts from deny default, explicitly denies
direct network operations, grants no file writes and grants one executable
path for the exact staged worker. The available read content comprises the
staged worker, its scratch directory entry, OS bootstrap root and /dev/null,
and Apple system libraries. Selected ancestor metadata is permitted to
resolve those paths. File content from the project, home, other scratch
directories, or other plug-ins is not allowed.

AVFoundation offline setup requires **two named local Mach services**
(`com.apple.audio.AudioComponentRegistrar` and `com.apple.audio.audiohald`).
On the tested Mac, allowing registrar only failed to initialize the worker;
the exact two services suffice, without a general Mach lookup allowance,
a plist preference read, or the Apple audio SandboxHelper. These Apple
services are trusted system dependencies: this is not proof about what
operating-system services themselves can access or provide. It does not
imply generic AU/VST3 hosting, undocumented cross-version guarantees,
or an OS-policy equivalent to the separate editor-wide App Sandbox.

Disposable Mac regression (already-built receipts for browser cases):

    PYTHONPATH=. CUT_STUDIO_QA_DISPOSABLE_AU=1 nice -n 18 python3 -B qa/test_apple_au_seatbelt.py -v
    CUT_STUDIO_APPLE_AU_REQUIRE_SEATBELT=1 CUT_STUDIO_QA_DISPOSABLE_AU=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 18 node qa/test_apple_au_runtime_probe.cjs
    CUT_STUDIO_APPLE_AU_REQUIRE_SEATBELT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 18 node qa/test_apple_dynamics_asset_browser.cjs

The standalone policy test exercises the real fixed Apple HiPass before
attempting a read/write of generated sentinels and a loopback connection
in an isolated QA-only copy. A direct control verifies those targets are
accessible without policy. No outside network or user files are probed.

## AUD-10 exact saved project capability query

`--scope-apple-au-capability PROJECT REVISION EFFECT` scopes the official MCP
`get_approved_apple_au_capability(project_id,expected_revision,effect)` tool
to one exact saved project revision and one of `eq`, `highpass`, or
`dynamics`. It returns only native WAV-picker **metadata eligibility** counts
and the current process's fixed app-owned worker receipt/registration,
Apple system manifest version, isolation policy, and static availability.
No registered media or effect output is opened, no worker is executed or
compiled, no files are installed, and there is no external plugin discovery,
sandbox enforcement claim or third-party AU/VST3 hosting.

The three native WAV-copy dialogs show the same receipt/policy and eligible
source count. A valid receipt is not runtime verification; the existing
explicit generated-signal self-check remains separate. The disposable Mac QA
checkout intentionally contains no local workers. Actual native UI tests
register a generated 0.5-second stereo PCM source, compare the exact official
SDK and native dialog/API readings for all three effects, verify that source
selection and consent cannot enable a missing worker, and verify unchanged
project/media/export bytes. No worker installation or runtime claim is made.
Runtime parity and generic plugin hosting remain separate unverified work.

```sh
PYTHONPATH=.:qa python -B -m unittest qa.test_mcp_apple_au_capability qa.test_apple_au_preflight
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/mcp/python \
  node qa/test_mcp_apple_au_capability_browser.cjs
```
