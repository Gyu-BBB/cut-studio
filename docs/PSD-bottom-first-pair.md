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
