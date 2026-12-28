# KDL-MON-06 bounded frame-to-bin saved copy candidate (corrected)

Explicit Korean/English Frame → bin copy command. Admits an already-saved
exact ordinary v1 1280x720 graph; ≤7 existing PNG assets, ≤4 visual tracks,
≤16 still clips. Unknown optional graph/track/clip fields, effects, titles,
audio/video, masks beyond neutral, transitions, group and alternate working
color are refused. No generic composite or P3 conversion. The existing
native transparent sRGB proof planner, source-over arithmetic and encoder are used
on exact app-shaped local sRGB-tagged RGBA8 unfiltered PNG stills with zero
RGB beneath fully transparent pixels. Sources are decoded from bounded
verified PNG scanlines, with no subprocess, ffmpeg, ffprobe or external tool.
Generated PNG is checked for exact dimensions/profile, strict
IHDR/iCCP/IDAT/IEND, CRC and bounded filter-zero scanline data, never retaining
original ancillary metadata. Canonical ordinary native image registry record
is generated directly from verified bytes (5.0s still default, image type,
width/height, no audio, fixed URL/name/filename). No ffprobe, store_media,
arbitrary source scan or external image worker is invoked by this lane.

Two-phase native operation. Read-only preview validates the saved exact
graph and ordinary registry sidecars using FD-bound owner-only/non-group
writable reads (max 64KiB per sidecar), root identity and known PNG
paths. All existing metadata must match the graph's public asset record,
and active source bytes are bounded/read and SHA-bound. Saved JSON raw SHA,
frame, registry SHA/path stamps and active hashes form the exact binding.
Server issues a one-use process-local operation ID, max128 pending with
120-second expiry, max1024 verified success entries. Confirm requires
explicit approval plus exact token/digest; consumes before any rendering,
so stale/replayed/mismatched requests never run another capture. An exact
new project ID equals op ID; fixed new image ID derived from op. On confirm,
active input bytes are held in bounded memory and only those verified
bytes are composited. No private source path is supplied to a decoder. Before exclusive publication the saved graph, all sidecars
and active source SHA are reverified under the existing save lock.
The original graph and source files are never edited or overwritten.
Native isolated validation checks exact new graph, id/name/assets only
change and capture is added at the bin root. New image, metadata and saved
copy are published as exclusive hardlinks with project last. Rollback
attempts every still-owned link; no deletion of foreign replacement.
Any exception after publication starts is classified uncertain (even
if rollback appears complete); no claim of crash-atomic multi-file publish.
No successful receipt is certified before owned staging exits.

If confirmation response is lost, the UI may explicitly query the exact
completed operation only, never re-execute; recovery reads and compares
the exact successful project/metadata/image SHA triplet from the
process-local ledger. It cannot certify after restart, partial publication,
or changed files. The UI shows the copy name, says not to repeat, and
directs user to open any existing copy. If the editor's identity, frame,
dirty/revision/generation or operation state changes, the separately saved
copy does not replace the current work. Only confirmed current result opens
and downloads existing registered PNG through its fixed same-origin URL.
No live project overwrite; stale or uncertain outcome never auto-retries.

## Future guarded native acceptance (not run)

Use a separate exact source worktree and existing accepted native HTTP
bootstrap, process/resource guards, pinned runtime, private data, kernel
loopback and reserved negative network controls without relaxing limits.
Independent peer review required before one fresh scheduled execution.
Author two synthetic 1280x720 tagged sRGB RGBA8 stills, known transparent
and opaque quadrants and 127-alpha overlap, using fixed existing local sRGB
profile and independent PNG encoder/oracle. Actual native save/reopen,
read-only preview, one confirmed capture, independent media GET plus
saved copy GET. Compare RGBA independent oracle, PNG chunk/profile/CRC,
size/SHA, graph only changed id/name/added asset, registry exactly one
new PNG+metadata and new project, original/frozen input unchanged. Same
operation replay must refuse without publication; exact read-only recovery
returns same completed copy and image; changed graph, noninteger frame,
expired/wrong/replayed token, untagged source, unsupported graph and
malformed metadata refuse with invariant inventories. Rollback fault
injection remains pure; no weakening native guard. No broad full KDL-MON06,
MCP, browser, host or 188-core completion is implied.

Pure tests are authored only: strict PNG metadata/profile, independent small
RGBA composite expectation, bounded stable
reads, mocked link/rollback/uncertainty, strict scope/numerics/duplicate JSON,
one-use expiry/consumption, mocked isolated transaction/recovery/stale (publication bytes only, no real hardlinks).
Native render, actual browser and all tests await exact guard and peer.
