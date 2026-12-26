# Fixed copied FFmpeg component deployment-target declaration (held)

The complete Python+media+SDK QA-04 deployment floor cannot yet be measured:
there is no independently validated combined manifest in the previously
approved input scope. The earlier fixed copied FFmpeg/FFprobe relocation
receipt covers exactly 94 ARM64 copied images, 79,056,512 bytes, two bin
entrypoints and 92 numbered dylibs. This separate candidate projects only
their declared minimum macOS version. It does not prove a new loader closure
or combined runtime compatibility.

The existing audio plugin static loader's strict declarations admission is
untouched. It deliberately rejects MH_EXECUTE and LC_LOAD_DYLINKER; its
LC_BUILD_VERSION checks only macOS platform/framing, without retaining minOS.
The new byte parser is a distinct deployment-target-only interpretation of
bounded ARM64 64-bit header and load-command framing. Fixed copied bin targets
must be MH_EXECUTE, all receipt dylibs MH_DYLIB. An ARM64-only single-slice fat
container is allowed only if exact architecture/offset/subtype framing checks
pass. Other load commands are bounded opaque frames, never validated as a
loader graph. Modern macOS platform1 LC_BUILD_VERSION or legacy
LC_VERSION_MIN_MACOSX must appear exactly once. Malformed/duplicate/other
platform, absent target, wrong kind/CPU, truncated table, impossible command
lengths and out-of-range version values refuse. No inferred fallback minimum.

No caller-supplied path or pin. The future actual candidate can use only
previous private plan digest
`919e00124830bd6055bbc80a62c441d6ae5c47e3ed5bc4bbbf662f36d1b9419c`
and relocation receipt digest
`9a72f389b865f0138504d865caf23c0e04921363d1203f9e52a9a89f74cc7be4`,
at the fixed existing authorized copied runtime. Both raw digests and exact
canonical plan→receipt relation, status/negative claims, role references,
exact inventory, and total byte count are prerequisites before any binary
read. No path in the source plan is followed. Relative owner-private
directories opened with nofollow descriptors, exact inventory before/after,
regular single-link mode0700 files read/hashed/parsed through the same
descriptor, stable metadata before/after and rechecked path identities.
Metadata only mode0600, bounded. No writes. Source input never modified.

Pure synthetic tests:

    PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest qa.test_offline_ffmpeg_deployment_floor

Future fresh separately approved run (fixed exact clean candidate, source
SHA, trusted CPython and fresh independent resource/ownership preflight;
no actual authorization is implied by this file):

    cd /private/tmp/cut-hidden-ffmpeg-integrated-195
    env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C CUT_STUDIO_QA_FFMPEG_DEPLOYMENT_FLOOR=1 /opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -I -S -B qa/offline_ffmpeg_deployment_floor.py --approve-fixed-copied-ffmpeg-deployment-floor

Python audit checks deny process/network/ctypes/write attempts and constrain
read opens to the exact path/descriptor-relative leaf names; this is a trusted
code diagnostic, not syscall-level containment. Existing resource/time/owner
approval remains a separate prerequisite; no collector should run if it
cannot be satisfied. There is no generic runtime/path mode, no alternative
execution on refusal, no otool or installed library inspection, no SDK import,
no downloads or administrative action. Do not broaden the fixed scope if
actual ARM64 declarations or artifact pins refuse.

Report only component, exact prior plan/receipt SHA, counts, maximum declared
floor and two entrypoint declared floors. No private path or original system
library contents are returned. A pass is a fixed-component byte/declared
target observation, not proof that macOS APIs or packages work. Combined QA04
floor, copied runtime execution, SDK, destination host, clean Mac installation,
new loader closure and redistribution rights remain false. No actual artifact
bytes were read or collector run during preparation.
