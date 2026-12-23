# MSK-05 native timeline v2 contract -- pure prototype only

The frozen ten-fixture geometry audit in `REAL-CAMERA-MASK-TRACKING.md`
shows that fixed center translation or uniform scaling cannot represent
three of ten measured shape-change cases. It also documents 23 native
Python modules plus browser edit gates touched by ordinary mask metadata.
Adding a version-1 field would silently lose data in older normalizers,
so this proposal instead uses a strict **version 2** timeline with a
distinct schema, one new creative alpha clip, and exact source binding.
Existing ordinary server/MCP validators reject it even if extent keys
are removed; no existing project is converted.

`mask_extent_timeline_v2.py` is not connected to server routes or the
ordinary UI/rendering paths. The future route must independently authorize
a newly registered protected source, verify the protected metadata token
and source hash/identity, and pass the trusted metadata/token separately.
No arbitrary paths or ordinary existing sources are accepted by this
pure contract. Shape/extent keys use the existing protected core;
integer local frames map to source ordinal independently of clip start.
Initial constraints: 1280x720, 30fps, exactly one visible unlocked visual
track and one fresh image/silent native video clip, up to 60 selected
source frames and 120 total program frames. Source dimensions and keys
retain protected-core limits. No crop/effects/privacyMosaic/other masks,
feather/inversion/retiming/transitions, duplicate or existing alpha
redaction modification.

Central exact-revision explicit approval command gate allows only:
- `extent`: change the new rectangle or ellipse geometry/key list.
- `move`: whole clip start frame only, retaining source and local keys.
- `rename`: project label only.
No arbitrary patches, trim, split, deletion, duplicate, source swaps,
mask removal, external interchange, or ordinary project save. Future
output plan allowlist is native preview and native RGBA PNG sequence only;
returns no media and no file attestation. Before enabling production:
integrate v2 project load/save/recovery and native ordinary editor gate
transactionally, refuse unsupported commands at every entry point,
source-bound preview and renderer with full decoded pixel parity, explicit
external export rejection and legacy ordinary regression. Physical
camera tracking/detection is a separate acceptance gate.

Four targeted pure tests passed: fresh tiny synthetic source with
nonzero timeline start/source offset, independent width/height,
exact revision and immutable source binding, movement without retiming,
negative old-version/legacy server and MCP rejection, unsupported
operations and external-output rejection. No browser/server/render
production behavior changed and no generic editor support claimed.
