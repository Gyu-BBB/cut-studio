# Internal stereo balance component: scoped local acceptance

Product d0adb2bef3644063eb0c5b60be0cddd623af4362, tightened component
f8dd1aed65589f35fb022ede528edbbd2294b276, explicit QA marker
640703252dbc3225a8475428193e0b0b4726db99, exact held witness
33bb9aa74ce39c6e316e24c7bfdadae169e9daee.

Observed once, session 83204: EXIT0, status passed,
pythonTestsPassed=4, nodeTestsPassed=5. Both fixed sequential children
had childExit=0, namedChecksPassed=true, guardEvidence=null,
ownedGroupGone=true, ownedTempMarkerAbsent=true. ownedTempRemoved=true.

Exact source SHA-256:
- stereo_balance.py: d95991cf4ebc0ef1e0af8867a125aef7ff23a95c51861b7fb762f06f9feb50cc
- static/stereo-balance.js: bae8d7b9eb2ff08388d4f92ac88b00996027b289413d6e4dd0015c30966f37ae
- qa/test_stereo_balance_core.py: 86e5289916ff9460034a789de40719e6179d2fd156dddae92a78f8de9ff91144
- qa/test_stereo_balance_core.cjs: c4d7bf9fe3b9645e94a77dff4685971b2a73164c1d371c68d3d996faf87aab6b
- qa/guarded_stereo_balance_core.py: 5a907f99b8af43722f2eb0ea46b2b477bbfed99934b0f4d2ec08898a2f234ded

Four exact native pure checks: all 201 integer positions and mirror
symmetry, neutral no-op and exact filter strings, rejection of invalid
values or non-stereo/non-48k declarations, signed synthetic sample math.
Five JS checks: all integer positions and signed sample math, mocked
discrete splitter/gain/merger routing and neutral reset, caller-declared
stereo admission refusals, graph construction/connection cleanup, and
failed update cleanup. No actual Web Audio context rate, channel
normalization or browser behavior was measured.

The guarded children used only synthetic data and exact staged source
files, not media or FFmpeg. No editor bootstrap, actual media read,
actual FFmpeg, browser, context sample rate, native save/reopen, render,
MCP or full regression was verified. No UI control, persisted field, or
renderer integration is enabled. This is an internal prerequisite, not
completed track balance/pan, and the original core count does not change.
Historical receipt only; no rerun instruction.
