# GFX-13 — Native vector paths at enlarged PNG output resolution

A plain native vector layer now traces rectangle, ellipse, or straight/cubic pen
commands directly into the editor's preview and the transparent **Frame PNG**
canvas. Its editable fill, stroke, controls, normalized path anchors and timeline
placement remain the source of truth. Enlarging its scale does not interpolate
the old PNG edge. Older native vector documents require no migration, keep
their stored PNG, and can still be reopened and edited.

This test covers static scale and position with full layer opacity. Rotation,
animated transform/motion, fades, crop/masks, layer effects/adjustment, blend and
other complex cases deliberately keep the established raster compositing path.
Rendered video, PNG image sequences, PSD and other still formats still use
the raster asset. This does not add SVG/PDF import/export, Adobe interchange,
or unbounded editor canvas sizes.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_vector_shapes
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_vector_shapes_browser.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_vector_enlarged_output_browser.cjs

M1 Mac Chrome test: author a cubic pen with distinct colors, save/reopen,
move an anchor, edit fill from green to red, then download a transparent
3840×2160 Frame PNG at 300% clip scale. In a 1400×1120 edge window, the
exported alpha matched an independent Canvas Path2D drawing exactly.
The bilinear raster control differed by at least eight alpha levels at
11,442 pixels, and the nearest-neighbor control at 5,716 pixels. The actual
output contained 308,751 fully opaque red pixels, 51,032 fully opaque blue
pixels and 1,202,485 transparent pixels within the window.

A 10° rotation entered in the inspector exercised the unchanged raster
fallback: only five alpha pixels differed by eight or more levels from the
legacy reference, versus 12,509 against the direct vector reference. These
are regression fixture measurements, not a claim that all editor outputs
are now resolution-independent.
