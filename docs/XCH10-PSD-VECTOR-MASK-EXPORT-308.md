# XCH-10 explicit one-layer vector mask PSD export (source candidate)

The existing native PSD rectangle importer handles a very narrow version-1
RGB8 RAW rectangle vector mask. Generic layered PSD export previously wrote
raster layers, not an editable vmsk record. This separate monitor button and
preview/confirm route preserve the vector rectangle as a real version-3
`vmsk` path record. The generic exporters/importers are untouched.

Scope: a saved ordinary 1280×720 project, supported integer frame rate,
exactly one image clip and one registered matching original RGBA PNG; empty
ordinary tracks permitted. Half-open current frame must be inside the clip.
Neutral full-canvas transform, opacity, crop and effect state; exact ordinary
rectangle mask, no inversion/feather/extra keyframe or unknown structures.
All edges must be exact fixed-point coordinates and coincide with whole
document pixels. The registered PNG must already have opaque binary-alpha
interior and all channels zero outside the rectangle, including hidden RGB
under zero alpha; nothing is inferred or unmasked. This profile uses the
untagged, unfiltered, bounded RGBA8 PNG envelope produced by the existing
vector-mask importer. Other color profiles, filtered PNGs, subpixel bounds,
arbitrary raster/effect/PSD project scopes and concealing source samples
refuse without producing a file. No changes to existing import semantics.

The preview receives only an explicit current snapshot, fixed geometry and
opaque exact digest binding snapshot bytes, source digest and output digest.
A second consent and exact recomputation are required. The UI checks project,
generation, revision, frame and serialized graph before and after requests
and refuses dirty/active editing states. No project or media is written,
no names, identifiers or paths are serialized into PSD. One fixed generic
PSD download, not a complete project or timing transfer. Existing source
and current graph remain unchanged. Enlarging the mask cannot recover
information that does not exist in the raster. Photoshop compatibility,
general PSD masks, arbitrary layer schemes and MCP are not established.

The writer creates a deterministic PSD v1 with one full-canvas RAW RGB/alpha
layer and a vmsk version 3 path (flags zero, even/odd fill, initially empty,
closed four-knot rectangle). Embedded merged RGB matches the already-visible
source pixels. Existing exact rectangle import reader verifies output planes
and rectangle geometry before response.

Prepared tests: independent binary-record decoder (not the product reader),
all channel/merged bytes, deterministic writing and reimport, exact
geometry/hidden sample refusals, strict PNG envelope refusals, digest-bound
preview/confirm and no mutation/refusal before registry. These are planned
pure assertions; no browser/server/native invocation performed here.

Next distinct guarded native proof: use existing owned native HTTP test
bootstrap and one fixed synthetic untagged 720p RGBA8 vector import source
(quarter bounds with spatially varying visible colors). Independently decode
actual registered PNG; create/save/reopen a v1 one-layer native project;
request actual preview and confirm, validate independent PSD vmsk records
and all source/channel/merged bytes; actual legacy vector-mask import
preview/confirm and native save/reopen with restored editable geometry.
Compare bounded one-frame source and reimport RGBA outputs using an
independent oracle and confirm private graph/source/inventory unchanged
except explicitly created new import/project and expected export file.
Check invalid geometry, hidden-RGB/alpha mismatch, stale digest, wrong
profile/project scope, and missing consent before publication. Maintain
existing fixed owner guards, loopback/cleanup, no general media reads.
Actual native browser/app/Photoshop/MCP or full QA remains unverified
until separately proven; XCH-10 remains partial.
