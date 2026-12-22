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
