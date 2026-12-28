# KDL-CUT-12: explicit ordinary timed source target
The source monitor now offers a separate Insert/Overwrite target selector.
It initially selects the compatible active track, otherwise leaves the
choice empty. Changing the selector does not activate a timeline track,
change the project, or edit history. The existing atomic edit will select
its inserted clip only after success. Regular Add and three-point controls
retain their existing independent behavior.
The selected ID, source identity, project object, revision and live track
eligibility are revalidated before editing. Ordinary audio/video only;
locked, caption, PSD and matte/adjustment/multicam tracks are excluded.
Project-level brightness/invert/posterize (v1/v2) and RGB (v3) recipes
exclude both owner and all targets even when disabled; malformed recipe or
matte routes fail closed. Special still-working-color projects are excluded.
No new persisted project field, source mutation or fallback destination.
Pure source-target and exact frame-plan assertions are prepared; real
source monitor keyboard/focus, save/reopen/output and UI integration still
require guarded local validation. This is not multi-track activation or full
Kdenlive parity, MCP or complete acceptance.
