# WebM first25: required primaries field absent/unreadable

Actual guarded session 25455 at exact diagnostic commit `aca9fa7a0eeb130d93114b1da4da87f13acf02f3` exited 1 (fixture exit 1). Last entered admitted, valid incomplete sequence, terminal failed/stagedVerification, stagedVerificationSubgate videoDescriptorRead:primaries. Diagnostic receipt and HTTP mismatch/guard evidence null; fullSuiteAccepted false. Owned group gone, temporary marker absent, owned temporary directory removed all true.

This narrows session1402 to the exact attempted indexed read of color_primaries from the singleton selected video descriptor. The preceding field reads through color_range did not raise; their equality was not evaluated yet, so none can be claimed as individually matching. The primaries read failed; no actual primaries value was obtained and no subsequent transfer/timebase/start-PTS comparison or video/audio independent oracle ran. No accepted output, publication/download, full/range WebM or browser/MCP/host/full QA is established.

Existing strict required BT.709 primaries/transfer and limited range, clocks, fixture and guard unchanged. No same-wake retry, threshold relaxation or product adoption.
