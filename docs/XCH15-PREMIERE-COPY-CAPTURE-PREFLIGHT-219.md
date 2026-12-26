# XCH-15 exact before-edit capture checkpoint (source only)

The existing independent synthetic Premiere acceptance kit checks the
original capture before Save As and four captures after the completed
manual test. This separate owner-approved data-only MCP checkpoint checks
the two before-edit captures at the intermediate stage, before the
operator trims the copied sequence. Both must match the same existing
fixed synthetic 1280x720 30fps, two-source three-cut oracle. Valid but
different metadata produces false per-side/result booleans; malformed or
unsupported input is refused. The strict matching oracle is extracted
unchanged from qa/premiere_host_acceptance.py and shared by both paths;
the earlier file-baseline and after-reopen verifier remain unchanged.

The mode is exclusive and requires local operator startup:
`--approve-premiere-copy-capture STAGED_TOKEN PAIR_SHA256`.
The approved single private stage is `TOKEN.json`, exact SHA256,
regular owner-private file under the existing staged read boundary.
The exact JSON fields are schema
`cut-studio-premiere-copy-before-edit-pair-v1`,
`originalBeforeBase64`, `copyBeforeEditBase64` (canonical base64
of exact captured UTF-8 UXP picture-cut JSON bytes, max64KiB per capture),
pair max192KiB. No paths in arguments, no project/native/media file
read, no output files, no edit or authorization. The result contains
only fixed metadata check booleans and explicit false host/file identity/
native format/media/path/edit flags. An equal pair is not proof of
distinct file identity or genuine host capture; the operator must still
manually confirm the active copy and all documented acceptance steps.
The project/cut effect exclusions are unchanged. No actual Adobe host
or MCP SDK run; no actual .prproj reverse-save or imported media.

This source candidate is listed in the capability catalog for exact
startup and is deliberately not promoted to verified feature routing
or workbook status. XCH-15 and PST-04 remain unlinked in the verified
feature index pending appropriate future host/SDK evidence. PST-04
manual native opacity handoff exists but native .prfpset generation
has no verified on-disk serialization/mapping contract, so no new
preset writer or redundant static route was added.

The exact capture approval uses a dedicated early-return server branch
before shared ordinary project tool registration. Only the one capture
checkpoint is registered; list_projects, get_timeline and every other
ordinary tool are unavailable in this mode even though the stage boundary
inherits the normal store. A pure AST/control-flow regression and an
executed synthetic recorder (no MCP SDK) confirm the sole tool, exact
read-only flags, fixed instructions and wrong-store refusal.
