# GFX-17 · Image layer hard shadow

Select an image clip and open **Layer style · Shadow** in the inspector.
The native still compositor casts a flat color shadow from the current
image silhouette behind the clip. The shadow follows the source alpha
(excluding fully transparent pixels), and the X/Y offset is measured in
output-frame pixels, not in source image pixels. The supported range is
±256 pixels and 0–100% opacity. This is a hard shadow, without blur.
Settings remain in the project while the effect is unchecked.

Preview and composited still output use the same drawing path; the
transparent frame PNG includes the rasterized shadow. Standard video and
PNG sequence exports containing a visible active shadow are rejected
rather than silently omitting it. An export range that does not overlap
the styled image is not blocked. Native project saves and portable
packages retain the settings. Project interchange does not support an
editable shadow recipe. This shadow does not add bevel/gloss, editable Photoshop layer styles,
or new blend modes. See the separate outline below.

Mac Chrome: `node qa/test_layer_shadow_browser.cjs` checks native
save/reopen, preserved original PNG bytes, on/off changes, the decoded
frame PNG's opaque/semitransparent shadow alpha, unaffected original
pixels, and early rejection of unsupported video export.

## Independent outer outline

The image inspector also has **Layer style · Outer outline**, with another
saved toggle, color, 0–100% opacity and 1–16 px thickness. It dilates the
layer's alpha with a square footprint and colors only transparent pixels,
so it does not modify existing opaque or semitransparent pixels. The
outline can also border transparent holes inside a layer. The alpha
before dilation controls the opacity of colored pixels. When the same
image has a shadow, the outline is painted over the shadow and off the
original visible pixels. The source pixels themselves are unchanged.

The post-scale outline scratch canvas (including padding) is limited to
1,952 pixels on either side and 2.2 million total pixels. A source that
exceeds that limit does not silently export: the preview reports the limit
and still export fails; reduce the scale or turn off the outline. A hard
clip mask may clip the outline just as it clips the image. The outline
uses the same still compositing path in preview and real PNG. As with
shadow, enabled visible outlines are explicitly unavailable in video
or PNG sequence export and editable project interchange. Both styles
round-trip in a native portable package.

Mac Chrome: `node qa/test_layer_outline_browser.cjs` verifies native
persistence, alpha on opaque and semi-transparent edges, independent
toggles, overlap order, PNG export, and portable import.
