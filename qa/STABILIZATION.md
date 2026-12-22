# FX-15: Stabilize a short shot
Select a video clip, then **Analyze and stabilize** in its inspector. The source and project must share an integer 24, 25 or 30 fps as reported by the source probe, and the selected clip must be normal speed, 0.5–2 seconds. Analysis estimates each frame's translation against the first using normalized luminance appearance on a 120×72 plane. When a match is ambiguous, has low texture, exceeds the bounded motion search, or a cut is suspected, the app rejects it without applying anything. Split the shot and retry. The UI shows the added common safe crop per side. It is calculated from the largest correction plus a border guard, then resized to the original source plane; no black-fill/alpha padding is introduced by the stabilization itself. Existing timeline transforms and rigid masks remain editable in stabilized coordinates. Original media/audio is untouched.

This is fixed-reference camera translation, not pan-preserving stabilization, rotation, rolling shutter, perspective estimation, or an independent VFR detector. It is intended for a brief shot with a stable background; central moving foreground can weaken analysis. No edit interchange representation is provided (MP4/compatible composite outputs remain available). Use **Clear stabilization** before trimming, splitting, replacing, or retiming the analyzed segment.

`node qa/test_stabilization_browser.cjs` measures the RMS center variation of a colored marker on six rendered frames before and after applying the native setting, plus six real Mac Chrome seeks, samples full-alpha guard borders, verifies native re-open and clear, and checks that an actual abrupt synthetic scene change returns a warning before mutation.

## Local MCP: one approved native stabilization copy (FX-15 partial)

`--approve-native-stabilization SOURCE_ID CLIP_ID TRACK_ID REVISION
SOURCE_SHA256` exposes only the additional
`apply_approved_native_stabilization` tool. The exact clip, track,
revision and content digest are required. It pins owner-private local
directories, stages only the selected registered MP4 under a generated
temporary filename, checks the original registration and SHA-256, and
re-verifies the safelisted H.264 MP4 and contiguous packet clock before
the native analyzer. Caller-controlled paths and decoder options are
not accepted. Source media and sidecar must remain unchanged up to
publication; the original project is never overwritten. A successful
approval writes one private project with the native stabilization data.
The receipt gives only bounded offsets in the 120×72 analysis plane,
not frames, a local path, or the source hash.

This mode accepts one ordinary plain silent H.264 SDR video clip/source,
at native matched 24/25/30 fps, 0.5–2 seconds, and at most 640×360 and
2 MiB. No other tracks/clips, preexisting effects, masks, stabilization,
transform, retiming, or derivative sources are allowed. It estimates
only fixed-reference translation, not an audio feature or a
rotation/rolling-shutter correction. Verify actual user results
separately; this proof uses generated geometric calibration footage.

Official SDK tests cover missing/invalid sources, wrong approval,
stale revision and replay. Mac Chrome used a generated 240×144,
24 fps, 18-frame textured calibration image with known shifts, and
tested wrong-digest refusal first. Native UI analysis and MCP gave
identical saved offset lists and six full decoded PNG frame hashes.
Center jitter RMS on those six frames fell from 29.275 px to 0 px;
Chrome preview measured 23.917 px to 0 px separately. The original
saved project, registered MP4 and sidecar stayed byte-identical.
