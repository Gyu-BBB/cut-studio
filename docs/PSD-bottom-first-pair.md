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

## Held separate native HTTP asset-pair witness

The new `qa/guarded_psd_bottom_first_pair_http.py` uses the same prior
owned disposable PSD HTTP runner shape, idle >=90s, resource checkpoints,
output/time/storage bounds, owned group cleanup, inherited loopback-only
kernel policy and user-port exclusion (ephemeral 127.0.0.1, never 8768).
It pins the exact 1,057 Python/release source files including the new
fixture, installed Python/FFprobe/FFmpeg/sandbox executable paths and SHA256,
and exact local system sRGB profile bytes before and after; not a proof
of the complete dynamic loader closure or actual ICC color fidelity.
No original user data, seed/demo import, browser, project or render call.
Existing policy is loopback denial, not a comprehensive filesystem sandbox;
actual source uses a new owner-private data root and exact generated inputs.
No widening of prior guard/timeout/port policy.

The fixed synthetic 8x6 pair has 48 RGBA pixels/layer, 12 transparent upper
pixels (RGB=0), opaque base and independently computed source-over RGB.
The first native import previews the exact SHA read-only, confirms and
registers two PNGs. The same registered asset IDs then supply ordinary and
smart pair export independently. Verify exact digest from names/order/IDs/
PNG SHA/dimensions/profile/smart mode; independent struct parser validates
base/top record order, four source/cache channel planes and stored merged
RGB. Confirmed smart output embeds exactly the original top PNG bytes.
Each export independently previews and reimports, checks registered PNG
pixel/channel/order/metadata and smart original bytes. Six PNGs total (288
pixels), three PSD merged RGB fields (144 pixels). Four invalid imports
(wrong/changed digest, wrong explicit profile, insufficient capacity), five
invalid exports (wrong digest, smart mode/name mutation, project injection,
duplicate asset), and one stale actual owned source mutation are refused
with unchanged inventory; restore exact owned source bytes and verify no
projects/exports created. No save/reopen or native placement claim because
this API intentionally accepts asset pairs, not projects.

Source-only tests: manifest pins, closed evidence parser, refusal of inflated
project claim, exact scope and synthetic counts. Actual fixture/HTTP has not
run. After independent peer review and fresh scope/guard, exact clean root
`/private/tmp/cut-psd-external-ci-199`, trusted CPython -I -S -B explicit root
insertion, exact opt-in CUT_STUDIO_QA_GUARDED_PSD_BOTTOM_FIRST_PAIR_HTTP=1,
module `qa.guarded_psd_bottom_first_pair_http` without arguments. No retries
after resource deferral or permission refusal. This will be native HTTP
asset-pair wire/registration proof only if it passes, not actual Photoshop,
native canvas rendering, browser, saved project, MCP or full QA acceptance.

The peer-requested source bootstrap correction supersedes the previous direct
module command. No repository source helper is imported until stdlib-only
bootstrap verifies exact caller-specified reviewed HEAD, clean worktree,
canonical isolated CPython 3.13.3 `-I -S -B`, all 1,061 captured source/release
files, fixed runtime/profile hashes, no ignored data root, no source shadow,
symlink, sourceless/compiled module or bytecode cache. The original 1,057
source files remain pinned; added wrapper, native worker and two pure tests
are also captured. Parent, fixture, server and network-control children all
use the same hash-checked bootstrap and captured source loader, with no
repo path inserted into Python import search; no stale `.pyc` lookup. The
bootstrap itself is pinned by reviewed invocation and compared against the
exact Git blob. Existing resource/idle/loopback/group cleanup unchanged,
including the nlink<=2 inventory condition: a possible transient third hard
link is a deferral, not authorization to relax or retry the guard. No product
or native API change. Pure bootstrap/captured loader/cache rejection tests.
Actual only after peer review and fresh scope: trusted `-I -S -B -c` with
literal `BOOTSTRAP_CODE` from reviewed `qa/psd_bottom_first_http_bootstrap.py`,
exact `CUT_PSD_EXACT_HEAD` and `CUT_PSD_BOOTSTRAP_PIN` in the minimal opted-in
environment, argument `parent` only. This command reads the bootstrap bytes,
checks exact SHA256 and compiles those captured bytes; no direct `-m` wrapper.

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

## Browser proof currently held

The new editor controls passed source-only DOM/transport mock tests. The
native HTTP asset-pair transaction and separately pinned external SDK wire
recomposition have actual bounded evidence, but neither is a browser proof.
No trusted immutable Linux browser/dependency closure with native sandbox and
kernel-isolated loopback-only runtime was established for this branch. The
previous Mac Chrome isolated launch path was refused by its profile/process
singleton controls and is not retried or relaxed. No hosted browser run,
Chromium download, browser sandbox weakening or fake browser acceptance was
performed.

## Exclusive staged MCP source-pair modes (source-only candidate)

This is a separate data-only lane, not browser automation, native timeline
render, or ordinary registered media access. An operator stages a private
mode-0600 `<32-hex-token>.psd-pair.json` in the mode-0700 `mcp-media-import`
directory under the explicitly selected data root. The exact JSON schema is:

    {"schema":"cut-studio-staged-bottom-first-pair-v1","width":8,"height":6,
     "base":{"name":"Base","pngBase64":"<canonical base64>"},
     "top":{"name":"Top","pngBase64":"<canonical base64>"},"smartTop":true}

Both original exact-profile PNG byte payloads are explicitly staged. Each
is at most 2 MiB, pair at most 6 MiB; same-size 512px-per-axis maximum,
opaque normal base, opaque/binary upper with no hidden RGB, exact declared
color profile, distinct exact labels. No paths, arbitrary registered IDs,
external dependencies or subprocess execution are accepted. The source pair
is never registered as project media or exposed in tool results.

* Launch the existing local stdio host in exclusive mode
  `--approve-psd-bottom-first-preview TOKEN PAIR_SHA256`. The only advertised
  tool is `preview_approved_psd_bottom_first_pair(approval_id)`. Read-only
  schema/pixel/profile/order verification returns technical dimensions, smart
  mode and a confirmation digest binding exact staged bytes and all choices.
  No names, source pixels, output or live project are returned or changed.
* After operator review, launch a separate exclusive stdio process with
  `--approve-psd-bottom-first-export TOKEN PAIR_SHA256 CONFIRMATION_DIGEST`.
  The only advertised tool is
  `export_approved_psd_bottom_first_pair(approval_id, confirmation_digest)`.
  Re-read exact private pair, revalidate binding, write through the same
  native bottom-first codec and verify exact readback and original embedded
  PNG bytes, then publish one new mode-0600 PSD in owner-private
  `mcp-package-output` using an exclusive opaque final name and continuously held file descriptor.
  The staged file identity is rechecked before creation, before writing and
  after verified content. Creation consumes the one-shot approval; a verified
  receipt is opaque artifact ID/hash,
  dimensions and byte count without source names, source pixels or paths.

Preview and export are mutually exclusive with one another and all ordinary
MCP modes. Neither accesses or mutates the live project or media directory.
Pure staged-file tests exercise exact output, wrong token/confirmation,
changed source digest, prepublication source mutation, existing output
collision, symlink and ownership-mode refusal, malformed private JSON and
one-shot approval. Actual official SDK stdio protocol verification has not
been run for these new specific modes, and XCH-09/10 remain partial.

### Publication race boundary

Darwin does not expose an atomic inode-anchored link/unlink primitive for this
workflow. The staged MCP export therefore does **not** hard-link or unlink a
pending pathname. It exclusively creates one opaque owner-private final PSD
with `O_CREAT|O_EXCL|O_NOFOLLOW|O_NONBLOCK`, retains that FD, verifies full
owner/mode/regular-file/link-count/size/device/inode/time identity before and
after write, reads back exact bytes, and rechecks source and directory privacy.
A path replaced by another file or symlink is detected and never written
through or removed. Existing output is never overwritten. The final opaque
name is returned only after verification, but a local owner who enumerates
the private directory may see an incomplete file; this is not atomic hidden
publication or a claim against arbitrary same-UID changes after verification.
Once exclusive creation succeeds the approval is consumed. Any post-creation
verification/write/cleanup uncertainty returns only the finite
`PSD_BOTTOM_FIRST_PAIR_PUBLICATION_UNCERTAIN` error; a new or partial private
file may remain and must be inspected by the operator, not blindly deleted or
retried. No path or replacement is removed on failure. A pre-creation collision
leaves the existing file untouched. Pure controlled race tests cover regular
replacement, symlink replacement, after-fsync replacement and fsync failure,
with one-shot consumption and no unlink invocation.
