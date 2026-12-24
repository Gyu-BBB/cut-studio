# Independent private copied-FFmpeg smoke (QA04 partial)

This is an opt-in acceptance checker for the exact already-built private
v2 relocation receipt and plan. It is a **private local GPL-build** test,
not permission to redistribute the media tools or a complete clean-Mac,
Python, editor, hardware acceleration, font/plugin or legal certification.
The receipt continues to record its original static-only evidence; the smoke
never rewrites the receipt, plan or installed source. Do not publish any
private copied binaries, source plan paths, or runtime receipt.

## Run only after review and quiet resource guard

Use an explicitly prepared owner-private runtime (0700), the separately
pinned source plan (0600), and the unchanged pinned `RELOCATION.json` (0600).
The invocation requires **both** explicit opt-ins. Pass the previously
approved SHA-256 values, not a new unreviewed receipt or user data path.

```
CUT_STUDIO_QA_PRIVATE_FFMPEG_SMOKE=1 python3 -B offline_private_runtime_smoke.py \
  /absolute/private-runtime /absolute/private-plan.json PLAN_SHA256 RECEIPT_SHA256 \
  --deny-original-root /absolute/original-package-manager-root \
  --approve-private-ffmpeg-smoke
```

The exact pinned manifest must name only `bin/ffmpeg`, `bin/ffprobe` and the
private relocator's bounded `lib/dNNNN.dylib` image inventory. The checker binds
the receipt to the canonical exact plan digest and source pins, validates
private ownership/modes/no links, verifies every copied file hash/size,
re-inspects actual ARM64 Mach-O load commands and checks strict code signatures.
All declared original source/alias paths must be covered by explicit legacy
root denial. Plan and receipt must be the original static-only private
records, never a claim of redistribution rights or prior independent-copied
execution. The original installation is not read by any copied process;
original path strings are never passed as tool arguments.

Every copied command runs at low priority behind the existing resource guard,
with a fresh default-deny Seatbelt policy: only exact pinned media executables
may run; only exact pinned image files, explicit system shared libraries and
required metadata ancestors are readable; original roots are explicitly
excluded; no file writes or network access are allowed. Environment contains
only private scratch HOME/TMPDIR and fixed system PATH/locale, not inherited
DYLD/PYTHON/credential variables. Media is passed through bounded inherited
OS pipes, not temporary regular files or user media. No unsandboxed fallback.

The fixed proof sequence is:

1. Exact copied FFmpeg and FFprobe version responses and matching GPL build
   metadata. License/build flags are observations, not rights clearance.
2. FFprobe attempts to read a **test-owned** synthetic file sentinel outside
   its allowlist. A kernel permission error is required, not a format error.
   Original installation files and user data are not used as sentinels.
3. FFprobe attempts a connection only to a test-owned loopback listener.
   Immediate kernel permission denial must occur and the listener must
   accept no connection. No external host or protected media is contacted,
   even if the policy is unexpectedly ineffective.
4. The copied FFmpeg creates three frames of plain red, silent 32×32 H.264
   software-encoded fragmented MP4 in memory (`-an`). FFprobe must see exactly
   one video stream, no audio, 30fps, 32×32 yuv420p, and exact three frame
   times within 0.00001s of the expected CFR clock. A copied FFmpeg decode
   checks every RGB pixel remains red within fixed tolerance. No audio is
   generated or played and no actual user media is read or written.
5. Reverify exact plan/receipt/image hashes, native load declarations and
   code signatures unchanged. A successful output reports private copied
   pair smoke only, explicit GPL-build flag and no public rights or clean-Mac
   acceptance. Resource, sandbox, decoder or evidence failure refuses rather
   than loosening constraints or selecting another runtime.

Five source-only fixture tests pass: exact receipt/plan pin and static
commands, inventory and same-size hash mutation refusal, original alias root
coverage, default-deny/no broad file write/read, explicit approval, exact
silent video frame clock and permission-denial classification. Actual local
private relocation **metadata-only** compatibility was read: 94 image entries,
79,056,512 receipt bytes, exact plan/receipt binding and coverage of all
source aliases by the declared original root. No copied executable was
invoked by this review. Actual isolated copied-runtime smoke is prepared,
not executed during the concurrent regression. QA04 remains partial.

## Resource denial diagnostics (no guard changes)

A real first copied-runtime smoke attempt returned the existing generic
`CHUNK_4K_RESOURCE_UNAVAILABLE` and exit 1. Separate pre/post resource probes
were not the exact in-command samples; therefore neither the failing stage
nor the violated field was established. Runtime acceptance remained blocked.
The smoke guard now returns bounded `resourceGuard` evidence only on denial:
fixed stage (`version-primary`, `version-secondary`, `file-denial`,
`loopback-denial`, `silent-encode`, `frame-probe`, `pixel-decode`), checkpoint
(`before-start`, `child-active`, `after-exit`), first violated field, and the
exact available safe aggregate sample. Missing/failed sampling is reported
as `sampleUnavailable` without raw process/error data. No PIDs, process
names, tool arguments, file paths or other private data are included.

The common guard uses the same thresholds and same `ValueError` as before;
only the pure first-failed-field helper is shared with diagnostic output.
Checks occur before every child launch, while the child is active, and after
it exits. A before-start refusal never launches anything; an active refusal
kills/waits for only its own child. No retries, no unsandboxed fallback, no
additional resource acceptance. In particular a child that has not reached
its required nice value yet is still a denial, not a race to waive.

Separate read-only sandbox review: the copied primary tool has declared
system framework links including AVFoundation, VideoToolbox, Metal,
CoreImage, AudioToolbox and AppKit. The strict profile's system read allowlist
is limited to `/usr/lib` and `/System/Library`, and does not grant arbitrary
Mach-service lookups or extra config/font/plugin paths. The OS shared-cache
physical location and framework startup services may matter to loader
startup; successful simpler fixed-native workers under similar profiles do
not establish that the broader copied tool will start. This remains a
possible, unverified failure class distinct from resource denial. The
sandbox profile has not been loosened and no copied command was launched
while preparing diagnostics. A subsequent quiet guarded attempt can identify
the actual failure stage without assuming a loader problem or weakening
policy.

## Distinguish timeout from a resource denial (QA04 remains partial)

A subsequent actual digest-bound attempt reported only
`private runtime smoke timeout` (exit 1). The separate preflight sample did
not establish whether startup, a later smoke command or drain of inherited
pipes caused the timeout. The previous report therefore has **no proven
timeout stage or loader failure cause**. It is not a successful runtime
report and cannot satisfy the offline editor planner.

The timeout now has fixed, bounded `timeout` evidence in addition to the
unchanged blocked reason:

- `stage`: the command's existing fixed stage label.
- `phase`: `child-active` if the direct child was running at the deadline,
  or `pipe-drain-after-exit` if it had exited but the parent was still
  waiting for pipe events.
- `deadlineSeconds`: the existing 15-second command or 5-second loopback
  deadline. The strict elapsed-time comparison and resource limits are
  unchanged. No additional smoke execution time is granted.
- `ownChildKillRequested`: true only if a signal was requested successfully
  through the launched Popen object. A direct child already exited is not
  signalled.
- `ownChildWaitVerified`: true only if the direct child's exit was confirmed
  through wait and the matching Popen return code. A separate two-second
  cleanup-only wait after the deadline is bounded; failure does not trigger
  retry and remains unverified.
- `parentDescriptorsClosedVerified`: true only if closing the parent selector
  and each parent pipe completed and the pipe descriptors are closed.

Unknown labels/limits are sanitized. The report does not expose output
bytes, stderr, exception text, command paths, arguments, PIDs or numeric
exit codes. It remains a blocked report (exit 1) even if cleanup succeeds.
A direct-child wait is **not** proof of all possible descendants or that
pipe drain completed. If either cleanup verification is false, stop and
investigate the exact owned run before any separate quiet-window attempt;
do not signal unrelated processes or broaden sandbox policy to make it run.

Static metadata-only inspection of the already prepared plan found that both
copied entry images declare 80 direct load commands (one dyld command,
79 dylib commands), including 57 relocated loader-relative references and
15 system frameworks. AVFoundation, VideoToolbox, Metal, OpenGL, AppKit,
CoreGraphics and CoreServices are among the framework links. This establishes
a relatively broad static startup dependency graph; it does not establish
which library initialized, whether a Mach service was requested, or why the
actual smoke timed out. No subprocess execution, Mach-service permission,
file write permission, network permission, resource threshold, deadline,
or copied-runtime receipt was modified during this source-only review.
The tests simulate Popen/pipes/time and cleanup failures; they never execute
the copied tools. Actual quiet-window verification remains open.

## Actual digest-bound owned Mac acceptance (0.162.0)

A later separate quiet-window check completed for the exact private copied
FFmpeg/FFprobe 7.1.1 pair. The three silent 32x32 H.264 frames had
30/1 fps and zero audio streams; decoded red pixels passed. Read of an
owned unrelated file and owned loopback connection were denied; no write
permission, old package-manager roots denied, all relocation pins unchanged.
The successful report contains exact plan/receipt, canonical private root
and legacy deny policy SHA-256 binding. The report and private binaries are
not published. A prior copied Python test passed historically, but
later digest-bound attempts were resource-denied; metadata-only combined
editor preflight therefore remains blocked. No independent editor,
clean Mac installation or redistribution rights are asserted.
