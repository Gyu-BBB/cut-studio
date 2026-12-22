# XCH-10 / XCH-16: import raster layers from grouped PSD

The explicit **Import layers from grouped PSD** action asks for consent before creating tracks. It keeps each raster layer inside or outside a folder independently editable, in its original order, with source alpha and per-child opacity separate. Folder names, open/closed state and one-level raster membership are stored on the associated project tracks. There is no automatic flatten-to-image fallback. The ordinary PSD and PSB readers are unchanged.

Supported: one or more non-nested visible ordinary full-opacity Pass Through folders plus optional loose raster layers, up to sixteen plain RGB8 layers before accounting for existing project track capacity on an empty project of the same dimensions, PSD v1 <=4M pixels, no clipping, effects, masks, hidden/nested groups, alternate layer sections, custom blend ranges, or foreign color. Untagged or exactly the local sRGB resource only. In Photoshop's layer data, this subset has Adobe `lsct` boundary kind 3 followed by child records and the pass-through kind 1 or 2 folder. See the [Adobe file format reference](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/), section divider and layer records. The marker sequence was independently checked in [pinned psd-tools group.psd](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/group.psd) (SHA-256 `1aaf572b69f0b0fa7c04b7b3a14c97e310a0c7bbdc06e733c9dd0d0cdcf7df1c`), which also contains vector/global structures and does not match the import subset. That file is not shipped.

Mac test: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSD_REAL_GROUP=/tmp/psd-folder-fixtures/group.psd node qa/test_psd_group_import_browser.cjs`. Valid synthetic folder: no media written on cancel; three child layers separate; exact child order and editable opacity; independently decoded PNG pixels match the expected source-over result to one code value before and after editing, saving and reopening. Refused synthetic half-opacity folder and the pinned external document both leave media unchanged. No Photoshop host validation or PSB layer support.

Extended test: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_GROUP_SIBLINGS=1 node qa/test_psd_group_import_browser.cjs` uses an owned 1280×720 fixture with two distinct folders (open and closed) and two loose siblings. The actual downloaded PNG matches the authored PSD composite independently decoded with macOS `sips` across the whole frame within one code value. The untouched transparent cyan layer retains RGB beneath zero alpha. Editing only the blue clip opacity survives save/reopen and changes the expected pixels. Folder membership is preserved on save/reopen, and the separate grouped export below writes this exactly.

## Native grouped export and folder edit

**PSD with folders** writes actual Adobe `lsct` Pass Through folder records
(type 3 boundary and type 1/2 open/closed mark). It preserves contiguous
folder membership, the exact original layer rectangle and straight RGBA at
that rectangle (including hidden RGB), order, simple folder names, and exact
byte layer opacity. A folder can be renamed once in the ordinary Layers
dialog, and the Unicode rename updates all its child tracks.

Supported export subset: one ordinary opaque unchanged full-canvas base,
at least one imported one-level Pass Through folder, up to eight original
raster tracks at the same ≤1,000,000-pixel canvas and a 24 MiB modeled layer +
composite cap. The exporter refuses every non-neutral raster transform,
mask, blend, adjustment, nested Photoshop construct beyond this
approved subset, missing grouped members, mixing unsupported layers,
non-contiguous group placement, unexpected data outside a stored crop, or
non-byte-exact opacity. The native track objects remain independently
editable; folder metadata does not provide a Photoshop group mixer or
general PSD hierarchy editor. No Photoshop host verification.

The six-asset Mac test with `CUT_STUDIO_GROUP_SIBLINGS=1` creates a known
two-folder PSD with open/closed states and loose layers above and below.
After a real Layers-dialog Unicode rename, the exported PSD's embedded frame
decoded independently through macOS sips is byte-identical to the original.
Reimport in a distinct project preserves every decoded RGBA source, original
crop, folder name and state, opacity and track order. After reopening, a
single raster opacity changes without flattening its neighbors. Unsupported
geometric edits are refused; the original three-child fixture and pinned
external unsupported vector/hierarchy negatives remain covered.
