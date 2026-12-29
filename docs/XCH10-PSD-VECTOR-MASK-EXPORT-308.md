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

The preview requires a submitted graph equal to the actual saved native
project; missing, different, malformed or stale saved data refuses. Under
the existing ordinary save lock (nonblocking admission, shared 15-second
capture deadline), open and hold only the app-owned Projects and Media
directory descriptors. Read one saved project (2 MiB), one registration
JSON (64 KiB), and one selected PNG (5 MiB) with relative no-follow regular
owner-owned, non-group/world-writable named/held inode checks, exact byte counts, bounded reads and
strict duplicate-key JSON. The ordinary registry load() already rejects a
stable path symlink, but its later JSON open is not descriptor-bound and
has no size/owner/stamp/duplicate-key bound; this new route does not use
it or the ordinary read_asset path. Saved public metadata must match the
actual registry plus the fixed ID-derived PNG filename. The ordinary
validator receives only isolated verified asset metadata and must preserve
the entire saved graph (canonical browser integer-valued number equivalence).
Rehash the saved project and metadata before source capture, all three
files before returning any proof or output; check directory and file
identity/stamps. A second consent recomputes all checks and must match an
opaque digest binding exact saved/metadata/source/output bytes, frame and
identity/stamps. Even a same-byte inode/stamp replacement invalidates a
prior confirmation. Lock released before network transfer; stale client UI
also checks project, generation, revision, frame and serialized graph
before and after requests and refuses dirty/active editing states. No
project or media is written, no names, identifiers or paths are serialized
into PSD. One fixed generic PSD download, not a complete project or timing
transfer. Enlarging the mask cannot recover information that does not exist
in the raster. Photoshop compatibility, general PSD masks, arbitrary layer
schemes and MCP are not established.

The writer creates a deterministic PSD v1 with one full-canvas RAW RGB/alpha
layer and a vmsk version 3 path (flags zero, even/odd fill, initially empty,
closed four-knot rectangle). Embedded merged RGB matches the already-visible
source pixels. Existing exact rectangle import reader verifies output planes
and rectangle geometry before response.

Prepared tests: independent binary-record decoder (not the product reader),
all channel/merged bytes, deterministic writing and reimport, exact
geometry/hidden sample refusals, strict PNG envelope refusals. Owned
synthetic test fixtures exercise actual directory/file descriptor reads and
PNG capture (mock native validator), exact registry and saved graph binding,
missing/different saved file, metadata mismatch and duplicate keys,
oversized files, file and directory symlink refusal, writable-mode/hard-link refusal, lock failure, same-byte
inode replacement between preview/confirm, and replacement during capture.
Invalidations stub only writer output where pixel semantics are already
covered by the separate actual writer assertions. The future guarded test
must allow writes only to its owned scratch for fixture creation and
replacement. These tests are prepared but not executed; no browser/server/
native validator or host invocation performed here.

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
