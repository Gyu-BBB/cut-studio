# Native nested PSD folders: exact bounded raster path

Use **Import nested PSD folders** with an otherwise empty matching canvas, then the
Layers panel to view the outer/inner folder path and rename a folder (all members
change together). **Nested folder PSD** exports the eligible selected frame.
The project save retains each raster's exact printable leaf label, original bounds and ordered folderPath
with stable local IDs, name and open/closed state. A folder ID cannot reopen in a
later disjoint track range or alias another parent. The Track Settings
controls block reorders that would split a folder before changing the timeline. The legacy one-level folder
export explicitly refuses nested metadata. Duplicating nested tracks is disabled
until group duplication semantics are implemented.

Scope: PSD v1 trusted local sRGB, raw RGB8+A records; 3–5 visible ordinary normal
raster layers, loose full-canvas opaque base, at least one two-level Pass Through
group and at most four folder nodes. Up to 1,000,000 canvas pixels and 24 MiB
input. Folder blend/opacity, hidden/clipped layers, masks, effects, custom ranges,
unknown metadata, malformed section markers, alpha-zero hidden RGB and entirely
obscured lower pixels are refused. Upper layers must each contribute and may not
fully obscure lower source pixels. The original embedded merged RGB must match
every pixel under the bounded per-layer integer composition rule. Import preview
is read-only; exact source SHA is required for apply, and all PNG assets are
staged and published together. Export uses unmodified registered tagged raster
bytes and refuses nonzero pixels outside original crop geometry, incompatible
effects/adjustments/transform/visibility, aliased or missing sources, and
unsupported layer count or hierarchy. Explicit flattened exports are separate.

This is a native data-only subset. It is not a claim of general Photoshop,
PSB, externally authored documents, actual Photoshop host interchange, browser
render parity, or expanded MCP support.

For a later approved quiet, isolated actual native HTTP proof (never the live
app), from the exact disposable worktree:

    CUT_STUDIO_QA_GUARDED_PSD_NESTED_FOLDERS_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_nested_folders_http

The witness independently authors a 720p nested hierarchy, compares every
registered PNG pixel, source crop/alpha/geometry and full merged RGB, saves and
reopens two project-data versions (original and renamed outer folder),
retains punctuation in all leaf and folder labels, checks
actual native PSD output with a separate parser, reimports the renamed PSD, and
checks refused inputs/exports against the unchanged private inventory. Rename and a refused disjoint folder reorder
in this proof are via project data, not an exercised browser control.


### Whole-folder sibling move (native editor)

For the exact 3–5-layer nested raster profile, the Layers dialog offers Up/Down on a folder. A move swaps the entire contiguous folder subtree with its adjacent sibling block under the same parent, preserving the internal paint order, current folder IDs/names/open state, clip and asset identities, and raster geometry. It cannot move the bottom loose PSD base, cross a parent boundary, mix active nonvisual/incompatible tracks, or move locked members. Empty non-PSD tracks outside the contiguous raster block stay untouched (including the pre-existing tracks that the importer leaves in place). Affected clips must have opacity strictly between zero and one: without reading source pixels this conservatively avoids introducing completely concealed source detail behind an opaque raster. The existing individual track controls retain their separate behavior. One move is one undoable editor mutation.

Pure DOM callback tests exercise actual editor handlers and stale/locked/invalid/base/opaque refusals. A separately authored six-by-four PSD fixture confirms exact native export-plan order, unchanged source planes/opacity/bounds and folder labels/hierarchy, and an independently computed, changed composite after both outer and inner moves. These tests are not actual browser, Photoshop, or other host acceptance; guarded end-to-end editor/saved-project/reopen/export validation of the new move remains necessary. No new descriptor, media access, or interoperability claim is introduced.

### Standard top-down PSD v1 folder record order

The existing nested PSD v1 pathway deliberately keeps its original
bottom-to-top record/section-divider dialect for backward compatibility.
**Import standard-order nested PSD** instead explicitly selects a document
whose wire records are top-to-bottom: each open/closed Pass Through folder
record precedes its children and its end-divider follows them; the loose
opaque base is last. The reader reverses record references for native
bottom-up paint traversal, but consumes channel data strictly in the original
wire order. This prevents pixels or folder membership being misassigned.
Both preview and digest-bound confirmed import use the explicit
`X-PSD-Standard-Layer-Order: 1` selection; the old route cannot silently
reinterpret the other order.

**Standard-order nested PSD** exports the same native editable folder graph
with top-down record and channel order, PSD v1 32-bit section lengths, and
Pass Through folder blend records and section dividers. The JSON request
explicitly selects `standardLayerOrder: true`; existing PSD and PSB export
payloads unchanged. The separate filename identifies the standard order.
Layer/folder names, group membership and open/closed state, raster bounds,
byte opacity, immutable registered source pixels and independently verified
merged RGB are still preserved. The explicitly selected standard v1 input
accepts RAW, PackBits RLE, bounded ZIP, or ZIP prediction independently per
cropped leaf channel and for the three-plane merged stream. Folder marker
planes remain empty RAW. Canonical standard output remains RAW; source
compression bytes are not preserved. The legacy reverse-order v1 and PSB v2
profiles remain RAW-only. All other existing constraints remain: sRGB
RGB8+A, visible 3–5 leaves, loose opaque base, up to two Pass Through levels,
no unsupported opacity/blend/mask/effects/clipped/hidden metadata or
concealed source pixels. This does not enable arbitrary Photoshop PSD files.

Independent compact synthetic standard-order wire fixtures include sibling
and nested folders, punctuation and Unicode labels, group marker order,
source channel and merged byte checks, malformed/order refusal, and actual
tiny registration through the data-only native function with owned local
fixtures. Pure native validator and mocked real UI callbacks check save/reopen
metadata preservation, explicit preview/apply flags, cancellation, and export
route separation. A future actual native HTTP proof must use a separately
reviewed fixed synthetic standard-order source, independent top-down parser
and exact source/merged PNG checks in the existing resource and process
restrictions; actual host/renderer/browser/MCP acceptance remains unverified.

A separate fixed synthetic standard-order guarded proof selection is prepared:

    CUT_STUDIO_QA_GUARDED_PSD_NESTED_FOLDERS_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_nested_folders_http --standard

Only use in a separately approved quiet window from the exact disposable
worktree. The prior default proof is unchanged and must be run separately.
This selection creates only a fresh owned synthetic 720p nested PSD. An
independent binary parser checks its actual standard top-down folder and
raster record order, explicit Pass Through group blend, channel order,
source planes and merged RGB before import. Default preview and valid-digest
confirmed import refuse the standard record order; explicit standard preview
and changed-input refusal are read-only. Correct-digest import must preserve
all 3,686,400 expanded PNG pixels, 1,068,800 original crop pixels and 921,600
merged RGB pixels and the native two-level folder graph. It saves/reopens
original and consistently renamed folder versions, verifies the actual
standard-order exports with an independent binary parser, then explicitly
reimports the renamed output. Default legacy export must still match the
old independent wire oracle and default preview, and the explicit standard
mode must refuse that legacy order. Eight malformed inputs each refuse
preview and correct-digest confirmation; three invalid export opt-in values
refuse. Source, prior project, and all earlier registrations stay unchanged.
Existing idle/resource/time/owned-process, loopback policy, file and inventory
caps are identical. Proof schemas are distinct; no actual host, browser,
renderer or MCP claims. Source-only pure tests have passed; this new actual
guarded proof has not yet run.


A separate fixed standard-compressed proof selection is prepared (actual
execution not yet performed):

    CUT_STUDIO_QA_GUARDED_PSD_NESTED_FOLDERS_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_nested_folders_http --standard-compressed

The 720p candidate independently authors standard top-down hierarchy inputs
with PackBits, ZIP and mixed RAW/RLE/ZIP/prediction leaf streams and with all
three compressed merged forms. A separate wire parser compares the actual
record framing, ordered channel bytes and empty RAW group marker channels.
Preview validates all three profiles without registration; only the mixed
file is digest-confirmed and registered, keeping the previous PNG/inventory
and resource bounds. The earlier exact original/renamed folder save/reopen,
pixel/crop/opacity/name/group checks, canonical RAW standard export and
reimport, and exact default legacy RAW export remain. Compressed reverse
order is refused by both import modes; thirteen new compressed malformations
plus the eight prior malformed structural conditions refuse both preview and
valid-digest confirmation. The original RAW standard and legacy proof
schemas remain separate. No Photoshop host, browser, rendered pixel or MCP
acceptance is asserted.
