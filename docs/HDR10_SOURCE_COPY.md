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
private local store is capped at 512 MiB; ordinary native packages do not include the retained source. Use the
separate HDR10 ZIP option below for verified portability. No trimming, effects, mixed
sources, HDR preview/rendering, user clip time/volume edits, HLG or dynamic
HDR, 4K, or general delivery metadata claim. Workflow paths are intentionally
separate so a normal export never falls into HDR by accident.

The Mac Chrome check uses six synthetic Main10 frames with changing PQ
sample values, B-frame reorder and stereo AAC. It verifies actual output
packet payload/configuration and timestamp equality, six decoded 10-bit frame
hashes, exact decoded PCM, retained static SEI, and the browser download.
Normal 8-bit output and the refusal of range, trim, opacity or rate edits
are checked separately.

## Native keyframe trim (silent MP4 or decoded-audio MOV)

For a retained 720p30 source of at most four seconds, trim
one clip to the desired window at project time zero, then choose **Export
HDR10 keyframe trim (silent MP4 · audio PCM MOV)**. The Source Monitor lists known
zero-based starting frames for newly imported eligible media. A starting
keyframe is required. A positive end boundary can fall between keyframes
because all supported input samples appear in presentation/decoding order
without reordered frames. The result is rebased to zero and retains exact
duration at 30fps. Silent sources retain the original MP4 behavior. With
eligible 48 kHz mono/stereo AAC in a zero-origin continuous clock and
verified AAC priming, the result is MOV with 32-bit float PCM preserving
the exact decoded samples (1,600 samples per source frame).
AAC packets are not re-encoded, and unsupported audio is refused rather
than stripped. Output PCM has zero start, continuous sample timestamps,
matching channels, and the exact number of samples at the same exclusive
end. Older retained assets may need to be reimported for the Source
Monitor’s start-frame list to refresh. The untouched full-clip mode
still supports AAC and B-frame reordering under its original rules.

The [FFmpeg packet filter](https://ffmpeg.org/ffmpeg-bitstream-filters.html#noise)
is explicitly configured not to modify payload bytes. A timestamp-only
filter rebases timestamps in their exact integer units. In addition to
verifying the requested packet slice, its configuration and all static
metadata, the application compares SHA-256 hashes of the 10-bit decoded
picture frames from the full source against the result decoded independently.
A candidate is never published if any check fails. Benchmarked in Mac Chrome
with source frames 4–10 from a 15-frame known PQ chart. Reordered
B-frames and a non-keyframe start were rejected. This is not general HDR
editing, AAC-lossless packet editing, or native HDR canvas processing.

## Explicit native ZIP with original

Use **Save package with HDR10 original** from the Open Project dialog to
opt into including one original associated with an SDR clip used on the
active timeline. The ordinary v1 ZIP includes the SDR derivative only; the
separate PSD-source ZIP stays v2. HDR10 ZIP v3 declares exactly one fixed
original member with its digest and the linked derivative's package asset
ID. Included original bytes count toward the existing project package
budget (≤512 MiB total, ≤48 MiB for HDR10); unrelated native originals
stored on this Mac are not looked up or included.

The receiving Mac checks the member, stored bytes and original metadata,
regenerates the configured SDR derivative from the declared original using
the verified PQ workflow, and requires the exact derivative bytes before
installing any project, media or private original. It binds the accepted
source to the fresh local asset ID, not the sender's ID. An incompatible
FFmpeg version/encoding implementation may therefore cause a conservative
refusal even if a native HDR10 file can play. Older installations should
use ordinary v1 ZIPs; 4K, several HDR originals, and native external project
format integration are not included here.

Actual Mac Chrome QA moved a synthetic 720p30 HDR10 project between two
isolated stores, verified exact archive bytes and regenerated derivative,
and checked exact full and seven-frame keyframe-trim outputs after remap
and reopen. A different but valid HDR10 source with an updated hash was
refused because it did not reproduce the SDR copy.

## Join native HDR10 cuts

**Join HDR10 cuts (silent MP4 · audio PCM MOV)** handles two or three contiguous
unedited clips on one track starting at zero. Sources may differ, but the
verified video codec configuration bytes, native time base, PQ/BT.2020 color
and static mastering/CLL must match. All sources must present packets in decoding order and start each chosen
span on a verified keyframe. Per-source limit four seconds, combined
distinct source duration eight seconds, output at most four seconds,
1280×720 at 30 fps only. Gaps, overlaps, effects and mixed metadata
are refused rather than rendered or converted.

The selected packet spans are copied and verified individually. Their
concatenated timestamps are recomputed exactly on the integer source
clock, and the application validates all final packet hashes, PTS/DTS,
durations and static metadata plus a separate decoded 10-bit frame hash
check against each original clip. The full output is never published if
any check fails.

Mac Chrome proof: two different actual HEVC Main10 originals with one
four-frame and one five-frame cut. All nine compressed samples and
decoded frames matched the source spans; PTS/DTS rebased to zero with
an exact stride, and metadata stayed unchanged. The incompatible
4000-nit reference and a one-frame timeline gap were refused. A third cut from
one of the retained sources was also verified against the decoded frame sequence. The v3
package still transports at most one distinct retained HDR10 original.


For audio output, every source must carry verified same-layout 48 kHz
mono or stereo AAC with exact zero-origin timing and supported priming.
The application decodes from source zero and joins the exact sample
intervals in cut order before muxing float PCM MOV. It compares the
actual delivered audio bytes, zero-based continuous sample clock and
duration with the expected concatenation, independently verifying the
video packets, decoded 10-bit picture and static HDR metadata as usual.
Mixed silence/audio, mismatched channels, effects, unknown clocks and
AAC output re-encoding are unsupported. Silent sources still use MP4.

The Mac Chrome audio test (`CUT_STUDIO_HDR10_CUTS_PCM=1`) verifies
two and three cuts from distinct synthetic stereo sources, 14,400 and
17,600 exact sample words per channel, and refusal of mixed sound
availability. Unsupported jobs publish no output.

## Native HDR10 edited crop (lossless picture, bounded)

**HDR10 10-bit crop MP4 (silent)** is a separate opt-in **render**, not
packet copy. It uses one retained silent 720p30 PQ/BT.2020 Main10 original
up to four seconds, with native left-sited 4:2:0 chroma. Choose an even-pixel
crop plus optional source trim (start need not be a keyframe). Output is
limited to 12 frames. It keeps the 720p canvas, replacing pixels outside
the crop with native limited-range PQ black (Y64, Cb/Cr512) without resizing
or converting through SDR or eight bits. Decoded source words in the kept
rectangle and matte words anywhere else must match every output sample
before the encode is published. Non-matching chroma, audio, effects,
transitions, general compositing, edits beyond crop/trim and output
overrides are unsupported.

Output is encoded as lossless Main10 HEVC hvc1, with original
verified mastering display information, native PQ/BT.2020 tags and exact
integer frame timing. Because editing can change picture-derived MaxCLL
or MaxFALL, this output explicitly carries zero for both (unknown), not
the input clip's measured light levels. See [x265 content-light signaling](https://x265.readthedocs.io/en/stable/cli.html#cmdoption-max-cll)
and [ITU-T H.222.0 content light level unknown representation](https://www.itu.int/rec/dologin_pub.asp?id=T-REC-H.222.0-202308-S%21%21PDF-E&lang=e&type=items#page=139).
The earlier packet-copy/import modes are unchanged and still require
their verified static content light tags. Browser editing preview uses the
existing SDR derivative, not an HDR grading canvas.

The Mac Chrome download test starts at non-keyframe 3 and verifies
5 pictures (6,912,000 decoded native Y/U/V words) against an independent
source-plus-neutral-matte construction, including low-order highlight
detail and preserved static mastering fields. Odd crop or other edits
are rejected with no output. This is not a full HDR editing pipeline.
