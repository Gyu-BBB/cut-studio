# XCH-16: bounded editable PSB pixel layers

**Import PSB raster layers** is separate from **Import PSD/PSB composite**.
On an empty timeline it can add one to three separately editable images,
preserving their Unicode names, source alpha, raster offsets, order and
record opacity. Both imports have the same source-canvas proportions, so
application fit/rescaling moves them together rather than stretching one
layer separately. The user confirms before any media is created. The route
never silently substitutes the flattened image.

Scope: version-2 PSB, RGB8 with three-channel merged composite, RAW or
PackBits with 32-bit row sizes, normal visible raster layers, full-canvas
opaque lower layer and up to two unclipped overlays. Maximum 24 MiB input,
one concurrent editable PSB operation, and 22,000,000 modeled decoded bytes
(`width × height × (4 × layer count + 3)`). This allows 2 million pixels
for one or two layers and 1,466,666 for three layers. The preceding total
budget is unchanged.
64-bit section/channel lengths and bounded 32-bit inner record lengths
follow the [Adobe Photoshop File Formats Specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/).
Color profile is absent or exact local sRGB; masks, groups, adjustments,
linked elements, clipping, effect records, alternative layer sections,
extra channels and unrecognized per-layer metadata fail closed. Known
annotations, locks and document settings are not reproduced. No embedded
descriptor is executed. Re-composition must agree with every embedded
preview channel within one code value, including layer offsets and opacity.
This embedded comparison does not guarantee Photoshop parity for edits or
coverage of documents near the PSB format's actual limit.

Mac synthetic RAW test: consent canceled with zero writes, non-Normal
refused, three named separate layers retained raw alpha 128 and middle opacity
191/255, PNG RGB [159,96,0] in the two-layer overlap and [79,48,128] in
the three-layer overlap. After independently changing only the blue upper
layer opacity to zero and reopening, the latter became [159,96,0]. Pinned independent [MIT
2layers.psb](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/2layers.psb)
SHA-256 `863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab`
is a positive 101×55 PackBits example: both source PNG layers preserve their
different alpha/placement and Cyrillic names, independent composition of
decoded assets matched all pixels of the actual macOS `sips` reference,
and saved timeline reopened and exported. The source file hash stayed put.
No Adobe host; a limited native PSB export is described below.

`CUT_STUDIO_PSB_LAYER_FIXTURE=/tmp/psb-fixtures/2layers.psb python3 -B -m unittest qa.test_psb_layers qa.test_psb_composite`

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSB_LAYER_FIXTURE=/tmp/psb-fixtures/2layers.psb node qa/test_psb_layers_browser.cjs`


## Editable native PSB export
**Layered PSB** explicitly downloads a PSB v2 RAW snapshot of one normal,
opaque, unmodified full-canvas RGBA PNG and optionally up to two centered RGBA PNG
overlays. Both are in source-project raster geometry; the alpha and record
opacity of the upper layers remain separately editable. Output uses native
64-bit section and channel lengths, RGB8 planar composite and exact local
sRGB ICC. It retains the same 22,000,000 modeled bytes / one-operation scope, has no
layer mask/effects/timeline exchange or large-document promise, and never
falls back to a Composite PNG or Layered PSD. Unsupported inputs refuse.

Mac browser proof: re-exported the synthetic three-layer import as a
downloadable PSB, decoded it independently through macOS sips and FFmpeg
with pixel-exact agreement to the ordinary editor PNG, imported the PSB
again into a fresh project and independently decoded all three separate RGBA
assets byte-for-byte. Names, layer opacity and preview survived save/reopen;
a translucent lower layer was refused. Focused writer tests also cover
all one-to-three layer counts, profile and exact native RAW bank lengths. The original
external PackBits input test still passes. This is not a Photoshop-host
claim.
