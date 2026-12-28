# Media-bin type, usage and sort view: scoped local witness

Product 75cce1dc22a832280f0993c3325caf7aeddb13a3; strengthened QA
89a77da59496b06a32c7c0debd221b3bbc9643d1; exact held witness
7e83acaf8ec8dd82426504e0a41a3febaf09638d.

Observed once under the existing owner resource guard, chunk 505d4e:
EXIT0, elapsed 0.612 seconds, status passed, childExit=0,
sixNamedChecksPassed=true, guardEvidence=null. ownedGroupGone,
ownedTempMarkerAbsent and ownedTempRemoved were all true.

Exact feature and witness source SHA-256:
- static/media-bin.js: b058a593f8a1c68635653ae214de119141f3d79250ef56f0519b9daaa09721f9
- static/editor.js: 82ce0b830a780b13be96b1e9104d478376d763fde105663871a61ca5085536e7
- qa/test_media_bin_type_usage_sort.cjs: 324ff02a507014b2760958bad657e694e4778a6df6a2369ba1ce04fd2ab089fe
- qa/guarded_media_bin_views_feature.py: 15026ac3f43bf934b9298efb2f4b1af06a15479bca7a841a6268f92252677475

Six fixed synthetic checks passed: combined folder/name/type/direct
timeline usage filters including detached video audio; stable name and
source-duration sort without stored order mutation; unknown graph usage
fails open for visibility rather than being labeled unused; current
graph after add/remove/restoration; mounted mock DOM controls including
Korean/English selection, disabled unknown usage and project-switch
reset without commit; bounded extraction of the actual pendingProxyIds
function using mocked inputs to preserve original project ordering,
exclude filtered/ready/busy/audio selections, and clear picks on project
switch. The full editor was not executed.

No actual editor bootstrap, media read, physical browser, native
save/reopen, render, MCP or full regression was verified. No evidence
that actual proxy generation or native project persistence was tested.
No Kdenlive parity, core-completion or stable release promotion. This
receipt is historical evidence, not an instruction to repeat the test.
