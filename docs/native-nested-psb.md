# Exact nested PSB raster folders (native)

Dedicated **Import nested PSB folders** and **Nested folder PSB** commands use
an ordinary RGB8, trusted local sRGB, RAW PSB v2 profile. The three to five
visible raster leaves retain authored pixel bounds, separate byte opacity,
and up to two neutral Pass Through folder levels (at most four folders);
a full-canvas opaque loose base is required. Folder metadata remains
editable through the same native folder project structure used by nested
PSD. The original flattened image is never silently substituted.

The v2 route uses explicit top-down records and reverse paint-order assembly,
64-bit outer/layer-info/channel sizes, and zero four-byte layer-info padding.
Inner layer extra/Unicode/section-divider sizes retain their known 32-bit
framing. Exactly supported neutral divider records and matching Unicode
and legacy label representations only; no opaque descriptors are executed,
hidden source detail reconstructed, or external links resolved. Full stored
source planes and merged RGB must agree exactly. Source PNG publication is
staged atomically after a read-only preview and an explicit exact SHA-256
consent using the dedicated X-PSB-Nested-Folder-Digest header.

Same matching-canvas geometry, at most one million pixels, per-axis maximum
8192, existing PSB 22,000,000 modeled raster bytes and 24 MiB file limit.
This is editable hierarchy support, **not** arbitrary large PSB support.
Unknown masks/effects, alternate layer blocks, unsupported compression,
hidden layers, non-neutral groups, wrong framing, unrepresentable labels,
inconsistent folder membership, invalid composition and unsafe export
geometry fail closed. Existing v1 PSD and ordinary PSB routes keep their
prior support scope. A neutral qualifying folder project may be exported
explicitly as PSD or PSB.

Compact tests author the v2 record and sample data independently and check
both wire sizes and exact source/composite, consent, registration, export
plan and legacy refusal. No browser, Photoshop host, SDK/MCP, rendering,
external materials or cross-host typography claim.
