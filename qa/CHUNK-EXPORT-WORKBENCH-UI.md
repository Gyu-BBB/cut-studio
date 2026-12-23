# Experimental checkpoint export workbench UI

The separate page `/chunk-export-workbench.html` is served only when the
local server explicitly enables `CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT=1`.
No normal editor modification or auto-start hook is included. It is
intended only for the bounded synthetic project supported by the protected
checkpoint export backend, not an arbitrary user project or general
resumable export feature.

The user explicitly enters the already saved owned synthetic project ID
and checks the profile. Preflight is read-only and cannot start output.
Creation is separately approved. The page displays completed segments,
paused/ready/complete state, and pixel identity is explicitly unverified.
Each next one-second segment, finalization, download and checkpoint
discard has a separate checkbox and button. No automatic continuation
or retry is implemented. A failed/missing mutation response blocks further
changes until the user explicitly reopens and checks the stored status.
The user can pause between segments by doing nothing; while a request is
running, other controls are disabled.

The current browser stores only the job ID and binding digest, not source
information or project content. Reloading fills those fields without
sending a status or render request. Reopen is explicit. Finalization is
enabled only after three verified segments, download only after complete,
and discard only with explicit separate approval. Korean defaults; English
is selectable.

Tests:
- `node --test qa/test_chunk_export_workbench_ui.cjs` checks preflight
  metadata and exact action/state gating.
- `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_chunk_export_workbench_browser.cjs`
  uses real Mac Chrome and a deterministic loopback **mock** API (no encoder,
  no actual output). It tests the button/checkbox gating, no automatic
  requests initially or after reload, one segment at a time, reopen with
  remembered handle, uncertain response followed by explicit status
  recovery, verified-ready→finalize→download→discard, Korean/English, and
  absence of nonlocal requests. Its downloaded bytes are intentionally
  a placeholder, not video. Actual encoder and checkpoint persistence
  require the separate integrated backend acceptance test.
