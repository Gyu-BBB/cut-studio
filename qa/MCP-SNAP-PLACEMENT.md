# Saved timeline snap placement (CUT-10)

This is a read-only magnetic-edge plan, not an edit or an assertion that a move
is permitted. The local operator chooses exactly one saved project, clip,
track, and snapshot revision with `--approve-snap-placement PROJECT CLIP TRACK REVISION`.
The SDK client calls `inspect_approved_snap_placement` with matching identifiers
and explicit view inputs: candidate and playhead in milliframes, zoom pixels
per second (25–200), snap toggle and Shift bypass. No current browser playhead,
setting, media file or live project is inspected or changed.

Scope: ordinary same-track image or title placement, supported integer timeline
rates, unlocked visual non-caption track, bounded 30-minute geometry, no A/V
pair or transition on the moving clip. The helper uses the native candidate
order (origin, playhead, then other clip start/end in timeline array order),
strict distance comparison, min(0.17 s, 8 px / zoom) threshold, and mandatory
frame quantization even with snap disabled or Shift. The frame at the magnetic
edge and the duration-clamped candidate start are separate. Candidate geometry
is not collision validation, cross-track planning, ripple trim, Linked A/V
movement or a saved copy operation.

Verification:

- Native browser helper compared with Python over 162 deterministic cases:
  multiple supported fps/zoom values, disabled/bypass, ties and strict tolerance.
- Actual isolated Mac Chrome pointer movement and official SDK on the identical
  saved timeline: snap on/off/Shift respectively place frame 150/149/149.
  Undo restored the initial frame each time, original bytes unchanged and SDK
  left browser setting unchanged.
- Existing Mac Chrome snap regression: movement/trim, ripple, asset drop,
  linked A/V paired boundaries, toggle, Shift, undo, KR/EN and save state;
  no broad new coverage claim for these operations through MCP.
- SDK exact scope and argument checks; unsupported calls and unapproved mode
  fail, no media directory exists, original bytes unchanged.

```sh
PYTHONPATH=.:qa "$MCP_PYTHON" -B -m unittest qa.test_mcp_snap_placement qa.test_mcp_capability_report.CapabilityReportQA.test_report_schema_validates_all_mode_records_before_startup
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_PYTHON="$MCP_PYTHON" node qa/test_mcp_snap_placement_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_timeline_snap_browser.cjs
```
