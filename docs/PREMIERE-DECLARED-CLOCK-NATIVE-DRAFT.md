# Declared Premiere picture to unsaved editable Cut Studio draft (synthetic subset)

This separately selected native API is **not a general .prproj importer**.
It reuses the exact existing strict synthetic revision 38/45 declared-clock
read-only plan grammar. The original preview route is unchanged. In particular
the strict parser refuses all other graph fields, effects, adjustments,
audio/captions, transitions, remap, missing/overlap or ambiguous reference.
The grammar's applicability to arbitrary actual Premiere-authored projects
is not established. Adobe source origins and association are still explicit
operator declarations, not inferred or verified original source identities.
The declared graph has no verified canvas; the operator must select a native
supported canvas. It must match every chosen physical silent-picture source.

POST /api/exchange/premiere-declared-clock/native-draft-preview accepts JSON
with precisely:
- profile: "cut-studio-premiere-declared-clock-native-draft-v1"
- declaredPlan: exact existing declared-clock-plan-v1 preview request object
  (canonical base64 project bytes, raw SHA-256 and sourceClocks).
- planDigest: exact digest from existing read-only arithmetic preview.
- width, height: native integer supported canvas.
- mapping: one {mediaObjectOrdinal, assetId} per source, distinct explicit
  registered asset IDs. No path, filename, current project ID or automatic
  resolution is accepted.
- acknowledged: true, acknowledging that operator origin/source mapping and
  canvas are assumed and only this limited silent-picture draft results.

This route verifies selected registrations, and returns exact input plan,
selected source/metadata SHA-256, frame count and a confirmationDigest.
No project or file is written. The second POST
/api/exchange/premiere-declared-clock/native-draft-confirm accepts the exact
same request plus confirmationDigest. All checks are repeated; changed
registered metadata bytes, source bytes, mapping, plan or canvas refuse.
Only then the response includes a newly identified native editable project,
which is **unsaved**. Caller may inspect then separately save through ordinary
native workflow. No existing project is loaded, mutated or overwritten.

Only explicit registered IDs are accessed under the owner-controlled canonical
media root, via one held directory FD. The selected registration and regular
MOV/MP4 source are opened nofollow/nonblocking, single-link/owner/non-writable
by group/others and identity checked before/after. Metadata cap2MiB each,
source cap64MiB each/128MiB aggregate; 15s total nonblocking single-request
gate. The proposed physical clock probe uses already-held source FD with fixed
MOV demuxer, file protocol only and data references/absolute paths disabled,
fixed stream and capped packet queries, per-process 5s and bounded pipe output
(max512KiB each). It refuses anything except one progressive square-pixel
H264/ProRes video stream, zero-start integer CFR with exact count, duration,
geometry and contiguous packet timeline at the declared rate. Registry
duration must also agree within six-decimal registration rounding. The
native validator receives only captured public metadata and explicit cut
data; any cut clamp or source/timeline mismatch is rejected. No output
source project metadata or FilePath is used. The media registry and ordinary
save workflow remain independent; this is not a claim of immutable later media
identity after a user separately saves or edits the draft.

## Evidence (source-only)

Pure synthetic tests with probe/validator doubles verify exact two nonzero
operator origins and three cuts/gap/reuse, source/digest preview and confirmation,
unchanged input registry, no prior project writes or path extraction, changed
source/metadata/mapping, incorrect plan, unsupported graph, duplicate mapping,
invalid IDs, linked/mutated sources, bad stream/packet, validator clamp and
resource cap refusal; previous strict parser tests unchanged. No actual media,
native FFprobe FD behavior, HTTP, browser, render, Premiere host, MCP or
Adobe reverse writing verified. The new routes are API-only; no GUI exposure
or host compatibility/completion-count promotion is claimed. Real guarded
acceptance and independently reviewed GUI work remain separate.
