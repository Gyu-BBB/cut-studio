# XCH-16: bounded editable PSB pixel layers

**Import PSB raster layers** is separate from **Import PSD/PSB composite**.
On an empty timeline it can add one or two separately editable images,
preserving their Unicode names, source alpha, raster offsets, order and
record opacity. Both imports have the same source-canvas proportions, so
application fit/rescaling moves them together rather than stretching one
layer separately. The user confirms before any media is created. The route
never silently substitutes the flattened image.

Scope: version-2 PSB, RGB8 with three-channel merged composite, RAW or
PackBits with 32-bit row sizes, normal visible raster layers, full-canvas
opaque lower layer and at most one unclipped overlay. Maximum 24 MiB input,
2 million pixels, two images, and one concurrent editable PSB operation.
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
refused, two named separate layers retained raw alpha 128 and upper opacity
191/255, PNG RGB [159,96,0] in the overlap then [255,0,0] after individually
changing upper opacity to zero and reopening. Pinned independent [MIT
2layers.psb](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/2layers.psb)
SHA-256 `863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab`
is a positive 101×55 PackBits example: both source PNG layers preserve their
different alpha/placement and Cyrillic names, independent composition of
decoded assets matched all pixels of the actual macOS `sips` reference,
and saved timeline reopened and exported. The source file hash stayed put.
No Adobe host and no native PSB export claimed.

`CUT_STUDIO_PSB_LAYER_FIXTURE=/tmp/psb-fixtures/2layers.psb python3 -B -m unittest qa.test_psb_layers qa.test_psb_composite`

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSB_LAYER_FIXTURE=/tmp/psb-fixtures/2layers.psb node qa/test_psb_layers_browser.cjs`
