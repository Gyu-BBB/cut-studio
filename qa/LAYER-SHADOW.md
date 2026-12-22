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
editable shadow recipe. This does not add outer stroke, bevel/gloss,
independent Photoshop layer styles, or new blend modes.

Mac Chrome: `node qa/test_layer_shadow_browser.cjs` checks native
save/reopen, preserved original PNG bytes, on/off changes, the decoded
frame PNG's opaque/semitransparent shadow alpha, unaffected original
pixels, and early rejection of unsupported video export.
