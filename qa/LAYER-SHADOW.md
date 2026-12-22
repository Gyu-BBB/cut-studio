# GFX-17 · Image layer hard shadow

Select an image clip and open **Layer style · Shadow** in the inspector.
The native still compositor casts a flat color shadow from the current
image silhouette behind the clip. The shadow follows the source alpha
(excluding fully transparent pixels), and the X/Y offset is measured in
output-frame pixels, not in source image pixels. The supported range is
±256 pixels and 0–100% opacity. This is a hard shadow, without blur.
Settings remain in the project while the effect is unchecked.

Preview and composited still output use the same drawing path; the
transparent frame PNG includes the rasterized shadow. The bounded MP4 and
PNG sequence path below renders eligible PNG clips; other combinations
are rejected rather than silently omitting a visible shadow. Ranges that
do not overlap the styled clip are not blocked by that clip. Native project saves and portable
packages retain the settings. Project interchange does not support an
editable shadow recipe. This shadow does not add bevel, editable Photoshop layer styles,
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
uses the same still compositing path in preview and real PNG. The bounded
MP4 and PNG sequence path below also supports an enabled outline;
editable project interchange does not. Both styles
round-trip in a native portable package.

Mac Chrome: `node qa/test_layer_outline_browser.cjs` verifies native
persistence, alpha on opaque and semi-transparent edges, independent
toggles, overlap order, PNG export, and portable import.

## Independent gloss

**Layer style · Gloss** adds a smooth white reflected band within the
visible image. Strength and location span 0–100%, band width 5–100%,
and the direction is −90 to 90 degrees. These are relative to the
displayed source crop and rotate and move with the clip. The gloss
alters only source RGB, never the source alpha or original media.
The shadow and outline still use the same silhouette, so enabling
gloss does not change their color, position, shape or settings.

The gloss requires a compositing source at most 1,920 px per side and
2.2 million pixels, and is a deterministic sheen, not 3D material gloss
or Photoshop exchange. The Mac preview and composited still outputs
support it, as does the bounded MP4 / PNG sequence path below. Editable
interchange is rejected.
Native save and portable package preserve its parameters and toggle.

Mac Chrome: `node qa/test_layer_gloss_browser.cjs` decodes real PNGs
with three styles enabled, verifies that gloss lifts opaque and partly
transparent source RGB without changing their alpha, checks the region
outside the band and all shadow/outline pixels are unaffected, and tests
individual toggle, save/reopen, and portable-package behavior.

## Bounded H.264 / PNG sequence output

The renderer bakes all three enabled styles once for each eligible PNG
still and then overlays that RGBA layer at the correct start time and
position. Shadow → image color/gloss → outer outline preserves the same
ordering as the Mac compositor. H.264 MP4 composites onto black where
nothing else occupies the frame. PNG sequences retain transparency.

The eligible clip is a stationary, unrotated local PNG still, at
100% clip opacity, with integer fitted size and placement,
no crop, fade, mask/matte, color/effect stack, per-layer adjustment,
animation, or transition. The output must use the same logical project
resolution. Source, fitted size and project are limited to 1,920 px per
side and 2.2 million pixels, with a 12-million-pixel aggregate bake
budget and the existing outline bounds. Active styles on incompatible
visible clips fail preflight. HEVC, ProRes, movies as styled sources,
and blend modes other than Normal, Multiply, Screen, and Overlay are not supported by this path.

Mac Chrome: `node qa/test_layer_style_output_browser.cjs` compares an
independently captured preview frame, the downloaded still image, an
actual three-frame PNG ZIP, and actual H.264 at two timestamps. The
synthetic layer is offset in both dimensions. Sample tolerances are
within three RGBA values for sequence vs. standalone PNG and nine
encoded channel values for H.264 vs. opaque preview; not a global
pixel-exact claim.

### Combining a blend mode with styles

For a styled image using **Multiply**, **Screen**, or **Overlay**, the
preview/still compositor first draws shadow, glossy image, and outline
into one transparent scratch layer. It applies the blend operation once
to this layer and the current backdrop rather than blending each element
separately. The encoded path uses that same order and the existing
straight-alpha blend filters. Transparent PNG sequences preserve the
backdrop alpha; MP4 blends against the opaque program (including black
in otherwise clear areas). Editable PSD style/blend exchange is not
included.

The existing blend pixel-frame cap remains in force. The combined
browser canvas is limited to 1,920 px on either side and 2.2 million
pixels. The static PNG, placement, and other export restrictions
above are unchanged.

Mac Chrome: `node qa/test_styled_blend_browser.cjs` verifies a delayed
styled clip over transparent, half-alpha, and opaque backdrops in all
three modes. It captures preview separately from the standalone PNG,
checks that PNG against source-over blend math, and compares decoded
transparent PNG sequence and MP4 outputs. It verifies the blend mode
and all three styles after native reopen and portable package import.
