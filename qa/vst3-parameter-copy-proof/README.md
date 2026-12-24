# AUD-10: selectable app-owned static gain copy candidate

This source candidate is disabled by construction until a new, separate
actual proof returns exact artifact digests and those digests are reviewed
and pinned in fixed_vst3_parameter_local.py. The initial PINS table is
empty; neither registration nor native processing can run. Never copy
previous worker digests into this table. No real build, codesigning,
processing, registration or browser/media test was run in this source commit.

The prior .154 disposable parameter queue proof remains unmodified. This
candidate builds its exact authored queue processor and single fixed bundle
using the same already-local official SDK source/header/license pins, and a
new separately pinned authored host. In addition to re-running the old
1,024-frame queue proof against the new host, the candidate proof will
pass one exact static normalized point at sample zero to the queue for each
of four operator-selectable values, process only 48kHz stereo 24,000 frames
provided as exact PCM16-representable floats, verify all output float
samples against independent .25/.5/.75/1 gain, and compare saved CSG1 state.
Malformed input and step, failed/timed-out worker and retry are tested.
There is no arbitrary plugin path or discovery. The previous certified
fixed VST3 worker, binary pins, registration, API/dialog and MCP remain
unchanged.

## Next guarded proof sequence

Execute only in a disposable trusted worktree after all concurrent heavy
jobs finish, with already-local exact SDK header/license, Apple Silicon and
strict Seatbelt prerequisites:

    nice -n 15 python3 -B qa/vst3-parameter-copy-proof/build_and_prove.py --sdk-dir /path/to/pinned/sdk

Do not register on that first run. If all actual tests pass, record and
review the returned artifact hashes; pin only those four digests in the
new module in a separate commit. Rebuild and explicitly certify/register
only in the disposable QA worktree (not a live application):

    nice -n 15 python3 -B qa/vst3-parameter-copy-proof/build_and_prove.py --sdk-dir /path/to/pinned/sdk --register-fixed-parameter-copy
    CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE=1 CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fixed_vst3_parameter_native_copy_browser.cjs

Registration refuses any differing artifacts, invalid provenance, or
preexisting registration. It is private under
.fixed-vst3-parameter-copy-v1/ and not part of source archives/releases.
The browser test requires a certified isolated build, actual local native
source WAV registration and new selectable gain UI; .75 gain selected,
PCM24 copy and preview compared, project save/reopen and exact replay,
timeline edit and actual WAV output compared, wrong step/stale source/
receipt/worker failure refused without partial publish. No real vendor data.

The separate opt-in route/dialog permits only one registered canonical
48kHz stereo PCM16 WAV of exactly 24,000 frames and a typed integer step
0–3 (0.25/0.5/0.75/1.0 gain). Save a new independent PCM24 asset; never apply
in place. Each sample is independently checked against the expected
dyadic gain. The saved fixedVst3Gain marker has a distinct
cut-studio.fixed-vst3-parameter-gain-copy.v1 schema with the exact step,
worker/header digests and original/output PCM digests. Existing portable
package/interchange refusal and derived-asset chaining guards apply to
that marker; previous fixed half-gain copies cannot be replayed as the
new parameter copy. No product MCP tool is introduced in this source
candidate. The old exact fixed-copy MCP remains unchanged. The new route
is not a generic parameter editor, real-time processor, controller
discovery or third-party host.

Pure unit tests check source pins/oracles, unconfigured gates, typed
selection, mocked worker PCM verifier and exact replay/rejection,
and existing marker package refusal. They are not native proof. AUD10
remains partial.


### Actual standalone proof (2026-12-24)

The no-registration build/probe passed with the exact previously reviewed SDK header and notice, four artifact SHA-256 values now pinned only in the new module, four static gain steps of 24,000 stereo frames with independent exact PCM and CSG1 states, malformed input refused, failure/timeout rejected and deterministic retry. The separate old queue proof and strict isolation also passed. Native registration/UI proof is a separate next verification.


### Actual native app acceptance (2026-12-24)

Separately rebuilt all four pinned artifacts and registered them only in the disposable integrated QA worktree. Actual native Chrome .75-gain copy + save/reopen/replay succeeded with independent exact PCM and actual audio preview/WAV output, preview max deviation 0.000005587935447692871. Failure and timeout published no derived asset; source/saved project unchanged. The first unregistered proof validated all four 24,000-frame steps and exact states. No arbitrary vendor, controller discovery, generic host, user installation or native MCP was verified.

## Exact selectable-step MCP mode

Use a separate exclusive operator-approved startup mode, after the exact
certified selectable worker is already enabled in a private disposable
checkout:

    python3 -B cutstudio_mcp.py --data-root /absolute/private/data --approve-fixed-vst3-parameter-copy ASSET_ID WAV_SHA256 STEP_INDEX - -

For a replay, replace the two dashes with the exact prior registered
derived asset ID and whole WAV SHA-256. The startup step must be one of
0, 1, 2 or 3 (gain .25, .5, .75 or 1.0). Requests must supply the identical
source ID, integer step_index, and previous_id (null initially) via the
exclusive apply_approved_fixed_vst3_parameter_copy tool. No path, plugin
ID, other parameter or arbitrary value is accepted. The default MCP
server does not expose this mode. Explicit enable and operator approval
are required; the previous fixed-half MCP remains unchanged.

The store requires private owner-only source registration directories,
strict canonical 24,000-frame PCM16 WAV with the exact whole WAV digest,
and a private staged copy. For replay the previous PCM24 registration
must have the same selectable schema and step and the exact native recipe
binding the original/output PCM digests, worker pins and stored state.
The existing certified app-owned strict queue worker and independent
native Python sample verifier run only on the private stage. After native
registration the output is independently checked again for exact canonical
PCM24 layout and matching output PCM digest before no-overwrite atomic
registration publication. Original source/prior metadata and artifact
pins are rechecked; changed inputs, invalid registration or a failed or
timed-out worker publish nothing. Success consumes the one-use startup
approval. It returns only IDs of the explicitly approved source and
newly registered copy, declared step, and bounded technical/state
booleans; no waveform/PCM, path, plugin binary, raw digest, project
contents or arbitrary vendor hosting. The project timeline is not changed.

Mock/temporary-fixture unit tests exercise the actual native Python
independent sample verifier, exact prior replay, invalid step/metadata/
source digest, failure and changed-witness rollback, and mismatched
registered PCM refusal without running a plugin, FFmpeg or browser.
The optional real SDK verification in the disposable native browser test
must be run only after the actual certified selectable worker registration,
when no heavy jobs are active:

    CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE=1 CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_FIXED_VST3_PARAMETER_MCP=1 PYTHON=/absolute/mcp-venv/bin/python node qa/test_fixed_vst3_parameter_native_copy_browser.cjs

This compares exact actual native and MCP source-bound copies (including
prior replay) and checks default-off/exclusive typed approval, failure,
timeout, digest and wrong-step refusal and source/project invariance. No
general vendor plugin execution or parameter automation is implied.
