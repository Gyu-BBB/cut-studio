# Color scopes QA

The program monitor's color scopes measure the 8-bit composite preview, not the raw source, HDR, legal broadcast range, or final encoder signal. The luma trace uses Rec.709 coefficients on the displayed nonlinear RGB. RGB Parade keeps each pixel's horizontal position separately for the three channels. The 0–100 scale is percent of display code values, not IRE. Luma summary is the 1st to 99th percentile of the sampled display frame.

Isolated Mac Chrome with a synthetic red-left/white-right preview: luma percentiles 21% and 100%, and RGB parade samples verify high red on the left, low green/blue on the left, high green/blue on the right. Korean and English labels, initial closed state, 1024px layout and close action passed. Sampling is limited to 180×100 at about 8 Hz when open on a visible document; stopped when closed or hidden.

## RGB histogram and vectorscope (COL-09)

The RGB histogram uses all 256 full-range RGB display-code bins separately for R, G and B. The three traces share a linear count scale labeled as a percent of the current sample; the highest observed bin sets the graph top. The summary names the most frequent code per channel. Chroma vectors use nonlinear full-range display R′G′B′ and Rec.709 matrix coefficients, with Cb pointing right, Cr pointing up, and neutral in the center. The six reference squares are 75% RGB-amplitude primary/secondary marks, not broadcast targets or encoder-range compliance marks. The scope is not a color-managed HDR monitor, legalizer, or final-file QC tool.

All modes read 180×100 pixels. The scope renders roughly eight times per second during playback and roughly four while paused to react to edits and seeks. It does not sample while the panel or document is hidden. Histogram/vectors use nearest-neighbor test sampling to avoid inventing mixed code values at a downsampled patch boundary; old waveform/parade sampling remains unchanged.

Mac verification: `PUPPETEER_CORE=/path/to/puppeteer-core node qa/vector_histogram_browser.cjs` opens an isolated Cut Studio in real Chrome, creates a timeline of known RGB patches, and compares Canvas pixels with independently calculated histogram bins and Cb/Cr positions. The checks cover shared histogram heights and an empty bin, all three channel traces, neutral center, the 75% green reference marker, a frame change during actual playback, paused seek, Korean/English labels, waveform/parade accessibility, and closing the panel without JS errors. Color handling beyond the viewer's rendered 8-bit RGB and output-file consistency were not tested.

### Bounded local MCP composed-frame histogram

Enable `--approve-frame-histogram PROJECT FRAME ASSET REVISION SOURCE_SHA256`.
`get_approved_frame_histogram` checks exact project, frame, saved revision and
operator-bound source digest. It supports one short opaque silent H.264 720p30
composite within the private render constraints, with the approved source staged
and checked before decoding. It uses a temporary one-frame native PNG render.
Only the 180×100 nearest-neighbor sample's per-channel counts and dominant
codes leave the tool; no image, local path or export is published. Ties pick
the lowest code as in the browser. This is not vectorscope, display calibration,
general viewer/export equivalence, HDR, broadcast range or encoder QC.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_histogram_browser.cjs`
compares all 768 counts with the actual Mac Chrome viewer on known black/white
patches and checks the actual native scope plot. The independent RGB PNG
math test verifies distinct channel codes, a tied red peak and exact counts.

### Bounded local MCP luminance waveform (COL-04)

`--approve-frame-luma-waveform PROJECT FRAME ASSET REVISION SOURCE_SHA256`
adds one local read-only `get_approved_luma_waveform` call. This reuses the
same private, hash-pinned opaque native 720p30 composition as the histogram
mode. It returns only the sparse per-column counts over 64 brightness levels
and the first/99th percentile as percentages of display code (not IRE).
Each sampled RGB channel is bilinearly sampled, and the rounded nonlinear
Rec.709 display-luma formula and quantization match the native scope math.

The measurement is from the temporary native composed frame, not the video
element or the encoder. The approved source and project are unchanged, and
no image, frame, file path or export is returned/published. Renderer and browser
can differ for untagged video, color conversion, or antialiasing at detailed
edges. This is not universal viewer equivalence, broadcast legal range, HDR,
or a chroma/vector scope.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_luma_scope_browser.cjs`
verifies all 180×64 bins, the actual native plotted trace and the readout
against Mac Chrome, for correctly tagged Rec.709 test bars. Known dominant
levels were 13/39/4/63 and the percentiles were P1=7%, P99=99%. The official
SDK test additionally checks exact scope, source digest, no file output and
rejection of unauthorized or repeated requests.

### Bounded local MCP RGB parade (COL-05)

`--approve-frame-rgb-parade PROJECT FRAME ASSET REVISION SOURCE_SHA256`
opens one local read-only `get_approved_rgb_parade` tool. It measures the
same approved native temporary opaque 720p30 SDR frame as the luma mode,
with the same source digest and saved-revision bounds. The response contains
three separate arrays of 58 spatial columns, each with up to 64 sparse
display-code levels and positive counts. The native browser's 180×100
input raster is reduced to 58 spatial columns for each separate channel.
No pixels, path, image, or export are returned or published.

Mac Chrome and the official SDK agree on all 11,136 bins and on the actual
native traces for the explicitly Rec.709-tagged test bars. Display-preview
color conversion and resampling can differ from the rendered composite for
other sources, notably untagged material or detailed edges. This mode is
not a calibrated monitor, HDR scope, or broadcast legal-range check.

QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_rgb_parade_browser.cjs`.
