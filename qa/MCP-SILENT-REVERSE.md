# CUT-21 partial MCP: approve a short silent native reverse

`--enable-silent-reverse-preview` exposes read-only
`preview_silent_reverse`. `--approve-silent-reverse-copy SOURCE_ID
CLIP_ID TRACK_ID REVISION` also authorizes one exact
`apply_approved_silent_reverse_copy` into a new private project.
The only change is the existing native `reverseVideo` flag. The saved
source span and exclusive timeline boundaries do not move, no audio
direction setting is added, and the source project and media stay
unchanged.

Scope: one ordinary registered silent video clip of at least two frames
and at most three seconds, with matching saved integer-clock facts and
the native reverse pixel budget. Known HDR, other clips, audio-bearing
sources, existing retime, links, masks, effects and interpolation are
refused. The MCP tools validate saved state and do not inspect media or
render. Receipts report the first and last displayed saved frame
addresses, with `filesVerified=false`. This is not audio reverse,
optical flow, VFR or a general reverse-range edit.

Official MCP SDK tests cover the immutable source, no writes for wrong
approval, rejection of unsupported state and replay, and exact timing
metadata. In isolated Mac Chrome the manual reverse control and the
SDK-approved copy both saved/reopened and matched five preview positions.
The two 720p30 H.264 exports had identical full decoded RGB frame hashes,
PTS addresses 0–20, and zero-valued decoded PCM. Independent frame-ID
markers confirmed that the 18 visible frames descend from source frame
24 through 7 while occupying timeline frames 3–20, as approved.
