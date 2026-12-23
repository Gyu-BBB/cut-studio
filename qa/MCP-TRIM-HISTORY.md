# Approved saved trim history (CUT-09)

Native browser Undo/Redo restores in-memory project snapshots, selection and active track. The local MCP service does not read or control that browser history. This scoped mode is a saved-snapshot counterpart for one ordinary hard trim only:

- The operator supplies two distinct private saved project IDs, both exact revisions, the clip and track IDs, and direction via `--approve-trim-history-copy BEFORE_ID AFTER_ID CLIP_ID TRACK_ID BEFORE_REV AFTER_REV undo|redo`.
- The original project must have one ordinary visible video clip, one track and one asset; no masks, effects, retime, layers, transitions, fades or non-neutral visual adjustment. Native metadata checks and the existing shortening-only trim planner are rerun. The entire after snapshot must exactly equal the planner's copy result, including every otherwise untouched field.
- Preview describes the two spans and writes nothing. Apply creates exactly one fresh private UUID matching the chosen approved snapshot (other than the new ID). It rechecks both revisions and file signatures at publication. The exclusive link cannot overwrite an existing path; stale or failed publication leaves no new project. Neither original is modified and the direction is one-use per operator approval.
- This does not infer or recover missing history, reopen discarded content from media, access browser state or read/verify any media bytes. There is no general multi-step or live Undo/Redo claim.

Run the opt-in SDK tests with the existing SDK Python:
```sh
PYTHONPATH=.:qa python -B -m unittest qa.test_mcp_trim_history
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/mcp/python node qa/test_mcp_trim_history_browser.cjs
```

The browser fixture creates an owned synthetic video and tone, performs real native right-edge trim to 19 frames, Undo to 30 frames and Redo to 19 frames. Exact saved before/after snapshots are used for two separately approved private MCP copies. Their reopened project records, complete decoded RGB frame hashes and all decoded stereo PCM match native exports. Refusal tests cover wrong direction, identity, revisions, caller paths, unrelated edits, masked scope, stale second witness, publication failure and replay. No source or approved snapshot changes.
