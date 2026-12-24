# Opt-in private ordinary-render proof (source candidate)

This candidate is **not executed or certified**. The only testing of this
change was pure Python and mocked process/metadata validation. No existing
user project, app, media, installation, runtime artifact or receipt changed.
Do not run on the live editor or attempt ordinary rendering from any
unverified directory. No network, HTTP, browser or socket is created by
the proof.

The prior exact successful metadata-only preflight, exact source ZIP, and
both separate successful digest-bound smoke reports remain prerequisites.
Recompute and compare the complete earlier preflight object; never alter
its conservative status/false assertions or recreate report bindings.
The parent harness uses the already-existing static verification functions
to recheck the exact Python framework and FFmpeg/FFprobe receipt inventory,
file bytes, native load command closure and strict signatures, legacy root
coverage, source archive bytes and report bindings before extraction. The
same pins are checked again after successful rendering/decoding. The
operator must approve the exact complete preflight bytes (not a signature)
and each individual input digest; no report-derived implicit approval.

## Fixed actual command for later separate quiet window

From a reviewed, isolated source worktree, not the running app:

```
CUT_STUDIO_QA_PRIVATE_EDITOR_RENDER=1 PYTHONPATH=.:qa \
  nice -n15 /opt/homebrew/bin/python3 -B -m qa.offline_editor_execution \
  /canonical/private/source.zip SOURCE_SHA REVISION \
  /canonical/private/python-root /canonical/private/python-plan.json PY_PLAN_SHA PY_RECEIPT_SHA \
  /canonical/private/python-success.json PY_REPORT_SHA \
  /canonical/private/media-root /canonical/private/media-plan.json FF_PLAN_SHA FF_RECEIPT_SHA \
  /canonical/private/media-success.json FF_REPORT_SHA \
  /canonical/private/combined-preflight.json PREFLIGHT_SHA \
  --deny-original-root /opt/homebrew --approve-private-editor-render
```

Supply only previously approved exact pins, canonical owner-private paths
and any additional explicit legacy roots required by both receipts. Never
use arbitrary downloaded binaries, a blocked/unbound report, another
checkout's files, an installed tool substitution, or actual user media.
If prerequisites, sandbox, idle/resource limits, execution, output oracle
or cleanup fail, stop. There is no automatic retry or relaxed fallback.
Do not publish any private report, receipt, source archive or binary.

## Exact owned execution, policy and oracle

* Only checked manifest file bytes are individually staged into a new
  private source root. No extraction of unverified entries, source root
  writes by the renderer, external package installation or use of current
  application data. Parent supplies two own opaque 1280×720 RGBA PNGs
  (pure red and pure blue), registered sidecars and a fixed project JSON.
  Inputs are immutable to the sandboxed child. The child uses only copied
  CPython's isolated/no-site/no-bytecode entry, exact private prefixes and
  search paths plus the staged source root. It asserts the actual
  `server.py` import path, `CUT_STUDIO_DATA`, and configured copied
  `CUT_STUDIO_MEDIA_BIN` pair. It re-opens and validates the ordinary
  project and calls ordinary `server.render(project,token)` with the
  software H.264 default. No `isolated_assets` or hardcoded installed
  FFmpeg branch; no HTTP/upload/browser or real-project migration claim.
* The kernel Seatbelt profile is default-deny, denies all network, permits
  process execution only of the exact copied Python/FFmpeg/FFprobe
  executable paths, process-fork for Python's ordinary renderer child,
  exact pinned source/runtime/input file reads plus ancestor metadata and
  the existing explicit system-library allowlists. It grants file writes
  only within newly-created private `scratch/tmp` and
  `scratch/data/exports`; input, app, copied roots and unrelated user data
  remain unwritable. Legacy roots explicitly denied, no inherited loader
  overrides or PATH search fallback. The child uses a fresh private HOME,
  TMPDIR and 0077 umask. A separate tighter verifier profile grants no
  file writes or process-fork; only exact copied media executable paths and
  exact output file read. Nested policy compatibility is unverified; any
  actual denial is a blocker, not permission to expand scope.
* Each stage requires a fresh unambiguous >=90-second idle sample before
  launch. Reuses existing guard sampler for process/free/disk values;
  the checked empty flat sibling is only a process/disk sample input,
  never a stage-size substitute. Every checkpoint independently inventories
  **all** owned nested files (including staged app, scratch, output and
  parent-owned named stdout/stderr logs), through no-follow directory
  descriptors. Refuses links, multi-link files, foreign owners,
  nonprivate modes, unexpected device/depth/count or races; replaces flat
  byte count with exact recursive aggregate/max file bytes before invoking
  unchanged guard thresholds. Stage wall limits 75s/15s/15s/30s/15s,
  exact per-stage output caps, start-new-session and proven owned group.
  No arbitrary signal by path or process name. Every child is reaped only
  after verified owned group drainage; cleanup failure stops and retains
  only this unique owned QA scratch. No user/other application process is
  stopped.
* Parent independently reads copied FFprobe stream/frame/packet reports
  from separate guarded children: H.264 1280×720, six exact 30fps
  presentation timestamps, stereo AAC 48000 Hz, exact 9600 declared
  samples/channel, one 1024-sample priming packet with skip-sample
  indication, contiguous presentation packet durations including the
  partial final packet. Copied FFmpeg decodes every RGB pixel of exactly
  six frames; first three red, last three blue, correct-channel >=240,
  other channels <=16 (H.264 RGB conversion tolerance, not byte identity).
  Independent stereo PCM decode must have exact observed frame count and
  zero-valued samples including any bounded (<1024) codec padding beyond
  the declared 9600-sample presentation duration. Verifier children
  cannot write or replace the MP4; parent also checks output SHA before
  and after. Final named scratch inventory must be exactly the expected
  file set; the unique output and all proof files are removed on success.
* Successful execution would prove only this bounded ordinary-render
  image-cut fixture in these privately copied runtimes on this Mac. Broad
  app, independent full editor runtime, clean-Mac deployment, arbitrary
  codecs/plugins, license and redistribution status remain false.
  Presence of the source candidate or a successful preflight alone is not
  a successful execution result.

Pure unit fixtures:

```
PYTHONPATH=.:qa nice -n15 /opt/homebrew/bin/python3 -B -m unittest \
  qa.test_offline_editor_execution qa.test_offline_editor_smoke_plan \
  qa.test_guarded_hidden_psd_browser \
  qa.test_offline_private_runtime_smoke qa.test_offline_python_framework_smoke
```

## Actual initial refusal and subsequent diagnostic-only change

The first actual opt-in candidate run returned `ordinary-render`,
`childBlocked`, with verified owned process cleanup and no resource-guard
denial. No proof of successful ordinary rendering or output was obtained.
The initial runner did not preserve a diagnostic stage inside the child.
No cause can be established from that result alone.

Static AST inspection of the direct local import closure (125 modules)
found no direct top-level mkdir/write call. The ordinary module reads its
version, resolves its source/data paths and creates two ThreadPoolExecutor
objects; three dependent modules resolve their own source paths. The
`seed()` path makes directories only when called; this worker imports
`server` and never calls `seed()`. This is static evidence, not exhaustive
proof of behavior inside stdlib imports, constructors, or native code.

The later diagnostic candidate adds a fixed ordered stdout stage marker
protocol inside the copied worker, distinguishing interpreter entry,
stdlib and source-module import, private paths and copied-tool checks,
ordinary project load/validation, rendering and output state. Known
exception classes and the specific existing renderer task-error prefixes
are translated to a closed vocabulary without exception text. Before a
worker marker, bounded stderr can only classify predeclared indicators
(e.g. Seatbelt apply, permission, dyld, Python fatal initialization,
import, FFmpeg or missing file); unmatched output is unclassified, never
an inferred cause. The parent emits only allowed stage/code labels after
verified owned cleanup and rejects malformed/duplicate/out-of-order
markers. An output-oracle refusal is likewise attributed to a fixed proof
stage. No raw output, exception messages, paths or process IDs are printed.

No actual run of the diagnostic candidate has been performed; guard
thresholds, wall limits, profile, source archive/receipt linkage and
actual render commands remain unchanged. Do not relax policy on a failure.

## Actual diagnostic refusal and corrected embedded entry (source-only)

The subsequent guarded diagnostic run was also blocked before any worker
stage marker: `ordinary-render / childBlocked`, bounded stdout/stderr,
valid empty marker sequence, no payload, `UNCLASSIFIED_STDERR`, no
resource-guard evidence, and verified owned cleanup. That observation
does not establish a historical stderr cause.

Read-only ARM64 inspection of the exact copied CPython launcher stub
found its `_posix_spawn` call, the fixed
`Resources/Python.app/Contents/MacOS/Python` target string, and the
`posix_spawn: %s` error string. The earlier independently successful
framework smoke allowed both exact interpreter paths; its bound result
verified both the stub and embedded executable/base-executable identities.
The ordinary-render candidate had allowed only the stub plus the two
media binaries, omitting the stub's spawned interpreter.

Replace the ordinary-render command with the already independently
verified copied embedded executable. Replace the one exact Python
process-exec rule (do not add a second rule); the worker checks that
both actual executable identities are exactly the embedded path.
The remaining interpreter flags, prefixes, source and runtime pin
verification (including both prior smoke roles), private policy,
guard limits, process-group ownership and output oracles are unchanged.
The previous metadata-only preflight remains byte-identical and retains
its historical `entry` and false flags; its complete bound inputs already
attest both interpreter paths. A successful new ordinary proof separately
labels its actual entry as embedded. The fixed stderr vocabulary also
recognizes a launcher spawn indicator without leaking raw text.

This corrects a specific static launch dependency mismatch, not a proven
cause of the earlier unclassified failure. The new entry has not been
executed with the ordinary-renderer candidate. Do not broaden privileges
or repeat a failing test without concrete new evidence.


## Embedded-render progression and ASCII verifier filename (source-only)

The subsequent actual guarded embedded-executable attempt reached the
separate `output-clock` verifier, reporting `childBlocked`,
`PERMISSION_REPORTED`, no resource-guard denial, and verified owned cleanup.
This establishes that ordinary worker execution, its ordered completion
report and the initial exactly-one-output inventory passed. It does not
establish an independent clock, pixel, packet, or audio-output proof, or
identify the historical permission failure's cause.

The ordinary filename includes a middle dot (`U+00B7`). It is created
under the renderer's existing exact private export subpath authorization.
The tighter read-only verifier instead quotes the individual filename in
its literal rule using `json.dumps` with the default ASCII escapes;
therefore that rule contains the ASCII escape `\u00b7`. This static
encoding mismatch can be removed without adding any filesystem access or
relying on Seatbelt's interpretation of the escape.

After the owned render process group drains, the unsandboxed QA parent
checks the exact single ordinary output and owner-private export directory
using no-follow descriptors. It then renames that one file within the same
private directory to the reserved ASCII `verified-output.mp4` name. The
original and renamed entries must have the same inode, device, owner,
mode, single-link count, size and SHA-256; an unexpected entry or existing
destination refuses the operation. The parent verifies exact renamed
inventory and rechecks the complete pin before each copied verifier and at
the final inventory check. No bytes are re-encoded, copied or changed.
The verifier commands and the read-only literal rule both require exactly
this ASCII path; the original non-ASCII name is no longer accepted by
the verifier. All source/runtime/receipt binds, existing sandbox write,
network/process restrictions, numeric guard thresholds, output clock,
packet, pixel and audio oracles remain unchanged.

This change is pure/source-only; no actual copied runtime or ordinary
render was started with the new verifier path. Do not interpret its
presence or pure fixture tests as a successful independent output proof.


## Outer refusal diagnostic coverage (source-only)

The actual subsequent ASCII-filename candidate invocation exited early
with the prior generic `private ordinary proof prerequisites or
verification failed` reason. It produced no stage or guard evidence; no
ordinary renderer or output-clock completion can be inferred for this
attempt. The exact historical reason is unknown.

Static audit found a concrete diagnostic hole: the initial executor
resource checkpoint was outside `guarded_run`; a legitimate
`ownership.Blocked` (`RuntimeError`) at that checkpoint was caught by the
CLI's generic refusal, discarding its sanitized guard evidence. The final
checkpoint and metadata, scratch and other parent-side verification
failures were also not assigned explicit phases.

The source-only diagnostic correction labels fixed outer phases for
combined pin/recomputation/equality, scratch creation/validation, initial
and final resource checkpoints, copied runtime static rechecks, source
binding/staging, fixture and policy preparation, and final integrity.
Expected failures use a closed exception-class label without any raw
text or paths; an existing resource denial retains the existing sanitized
guard evidence. Exact owned cleanup remains mandatory, and a failed
cleanup explicitly refuses with `ownedCleanupUnverified`, never a success
claim. No sandbox rule, path access, pin, fixture, rendering command,
resource threshold or verifier oracle changed. These source-only mocked
checks do not establish why the previous actual invocation was refused.
No new actual attempt was performed.

## Actual guarded copied ordinary renderer proof (0.164.0)

The corrected fixed embedded Python / exact ASCII verifier path completed a
real private ordinary renderer run using the exact public 0.162.0 source ZIP,
bound CPython and FFmpeg smoke reports and pinned relocated runtime trees.
Independent read-only verification accepted six 1280x720 30fps frames with all
pixels within the declared two-color bounds, 9,600 presentation stereo PCM
samples, 10,240 decoded samples including silent AAC padding, exact packet
clock/priming and silence. Source/runtime pins and static signatures were
rechecked, and the private output and owned process/tree were removed. HTTP
was not started; network was denied by policy. This is only the exact synthetic
ordinary-render path, not general independent editor runtime, clean-Mac setup,
redistribution rights or permission to publish private runtime/output. No
private archive, report, output or runtime binary is included in this release.

## Second fixed ordinary project: transparent mirror composite (source-only)

The explicit selector `--project-proof mirror-composite` chooses a genuinely
different fixed synthetic project without accepting any user-selected path,
project, asset, effect parameters, or output settings. The existing default
two-cut proof remains unchanged. The same existing `CUT_STUDIO_QA_PRIVATE_EDITOR_RENDER=1`,
`--approve-private-editor-render`, source archive / receipt / runtime report
pins, paths and explicit deny-original-root arguments are still mandatory;
this extra selection does not authorize execution by itself.

The fixed input remains six 1280x720 frames at 30 fps and uses two image
tracks, not two adjacent cuts. A full red lower still spans all six frames.
An asymmetric upper PNG contains opaque blue on the left half and zero-alpha
green on the right (deliberately nonzero RGB underneath transparency).
It enters at frame 3 with the ordinary enabled horizontal-mirror effect.
The exact pinned 0.162.0 editor source already implements this ordinary
`mirrorHorizontal` / FFmpeg `hflip` effect on still images and straight-alpha
track compositing. The worker verifies the validated dimensions, clip spans,
track order, ordinary effect flag, and transform defaults before using the
unchanged actual `server.render` entrypoint. The independent worker report is
bound to the fixed composite selection; the old two-cut report cannot pass
this selection or vice versa.

The read-only decoded RGB oracle specifies red over the full first three
frames, then red left / blue right over the last three frames. Interior pixels
must meet the old high/low endpoint bounds (hot >= 240, other <= 16); a
four-column margin at each side of the known 4:2:0 seam is bounded separately
by green <= 32 and 180 <= red + blue <= 300. No pixels are ignored. This is a
bounded lossy-color test, not bit-exact lossless pixel equality. It refuses
reversed mirror orientation, leaked zero-alpha green, missing overlay, early
or late insertion, corrupted interior and corrupted seam. Existing full
6-frame video clock and AAC priming/presentation/decoded-padding silence
oracles remain identical. No new files outside the two exact synthetic
inputs/project and the existing owned scratch/output roots, new libraries,
sandbox privileges, wall/RSS/CPU/idle/byte thresholds or retries are added.

Explicit future guarded actual operation: use the same exact prior
`python3 -B -m qa.offline_editor_execution ... --deny-original-root /opt/homebrew
--approve-private-editor-render` command and all 17 pinned positional arguments,
from this candidate checkout, with only `--project-proof mirror-composite`
appended and a distinct private report filename. A successful report must
contain `projectProof: mirror-composite`,
`transparentMirrorCompositeVerified: true`,
`boundedChromaSeamWidthPixels: 8`, and the same strict ordinary renderer,
source/runtime pin, frame/audio/cleanup flags. A blocked result retains the
selection label but does not certify the composite. Do not retry blindly.

Pure source tests construct only fixed synthetic buffers and validate the
worker/policy/command/oracle; no actual copied interpreter, FFmpeg, media
render, user files, network, browser, or host editor is exercised by those
tests. The second actual project, third representative project, clean-Mac
installation, ordinary interactive editor execution, license/redistribution
rights remain unverified by this candidate.

Static read-only checks separately confirmed the existing pinned 0.162.0 ZIP
SHA-256, exact bytes of server.py, native_project_effects.py, and the native
position/scale/opacity modules against the public revision; the native
`validate`, `normalize_effects` and `render` function ASTs are unchanged in
the 0.164.0 checkout. The pure ordinary native metadata validation accepts
the exact fixed project with mocked synthetic asset lookup, satisfies the
worker's exact assertions and rejects substituted track order. This is not
a real media render or a claim that the copied runtime will execute it
successfully.

### Actual second fixed ordinary project (0.165.0)

The separate mirror-composite fixture passed on the exact already-bound
public 0.162 source archive and copied runtime. All six 1280x720 30fps decoded
frames satisfied the independent red/blue orientation and alpha oracle,
including the bounded eight-column chroma seam; no clear-green leakage.
9,600 presentation stereo samples and 10,240 decoded silent samples including
AAC padding, exact packet/priming clocks, runtime/source pins and static
signatures, and owned output/process cleanup passed. No HTTP/network was
started or permitted. Two exact bounded ordinary projects now have real
verification; independent interactive editor, clean-Mac installation,
redistribution rights and third representative project remain unverified.
