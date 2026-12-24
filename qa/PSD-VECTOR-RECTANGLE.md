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
