# MOT-05 partial MCP: two exact linear rotation keys

`--enable-rotation-keys-preview` exposes read-only `preview_rotation_keys`.
`--approve-rotation-keys-copy SOURCE_ID CLIP_ID TRACK_ID START_DEGREES
END_DEGREES REVISION` also exposes one exact
`apply_approved_rotation_keys_copy` in a separate private project.
The distinct angles are required integers −90 to +90 degrees, interpolated
as signed degrees, not by wrapping a turn. They create two native rotation
keys at normalized times zero and one, with linear interpolation and
unchanged base geometry. The last exported frame precedes the exclusive
end key.

The same short-still guard serves this and the existing scale-key tool.
It permits a 2–60 frame ordinary neutral still without prior animation,
linked media, effects, retiming, known HDR or other visuals. No effect
stack or file is changed. It does not render media via MCP.

Real Mac Chrome authored the −36°→42° pair through the native rotation
property inspector and a separate official SDK-approved copy, both
saved and reopened. Three preview positions and all 18 decoded
720p30 ProRes frame hashes matched across those workflows. The synthetic
red bar independently followed the signed trajectory: major axis
−36.0° on frame 0, +3.1° on frame 9, and +37.6° on frame 17, with
every decoded angle within 2.5° of the expected value and centered.
Original project and image bytes were unchanged. Targeted official SDK
tests cover bounded degrees, identical endpoints, stale revision,
unsupported visual state, and single-use approval.
