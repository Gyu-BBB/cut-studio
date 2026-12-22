# MOT-09 partial MCP: read one approved saved speed-curve map

`--approve-speed-curve-map PROJECT_ID CLIP_ID TRACK_ID REVISION` is a local,
read-only mode. Call `inspect_approved_speed_curve_map` with the exact
approved identifiers and saved snapshot revision. The receipt reports
sequence FPS, native profile and endpoint rates, exclusive timeline and
source bounds, and one zero-based source frame address per timeline
offset in the clip. It opens only the owner-private saved project,
not media or a sidecar, writes nothing, and sets `filesVerified=false`.
A concurrent revision change is rejected rather than silently re-reading
a new map.

Only a continuous native linear speed curve (either preset or an existing
valid custom profile) on a single ordinary silent video with matching
saved integer-clock registration is supported. The native extent validator
limits coverage to 8 frames–3 seconds. Holds, audio, unsaved clips,
multi-clip projects, linked clips, tracking, masks, effects, optical
interpolation and known HDR are outside this mode. The result is a
prediction from a saved frame map, not media integrity, VFR conformance,
decoding authorization, or proof of a particular render on user media.

Official SDK tests check scope, approval and wrong revision, no read-mode
registration without approval, and no media directory or writes needed.
Isolated Mac Chrome authored the native custom 135%→65% curve on a
synthetic silent 30fps clip, saved/reopened it, and queried the real SDK.
The independently calculated and H.264-decoded addresses for its 18
displayed frames matched exactly: 7, 8, 9, 10, 12, 13, 14, 15, 16, 17, 18,
19, 20, 21, 22, 22, 23, 24. Five native Chrome preview seeks matched.
Original registered media and saved snapshot bytes were unchanged.
