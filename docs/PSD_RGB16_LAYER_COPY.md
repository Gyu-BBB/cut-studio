# PSD RGB16 as separate 8-bit layer copies

On an empty matching timeline, **PSD 16-bit → 8-bit layers** explicitly
converts a supported PSD to one to three independent editable image tracks.
The initial inspection does not create media, and requires acceptance of
precision loss. The source file is untouched; this is not a 16-bit editing
mode or Photoshop save round-trip.

The accepted subset is PSD v1, a normal RGB16 document with a single exact
local Mac sRGB or Display P3 ICC resource and a standard global `Lr16` layer table with no
other global layer data. Source pixels can be raw planar or PackBits. Layer
names, stack order, in-canvas placement, visibility, and independent layer
opacity are retained. Masks, adjusted or vector layers, blends, unknown
profiles/metadata, PSB, CMYK, other wide gamut profiles, 32-bit data, ZIP channels and
out-of-canvas layers are not accepted by this path. Limits: 24 MiB input,
2 million canvas pixels, three layers. The embedded composite is not used to
generate these layers.

The [Adobe PSD file specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
defines the layer table and channel data. The importer rounds unsigned
big-endian 16-bit straight components independently with `(value + 128) // 257`,
carries the original sRGB ICC onward unchanged for sRGB inputs, and converts
verified Display P3 to tagged sRGB as described below. Alpha is rounded separately, not premultiplied before
quantization. The separate layer opacity is not baked into RGBA.

`qa/test_psd_rgb16_browser.cjs` uses a synthetic source with actual 16-bit
sample differences, raw and PackBits sections, partial alpha, an invisible
layer, and independently generated 16-bit composite. FFmpeg decodes its
16-bit original composite as a reference, while benchmark checks use decoded
individual app PNGs and ICC bytes, visual PNG output, and actual opacity
edit/save/reopen in Mac Chrome. Adobe Photoshop itself was not exercised.

## Exact original download

For this opt-in path only, a capped private local archive retains the source
bytes alongside a receipt with their SHA-256 and each derived PNG's SHA-256.
Declining the import creates neither media nor a receipt. The original is
retained in the local archive (total cap 512 MiB); no source data is sent to
a network service. The app does not interpret arbitrary files there or serve
them by pathname.

**Download unchanged RGB16 PSD source** returns those original PSD bytes
only for the same project ID, canvas/rate and normalized unedited layer
stack at the original timeline origin, with intact source and derivative
digests. It refuses changed order, visibility, opacity, positioning and
other clip or track edits, as well as additional timeline clips or track
adjustments. The download is not a rendering of edits. Saves/reopen leave
the local receipt intact. Previously imported copies without a receipt need
reimport. Ordinary project packages still omit the PSD original.
The regular edited PNG and PSD exports still use their existing 8-bit paths.

## Explicit portable project archive

In Open Project, choose **Save package with unchanged 16-bit PSD original**
to include this project's one validated original. The standard package
button stays format v1 and does not copy this source. Explicit packages
are format v2 and use one fixed member, `source/original-rgb16.psd`, which
counts toward the existing 512 MiB total limit and remains individually
bounded to 24 MiB. Plain v1 imports remain supported.

On import the recipient verifies the package structure and source digest,
reads the original PSD anew, regenerates each separate canonical RGBA8 PNG
and verifies its exact bytes (including the ICC and alpha) against the
declared media, and checks the untouched timeline. Only after these checks
does the app register the project, source receipt and media, all with the
recipient's local project and asset IDs. A receipt is never trusted across
machines. A different local sRGB profile or PNG encoding implementation may
cause a conservative refusal; no color retagging or flattening is performed.
Existing installations predating v2 will not open the new archive.

`qa/test_rgb16_project_package_browser.cjs` validates an actual export from
one Mac Chrome app and import into another initially separate datastore.
A ZIP holding another valid synthetic PSD and updated digest is rejected
because it does not reproduce the declared layer PNGs, and imports only
apply to the new local project. After reload, its source downloads byte for
byte; the archived source still cannot stand in for later edits.

## Verified Display P3 conversion

For the exact system Display P3 profile only, the import report explicitly
states that the original's color is converted to sRGB and out-of-gamut
values are clipped. The other RGB16 restrictions still apply. ColorSync
converts a bounded 16-bit RGB buffer using relative colorimetric intent
into a 16-bit sRGB output buffer before the single final rounding step.
The straight alpha plane does not enter the color transform. The canonical
8-bit PNG carries the exact local sRGB profile rather than re-labeling P3
data. The retained original and explicit v2 package remain full RGB16/P3.

Unlike the image conversion utility, which returned RGB8 prematurely in an
isolated probe, the [native ColorSync pixel layout](https://developer.apple.com/documentation/colorsync/pixel-format)
preserves distinguishable color values inside a single 8-bit quantization
step in the unit test. The Mac Chrome test compares eight actual derived
layer patches to the [W3C Display P3 and sRGB transfer and matrix reference](https://www.w3.org/TR/css-color-4/#color-conversion-code);
maximum observed encoded RGB8 difference is 1 per channel, alpha is exact
after intended 16→8 rounding, including the fully transparent sample.
The actual program PNG and byte-identical P3 original from a separate
store after ZIP import were checked. This does not claim gamut preservation
in editable copies, broad ICC support, or native edited HDR/16-bit output.
