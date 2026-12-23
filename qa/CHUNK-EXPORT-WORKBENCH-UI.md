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

## Real integrated Mac UI acceptance

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT=1 node qa/test_chunk_export_workbench_real_browser.cjs`

This separate actual-server test creates three one-second owned 320×180
synthetic H.264/AAC sources, assembles and saves a 1280×720 30fps neutral
native project through the ordinary editor, and uses the real workbench
page to explicitly preflight, approve create, run exactly one chunk,
reload without any automatic action, explicitly reopen, run two remaining
chunks, finalize, download the actual HEVC file, and discard. It verifies
first part bytes and mtime are unchanged upon reopening and that the
original project/media inventories remain unchanged throughout.

The downloaded MP4 decodes to 90 frames with frame PTS and color metadata
exactly matching the ordinary bounded hard-cut export. Decoded stereo PCM
is exact against the ordinary export. Its decoded video frame hashes equal
the concatenated independently verified chunk videos; equality to ordinary
video frame hashes is **not** claimed. The downloaded copy remains after
the experimental checkpoint is discarded. There are no nonlocal requests.
This proves the restricted UI and real backend together on the synthetic
3-second 720p profile only, not long 4K or general export resume.
