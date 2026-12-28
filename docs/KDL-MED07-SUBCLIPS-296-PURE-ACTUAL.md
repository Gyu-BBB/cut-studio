# KDL-MED07 / KUX-36 named source ranges — fixed pure witness

Status: passed for the isolated pure helper suite only (actual Python
execution, not application/native HTTP execution).

Held candidate `7e523297ddf4d74e77388e703e91cad7765560f4`
tested product `bfa448ba2412f650a2e27f00881f043363127e39`.
Execution receipt chunk `adc146`: exit 0, child exit 0, all three named
tests passed, invariant and stage sequence true, owned group gone,
owned temporary marker absent, owned temporary directory removed.
Actual FFmpeg, actual runtime, editor, native save/reopen, render,
browser and MCP were not exercised. No user media was read.

Pinned source:
- Product `subclips.py`: `620e18680015e40a855acc548b63966cd6a3a76342d7f5c543b324615e4179c1`.
- Product `clip_groups.py`: `828443e28bf6f37b8b852a27a13a20f85c41200b0e1457c59b0f1104214f59e9`.
- Held `qa/test_subclips.py`: `8cca3e0cb95b53b67efdfafd07eefd30d45fd98444fe8ceb17325f6dbd123b50`.
- Held `qa/guarded_subclips.py`: `defeac19b8fcfed41ae8636760bd50ea870cf2961f6c27623aaec9942ec9e5d0`.

Three named tests:
1. `SubclipQA.test_ranges`: two Korean/English named half-open ranges
   at 24/25/30/50/60 fps; normalized rows and source frame counts exact,
   insertion arithmetic correct, inputs unchanged.
2. `SubclipQA.test_refuse_stale`: stale source and raw registry digests,
   frame count, FPS and asset ID refuse; invalid bounds, boolean, name,
   extra field, missing asset, duplicate name/ID refuse.
3. `SubclipQA.test_native_scope`: strict ordinary v3 raw presence scope
   with version/schema/group/adjustment/track/clip restrictions and
   revision digest sensitive to subclip metadata.

The witness uses captured helper source and a fail-closed stub for
native registry/probe I/O; no actual source registration, insertion
through the application, browser search/reinsert, or UI behavior was
verified. The separately held native HTTP candidate
`91bafbe189b61d682309fd4cc5cb7f4a05d44389` remains NOT RUN as of this
receipt (four distinct synthetic CFR source centers, sampled output
identity); its own exact guard and oracle are required before
runtime integration. This receipt does not integrate runtime source
into the combined developer or canonical branches. KDL-MED07/KUX-36
remain scoped supplemental evidence; no core or supplemental
completion count is changed.
