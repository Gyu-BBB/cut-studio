# Native nested PSD folders: exact bounded raster path

Use **Import nested PSD folders** with an otherwise empty matching canvas, then the
Layers panel to view the outer/inner folder path and rename a folder (all members
change together). **Nested folder PSD** exports the eligible selected frame.
The project save retains each raster's original bounds and ordered folderPath
with stable local IDs, name and open/closed state. A folder ID cannot reopen in a
later disjoint track range or alias another parent. The legacy one-level folder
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
