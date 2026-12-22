# COL-02: exact native contrast and saturation via local MCP

`--enable-color-controls-preview` exposes `preview_color_controls` without
writes. `--approve-color-controls-copy SOURCE_ID CLIP_ID TRACK_ID
CONTRAST_PERCENT SATURATION_PERCENT REVISION` also exposes one exact
`apply_approved_color_controls_copy`. Both values are required: integers
50–150% contrast and 0–200% saturation. A stored 0% saturation is not a
missing value. The preview reports the current effective native scalars
(the editor's existing default 1.0 per absent field) and both requested
percentages. A copy writes just the two normalized native fields on the
approved existing ordinary visual clip, leaving the original project and
media untouched. Simple existing mirror/posterize/gray effects keep all
values and ordering. Complex, retimed, locked, known HDR, or ambiguous
stacks are refused. No rendering or source-file verification by MCP.

The official SDK tests cover boundaries, metadata exactness, stale revisions,
wrong parameters, private copies, and the read/write mode inventory. The
Mac Chrome test uses an authorized generated 720p image for three frames.
Actual native inspector save/reopen and approved MCP save/reopen produce
byte-identical decoded RGBA PNG and ProRes 4444 respectively, compared
within each format. On the retained horizontal-mirror colored patch, RGB
spread is at least 30 levels before changing saturation and at most 1 in
PNG and 2 in decoded ProRes at saturation 0. The 104%/92% to 120%/0%
change alters at least four RGB codes at 918,575 PNG pixels; alpha and
raw source bytes do not change. No host or HDR parity claim.
