# Untouched HDR10 source MP4

Use **Keep HDR10 original (SDR preview)** to register a bounded static HDR10
source. The editable clip and its preview remain the existing Rec.709 SDR
derivative. The application keeps the verified original privately on this
Mac alongside the derivative, without registering the HDR bitstream as an
ordinary editable asset. Other imports, the compositor and the ordinary
8-bit SDR output remain unchanged.

With one untouched matching 1280×720, 30fps clip occupying the entire
project, choose **Export untouched HDR10 source MP4** in the format menu.
The operation stream-copies full samples, not pixels passed through the
preview or timeline renderer. It verifies HEVC Main 10 `hvc1`, limited
BT.2020/PQ 4:2:0, its consistent decoded in-band static mastering and
content-light metadata, codec configuration bytes, all video and AAC
packet payloads, timestamp fractions, video presentation clock, and optional
mono/stereo 44.1/48k AAC priming and exact duration. If anything differs,
there is no output. Ordinary incidental container labels may be removed.
A source hash is checked before and after the copy. Neither source nor
ordinary project is changed.

Supported only for the known static D65 mastering gamut/peaks of the
existing HDR10 verifier; import is max 48 MiB, 30 seconds, 720p30. The
private local store is capped at 512 MiB; the retained source is not
currently included in a native package. No trimming, effects, mixed
sources, HDR preview/rendering, user clip time/volume edits, HLG or dynamic
HDR, 4K, or general delivery metadata claim. Workflow paths are intentionally
separate so a normal export never falls into HDR by accident.

The Mac Chrome check uses six synthetic Main10 frames with changing PQ
sample values, B-frame reorder and stereo AAC. It verifies actual output
packet payload/configuration and timestamp equality, six decoded 10-bit frame
hashes, exact decoded PCM, retained static SEI, and the browser download.
Normal 8-bit output and the refusal of range, trim, opacity or rate edits
are checked separately.
