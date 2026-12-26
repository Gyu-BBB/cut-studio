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
  `profile: bottom-first-pair-v1`, `base: {assetId,name}`, `top: {assetId,name}`,
  `smartTop` boolean. The two explicitly selected registered owner-local
  canonical PNG assets must have matching dimensions (each axis <=512),
  distinct lowercase 32-hex IDs and exact distinct layer names. No project or
  timeline canvas is accepted. The server's bounded nofollow metadata reader
  checks ownership, identity and stability; source PNGs are exact bounded
  owner-regular files. Preview is read-only 409 and returns a SHA-256 binding
  of selected IDs, names, dimensions, smart mode and exact source PNG hashes.
  Resubmit the same object with `confirmationDigest` equal to that binding.
  Any changed source, label, order or smart mode is refused; confirmed smart
  upper embeds that selected PNG's exact bytes. Sources are never changed.

An API caller must explicitly choose the profile. This is an asset-pair exchange API, not native project export or canvas rendering. No browser control or
project schema migration is added; original layer indexes are returned in
the profile import response and fixed by the pair's order, not persisted as
new project metadata. No general Photoshop compatibility is claimed. The
external parser forced-recompose proof is held pending independent review.

The selected asset opener uses `O_NOFOLLOW|O_NONBLOCK` and requires the
full initial path identity (device, inode, owner, mode, size, mtime, ctime)
to equal the opened file descriptor identity before reading and both the
post-read descriptor and final path identity afterward. A swapped FIFO or
other nonregular file is refused before any byte read; nonblocking open
avoids indefinite wait. Captured bounded bytes go directly to the shared
PNG decoder without reopening the path. Existing legacy PNG path callers
retain their original reader behavior. Pure mock race tests cover FIFO,
owner, mode, inode, device, size and timestamp substitution before/after
read without opening a real FIFO.

## Actual independent external SDK proof

Disposable Linux ARM64 CI [run 51918278408 / job 160519223126](https://github.com/Gyu-BBB/cut-studio/actions/runs/51918278408/job/160519223126)
succeeded at exact `72bbead68fcbc107d3b8d0cf73205966e16a29a2`. Actual
psd-tools 1.29.0 parsed four bottom-first pair variants, two ordinary layers
and two embedded smart sources; 12 binary-alpha pixels. Cached planes,
embedded PNG bytes, merged pixels, both smart-pair embedded sources and
forced external layer recomposition all matched exactly. Hash-locked staged
wheel inventory 620 files / 47 native ELF objects; Landlock/seccomp demonstrated
execution, fork, network and outside read/write denials. Synthetic ICC profile
only. This supersedes the earlier held SDK proof for this exact explicit new
profile, not the historical legacy stacking order or other PSD profiles.

This is an actual external SDK data-path result, not Photoshop host, native
Mac HTTP, actual ICC color fidelity, smart-object rerender, MCP or full QA
acceptance. The separate native HTTP pair path remains to be tested; no
project/canvas support is added by the pair API. Feature status remains
partial/reverification, and no full compatibility claim is made.
## Actual native HTTP asset-pair proof

Separately approved native Mac synthetic HTTP witness at exact source
`9d93a2c6b6556cd61c9a440aca957a6eda0ab446` (session87809, exit0) returned
`passed`, ordered stages accepted and no mismatch. Native asset-pair
read-only preview, independently bound confirmed export, import and reimport
all passed. Six registered PNGs, 288 exact pixels; three stored merged RGB
fields, 144 exact pixels. Bottom-first wire order, independent re-export
source/cache planes and byte-identical embedded smart PNG verified. Four
invalid imports, five invalid exports and stale owned source digest request
refused; input/prior/refusal inventories unchanged. Parent/child kernel
loopback control and owned process/temporary cleanup verified. Exact scope
synthetic stills only; no project created and no save/reopen, native canvas
render, Adobe host, browser or MCP verification. This distinct native HTTP
wire/registration proof and earlier actual external SDK recomposition proof
support the explicit asset-pair profile only, not general Photoshop/PSD or
full QA completion. Existing feature and MCP specification states unchanged.
The earlier deterministic bootstrap-path failure was corrected solely by
pinning the canonical framework executable path without changing its SHA or
guard thresholds; no guard relaxation or third-hardlink accommodation.
## Explicit editor controls (source-only candidate)

The Korean-default/English-switchable **Compatible PSD asset pair** panel is
separate from ordinary PSD import/export. It lists provisional eligible PNGs
already registered in the current project's media (same-size exact-profile
eligibility is still checked by the server), and allows distinct base/top
selection, editable exact layer names and optional embedded smart upper.
The export button requests the server's selection digest preview, shows the
chosen names/dimensions/mode for confirmation, and downloads only a bounded
PSD v1 response with the expected media type and signature. Changed selection
or project media identity refuses the operation before confirmation/download.

A separate explicitly selected PSD file and import button show the existing
legacy order warning and require server preview plus user confirmation before
registration. The validated two ordered assets are attached in one existing
project mutation (no timeline clips, canvas change or inferred legacy order),
refresh the panel, and select the base/top IDs and exact names in wire order.
The smart-source marker remains the exchange selection, not a new project
linked-source field. If the project changes after confirmed registration, the
panel does not attach to another project and explains that the server may
already have registered assets. Source files are not edited or converted by
this UI. Project/media limits and exact ID collision checks remain enforced.
The panel makes no general Photoshop interoperability claim.

Pure JavaScript DOM/transport mock tests cover Korean/English labels,
provisional eligibility, explicit selected source binding, invalid labels,
wrong/malformed preview, cancel/stale before confirmation, stale during
download, PSD signature refusal, exact confirmation digest, ordered atomic
media-only update, malformed confirmed report, stale project after registration
and transport failure. Actual browser interaction, render or host compatibility
have not been run for this UI candidate.
