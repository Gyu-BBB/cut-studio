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
