# FX-05 / PLG-04 · Scoped real Frei0r compatibility: Invert0r

This optional path uses **one real third-party Frei0r module**: the exact
Invert0r arm64 bundle of the preinstalled Homebrew core Frei0r 2.3.3
build listed below. It is not the app-owned C neutral/monochrome/contrast
worker, does not install software, and ships neither a third-party binary
nor its source. It does not load other plugin names or accept paths.

An operator in a trusted Cut Studio checkout can register the already
installed fixed build explicitly by running:

    python3 -B frei0r_local.py --register

The registration validates the fixed Homebrew Cellar package version,
arm64 bottled receipt, Mach-O type, size, and exact bundle digest:
a0f99fa9004a7d50ff7b6c34805c6efdb199179d0e9330b266dd8f6d48b25dff.
A missing, newer/different, or modified package is deliberately unavailable.
Only a private local receipt is created; the Homebrew bundle is not
modified or copied into the project. Registration is separate from the
browser and will not overwrite a prior receipt. This checksum identifies
this tested local build; it is not a system or vendor signature.

Open the PNG in the Media source monitor, expand **Native image copy**,
choose **Frei0r Invert0r · Invert RGB**, then **Add a copy to Media**.
The independent Invert0r registration does not require the optional
app-owned tone worker build. Input must meet the strict local RGB/RGBA
8-bit PNG reader’s requirements, with both sides divisible by eight,
8–512 pixels, and no conflicting ICC/format signal. The resulting PNG
is separate, can be inserted and edited on the timeline, and preserves
every alpha value and the standard sRGB marker when present. The
original and project disk file are untouched until the person saves
their own project. It is not a reversible timeline effect instance.

The parent validates the local registration, snapshots the fixed bundle
bytes and app-owned worker code, and invokes its own child in a private
directory with a minimally set environment and bounded raw RGBA streams.
The child uses one absolute-library load, verifies the exact ABI, plugin
name, version, zero parameters and RGBA format, and allocates properly
aligned distinct input/output frame buffers. It does not use FFmpeg's
Frei0r loader: FFmpeg's source includes fallback searches in other
locations. The parent adopts output only on a clean exit, zero stderr,
the expected byte length, exact RGB complement, and unchanged alpha.
Crash, timeout, missing/corrupt receipt or output contract failure
produces no asset. This is a process boundary, **not an operating-system
sandbox**, generic plugin scanner, Adobe ABI, or arbitrary code runner.
The operator and local checkout share the same OS account; this path
trusts that account, the explicitly reviewed ABI and its pinned bundle.
The receipt is not a defense against an attacker who controls the app source.

Primary implementation references:
- [Frei0r v2.3.3 API header](https://github.com/dyne/frei0r/blob/v2.3.3/include/frei0r.h)
- [Frei0r v2.3.3 Invert0r source](https://github.com/dyne/frei0r/blob/v2.3.3/src/filter/invert0r/invert0r.c)
- [FFmpeg Frei0r lookup implementation](https://www.ffmpeg.org/doxygen/trunk/vf__frei0r_8c_source.html)

Mac validation in a disposable checkout with this exact already installed
bundle:

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 12 python3 -B -m unittest qa.test_frei0r_local qa.test_native_tone
    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 12 node qa/test_frei0r_invert_browser.cjs

The actual test loads the installed third-party effect only after explicit
registration and independently decodes all 64 RGBA pixels, including
opaque, partial and transparent alpha. It checks source/project bytes,
reopen and insertion, missing and mismatched registration, inappropriate
dimensions, and rejection of an extra plugin path field. Unit-injected
nonzero/signal exits with complete output, truncated output, stderr,
changed alpha and wrong colors are rejected. No third-party code is
downloaded or installed by these tests.

## Short CFR SDR video copies

The same explicitly registered, exact pinned Invert0r bundle can also
create a **separate MP4 copy** from a qualifying local video in the Media
source monitor. This is not a new playback renderer or a general plugin
slot. Updating the checked-in worker code invalidates prior image-only
receipts; in a reviewed checkout, register the new worker explicitly.
Existing source files and previously generated copies are unaffected.

Limits: single progressive 8-bit H.264 YUV420P MP4/M4V, square pixels,
explicit limited BT.709 matrix/primaries/transfer, one zero-start
integer CFR clock at 24/25/30/50/60 fps proven by actual presentation
packet positions and durations, at most two seconds and 8 MiB. Both
sides must be 8–512 and multiples of eight, with at most 24 MiB of raw
RGBA frames in one call. Non-BT.709, VFR, fractional-rate, additional
streams and incompatible media refuse. Audio is absent or one
zero-start continuous 48 kHz stereo AAC-LC track, with the same timing
span as the video (the existing AAC priming contract is checked).

Fixed FFmpeg decoding converts the tagged BT.709 source to straight
RGBA; only the already registered exact Frei0r effect is invoked in
the bounded isolated worker process. All frames are passed to its
fixed ABI in order with the exact source frame index/rate for time,
and parent validation compares every RGB channel and alpha before
re-encoding. The resulting H.264 keeps the verified input time base
and PTS lattice and uses explicitly limited BT.709 tags. H.264 and
4:2:0 produce minor RGB differences compared to raw worker bytes;
this is not lossless video. Audio is bitstream-copied and the parent
decodes source and candidate to stereo float PCM to require exact
equality before publication. Preview/render from the derived Media
item is the standard native MP4 workflow.

Mac Chrome test, in disposable checkout with the already installed
pinned local bundle:

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
      nice -n 12 node qa/test_frei0r_video_browser.cjs

In the 96×64 synthetic clip the candidate’s 12 presentation packet
timestamps and durations exactly match the source in 1/15360 ticks.
All independently measured per-frame RGB patches differed from the
ideal inversion by at most 5 code values after H.264. All 155,648
decoded stereo PCM bytes, including decoder padding behavior, were
identical, and a no-audio copy also passed. The browser reopened the
newly added copy and inserted it as an editable video. Source/project
bytes were unchanged before explicit save; missing registration,
untagged video and arbitrary parameters were refused.

## Optional non-destructive timeline still effect

On an eligible ordinary PNG image clip, open the clip inspector and check
**Frei0r RGB inversion → Invert this clip**. The editor checks that the
registered worker can produce a valid PNG before applying the toggle.
It saves only an on/off clip flag, never writes over the source, and
does not add another Media asset. Turn it off to compare against the
normal clip, or use Undo. The saved setting remains attached to the
clip after reopening.

Same verified local plugin, RGB/RGBA8 PNG and 8–512-pixel limits as the
native copy operation. This timeline path is for stills only, not live
video frame processing, and other effect stacks, layer documents,
transitions and animated transforms are out of scope. The app uses the
actual PNG produced by the pinned native worker for preview rather
than a browser-side approximation. Native composition similarly uses
a privately generated still once per source per export, with up to
12 distinct effect sources. If registration or processing is invalid,
the preview never silently shows the original while the effect is
on, and native export explicitly fails instead of silently flattening
the original. In this situation switch the effect off or fix the
local registration. Interchange exports and approved isolated MCP
rendering refuse this timeline flag.

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
      nice -n 12 node qa/test_frei0r_timeline_browser.cjs

Actual Mac browser fixture: add+bypass+undo, project save/reopen,
actual render at a fractional-second timeline boundary (frame 2 at
30fps), marked range PNG including opaque, partial and transparent
alpha samples, decoded MP4 color and exact visual frame count. The
original and Media file inventory remain unchanged. A wrong registration
is exercised both before applying and after reopening: no original
fallback was drawn and the submitted server-render job failed without
publishing another export. This is a process-bounded fixed native
effect for stills, not a sandbox, editable plugin chain, or generic host.

### Non-destructive short video timeline option

An ordinary video clip can toggle the same fixed Invert0r separately from the
source-copy feature. The first slice uses the same short, explicitly tagged
BT.709 CFR H.264/optional stereo AAC subset as the derived copy, with source
and project frame rates equal. Other effects, transforms with keys, retimes,
proxies and MCP are outside this slice. Short test files only (at most 2s).
Paused preview and export use the same checked native derivative. At most
three verified small encoded results are kept in a process-local cache keyed
by asset ID, actual source bytes and project FPS; replaced bytes evict that
asset’s prior cache entry and a failed receipt check clears the cache. Preview
byte ranges are served directly from checked immutable bytes, not temporary
preview files. Each request verifies the exact
registered local worker. Preview supports browser byte-range seeks and
export stages private inputs; neither adds a media asset. Disabling the
effect restores ordinary source preview/rendering. A missing worker or
unsupported source does not substitute the original video while enabled.
Timeline export includes the ordinary existing audio mix; inversion itself
never changes source AAC. Native playback uses the derivative's preserved
CFR/PCM, not a new promise about the editor's general realtime scheduling.

Run `node qa/test_frei0r_video_timeline_browser.cjs` in a disposable Mac
checkout with the pinned module already installed. It checks different
source-frame colors across a trimmed clip, actual preview and decoded
timeline output, exact paired ordinary-export PCM, byte-range reads,
unregistered/wrong-rate/mismatched-receipt handling, save/reopen, bypass,
undo and source/media immutability.

An already decoded browser frame is not recalled remotely; new media loads,
range requests and exports are rechecked. The temporary blob used solely to
validate initial activation is revoked immediately.

## Real worker-process failure and recovery (disposable QA only)

Optionally run the still-timeline browser test with
`CUT_STUDIO_QA_DISPOSABLE_FREI0R=1` in a disposable worktree beneath the
system temp directory. This mode also requires the actual pinned local
module already present. The test keeps the approved Homebrew module
unmodified; it stages a test-only revision of the app-owned worker and
re-registers its receipt using the normal operator workflow. No production
fault hook is exposed. Never run this mode in a live app checkout.

The test first runs the exact approved module and verifies the complete
RGBA complement, with unchanged alpha. It then repeats using the real
module followed by SIGKILL, and verifies the child had emitted the same
correct native bytes before being killed. Another run deliberately stalls
the child after valid output and triggers the existing production watchdog.
In both cases the actual app refuses preview/export without substituting
the original; its saved active-effect flag, project, prior exports, and
media inventory and bytes are unchanged. After restoration of the audited
worker and receipt, the same app process retries and produces the identical
decoded MP4 frames without losing the active effect.

This demonstrates isolation of a real plugin worker process failure in
the supported Cut Studio pipeline, not a reproduced vendor defect or an
OS sandbox.

## Optional macOS Seatbelt isolation for the fixed worker

Set `CUT_STUDIO_FREI0R_REQUIRE_SEATBELT=1` in the local server's launch
environment to require the optional deny-default OS policy **for this
one pinned Frei0r worker**. Unset it (or use 0) for the historic process
boundary only. Other values are refused rather than silently ignoring
a typo. If the legacy system command, fixed arm64 Homebrew framework
Python layout, profile or existing registration cannot run, the effect
fails; Cut Studio does not retry outside the policy. No OS, account,
service or plugin install settings are changed. This is not applied to
the separate Apple AU helpers or the Cut Studio server/FFmpeg.

The optional mode denies network and file writes, runs the direct
framework interpreter instead of its launcher stub and allows data reads
only for Apple's shared library roots, that interpreter/standard library,
and the two explicitly staged worker files. Literal root and scratch
directory reads and selected ancestor metadata support process bootstrap;
these do not allow reading descendant file data. Input/output still travel
over the existing bounded pipes and output validation. No arbitrary bundle,
Mach service or child-process creation is allowed by the profile. This
uses the deprecated system sandbox-exec command (see its macOS man page
and [Apple App Sandbox documentation](https://developer.apple.com/documentation/security/app-sandbox));
it is a bounded opt-in on the tested machine, not a portable capability
promise or a general isolation guarantee for untrusted code.

On macOS 26.6, actual pinned module output remains exact while the confined
worker was denied reading a synthetic sibling file, writing to sibling
and own staging paths, and connecting to a private loopback listener.
The same test without policy proved those generated targets reachable.
Actual Mac Chrome still/short-video preview and export also passed with
policy required; no change to saved source bytes and no extra Media asset.

In disposable local test checkouts only:

    PYTHONPATH=. CUT_STUDIO_QA_DISPOSABLE_FREI0R=1 nice -n 18 python3 -B qa/test_frei0r_seatbelt.py -v
    CUT_STUDIO_FREI0R_REQUIRE_SEATBELT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 18 node qa/test_frei0r_timeline_browser.cjs
    CUT_STUDIO_FREI0R_REQUIRE_SEATBELT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 18 node qa/test_frei0r_video_timeline_browser.cjs

The earlier opt-in after-output SIGKILL/timeout regression is a separate
process-recovery test, not a permission granted to a confined worker.

## Fixed video capability preflight (PLG-04 partial MCP)

The local source inspector's Native effect copy section reports the one
fixed Invert0r registration state and its current process's isolation
policy. Missing, invalid or unverified registration disables the action;
required legacy sandbox prerequisites are checked without executing any
sandboxed code. A verified registration and present prerequisites mean
only that preflight is ready, not that an individual source satisfies the
clock, dimensions or profile restrictions or that isolation enforcement
was verified.

An operator can opt in to the read-only stdio
`--enable-frei0r-video-capability` mode and call
`get_frei0r_video_capability` with `{"effect_id":"frei0r-invert0r"}`.
The returned typed report has the fixed video restrictions, registration
status, current process policy and readiness flags. It neither accepts nor
returns file paths, opens a media source, installs anything, loads a
plugin binary or launches the worker. It reads only the bounded pinned
registration and fixed binary bytes for verification. The legacy
sandbox prerequisite value is interpreter-specific; use an equivalently
configured process when comparing with the native server.

Disposable QA checks actual Mac Chrome, the native HTTP endpoint and
the official MCP SDK using the same interpreter and opt-in policy.
The disposable registration is created, deliberately invalidated and
restored while all source/project bytes are kept unchanged and no effect
request is issued. This is not a new plugin execution, sandbox or
arbitrary third-party plugin compatibility test.

## Strict fixed video copy (FX-05 partial MCP)

The local operator may start `--approve-strict-frei0r-video-copy PROJECT_ID
CLIP_ID TRACK_ID ASSET_ID REVISION SOURCE_SHA256` only with
`CUT_STUDIO_FREI0R_REQUIRE_SEATBELT=1` and the already verified fixed
registration. The approved one-use tool accepts the exact project, clip,
track and revision. It verifies the original private registered short MP4
bytes and runs the existing fixed worker under required Seatbelt, verifies
its pixel/timing/PCM contract and discards the derivative. Only a new
private project copy is published; no source or media file is replaced.
The copy persists the isolation policy and exact source SHA together in
`frei0rVideoInvert:{enabled,requiredSourceSha256}`, not a standalone boolean.
Older editors accept only a boolean and therefore refuse the record rather
than run it unconfined. Native preview and render require that exact source
and strict isolation, including after save/reopen and explicit disable/enable.
Guarded clips cannot use portable package/exchange or asset relinking. No implicit fallback to
the process-only worker or original image is permitted. This is not an
arbitrary plugin host, sandbox-enforcement proof, or support beyond the
fixed tiny approved SDR MP4 subset.

The disposable `qa/test_mcp_strict_frei0r_video_copy_browser.cjs` compares
the manually applied native and approved SDK copies via actual browser
preview, native save/reopen and decoded output/PCM. The negative tests
reject process-only policy without invoking a worker, wrong source digest,
and a guarded native render/preview with mismatched digest. No actual
user registration or plugin installation is changed.
