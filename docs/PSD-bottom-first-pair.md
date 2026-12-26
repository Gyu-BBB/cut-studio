# Explicit interoperable bottom-first PSD pair

This opt-in native API profile is separate from all historical PSD readers and
writers. It does not guess wire order or reinterpret existing saved documents.
The legacy default remains unchanged. This profile accepts only PSD v1 RGB8,
exact sRGB, two visible full-canvas 4-plane RAW raster records, opaque normal
base first and normal upper second, with upper opaque or zero-RGB binary alpha.
No partial alpha, hidden RGB, opacity, transformed placement, masks, effects,
external linked objects, other descriptors, or extra layers. A smart upper
may carry only the existing exact identity-placed embedded local PNG profile.
The independent merged RGB must equal source-over at every pixel. Import
returns originalLayerIndex 0 (base) and 1 (top), asset, name, and smartSource
flag. Embedded PNG bytes are registered unchanged; ordinary layers become
exact canonical private PNGs. A staged pair is registered before publishing
four exact owned links; refusal leaves no registered assets.

* `POST /api/psd/bottom-first-pair`, PSD body, required header
  `X-PSD-Wire-Order: bottom-first-pair-v1`, `X-PSD-Max-Layers: 2` (or greater).
  Read-only 409 returns exact body digest and ordered profile report.
  Explicit `X-PSD-Confirm-Loss: 1` plus `X-PSD-Bottom-First-Digest` equal to
  that digest is required for registration. Import does not create or edit a
  project. Legacy routes do not accept this profile automatically.
* `POST /api/psd/export-bottom-first-pair`, JSON object with exactly
  `profile: bottom-first-pair-v1`, `project`, `frame`, `smartTop` boolean.
  Exactly two active visual still clips in native bottom-up track order,
  neutral geometry and controls, distinct names/assets. Smart upper must be
  an existing native linked-source clip; current exact PNG is embedded, and
  original exact source is validated and retained. Ordinary upper cannot have
  a linked source. Raw and validated order/geometry/labels must agree.

An API caller must explicitly choose the profile. No browser control or
project schema migration is added; original layer indexes are returned in
the profile import response and fixed by the pair's order, not persisted as
new project metadata. No general Photoshop compatibility is claimed. The
external parser forced-recompose proof is held pending independent review.
