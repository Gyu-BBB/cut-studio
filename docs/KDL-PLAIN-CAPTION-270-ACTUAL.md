# Plain WebVTT and SBV caption import — scoped local acceptance

Product: eb3c51afbe989070ef40fbc2c96614a6306961fd (KDL-GFX-03 partial).
Held witness: 0199f346cfdb482a0658c86e65b5d53b096e05c9.
Owner-authorized one-time local invocation, observed chunk 821a7b:
EXIT0, 0.5838s, childExit=0, status=passed, parsePassed=true,
asyncPassed=true, guardEvidence=null, ownedGroupGone=true,
ownedTempMarkerAbsent=true and ownedTempRemoved=true.

Exact held proof sources (SHA-256):
- Parser fixture with post-success marker:
  82e0955c31bc75e8d52c6627a69c721a0c51c2f997d3973facb9fc1f91d591b1.
- Delayed File/mock fixture with post-success marker:
  33b566bdfce8f623c2bd0d8679f26d5fd1248536bab7aba12c5746c70450109e.
- Descriptor-bound guarded wrapper:
  a5dbc3ad1639071b4eca2d7084445d03ff2a872914968aa30053f5d281edfe90.
- Actual plain cue codec:
  5a6de59d6e4b7365ffb62748d359a0277fb7a2f3b94d06a2e791165e67ef0844.
- Actual caption client:
  a17eaa650bc0dd86f6e6656b5ee3714f45a3035516bc0c23c2e6fad09436e97b.

One guarded Node 23.11.0 ARM64 process loaded only the four fixed
copied JS files, with UTF-8 fixture inputs in memory. Actual parser
assertions passed at 24/25/30/50/60fps: VTT/SBV multiline Korean and
English, BOM/CRLF, time conversion and existing SRT text/timing
roundtrip, plus unsupported markup/settings/directives/overlap and
bounds refusals. Actual delayed-import helper assertions in a VM with
mocked context, file reader and insert callback passed: initial/active
drag, concurrent save, exact draft/revision/generation/project changes,
no room, and success. Mock mutation/undo counters, not editor undo proof.

Same existing owner resource admission thresholds, idle check, owned
group cleanup and narrow sandbox; no broad regression, browser, media,
SDK, host or live app invocation. The wrapper binds exact editor.js
source but does not execute it. No actual native save/reopen, render,
shortcut/drag, live UI or MCP verification. No ASS import/export, VTT
styling/settings/entities, overlapping cues or full KDL-GFX-03 claim.
The original 188-item completion count and stable release do not
change. The held witness is archival evidence only, not an instruction
to rerun or trigger a workflow.
