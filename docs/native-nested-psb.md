# Exact nested PSB raster folders (native)

Dedicated **Import nested PSB folders** and **Nested folder PSB** commands use
an ordinary RGB8, trusted local sRGB, exact PSB v2 profile (RAW, PackBits/RLE,
ZIP and ZIP Prediction). The three to five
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
source planes and merged RGB must agree exactly. Each declared leaf plane is
independently bounded to its authored crop dimensions; RLE uses PSB uint32
scanline tables (not PSD uint16), ZIP a single complete exact-size stream,
and RGB8 prediction resets per row and plane. Empty folder markers remain RAW.
Reexport is canonical RAW PSB; the original compressed byte sequence is not
claimed to round-trip. Source PNG publication is
staged atomically after a read-only preview and an explicit exact SHA-256
consent using the dedicated X-PSB-Nested-Folder-Digest header.

Same matching-canvas geometry, at most one million pixels, per-axis maximum
8192, existing PSB 22,000,000 modeled raster bytes and 24 MiB file limit.
This is editable hierarchy support, **not** arbitrary large PSB support.
Unknown masks/effects, alternate layer blocks, malformed/unknown compression,
hidden layers, non-neutral groups, wrong framing, unrepresentable labels,
inconsistent folder membership, invalid composition and unsafe export
geometry fail closed. Existing dedicated nested PSB preview plus exact digest
consent is unchanged; compression does not change represented native semantics.
Existing v1 PSD and ordinary PSB routes keep their prior support scope. A neutral qualifying folder project may be exported
explicitly as PSD or PSB.

Compact tests author the v2 record and sample data independently and check
both wire sizes and exact source/composite, consent, registration, export
plan and legacy refusal. No browser, Photoshop host, SDK/MCP, rendering,
external materials or cross-host typography claim.

## Strict guarded actual native proof candidate (not yet run)

```sh
CUT_STUDIO_QA_GUARDED_PSB_NESTED_FOLDERS_HTTP=1 PYTHONPATH=. \
  /opt/homebrew/bin/python3 -B -m qa.guarded_psb_nested_folders_http
```

Run only in an exclusive quiet owned disposable worktree. This is the same
existing kernel-loopback, private stage, process-group, file, CPU, idle,
RSS and cleanup guard as the nested PSD acceptance. The variant independently
authors a top-down v2 1280×720 PSB with four visible leaves (including
cropped partial alpha), a loose base and two Pass Through levels; 64-bit
section and channel lengths, full source and merged pixel witness.
Preview/consent, 3,686,400 registered PNG pixels per import, 1,068,800
authored source pixels, 921,600 merged RGB, exact names and closed folder
state, source/prior immutability, original and renamed graph save/reopen,
binary reexport and reimport are verified. Rename is a project-data edit,
not a browser/UI proof. Ten malformed imports, two legacy import-route
denials and six invalid exports refuse without publication, alongside stale
digest and disjoint folder save refusal. No actual native launch, media
rendering, browser, SDK/MCP or Photoshop host was performed in pure tests.
