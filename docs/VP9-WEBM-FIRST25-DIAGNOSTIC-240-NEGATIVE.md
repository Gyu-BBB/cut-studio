# WebM first full25 diagnostic: staged verification refused

Actual guarded session 23216 at exact diagnostic commit `94d86310d2a66906f4e6b6b1fcf2bfe6e59ce217` exited 1 (fixture exit 1). Stage sequence valid; last entered `admitted`; terminal state `failed`, fixed error category `stagedVerification`. All stages entered false, diagnostic receipt null, full suite accepted false. HTTP mismatch and guard evidence null. Owned group gone, temporary marker absent, owned temporary directory removed all true.

This advances the original negative receipt (session 16620) only by establishing that the first full 25fps render request was accepted and failed under the product's shared staged-verification error. No publication, download, independent stream/packet/sample/color or waveform oracle was reached. It is not evidence of a decoded Opus discrepancy, frame count mismatch, color discrepancy, or any particular FFprobe subgate. The fixed verification error also covers output size, probe timeout/exit/stderr/empty/cap, malformed JSON and all stream/frame/sample checks. No raw output or error collected.

The original product, fixture, acceptance thresholds and guard remain unchanged. This was the first full25 diagnostic only; neither full/range WebM acceptance nor browser/host/MCP/full QA is established. No same-wake retry, threshold relaxation or product integration recommended.
