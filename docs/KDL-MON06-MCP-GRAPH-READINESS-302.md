# MON06 dedicated MCP graph-readiness candidate (not executed)

Exclusive local stdio startup mode `--approve-frame-bin-readiness PROJECT_ID FRAME REVISION`
provides exactly one read-only tool, `get_approved_frame_bin_readiness`. No default tool changes.
Approval is for a single saved graph/frame and canonical revision; no generic project list or
caller-defined path. The held owner directory and project FD are checked for replacement,
unsafe modes, links, or changed bytes. Wrong scope refuses before reading. Response contains
only dimensions/fps/frame and active layer/source counts, graph-only feasibility, and explicit
false flags for registry read, source pixels read, actual native preview, capture authorization
and writes. This is a deliberately conservative subset of existing native MON06 graph scope
and sRGB still planner, not full native validation: missing/modified image bytes, metadata,
ICC, actual composition, reservations, and source proof are not checked. The operator must
still request the actual native preview and separately approve capture in the editor.
No source/registry IO, native token, copy mutation, user data or SDK execution is introduced.

Prepared pure tests: fixed synthetic graph reads, wrong/stale/invalid scope, unsafe file
entries, graph-plan refusal, second-read mismatch, isolated factory and CLI/schema static
wiring. The fake recorder is not an actual MCP SDK/client, and static contract matching
does not establish SDK argument rejection. Local official SDK requires separately reviewed
pinned runtime closure; no install/download, actual wire, UI, native capture, full MCP or
full KDL-MON06 acceptance claimed. No status promotion.
