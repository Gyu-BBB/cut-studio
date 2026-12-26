# Exact bottom-first raster stack source import

This is the inverse of the existing explicitly selected two-to-eight layer
bottom-first full-opacity and opacity-byte PSD export profiles. The prior
two-image pair, ordinary legacy PSD import/export, PSB and all other paths
are unchanged. No automatic order detection. Only exact canonical PSD v1
RGB8 normal full-canvas layers with the trusted local sRGB resource, opaque
base at 255, visible upper layers with binary or opaque per-pixel alpha,
all transparent RGB zero, supported unique exact labels, and 0–255 layer
opacity bytes are admitted. Bounds: each dimension <=512, total layer
pixels <=1,048,576, PSD/encoded source bytes <=8MiB. Smart/hidden/group,
mask, clipped, non-normal, fractional pixel-alpha and unknown fields
refuse rather than approximate. A different or stale merged preview
refuses. Native project canvases are not changed.

Format evidence comes from the public [Adobe Photoshop File Formats
Specification, November 2019](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/),
Layer and Mask Information / Layer Records / Unicode Layer Name: PSD
layer channel records, the per-layer 8-bit opacity field, clipping/flags,
and Unicode label structure are explicitly specified. As Adobe's document
describes byte format rather than rendering semantics, the existing
independent psd-tools 1.29.0 receipts
[full-opacity](PSD-bottom-first-raster-stack-sdk-proof.md) and
[opacity bytes](PSD-bottom-first-raster-stack-opacity-sdk-proof.md)
remain the authority for the limited tested external readback, not a
general PSD interpretation. The latter recorded 393/945 RGB samples
differing by at most one byte in forced recomposition, despite exact cached
preview/planes/opacity; the importer retains exact existing bytes and
does not change the rounding contract to imitate that compositor.

POST /api/psd/import-bottom-first-raster-stack:
- Require X-PSD-Stack-Import-Profile: bottom-first-raster-stack-import-v1,
  exact capacity 2..8, no Range. Raw selected PSD body only.
- Preview without consent parses the exact narrow writer shape, reads
  source RGBA, names and opacity and requires byte-identical canonical
  reconstruction. HTTP409 returns input SHA and exact ordered report;
  no registry writes.
- Confirmation requires X-PSD-Confirm-Loss: 1 and exact
  X-PSD-Stack-Import-Digest of reviewed bytes. Repeat all checks.
- Generate exact full-canvas PNGs with the existing vetted source codec.
  Register them privately with safe independent display labels; preserve
  original Unicode layer labels + exact opacity bytes in ordered rows
  separate from file names. All files are staged and source PNG hashes
  verified before live publication.
- Exclusive hard links into a held owner-controlled media directory,
  all PNGs before registration JSON. Verify exact stat identity and SHA
  of staged and linked files including metadata, and verify final single
  links after private stage cleanup. No overwrite, live unlink or
  destructive rollback. Prepublication failure leaves live media
  unchanged. A post-link failure returns explicit publication uncertainty:
  some new files may remain and the UI must not apply/retry blindly.
  This is not a multi-file atomic transaction on macOS.
- HTTP201 returns digest, ordered names/opacity/source PNG receipt and
  registered assets. The existing stack panel is repopulated only after
  strict response and project-media snapshot validation; add assets once,
  no timeline clips or project canvas changes. Cancel/stale/refusal does
  not add project assets. If the server may already have registered
  assets, the UI discloses this and tells the user to inspect before retry.
  Both Korean and English expose the scope and explicit consent.

The selection is editable and immediately reusable in the existing exact
stack export panel: unchanged source planes, order, names and opacity
reconstruct the original PSD bytes; user may edit individual source/stack
selection before re-export. The stack controls are session UI state, not
a claim of persistent native layered timeline serialization.

## Source-only evidence

Four new pure tests (five fixed input profiles up to eight layers):
independently constructed PSD wire and Fraction visibility-weight oracle,
PNG CRC/filter0 source decode and exact re-export bytes; stale digest,
capacity, unknown wire/tag/merged/consent refusal before registration;
preexisting collision and simulated partial publication preserve unrelated
sentinel and report uncertainty. Existing full-opacity/opacity tests
retained. New two mocked mounted UI tests cover Korean/English choice,
explicit preview/digest, exact selection and opacity restoration, cancellation,
stale context, malformed reply and publication uncertainty; old export tests
retained. No live native registration, HTTP/browser, new external SDK,
Photoshop host, rendering parity, MCP or complete XCH/QA verified.
