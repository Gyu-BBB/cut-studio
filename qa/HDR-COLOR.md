# COL-08 first slice: explicit Rec.709 copy from short PQ source

Use **미디어 → PQ → SDR 사본 가져오기 / Import PQ as SDR copy**. This adds a
separate SDR asset named `[SDR]`, not the unconverted HDR source. The input file
is not modified. Open the source inspector for its original technical color
tags, the SDR file tags, and the conversion designation.

A narrow offline CPU path using FFmpeg
[zscale and tonemap](https://ffmpeg.org/ffmpeg-filters.html#tonemap): convert
limited-range BT.2020 non-constant-luminance 10-bit PQ to display-linear float,
convert primaries to BT.709, map with Möbius (0.30 knee, fixed 1000 cd/m² reference
peak unless verified static 4000-nit HDR10 as below, and 100 cd/m² SDR reference white), encode limited-range Rec.709 8-bit 4:2:0
H.264/AAC. The 1000-nit setting is a fixed conversion recipe, not a measurement
of the source or HDR metadata. Studio-range luma/chroma are bounded; saturated
BT.2020 colors can change or clip in the smaller Rec.709 gamut. Supported input:
one H.264/HEVC video with optional mono/stereo AAC, MP4/MOV/M4V, at most
1920×1080 even dimensions, 30s, 1800 decoded frames and 256 MiB. Stream and all
decoded frames must agree with required color tags. Only the narrow in-band
static HDR10 scope below is accepted; additional streams, HDR10+, Dolby Vision,
ambiguous tags and other display metadata are refused.
Ordinary import refuses explicitly HDR-tagged sources instead of tone-mapping
or making an unconverted compatibility preview. Previously imported assets
and untagged sources are not reclassified.

The imported SDR asset is explicitly tagged Rec.709 and its optional AAC
decoded samples remain unchanged. Ordinary timeline rendering uses its SDR
pixels (no second tone map); the existing timeline MP4 encoder may still emit
unspecified transfer metadata. The optional explicitly selected copy-export lane below can preserve the color tags.
Neither lane establishes HDR monitoring,
end-to-end HDR project or output color management, wide-gamut grading, arbitrary
HDR mastering, calibrated visual parity, or VideoToolbox HDR conversion.

Run on the Mac with isolated local app and headless Chrome:

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_pq_sdr_browser.cjs
```

The test generates untouched neutral PQ patches from the independent ST 2084
equation at 0/18/100/300/600/1000 cd/m². It checks equation-derived target
samples (Möbius followed by nominal BT.1886 display inverse, as used in
zimg's display-referred Rec.709 transform), distinct near-white patches, SDR
tags, tested HLG rejection, ordinary import blocking, both browser source and
actual timeline MP4 samples, and avoidance of double conversion.

## Untouched Rec.709 MP4 export

In **Export format**, use **Rec.709 MP4 원본 보존 / Export untouched Rec.709
MP4**. It does not change the normal MP4 profile or apply settings from that
dialog. It is available only for one complete PQ-derived SDR clip, from source
and sequence frame zero, with no other clips, opacity/transform/color/mask/
retime changes, track mix, gain or other audio/video effects. Source and
sequence dimensions and integer frame rate must match. When present, the AAC
stream must start at zero and exactly cover the same duration. Variable
cadence, trims, subtitle overlays, output resize/reframe, replaced media and
unverified imports do not use this route. Job-level source probe confirms every
decoded frame's cadence and Rec.709 tags. Export uses MP4 stream copy, not a
compositor followed by color relabelling, and revalidates the resulting streams
before publishing. It does not imply mixed-source or general timeline Rec.709
tagging and never outputs HDR.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 REC709_COPY_QA=1 node qa/test_pq_sdr_browser.cjs
```

The 1280×720 fixture verifies `bt709` primaries/transfer/matrix, limited-range
8-bit 4:2:0, all frame and audio sample equality (decoded frame digests and
timestamps), independent physical-chart values and pre-queue refusal of source,
clip, mix, range and output-setting changes. Ordinary export remains unchanged.

## Opt-in plain HLG reference-display copy

**HLG → SDR 사본 가져오기 / Import HLG as SDR copy** creates a new H.264
MP4 asset (8-bit limited Rec.709). In Source Monitor metadata,
**Download converted Rec.709 MP4** downloads those exact converted bytes.
The ordinary importer, original media, project/global working color
settings, PQ filter, and PQ-only untouched-timeline Rec.709 export remain
unchanged. Normal mixed timeline output is not guaranteed to retain tags.

This is limited to supported local MP4/MOV/M4V with one square-pixel
progressive 10-bit limited-range BT.2020 non-constant HLG H.264/HEVC
video (even sides within 1920×1080, ≤30 s, ≤256 MiB, ≤1800 decoded
frames) and zero or one mono/stereo AAC audio stream. Stream and
decoded-frame tags must agree, and result frames are verified as Rec.709.
AAC is copied. Display/rotation metadata, Dolby Vision and unsupported
visual sample entries are refused rather than stripped and reinterpreted;
the gate checks both reported stream/frame side data and known ISO
visual sample-entry boxes, including `amve`, `dvcC` and `dvvC`.
[Apple TN3145](https://developer.apple.com/documentation/technotes/tn3145-hdr-video-metadata)
describes ambient-viewing metadata in iPhone HLG/Dolby Vision, so
"plain HLG support" is **not** native iPhone/Dolby Vision compatibility.
No actual iPhone file, 4K media, user footage or Immich sample was used.

### What the fixed conversion means

[ITU-R BT.2100-3, Tables 5–6](https://www.itu.int/rec/R-REC-BT.2100/en)
defines HLG inverse OETF followed by luminance-dependent OOTF. The
reference setting here is a 1000 cd/m² display, zero black lift, and
system gamma 1.2. The FFmpeg 7.1.1
[zscale options](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/libavfilter/vf_zscale.c)
default to approximate gamma, so this HLG lane specifies `agamma=0`
and explicit BT.2020 primaries to select
[zimg 3.0.5's reference-display operation](https://github.com/sekrit-twc/zimg/blob/release-3.0.5/src/zimg/colorspace/operation_impl.cpp).
It then converts linear BT.2020 to Rec.709 primaries, applies a declared
[FFmpeg Möbius tone curve](https://ffmpeg.org/ffmpeg-filters.html#tonemap)
with knee 0.3, peak 10 in 100-nit SDR units and no adaptive desaturation,
and encodes limited-tagged Rec.709. This creative SDR rolloff and clipped
out-of-gamut values are not an ITU conversion recommendation or matching
Apple's adaptive rendering. Changing only the input transfer tag in the
existing PQ graph would leave an HLG approximation implicit.

### Verified on Mac

Run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_hlg_sdr_browser.cjs`
and `PYTHONPATH=. python3 -B -m unittest qa.test_hlg_container`. The
browser fixture has eight Y′CbCr patches (five neutral, three chromatic)
at 512×96 for six frames. Its independent math evaluates the actual
decoded input codes, not presumed encoder-input codes. The pre-H.264
transform differs by at most one code from the independent reference;
all sampled final H.264 Y/U/V codes match the reference, whereas the
per-channel approximation differs by up to 14 codes. Chrome rendered
neutral red-channel samples `[0,77,185,241,255]`; source metadata,
exact file download, nonempty unchanged decoded AAC audio and original
bytes were checked. The header-gate test distinguishes a plain sample
entry from one with an ambient environment box. No claim of Dolby
Vision import, general project HDR, HDR output, 4K performance or
adaptive display color-management is made.

## Explicit limited-range SDR hard-cut archive (COL-08, partial)

The export dialog’s **Rec.709 두 클립 컷 보존 (MOV)** is independent of the untouched-PQ-derived MP4 option and never changes ordinary exports. It saves exactly two contiguous clips on one visual track, optionally trimmed on frame boundaries, at native 1280×720 and 25 or 30 fps. The edited output is limited to four seconds, with each registered original capped at 10 seconds/64 MiB. It accepts progressive square-pixel, left-sited, 8-bit 4:2:0 AVC in MP4/MOV with consistent BT.709 limited-range container/decoded tags and matching coded AVC SPS declarations. Both clips must have no audio or matching mono/stereo 48 kHz AAC or 24-bit PCM. It refuses gaps, dissolves, audio edits, transforms/effects, HDR, mixed modes, non-CFR timing and export overrides rather than retagging an uncertain conversion.

Decoded Y′CbCr samples are passed without RGB conversion, remapping, resize or additional lossy coding. Trimming video by frame and audio by decoded samples in separate graphs avoids concat's A/V padding; an integer video timebase and continuous PCM hold the join exactly. Source audio is kept at its original 48 kHz channel layout and represented in output as 24-bit PCM; previously lossy AAC is not restored and its decoded values are quantized to 24-bit PCM. The archive is coded as lossless AVC High 4:4:4 Predictive with 4:2:0 samples in MOV, not claimed compatible with browser playback, QuickTime, Adobe import or sharing services. We verify FFmpeg's emitted decoded tags/geometry, SPS, and timestamp/sample structure before publishing.

[ITU-R BT.709 Table 4](https://www.itu.int/rec/R-REC-BT.709) specifies the digital components and nominal sample ranges. This option preserves documented source coding, not physical color calibration or the truth of incorrect input declarations. The [FFmpeg filter documentation](https://ffmpeg.org/ffmpeg-filters.html) defines frame/sample trimming, timestamp reset, and concat timing. Neither a working color space nor general graded/HDR/ICC timeline output is implemented here.

Reproduce on Mac in an isolated store, using licensed-to-this-test generated video/audio only:

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_rec709_hard_cuts_browser.cjs
```

Actual Chrome tests reopen ordinary saved projects and download the UI result. For each cadence the 11 output frames (two different time trims, all 15,206,400 YUV bytes) match independently decoded source slices byte-for-byte. Stereo PCM matches across the cut (105,600 bytes at 30 fps and 126,720 bytes at 25 fps, including decoded AAC at 25); all 11 timestamps and tags match. Managed originals stay unchanged. The default MP4 still exports 11 frames and stereo. Untagged, unspecified SPS, different cadence and wrong audio sample rate all fail with no new file, as do gaps, grade, track gain, output override and range route.

## PQ/HLG SDR source copy: exact VFR video and AAC clock

Both explicit HDR imports can preserve variable presentation cadence on short,
zero-origin supported SDR-copy sources. The normal tone curves remain the
same, and Source Monitor can download the exact verified Rec.709 MP4 for
either transfer. This affects the imported source only, **not the integer
project timebase or a later timeline export**.

The encoder and muxer keep the original video time base. Each decoded
presentation timestamp and final video duration must match before the SDR
copy is registered. On irregular cadence, video is encoded without frame
reordering, and [FFmpeg setts](https://www.ffmpeg.org/ffmpeg-bitstream-filters.html#setts)
sets the last packet's duration to the original declared remainder. The
movie timescale can represent the verified video and AAC time bases.
The original AAC is copied and every packet's payload digest, timestamps,
duration, and declared priming/skip values are checked. Nonzero/ambiguous
origins, variable dimensions, unknown clocks, nonmatching A/V timing, or a
failed verification are not silently retimed or published. The same size,
length, tag, and transfer-specific source restrictions above still apply.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_hdr_vfr_clock_browser.cjs
```

Mac Chrome actual PQ and HLG imports/downloads preserved all 9 known
presentation times at a 1/120000 video time base (0, 3000, 11000, 24000,
29000, 45000, 52000, 60000, 64000), and the exact 65000-tick clip
duration. The original AAC packet timing and payloads (27 packets incl.
priming) and every decoded PCM byte matched. Independent PQ ST 2084 and
HLG reference equations gave maximum luma error 1/255 and 0/255
respectively; picture and sound were never externally transmitted.
Existing CFR PQ and HLG tests still pass. No 4K, iPhone metadata
interpretation, mixed HDR workspace or HDR output claims.


## PQ SDR copy with supported in-band HDR10 mastering

The explicit PQ import also accepts a verified static HDR10 subset: HEVC Main
10 `hvc1`/`hev1`, P3-D65 or BT.2020-D65 mastering primaries, exactly 1000 or
4000 cd/m² mastering maximum, black within 0–0.05 cd/m² and
0 < MaxFALL ≤ MaxCLL ≤ the declared mastering maximum. Both static fields are required and must be
identical on every decoded frame; any separately visible stream declaration
must agree. This is an **in-band only** path, so MP4/MOV visual sample-entry
boxes carrying a second HDR declaration, ambient data, or Dolby Vision are
refused, along with dynamic/changed/missing/conflicting metadata. The editor
does not measure true MaxCLL or infer producer intent from metadata.

These fields describe the declared mastering display and content limits
([FFmpeg mastering display](https://ffmpeg.org/doxygen/trunk/structAVMasteringDisplayMetadata.html),
[light levels](https://ffmpeg.org/doxygen/trunk/structAVContentLightMetadata.html)).
P3 mastering does not retag BT.2020-coded samples as P3. The explicit
PQ import uses a [fixed Möbius reference peak override](https://ffmpeg.org/ffmpeg-filters.html#tonemap)
of 1000 or 4000 cd/m² according to the supported declaration, keeping the
100 cd/m² SDR white level. This is not dynamic tone mapping or measured
scene brightness. The output still has no HDR10 metadata. Source monitor
shows the verified declaration and the selected curve as provenance.
Original media and A/V clock verification stay unchanged; arbitrary PQ
mastering, HDR10+ and HDR output are not supported.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_pq_hdr10_browser.cjs
PYTHONPATH=. python3 -B -m unittest qa.test_pq_hdr10 qa.test_hlg_container
```

Mac Chrome verified actual P3-D65 and BT.2020-D65 HDR10 chart imports and
downloaded SDR copies at both peaks: eight independent ST 2084 patches
per chart matched within 1/255 at 1000 nits and exactly at 4000 nits.
The 4000-nit test distinguished 1000/1400/2200/4000-nit patches at SDR
code values 232/233/234/235 (rather than all landing at the 1000-nit
recipe’s white). PTS and decoded AAC remained unchanged, and output
frames carried only the expected Rec.709 color tags. A 2000-nit peak,
MaxCLL above the mastering peak, and non-D65 declarations created no asset. Separate guards test conflicting or
missing metadata and HDR10+/Dolby Vision markers.

## COL-08: approved local MCP report for a retained HDR10/SDR pair

`--approve-native-hdr-proof PROJECT ASSET REVISION HDR_SHA256 SDR_SHA256`
opens one `get_approved_native_hdr_proof` request. This selects the exact
saved registered HDR10 original and its Rec.709 edit copy. Both files are
SHA-pinned, remain unchanged, and are inspected in private temporary staging.
The native original inspection verifies PQ/Main10 and its static display
metadata. The same native HDR→SDR recipe must reproduce the registered SDR
copy byte-for-byte on this host, including matching native conversion facts.

The scope is an already retained native 720p30 pair, 1–12 video frames, up
to 2 MiB per source, in the existing explicit HDR10 SDR-copy mode. The result
contains numeric frame/dimension/mastering data, technical profile labels and
the reproduction verdict. No file, image, audio, media paths or source
identities leave the tool. Nothing is saved or published. This is not a
general HDR editing/grade/export or delivery QC capability; it is a checked
local pairing of native assets. Cross-version re-encoding equivalence is not
assumed: otherwise valid but differing bytes are rejected.

Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_hdr_proof_browser.cjs`.
The actual native browser imports and reopens a six-frame HDR10 original
with companion Rec.709 copy. Independent frame decode checks its original
10-bit ramp, monotonic limited-range SDR ramp, exact decoded audio and
presence/removal of high dynamic range metadata as appropriate. Official SDK
verifies the report and rejects a differently remuxed editing copy even
when its exact SHA is approved.
