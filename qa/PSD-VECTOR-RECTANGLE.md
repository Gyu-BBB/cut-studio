# XCH-10 — narrowly editable PSD vector rectangle

The explicit **PSD 벡터 사각형 가져오기 / Import PSD vector rectangle** action
imports a single safe RGB8 raster plus an independently editable native
rectangle mask, on an empty 1280×720 canvas with no existing adjustment.
Ordinary PSD pixel-layer, raster-matte, and smart-object import behavior
is unchanged. The operation checks the input before showing consent,
rechecks the exact SHA-256 and entire format before registering a PNG,
and does not alter the PSD file.

The [Adobe Photoshop File Formats Specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
documents the version-3 vector mask block, its flags, and 26-byte path
records. The implementation intentionally accepts only:
- version-1 PSD, RGB8 3-channel document, one visible Normal opaque
  full-canvas raster record with straight RGBA planes, raw compression,
  untagged color mode/resource sections, no other layer/global data;
- one `vmsk` v3 flags=0, initial empty fill, even/odd rule, one closed
  subpath of four unlinked corners with coincident handles, each on the
  exact whole-pixel boundaries representable in the signed 8.24 fields
  (5px horizontally and 45px vertically on this 1280×720 canvas), axis
  aligned, non-self-crossing, at least 25% of each canvas dimension;
- RGB and alpha zero outside the rectangle, alpha 255 inside; the
  independent stored raw merged RGB must equal the visible source over
  black byte-for-byte. **Concealed RGB, partial hidden alpha and any
  raster/combined mask are refused**, not exposed as editable content.

This retains geometry separately, not Adobe's path descriptor or smart
object semantics. Editing the native rectangle width or position can hide
existing visible pixels; expanding the rectangle cannot reveal any
concealed source pixels. It is not a redaction removal feature. The
source is a single image clip with actual editable native mask fields.
General Photoshop vector paths, subpixel or smaller-than-25% geometry,
curves, multi-subpath booleans, invert/disable flags, feather/density,
ICC resources, effects, linked objects, editable text, and PSD vector
mask re-export are unverified/unsupported in this slice.

The independent self-authored positive fixture has a visible colored
rectangle with actual raw alpha and black/transparent exterior; its
known geometry and complete PNG pixels are compared. A real Mac Chrome
test uses the actual file picker and consent, dismisses the complex
mixed-mask fixture, cancels a positive inspection, rejects a wrong
digest without writes, confirms the editable native mask, saves/reopens,
checks the live viewer and full transparent PNG, then shrinks the mask
from 50% to 25% width, saves/reopens and checks the new viewer/output
against the independent expected pixels. Imported PNG and source PSD
bytes remain unchanged. No Photoshop host was run.

The coordinate expansion is tested with independent off-center, asymmetric
synthetic rectangles, including canvas-edge cases. Their native mask numbers
are exactly representable and every source pixel center remains classified
correctly even under the renderer's six-decimal formatting. Subpixel,
non-representable edges and dimensions below the existing 25% safety
boundary are refused; no rounding/snapping of the PSD geometry is done.
The existing browser QA also accepts `CUT_STUDIO_PSD_VECTOR_EXTENDED=1`
to exercise asymmetric geometry, edit and reopen, and full transparent PNG
comparison. This expanded browser case is prepared, not yet host-tested.

The already retrieved rights-cleared negative
[psd-tools fixture](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/masks/mask-feather-user-21-vector-10.psd)
(SHA-256 `52e1273b413ac43eab48581e8c1da0bd9c1d4e44eb8dce78be15325aefadb0d3`,
upstream [MIT license](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/LICENSE))
has both a vector path and separate raster mask channels. It is refused;
the synthetic same-canvas mixed-mask case also refuses. No external code
or new sample download is required.

```sh
CUT_STUDIO_PSD_VECTOR_NEGATIVE=/path/to/pinned/masks.psd \
PYTHONPATH=. python -B -m unittest qa.test_psd_vector_rectangle qa.test_psd_structure_inventory qa.test_psd_raster_matte

CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSD_VECTOR_NEGATIVE=/path/to/pinned/masks.psd \
node qa/test_psd_vector_rectangle_browser.cjs
```

This is genuine native editable-mask import for a deliberately restricted
synthetic-format subset, not general Photoshop compatibility or full
XCH-10 completion. The public Type Tool block framing does not specify
the complete text engine style/run/layout rendering semantics required
for exact editable text import; that remains a separate host-verified gap.

## Exact operator-approved MCP native project import

The dedicated mode `--approve-psd-vector-rectangle TOKEN SHA256` exposes
`apply_approved_psd_vector_rectangle(approval_id)` only for the exact
owner-staged `mcp-media-import/<32-hex-token>.psd`. The owner-private
ordinary file, exact SHA-256, unchanged source identity, and native
strict parser are checked; no arbitrary file path or source name is
accepted, and the existing exterior-zero proof cannot be bypassed.
The normal native validation routine creates **one new 1280×720 30fps
project** with a single raster clip and separately editable native
rectangle geometry. The returned receipt contains only technical
geometry and new project ID/revision; no source text or file content.
The two media records and project file are owner-only, published with
exclusive links, project last. A stale source or conflicting publication
rolls back newly created items; existing items remain unchanged.
Approval is single-use in that scoped MCP server. Ordinary projects are
not scanned or changed. As with other native project imports, the
explicitly approved new project and media can be opened normally in
Cut Studio afterward; this is not live editing or general PSD import.

In the actual Mac Chrome comparison, the independently SDK-created
project and actual native file-picker import both had identical source
RGBA and native mask geometry. Initial transparent PNGs and the PNGs
after independently editing each rectangle from 50% to 25% width,
saving, and reopening were byte-exact when decoded, matching the
synthetic oracle. Source PSD and original registered PNG remained
unchanged; no Photoshop host, vector re-export or editable text claim.
The separate SDK checks reject wrong token/path/digest/link/hidden
samples, replay within the same server, and publication conflicts/stale
source before the project commit. The ordinary PSD parser remains
unchanged.

```sh
CUT_STUDIO_PSD_VECTOR_NEGATIVE=/path/to/pinned/masks.psd PYTHONPATH=.:qa \
python -B -m unittest qa.test_mcp_psd_vector_rectangle qa.test_psd_vector_rectangle

CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSD_VECTOR_NEGATIVE=/path/to/pinned/masks.psd \
CUT_STUDIO_MCP_QA_PYTHON=/path/to/mcp/python \
node qa/test_mcp_psd_vector_rectangle_browser.cjs
```

## Native-only vector rectangle over a solid raster background

The same explicit action now additionally accepts exactly two visible
full-canvas Normal RGB8 records, ordered top-down as the existing safe
vector-backed RGBA rectangle and a uniform, opaque, single-color raster
background. The latter is required to be uniform across the whole
document, so an overlaid rectangle cannot conceal recoverable details
in the base. The strict exterior-zero proof on the upper masked raster
is unchanged. Both layers must have opacity 255, raw RGBA planes and no
extra mask, effect, resource, blend, or layer metadata beyond the top
vector rectangle block. The untargeted ordinary raster, other mixed
mask, and exact MCP one-layer API stay unchanged. Native import is
limited to 12 MiB, two new layer slots, empty 1280×720 project, and a
matching SHA-256 after the explicit report and consent.

The stored merged RGB is independently reconstructed by exact source
replacement within the mask and the unchanged uniform base elsewhere.
The two separate PNGs are staged in the local media filesystem, checked
for byte equality and registered identity, and published together; a
failed second stage or publication collision leaves no newly published
partial asset group. The editable rectangle geometry is applied only
to the upper clip; the base stays a normal raster and the upper clip
is selected for editing. Expanding the mask does not reveal any
discarded source detail. The general PSD parser, source approval scope,
vector-path re-export, external Photoshop host compatibility, layered
effects, and unrestricted mixed vector PSD are not expanded.

The independent synthetic-format tests check all layer pixel bytes and
exact merged-plane admission, staged PNG output, insufficient capacity,
changed approval digest, placement order, wrong mask, unsupported
additional layer metadata, wrong merged RGB, nonuniform or translucent
base, concealed overlay pixels, and stage/publication rollback. They
mock the media registration call and do not render or launch a browser
or Photoshop; the new two-layer UI/actual media-registration path still
requires separate native runtime acceptance.

    PYTHONPATH=. python -B -m unittest qa.test_psd_vector_rectangle qa.test_psd_vector_pair

### Separate guarded native HTTP acceptance candidate

The fixed source-only QA runner uses the previously established Mac
ARM64 loopback Seatbelt, exact owned process-group cleanup and unchanged
resource gate. It counts every file in the bounded owned fixture tree
(including stage and same-owned hard links) toward the existing byte cap.
It registers only the generated PSD's two PNGs through actual native
`store_media` metadata registration (existing FFprobe, no FFmpeg render
or playback), performs read-only inspection and explicit SHA confirmation,
refuses a different otherwise valid file with the approved digest,
saves/reopens the exact two-track native project, checks every decoded
RGBA pixel in both registered PNGs and compares independently reconstructed
RGB to the original stored composite. The source fixture and prior project
remain unchanged, as do the registered output and saved-project inventory
during capacity, nonuniform base and concealed-pixel refusals. The rendered
browser UI, Photoshop host, real user media and general MCP scope are
explicitly not verified. No actual invocation is implied by the pure
candidate tests.

    PYTHONPATH=.:qa python -B -m unittest qa.test_guarded_psd_vector_pair_http

A separate operator can explicitly invoke the isolated candidate with:

    CUT_STUDIO_QA_GUARDED_PSD_VECTOR_PAIR_HTTP=1 PYTHONPATH=.:qa python -B -m qa.guarded_psd_vector_pair_http

A guard denial or failed proof is not retried automatically. Only bounded
stage/result codes appear in the parent report; do not publish raw logs,
local source PSD or private fixture media.

### Actual native HTTP pair acceptance (0.165.0)

The guarded native Mac HTTP test passed using the two generated stills
from the exact PSD fixture. The read-only preview, explicit digest approval,
real media registration, two-layer save/reopen and independent rectangle
geometry were accepted. Both registered PNG planes were exact (1,843,200
pixels) and the reconstructed stored merged RGB was exact (921,600 pixels).
Changed input and three invalid scopes were refused without changes to the
source, prior project or inventory. Kernel loopback and owned process/temp
cleanup were verified. This is only the bounded solid raster plus visible
editable rectangle pair; browser/render, Photoshop host and broader MCP
PSD import were not verified.

### Native exact tight raster bounds

The ordinary native vector rectangle route additionally accepts an RGB8
uncompressed top raster record with its bounds **exactly equal** to the
whole-pixel document-relative vector path, rather than requiring a
document-size record. This is enabled in native one-layer and two-layer
solid-background input only. The strict existing exact MCP reader remains
full-canvas single-layer only; even a tight file within its byte limit is
refused. No generic PSD, compressed raster, subpixel/curved vector or
additional layer-structure acceptance is added.

The top record's channel lengths must match the exact tight rectangle
area, and all four channels retain the required uncompressed encoding.
Each plane is expanded into the existing full-canvas image representation
with zero samples outside the original bounds. The existing opaque
interior alpha, zero exterior RGB/alpha, vector path constraints and
whole merged RGB exact equality remain mandatory, including reconstruction
over the optional uniform opaque base. A shifted raster or vector,
incorrect channel data, partial interior alpha or a disagreeing merged
preview is refused. Approval SHA and all-or-nothing asset staging remain
unchanged.

Pure focused regression checks independently authored tight PSD records
with alternating rows and channel-varying pixels (one and two layers),
full-canvas expanded source byte equality, unchanged mask geometry and
base, whole merged verification and rejection, strict existing MCP
scope, preview read-only behavior, valid changed input after approval,
and staged PNG byte equality through the native handler with a
metadata-only local fake store. No actual HTTP server, browser,
external file, media/render process or Photoshop host was run.

    PYTHONPATH=. python3 -B -m unittest qa.test_psd_vector_tight_bounds qa.test_psd_vector_pair qa.test_psd_vector_rectangle

### Tight bounds guarded native HTTP candidate

    cd /private/tmp/cut-psd-tight-167
    CUT_STUDIO_QA_GUARDED_PSD_VECTOR_TIGHT_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_psd_vector_tight_http

Separate QA-only opt-in using the same strict kernel loopback profile,
fixed executable, interactive idle cutoff, owned process group, bounded
recursive private-stage inventory and original resource limits as the
native full-canvas vector pair acceptance. There is no browser, media
render, SDK, Photoshop, external file or live app access. Private cleanup
and exact typed result evidence must pass before reporting success.

The independent fixture is a 1280×720 document with uniform opaque base
and a non-full-canvas top rectangle extending from (165,45) to (965,495).
The tight source uses alternating rows with varying RGB values and
complete opacity. The native HTTP preview must be read-only and return
the exact PSD SHA256; a different valid fixture cannot reuse approval.
Confirmed import registers two PNGs and exact independent source/mask
metadata. Compare both complete registered PNGs, every original tight
source sample (360,000 pixels), zero outside, and all 921,600 merged
RGB pixels independently against the original PSD, not using a render.
Save and reopen via native HTTP checks exact asset ordering, track and
clip geometry. Capacity, shifted raster bounds, mismatched alpha,
merged RGB, channel length, compression and shifted vector path are
refused without mutating the input or prior projects/registered assets.

Only pure fixture/receipt and product handler regression has run so far.
The actual isolated HTTP proof awaits an exclusive quiet window.
A successful run cannot certify SDK, external host or rendered
composite parity.

### Actual guarded native tight rectangle acceptance

The isolated Apple Silicon HTTP acceptance passed for a synthetic PSD with
exact tight raster bounds on the visible whole-pixel rectangle over the
supported opaque base. Native digest-confirmed read-only preview, two media
registrations, save and reopen retained exact independent rectangle geometry.
All 360,000 tight source pixels, 1,843,200 expanded registered PNG pixels, and
921,600 reconstructed merged RGB pixels matched the independent witnesses.
A changed valid input and seven invalid scopes were refused, retaining the
source, prior project and inventory unchanged. Kernel loopback and owned
server/temp cleanup were verified. This is a synthetic still native HTTP
proof only; Photoshop, browser rendering, general layer support and MCP
expansion have not been verified.

### Native opaque raster background with a visible-adjacent flat patch

The ordinary native vector rectangle action additionally accepts a
nonuniform opaque Normal RGB8 base when **every pixel covered by the
upper rectangle and all available directly adjoining one-pixel perimeter
samples (including corners) have exactly the same RGB value**. The
visible exterior outside that patch may vary freely. The native source
raster is preserved byte-for-byte as RGBA, including the perimeter,
and the existing full merged RGB reconstruction must match every
stored pixel. This supports a bounded patterned or illustrated
background while retaining the prior no-concealed-detail contract:
a covered uniform color must also be evidenced by the visible adjacent
region, and varying concealed pixels or an unrelated hidden patch
are refused even if the stored merged image matches.

Either the original full-canvas or exact native tight raster geometry
is supported for the upper rectangle. The former globally uniform
base case remains unchanged (including its existing layer name and
read-only notice). The patterned visible-exterior case receives a
distinct localized consent notice and ordinary raster background name.
The upper native mask geometry, explicit exact approval digest,
all-or-nothing stage and publication, original opaque base requirements,
and strict zero exterior alpha/RGB rules remain unchanged. No arbitrary
hidden-content recovery, image approximation, PSD effects, extra
channels, generic raster base import, or new MCP support is added.

Pure regression independently authors full/tight top raster bytes and a
patterned base with a uniform covered patch and same-color visible
perimeter. Tests compare each registered source plane, distinct
exterior variation, the visible perimeter evidence, merged RGB from the
staged PNGs, exact mask geometry, and stale consent. A changed hidden
pixel and unrelated flat hidden patch are refused despite an unchanged
merged RGB preview. Disagreeing visible boundary, partial alpha and
merged quality are also refused. Existing native solid-pair/one-layer
and exact MCP parser boundaries are tested separately. This is parser
and native handler acceptance with a fixture store only; no actual
HTTP, browser, media/render process, SDK or external host was run.

    PYTHONPATH=. python3 -B -m unittest qa.test_psd_vector_raster_base qa.test_psd_vector_tight_bounds qa.test_psd_vector_pair qa.test_psd_vector_rectangle

### Patterned visible-exterior base guarded native HTTP candidate

    cd /private/tmp/cut-psd-base-168
    CUT_STUDIO_QA_GUARDED_PSD_VECTOR_RASTER_BASE_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_psd_vector_raster_base_http

This opt-in uses the same fixed strict native HTTP acceptance policy,
unchanged resource/interactive idle limits, kernel loopback proof,
bounded recursive private stage ownership/inventory and verified
process/group/temp cleanup as the exact tight native raster acceptance.
No external file, browser, media render, SDK, Adobe host or live app.

The independently authored patterned background supplies distinct
visible exterior pixels and the same flat RGB value across the
360,000-pixel covered rectangle and its 2,504-pixel available visible
adjacent perimeter. The native HTTP preview must return its exact
SHA256 and distinct consent notice without writing any data. A different
valid source cannot reuse approval. Confirmed import verifies both
registered full PNGs (1,843,200 pixels), every original tight upper
raster sample, exact native mask, whole base bytes including 561,600
visible exterior pixels, covered patch and adjacent perimeter, and
every one of the 921,600 stored merged RGB pixels independently from
registered source values. Native save/reopen verifies exact layer track
and clip geometry and original asset identities.

A too-small native capacity and five malformed backgrounds (varying
covered detail, unrelated uniform covered patch, disagreeing perimeter,
partial alpha, disagreeing merged RGB) are refused. The two concealed
content variants have byte-identical merged RGB to the accepted input;
direct confirmation with their own exact hashes must also refuse.
No hidden detail is output in any response or result evidence.
Prior project, registered assets, original PSD and bounded inventory
must remain unchanged by refusals. Actual isolated execution has not
been performed in this candidate; pure witness, guard and product
fixture checks passed, without launching HTTP or another media process.
