# MED-10 · exact approved saved clip VFR frame map

Opt-in local stdio flag: `--approve-vfr-frame-map PROJECT_ID CLIP_ID ASSET_ID
REVISION SOURCE_SHA256`. Provide the same exact saved identifiers and
revision plus 1–8 strictly increasing `query_frames` (timeline frame
indices within the normal-speed saved video clip) to
`inspect_approved_vfr_frame_map`.

The tool verifies private original-file identity and the exact approved
SHA-256, rechecks saved source registration metadata, and reads only the
bounded MP4 timing tables from a private disposable snapshot. Restriction:
native H.264/AAC MP4, ≤8MiB / ≤30 seconds, one video and one audio track,
normal-speed clip. No preview or HDR conversion, reverse, freeze,
interpolation or retiming. It chooses the latest presented sample at or
before each exact source time (derived from native clip source-in and
timeline frame). It refuses empty periods before the first video sample,
out-of-clock queries and constant frame timing.

The shared independent ISO BMFF reader (`mp4_source_clock.py`) checks
bounded box/sample/edit counts, signed/unsigned composition offsets,
and integer edit lists. No media decoding, external tools, file contents,
paths, identifiers, digest, revision or audio samples are returned.
The output contains only technical rational timestamps, presentation
indices, source duration/initial offset, and explicit limits. It is
container timing, not proof of source packet/pixel decode correctness,
physical sensor synchronization, A/V event timing, render output or
continuous whole-recording acceptance. MED-10 remains partial.

The actual short source proof uses three seconds of synthetic VFR H.264/AAC
from native registration, an offset clip, and compares the distinct mapped
source PTS against actual Mac Chrome source-panel frame callbacks while
confirming a held frame is repeated across a dropped source frame.
The separate optional [real camera-source QA](../qa/MED10-REAL-PHONE-VFR.md)
documents the longer external proof and remaining physical sync gap.
