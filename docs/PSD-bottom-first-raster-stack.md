# Explicit compatible bottom-first flat raster stack export

Separate from existing pair/smart and legacy PSD profiles. Select 2–8
registered, exact owner-local PNG assets in explicit **bottom to top** order
and enter distinct layer names in the Korean-default/English media panel.
This exports only selected source assets, not a timeline or current canvas.
No project mutation, source rewrite, host/plugin action, or legacy order
reinterpretation. There is no new stack import path or implicit PSD detection.

Each full-canvas source must have the same dimensions, 1–512 pixels per axis,
with at most 1,048,576 total layer pixels and 8 MiB combined encoded PNG data.
The base must be opaque; upper layers must be opaque or binary alpha 0/255
with zero RGB under transparency and at least one opaque pixel. All layers
are visible, normal blend, opacity 255. Fractional opacity/alpha, fully
transparent layers, hidden RGB, geometry, groups, smart objects, effects and
other layer modes are outside this explicit profile; unknown request fields
are refused rather than silently dropped. No claim about rounding for
fractional compositing. The independent cached merged image is exact opaque
RGB, and the RAW layer channel order preserves all source planes. A separate
internal strict readback verifies exact layer order, labels and data before
returning the result; it is not an import route.

`POST /api/psd/export-bottom-first-raster-stack` accepts only JSON
`{profile: "bottom-first-raster-stack-v1", layers:[{assetId,name}, ...]}`.
Only existing registered exact lowercase hex IDs; the server verifies the
real bounded owner-local metadata and PNG byte identities, no paths from
clients. Metadata/PNG initial/full stamps and complete source-set rechecks,
shared nonblocking exact smart/PSD gate, dimension/byte/pixel budget before
decode, and immutable captured byte SHA values. The 409 response is read-only
and contains a digest of exact ordered source IDs, labels, dimensions and
PNG hashes and full exact captured registration-byte hashes plus bounded
report (individual metadata hashes are never exposed); confirmation must resubmit exact selection
with `confirmationDigest`. Changed source, metadata, selection or order is
refused. Confirmed output is sent as a bounded PSD response with fixed
filename; no server output publication or project modification. The interface
requires preview and explicit confirmation and rechecks selected current
project assets before the local bounded PSD download.

Pure verification: independent struct offsets and Unicode layer names,
channel planes and topmost-source RGB oracle for 2–8 layers, including opaque
upper layer preserving hidden-underneath source planes; unsupported alpha,
geometry, names, limits and mutated wire/refused metadata; exact source
hash/ordered digest, owner-local registered metadata, stale source/metadata
including valid registration renaming or byte-only formatting changes between
preview and confirmation,
source symlink and unsupported request refusals. Node mock confirms Korean/
English labels, row budget, distinct ordered selection, digest confirmation,
cancel and stale project. Existing 6 pure pair tests pass unchanged.

`qa/psd_bottom_first_stack_sdk_oracle.py` is a prospective independent
psd-tools oracle without an executable entrypoint, imports or acquisition.
After separately reviewed exact public SDK 1.29.0 wheel/OCI/guard and source
pins, a disposable witness may call it with an independently generated
synthetic ICC profile and fixed 2/3/5/8/8-layer cases. It requires exact
external layer iterator order, Unicode name, RGBA planes, normal opaque
layer state, stored RGB preview and forced `composite(ignore_preview=True,
apply_icc=False)` pixel equality to topmost-source oracle (never merely the
cached preview). No actual SDK execution or external compositing acceptance
on this new profile yet. No Photoshop host, browser, actual HTTP, timeline,
MCP or full XCH09 completion claims.
