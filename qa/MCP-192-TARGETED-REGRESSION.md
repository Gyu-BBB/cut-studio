# Exact pending .192 changed-module regression candidate

Source-only disposable hosted test branch based on pending release commit
`3151727b0906acb81852a021fdc1cfdd0c870b4a`. No change to product behavior,
workbook state or release metadata. The earlier successful official SDK
run [51906872786](https://github.com/Gyu-BBB/cut-studio/actions/runs/51906872786)
at exact feature commit 71e9d5b8b5fd77e5eba35b68cd509810c304a9c0 proved five
named stdio tests, and prior local proof lanes passed. The subsequent full
local isolated runner failed before product bootstrap. That failed runner
is neither retried nor relaxed by this branch. This is a targeted alternative,
not the full 511-module regression.

Use the already observed working macOS ARM64 runner, canonical cached
CPython 3.13.17, unchanged exact 28-wheel hash lock (SHA256
d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72),
same official checkout action with credentials persistence disabled and
same network-deny profile for offline installation and all product tests.
Environment is cleared and only disposable owned temp/home/path supplied.
Proof requires actual loopback bind denial in parent and separately
spawned child. No external endpoint is contacted by the proof. No secret,
artifact, uploaded output, media, user project or native application input.
The exact source manifest pins all 411 root Python files plus release,
named tests, one shared fixture and lock; only the explicit named tests
run. Manifest count 423, including the new SDK test source.

## Exact finite acceptance

The harness inventories exactly 23 named unittest methods (zero skips,
all must pass), including two wrappers running existing pure planner scripts.
The legacy five actual SDK tests are included without alteration. Additional
genuinely distinct coverage:

* `qa/test_mcp_192_live_revision_sdk.py` (1 new actual stdio method):
  after the real preview, independently change each of the two saved
  revisions in both undo and redo. Preview and apply must return
  REVISION_MISMATCH (8 actual calls in total), redact private paths, never
  create output, and preserve all fixture bytes other than the explicit
  controlled mutation. Restore the exact prior bytes; same approval
  must still preview identically and apply exactly once, preserving old
  snapshots and publishing the correct UUID copy.
* `qa/test_mcp_split_history_sdk.py` (existing 1 method): two-direction
  actual official SDK scope and one-shot copy proof.
* `qa/test_mcp_split_history_unit.py` (3 methods): exact relation,
  private output, failure/race/one-shot publisher behavior.
* `qa/test_mcp_readonly.py` (3 existing SDK methods and 5 store methods):
  exact discovery, redaction, pinned previews, descriptor-rooted store,
  capped catalog, half-open ranges, canonical planner revision.
* `qa/test_mcp_approved_copy.py` (1 existing SDK method, 5 store methods):
  default/scoped approved copy, revision races, descriptor pinning,
  destination symlink no-replacement and planner refusals.
* `qa/test_mcp_split_copy_approval_preview.py` (1 method): actual SDK
  read-only preview, no granting approval, stale/locked/oversized
  refusal, no mixed approval flag, no output.
* `qa/test_mcp_capability_report.py` (schema inventory method only):
  all declared flags/coverage metadata match the existing static catalog,
  including media-opening mode declarations; no media mode invoked.
* `qa/test_edit_preflight.py`, `qa/test_edit_split_copy.py` (2 wrappers):
  shared synthetic fixture geometry, canonical revision, parity, refusal,
  immutable input and pure no-I/O/process/network assertions.

Excluded: the capability test that starts every optional mode, native
Mac/Adobe/Avid/Kdenlive/Photoshop/Apple AU/VST3, browser/live edit history,
physical pen, real-camera tracking, HTTP/render/export and user/private
project/media paths, long 4K/QA-03, offline deployment acceptance and all
other 511-module suite entries. No inferred full-feature or MCP coverage.
The harness reports `fullRegression=false`, `mediaTested=false`,
`nativeBrowserHistoryTested=false`, `privateUserDataTested=false`,
`qaCompleted=false`.

Local source-only verification: manifest/selection/guard 3 pure tests,
saved split history 3 pure tests, and two pure planner scripts passed.
No SDK provisioning or actual hosted run for this candidate yet. To run,
independently review exact source commit and disposable scope first; do
not report this candidate as an actual result or change workbook status.
