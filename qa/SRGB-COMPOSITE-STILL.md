# COL-11: bounded opt-in ColorSync timeline still proof

**Still image format → sRGB proof PNG** produces a new real composited
PNG, not a retagged screenshot or a copy of an input. The existing
ordinary Frame PNG/JPEG/TIFF/video paths are unchanged. This mode is
limited to a landscape 1280×720 sequence and a selected frame in its
first minute, up to four visible opaque registered RGB8 PNGs, one
still per visual track, a bottom image covering the complete canvas,
and native-size integer-pixel translations. Frame timing and paint
order follow the ordinary timeline. No resampling or blending is
needed: a fully opaque upper pixel replaces the lower pixel wherever
inside the translated source.

Before decoding, every participating image is checked against the exact
local Apple sRGB or Display P3 ICC profile. Untagged inputs, any other
ICC, conflicting signals, alpha, animation, and orientation metadata
are refused. sRGB sources preserve their numeric samples. Display P3
sources go through the same bounded ColorSync relative-colorimetric
conversion as the separate source proof; the resulting sRGB ICC and
dimensions must verify before decoding. The output contains exact
Apple sRGB ICC and opaque 8-bit RGB samples. Unsupported moving/title
layers, masks/mattes, transitions, adjustment tracks, effects,
scaling/rotation/fractional positions, partially transparent blends and
empty frames do not silently fall back to the normal export. No design
change to the ordinary preview, saved project or original assets.
CMYK remains source-proof-only; no project-wide working RGB space,
HDR workflow, general alpha compositing or print soft-proof claim.

## Verification

On Mac with Chrome/FFmpeg and the system ColorSync profiles:

```sh
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
export CUT_STUDIO_QA_LOOPBACK_ONLY=1
node qa/test_srgb_still_browser.cjs
node qa/test_color_proof_browser.cjs
node qa/still_formats_check.cjs
```

The actual format dialog downloads a 1280×720 proof with a solid sRGB
base and translated P3 patch overlay. The base RGB bytes at sampled
positions are exact, and five independently calculated P3 patches are
within one level per channel (test gate ≤2) of a D65 linear transform
based on [W3C CSS Color 4, conversion sample matrices](https://www.w3.org/TR/css-color-4/#color-conversion-code).
Chrome's sRGB Canvas sampling of the actual proof equals FFmpeg's raw
decoded output at the same positions. The embedded ICC was extracted
by macOS `sips` and compared byte-for-byte to the local Apple sRGB ICC.
Ordinary Frame PNG byte equality before/after and original media/project
bytes were checked. Unknown AdobeRGB, absent profile, RGBA, subpixel
translation, partial opacity and a built-in effect each returned an
explicit refusal. No test copied a general color-space tag onto
unmanaged output samples.
