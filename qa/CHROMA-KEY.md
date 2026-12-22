# FX-11: Chroma key and spill reduction
- Choose Chroma key in the video or image effects stack. Place the replacement background on a lower track.
- Adjust key RGB, tolerance, soft color-distance transition and green/blue spill. This multiplies source alpha and round-trips through the Cut Studio visual preset.
- FFmpeg regression tests cover green/blue keys, alpha and soft edges. macOS Chrome retained the key after reopening; the exported 720p MP4 decoded a blue background and retained the foreground patch. Layered PSD retained the keyed upper layer as a 240×280 pixel layer at (520, 220).
- Hair, transparent fabrics, uneven lighting and long 4K exports have not been evaluated.

## Local MCP: an existing canonical chroma key (FX-11 partial)

`--enable-chroma-key-preview` adds read-only `preview_chroma_key`.
`--approve-chroma-key-copy SOURCE_ID CLIP_ID TRACK_ID '#rrggbb'
TOLERANCE SOFTNESS SPILL REVISION` additionally exposes one exact
`apply_approved_chroma_key_copy`. Require all four parameters: lowercase
six-digit RGB, integer tolerance 1–100, and integer softness/spill 0–100.
The original row must already be enabled. Only simple static mirror
companions can be present; their order and values are retained. There is
no creation, disabling, privacy effect modification, mask adjustment,
Media I/O, rendering, path disclosure or original mutation through the
tools. Complex clips, duplicate/unknown effects, and known HDR are refused;
approval creates a new private project exactly once.

Official SDK tests run real stdio and compare inventory. The Mac Chrome
test uses a synthetic green fill and warm opaque geometric object on a
three-frame 720p timeline. It changes the stored blue-key settings
`#002aff/15/9/5` to green-key `#00ff00/30/25/80`. Inspector editing and
MCP save/reopen produce identical decoded pixels within each format
(PNG and ProRes 4444 respectively). The original background alpha of
255 becomes 0, with the warm object still opaque and colored in both
outputs; 709,200 PNG pixels change alpha. The original project and media
are byte-identical. This measures green-background suppression and native
equivalence, not stand-alone spill color accuracy, hair or HDR.
