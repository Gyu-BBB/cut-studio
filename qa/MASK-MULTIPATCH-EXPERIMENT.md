# MSK-05 separate experimental multiple-region tracker (source candidate)

Base exact v0.191 source dfd977b4bfefad94fe4e7270755e9c8af6174179.
The existing translation and rotation/scale paths remain unchanged, with no
automatically retried rejected legacy tracker. Previously observed eight
external public animal clips: three accepted, five refused; baseline and
alternate phase results identical. The later higher-native-grid second
case also refused both origins (ambiguous at sample 4, weakMatch at sample
7). Those observations motivate a different correspondence model, not
looser quality thresholds or another higher-detail retry. No external
sample has been loaded or evaluated in this worktree.

New explicit experimental inspector button (Korean default, English
translation), request mode `multiPatchSimilarity`, rectangle/ellipse
video mask only. Uses the same successful-path mask key/similarity format
and existing failure behavior; no new data-loss fallback. The legacy
button and route branches stay untouched. A failed experiment never
publishes partial/guessed track keys. Actual browser, render, MCP and
real-camera acceptance are not yet verified.

## Model

* Fixed native-bounded grayscale grid, no pixel upsampling, maximum
  192×384, 36 frames at 6fps, 0.67–6s. Bounded existing FFmpeg adapter only;
  no executable/model download, arbitrary path, or new dependency.
* Up to seven independent patches (centre and six ring anchors fully
  inside the selected ellipse). Maintain original normalized reference
  data without template update or self-reinforcing drift. Initial
  per-patch standard deviation ≥12, matching variance ≥36 per pixel.
* Each patch searches a bounded 21×21 displacement window around the
  previously accepted transformed centre, preserving fractional sample
  phase. Correlation ≥.78, uniqueness margin ≥.08 if another candidate
  beyond five pixels exceeds .70. These are stronger per-patch match
  gates than the old single-template similarity gate (.74/.055/.70).
* Independently match the surviving patches, fit hypotheses from every
  sufficiently separated pair, require at least four / two-thirds of
  original textured anchors including 2-D spatial distribution; 1.75
  pixel inlier residual. Least-squares similarity refines each supported
  model. Equally supported physically different solutions refuse. Final
  transformed patch re-score must independently retain the same minimum
  and spatial coverage. Per-frame position, angle and scale changes
  remain bounded. Missing/occluded patches are not positive evidence,
  and full occlusion, ambiguity or weak consensus refuses the entire
  operation instead of extrapolating. No camera-motion-vs-target-motion
  inference when features are absent, nor nonrigid deformation guarantee.

## Independent synthetic acceptance (pure only)

Fixed input textures use seed 101 / 202 and separately rendered affine
geometry (not tracker output). Six frames of known translation with and
without a specified independently moving occlusion rectangle, and small
combined rotation/scale/translation, match known centres/angles/scales
within explicit tolerances. Entire occlusion and independent scene cut
refuse at their ground-truth transition; flat seed, edge/undersized seed,
collinear support and repetitive ambiguous patch fail closed. Pure
preflight proves unsupported geometry never invokes decode. Static tests
check the opt-in API/UI/locale and unchanged legacy similarity preflight.
No native FFmpeg, browser, runtime, camera or public animal clip was
executed in this source-only development.

Next independent evaluation (not run): freeze commit, same previously
sealed eight public animal cases and the separately inspected higher-grid
case for comparison, *plus* fresh untouched public animal clips with
independent annotations. Record accepted frame count, center and pose
error, refusal reasons, runtime, and normal/no-target false positives;
test translation/legacy/experimental separately with same frame origins
and without changing fixed thresholds or cherry-picking. Only an actual
independent real-camera and end-to-end editor/render verification can
promote the corresponding feature's remaining acceptance. Do not change
the workbook completion/MCP status or call this a production-quality
tracker based on these pure synthetic results.

## Terminal coverage and bounded experimental work

A source review identified the risk of accepting a decoder's four returned
frames for a requested six-second interval. The experimental adapter and
pure analyzer now each require exactly ceil(duration × 6) complete frames
(up to 36). A truncated or missing terminal sample refuses the entire
operation before analysis; no last accepted pose is held across an
unobserved tail. No change to legacy frame-count behavior.

Only the experimental adapter acquires a new nonblocking one-analysis gate.
Busy requests refuse before decode; all success, decode failure, timeout
and analysis refusal paths release it in finally. Decode remains bounded
by the existing 25-second subprocess timeout, total call deadline is
30 monotonic seconds, and the pure analysis deadline is restricted to at
most 12 seconds within that total. Every patch evaluation charges its
actual bounded sample-point count (<=81) and checks the monotonic
deadline; every pair hypothesis charges work and checks the deadline;
each frame and final return also checks. Hard per-call maximum is nine
million charged patch-samples/work units; the bounded worst-case
7×441×81×35 plus initial/final evaluations and hypotheses fits the cap.
An exhausted count or time limit raises a whole-operation failure, never
a partial track. Busy and limit errors have explicit localized messages.
No tracking confidence/consensus gates changed.

Pure tests now additionally refuse six seconds/four frames, six
seconds/35 frames and one-second/missing final sample; assert no patch
or analyzer runs for truncated data. Synthetic mock decoder and
monotonic clock verify inner budget refusal, timeout, busy gate no-decode
behavior and gate release after budget/decoder refusal. All nine scoped
tests (including unchanged legacy preflight) pass; no actual decoder,
camera, browser or model was invoked.
