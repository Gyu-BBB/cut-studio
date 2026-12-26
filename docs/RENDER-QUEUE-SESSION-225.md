# Current-page render queue — KDL-OUT-02 / KUX-41..44 (partial)
 
This is an incremental functional usability change; no design overhaul.
The previous editor tracked one job id and one latest output link. It referred
to a missing export overlay, so the prior editor did not necessarily block
editing with a modal. The new explicitly nonmodal render list can be opened/
closed independently of export settings, and does not create a dialog or
disable the editor. Retains the existing footer status, cancel and last
successful download shortcut.
 
- User starts each job explicitly. Up to two unresolved jobs from this page
  (and only one admission request at a time); the existing server still
  enforces two globally queued/rendering and its one-worker pool. No server
  task registry, FFmpeg command, output publication, auth or path changes.
- Each request body serialized synchronously before any later edit. Row labels
  capture project name, local edit revision, full/range and range timecode,
  format/measurement, and unique page sequence number. Server validates and
  renders its submitted project snapshot. This is not a hash-sealed copy of
  source media or a durable revision id.
- Separate status, progress, per-id cancel and per-job safe download link.
  Terminal history bounded to 12 current-page rows, removes oldest terminal
  history only (not files). Active/unknown rows remain tracked. A lost GET
  pauses status checking, not the server job; explicit GET resume/cancel
  with the known token. Lost or malformed POST admission is uncertain; no
  invented id, automatic POST retry or implicit cancellation. Operator can
  explicitly dismiss only an unidentifiable uncertain row after warning.
- Cancel requests are single-flight; only an actual server terminal response
  marks terminal. No automatic retry on failure. Post cancel completion
  cannot be resurrected by an older progress response. Download URL must
  point to the existing same-origin /exports/ endpoint and decode to the
  exact basename returned by the server.
- No durable reconnect, refresh recovery, cross-tab job discovery, job list
  API, queue prioritization, auto-retry, output scripts, source pinning,
  exported file deletion, or general scheduler claim. Page close/reload
  may lose this list; active/uncertain jobs also request native unload
  confirmation, subject to browser behavior. KR/EN explanatory text is
  explicit. MCP remains existing backend primitives, not UI button clicks.
 
## Pure evidence
 
8 Node controller/mock tests plus syntax checks. No browser, app, network,
renderer, or actual media run. Pure tests verify snapshot separation, two
admissions/third refusal, independent completion records, failed polling
resume, cancel target/late response handling, unknown admission, rejection,
unsafe output links, measurement without output, history cap, static markup.
 
## Held native/UI acceptance plan (not run)
 
Use separately approved resource guard and an isolated private test data
directory/port; no live user session, source files or user exports. Fixed
tiny synthetic frame-coded solid-color source(s) + known nonmusical PCM at
720p25 or smaller, short enough for the approved guard. Freeze exact source
bytes, project requests, expected frame/audio boundaries before the run.
 
1. Open render list and explicitly submit A with identifiable clip/range.
   Wait for A admission (do not rely on wall timing). Close list and edit
   project B while A is admitted; reopen list; verify identity, progress
   and undo/edit/seek availability without modal or mutation by queue.
2. Submit B with a distinct range/format only if A is still active. Observe
   exactly two ids and refusal of a third while both unresolved. Never
   artificially slow native workers or tune fixtures to obtain concurrency;
   if overlap cannot be safely observed, report that scope not verified.
3. Allow both explicit jobs to complete; independent FFprobe/decoded
   frames/PCM prove each captured original request, not today's project.
   Verify distinct authorized local links and original project/media bytes
   unchanged by queue. Repeat controlled case cancelling only B while queued,
   with A unaffected; only actual terminal response marks B cancelled.
4. Use a controlled request mock (not server network failure injection on
   live machine) to check paused GET/manual resume and uncertain admission.
   Switch KR/EN, tab through controls, close/reopen list, ensure row actions
   remain bound to same ids and existing footer remains usable.
 
No claim of Kdenlive parity, durable jobs, cross-tab safety, full KUX
accessibility/performance targets, or full QA until separately measured.
