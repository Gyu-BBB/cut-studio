# MOT-04 partial MCP: two exact linear scale keys

`--enable-scale-keys-preview` exposes read-only `preview_scale_keys`.
`--approve-scale-keys-copy SOURCE_ID CLIP_ID TRACK_ID START_SCALE
END_SCALE REVISION` also exposes one exact
`apply_approved_scale_keys_copy` in a separate private project. Both
distinct scales are required integers 5–100%. Keys are created through the
native transform validator at normalized time 0 and 1, with linear
interpolation. The stored base scale is not changed.
The end of a clip is exclusive; the last rendered frame approaches but
does not duplicate the end key.

Scope: 2–60 frame ordinary still without existing animation, fades,
effects, links, retiming, known HDR, or another visual layer. Static
geometry other than bounded base uniform scale is neutral. No media is
read or rendered through these tools; original timing, media and project
remain unchanged. Intermediate times, easing, existing key changes and
video are not supported by this mode.

Official SDK tests cover exact endpoint values, strict schema, revision
changes, unsupported combinations and single-use approval. Real Mac
Chrome authored a native pair (20%→45%) and separately an approved MCP
copy on an isolated generated red square. Both saved/reopened key pairs
and three preview positions measured the expected widths. All 18 full
decoded RGB frame hashes of the 720p30 ProRes exports were identical
between manual and MCP; independent center-line scans measured
144→312 pixels, within three pixels of every predicted linearly
interpolated width. Source image and original project stayed unchanged.
