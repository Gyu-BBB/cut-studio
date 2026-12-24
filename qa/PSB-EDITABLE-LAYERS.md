# XCH-16: bounded editable PSB pixel layers

**Import PSB raster layers** is separate from **Import PSD/PSB composite**.
On an empty timeline it can add one to three ordinary dense layers, or up to eight cropped layers on matching Full HD or QHD,
preserving their Unicode names, source alpha, raster offsets, order and
record opacity. Both imports have the same source-canvas proportions, so
application fit/rescaling moves them together rather than stretching one
layer separately. The user confirms before any media is created. The route
never silently substitutes the flattened image.

Scope: version-2 PSB, RGB8 with three-channel merged composite, RAW or
PackBits with 32-bit row sizes, normal visible raster layers, full-canvas
opaque lower layer and up to two dense or seven sparse Full HD or QHD unclipped overlays. Normally maximum 24 MiB input,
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

### Incremental PackBits decode and editable raster budget

Editable PSB inspection now retains each PackBits plane as a read-only view
over the compressed upload with compact unsigned row offsets. It validates
every row before consent (even when opacity is zero), then reconstructs and
compares the embedded composite one row at a time. Writing independent native
RGBA PNG assets also expands only the requested row; it does not concatenate
the full expanded layer planes. RAW planes keep the existing zero-copy view
path. This change does not stream the upload itself, expand the maximum
document size, nor measure browser/OS process memory.

The report displays the modeled full-canvas layer-plus-composite raster bytes
and the existing 22,000,000-byte budget. An over-budget editable document is
blocked before channel decoding; the size-limited embedded flat-composite
route remains separate (it discards editable layers and effects). Legitimate
unsupported Photoshop hierarchy, masks, effects, profiles and higher precision
remain outside this RGB8 subset.

Mac Chrome checks a 1500×1000 three-layer file against the actual editable
budget (blocked, no assets), then the 720×720 three-layer RAW edit/reopen/
download/reimport cycle and a pinned independent 101×55 PackBits source
against macOS sips. Unit coverage proves compressed row views still point into
the uploaded bytes; a budget refusal does not call plane decoding.

### Full HD sparse editable raster import

On an empty matching **1920×1080** landscape project, a PSB document that
exceeds the ordinary full-canvas path can use an exact sparse-layer import.
The opaque base stays full-canvas and up to seven ordinary normal RGB8
overlays keep separate cropped RGBA assets instead of expanding the transparent
surround. Original document positions and layer opacity become ordinary editable
native properties. This path requires even aligned source rectangle geometry
and project dimensions exactly matching the document. The model counts
3 × document pixels plus 4 × actual layer pixels; exceeding the same
22,000,000-byte limit is blocked before channels are decoded. The PSB upload
limit is unchanged (24 MiB). Absolute app memory use is not inferred.

The Mac Chrome synthetic PackBits fixture has three independently editable
layers within a 14,720,000-byte modeled budget. The browser exports exactly
the same 1920×1080 RGBA frame as macOS sips decoding the source PSB. Changing
upper opacity alone, saving and reopening produces the expected lower
composite at the affected pixel and keeps unaffected pixels. Crop primitives
remain usable in Cut Studio. Native PSB export can preserve their exact raster
placement under the criteria below; ordinary full-canvas PSB export is unchanged.
Larger general editable hierarchies, portrait, TIFF/Adobe host and other
Photoshop layer types are not covered by this test.

### Export the verified cropped Full HD raster placement

**Layered PSB** re-exports qualifying 1920×1080 normal raster layers using true
record rectangles and separate native 8-bit layer opacity rather than
expanding the cropped upper PNGs to full-canvas bitmaps. The export only accepts
the native pixel mapping: an opaque full-canvas base, up to seven ordinary
overlay PNGs at an exact even position and native scale with representable
opacity, no rotation, resampling, effects or masks. It cannot export a cropped
asset if its placement falls between pixels. The same 22 MB modeled raster
and 24 MiB PSB limits apply; PNGs use the existing strict decoder and PSB
channel bytes are written one row at a time.

The Mac Chrome downloaded PSB decoded via macOS sips to the same full-frame
RGBA bytes as the independent reference. Reimporting to a fresh Cut Studio
project preserved every editable layer's raw RGBA, order, name, native offset,
scale and opacity; changing the top opacity independently and reopening
produced the expected composite. The previous full-canvas browser roundtrip
and external PackBits checks pass. No Photoshop host execution, arbitrary
layer structure or cross-host claim.

### Expanded sparse stacks under the same bound

Matching 1920×1080 projects can now import and re-export up to eight ordinary
visible raster layers: one opaque full-size base plus at most seven upper
raster rectangles. Other document geometries except QHD (below) remain on the original dense
path of up to three layers. The 22,000,000 modeled-byte and 24 MiB upload caps
do not increase. PackBits rows still decode incrementally; model rejection
and structural preflight happen before decoding any layer raster. After
consent, every asset is staged before being registered, and a failed publish
removes only the files created by that attempt.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSB_EIGHT=1 node qa/test_psb_sparse_browser.cjs`
uses a true eight-layer PackBits Full HD input and models 15,232,000 bytes
(14.53 MiB). Cancellation creates no media. The exported native PSB decodes
through independent macOS `sips` byte-identically to the input composite;
the browser-rendered RGBA PNG differs by at most one channel code because of
8-bit blending. A separate reimport preserves the names, placement, layer
opacity, and every decoded RGBA asset byte. After changing only layer eight
and reopening, pixels change in its rectangle but the unrelated lower
overlap does not. Unit tests also reject nine layers, insufficient track
capacity, mismatched canvas and an over-budget edit before channel decode.
No Photoshop-host, near-limit PSB canvas, or measured process-memory claim.

### Matching QHD sparse canvas with measured worker RSS

The new 2560×1440 landscape project preset accepts the same narrow visible
RGB8 layer geometry as the Full HD sparse path: one full-size opaque base and
at most seven exact cropped overlays, no hidden hierarchy, masks, effects or
resampling. The separately scoped QHD cap is 30,000,000 modeled raster bytes
and 32 MiB input/output; Full HD stays at 22,000,000 / 24 MiB. The importer
rejects over-budget stacks before layer channel decode. With ordinary dense
PSB geometry, an unmatched QHD canvas, or other unsupported layers, these
limits do not enable a general large-document editor. Import of the composite
is a distinct, explicit flattening action.

In the isolated Mac browser run, the eight-layer QHD packed fixture models
26,521,600 bytes (25.29 MiB). The valid larger-overlay negative fixture
models 31,334,400 bytes; the actual dialog displays the 28.61 MiB cap and
only a close action, with no assets written. Native QHD export and input
have byte-identical composites on independent macOS sips decode; the
browser PNG is within one RGB code. Reimport preserves the eight cropped
assets byte-for-byte, and changing one upper opacity survives save/reopen.
Creation through the actual QHD project preset is tested.

Run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSB_QHD=1 node qa/test_psb_sparse_browser.cjs`.
On the reported Mac mini run, sampling the isolated Python server every
70 ms reported 51,744 KiB baseline and 126,800 KiB sampled peak RSS with the
roundtrip and over-budget check. Chrome and FFmpeg child processes are not
included; this is an observed fixture result, not a global memory ceiling.
4K or arbitrarily large editable PSB and Photoshop-host compatibility are
not claimed.

### Exact cropped 720p native import/export within the dense budget

A matching 1280×720 ordinary project can now retain exact PSB raster crop
dimensions and position rather than expanding every upper layer to the
full document, allowing unchanged cropped image clips to be exported
back as editable PSB. The extension applies only to the existing
three-layer/count and decoded-byte budget, the trusted locally verified
sRGB tag, an opaque full-canvas base, in-bounds even integer rectangles,
native scale and exact byte opacity. All the existing source, format
and unsupported effect/mask/transform checks remain. No new larger
document or layer-count budget is enabled; Full HD/QHD sparse behavior
is unchanged.

For this new tight 720p import route, every combined RGB component must
exactly equal the stored merged preview. Previously accepted untagged,
non-matching, odd-coordinate or ±1 merged preview cases keep the legacy
dense padded path rather than silently being labelled exact native
placement. Larger discrepancies remain rejected. Native export also
refuses non-byte opacity or non-exact crop placement for the new route.
The localized 720p UI can use existing native placement and keeps the
three-layer limit. No changes to MCP or external host support.

Pure tests independently author a 720p PSB with two layers, a local
trusted sRGB tag, cropped partial-alpha overlay with separate 191/255
opacity, and exact merged RGB. The real native handler stages tagged
PNGs (through the existing isolated fixture store) and preserves both
source sizes, every RGBA sample and names. Real ordinary server
validation, revalidation and the native export plan retain exact
position/scale/opacity. The native PSB writer emits exact original
merged RGB and re-imports two source planes with their original
placement/opacity. Nonmatching/untagged/±1 cases keep the legacy path;
larger loss, odd crop, nonexact placement/opacity, effects and extra
layer counts refuse the new path. No actual browser, renderer, media
process, SDK or Adobe host was run.

    PYTHONPATH=. python3 -B -m unittest qa.test_psb_720_crop qa.test_psb_export qa.test_psb_layers.PsbLayers.test_raw_separate_layers qa.test_psb_layers.PsbLayers.test_incompatible_stack_and_composite_refused

### Exact native 720p cropped PSB guarded HTTP candidate

    cd /private/tmp/cut-psb-720-169
    CUT_STUDIO_QA_GUARDED_PSB_720_CROP_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_psb_720_crop_http

Dedicated fixed opt-in uses the existing strict kernel loopback profile,
owner-only isolated stage and process group/recursive inventory cleanup
with unchanged idle, resource and time limits. No ordinary application,
external asset, browser, video rendering, SDK or Adobe. Actual native
registration and re-export necessarily use the existing local ffprobe
and bounded single-frame PNG decode via FFmpeg on only the two owned
synthetic stills. No program is launched in the pure candidate tests.

The independent original PSB has an opaque 1280×720 base, tagged trusted
local sRGB and one 160×160 partially transparent crop at (80,80),
opacity 191/255. The native exact-crop preview is read-only, explicit
consent registers the two original-size PNGs (947,200 source pixels),
native save/reopen retains positions, scale, separate byte opacity and
asset identities. Native re-export returns a bounded binary PSB; a
separate witness checks its raw PSB v2 record sizes, coordinates,
channel order, full source plane bytes, and original merged RGB
(921,600 pixels), without relying on the app to validate its own
output. Re-import preview confirms the exact crop route without
creating any second assets. Nonmatching and tolerated ±1 originals
retain the separately reported legacy padded preview. Too-small
capacity, >1 merged discrepancy at preview or confirmation, and
inexact export position/opacity/rotation refuse with unchanged
prior project, source PSD hash and complete bounded private inventory.
The PSB route has the pre-existing explicit consent header rather than
the vector-PSD server SHA approval; the witness checks original SHA
before submitting the same bytes and after all operations but does not
claim a server digest lock.

Only the pure witness, product parser/handler/writer and proof schema
tests are complete. Actual native HTTP must run in an exclusive quiet
slot. No Photoshop, SDK, browser or renderer compatibility is claimed.
