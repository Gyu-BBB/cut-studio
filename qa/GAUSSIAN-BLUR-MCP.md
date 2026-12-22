# FX-07: local MCP precision for the native Gaussian blur

`--enable-gaussian-blur-preview` exposes read-only
`preview_gaussian_blur`; branch with
`--approve-gaussian-blur-copy SOURCE_ID CLIP_ID TRACK_ID SIGMA_X SIGMA_Y
REVISION` to additionally permit one `apply_approved_gaussian_blur_copy`.
Both explicit native axis controls must be integers 0–24 (px); finite
in-range fractional stored values are preserved accurately in the preview
receipt, but fractional requests are outside this bounded MCP mode. This
edits an existing enabled single Gaussian row only; optional canonical
mirror, posterize, or gray companions are preserved in order. It refuses
complex compositing, retimes, known HDR, other stack types including the
privacy effect, and ambiguous Gaussian rows. It does not read or alter
media or original project, or export anything.

Official SDK tests cover explicit typed arguments, revision and exact
one-shot authorization plus mode inventory. Mac Chrome tested an authorized
synthetic bright square on gray 720p still media for three frames: native
inspector and approved MCP copy matched byte-for-byte after save/reopen in
decoded PNG and decoded ProRes 4444, separately. At the fixed 8-px outside
edge samples the 2/2 baseline PNG measured X/Y 39/39; 12/3 measured 92/40
PNG and 87/42 ProRes, versus flat background 39/40 respectively, confirming
X-axis spread without treating PNG and MOV as equal. 24,132 PNG pixels
changed by at least four RGB levels and raw source and original snapshot
were byte-identical. No high-resolution, hardware or host parity claim.
