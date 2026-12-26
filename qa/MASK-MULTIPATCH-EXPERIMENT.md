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

## Guarded native synthetic HTTP acceptance candidate (not executed)

An additional source-only actual-proof harness at exact product commit
6a0256775bd3146001ff08abeaec0d17b534fff7 prepares three independent,
fixed 192×144 six-frame/6fps one-second synthetic textured ellipse
videos from procedural luma fields with distinct source seeds. Translation
has known (2i,i) pixel displacement; the partial-occlusion case has
known (1.25i,.75i) translation, 1.2i degrees and 1+.022i scale, plus a
moving independently specified rectangle after sample 2. Complete
occlusion covers the target and background from sample 3. These bytes
are authored independently of the tracker; synthetic only, no user,
public animal or private media, and no model. Bounded lossless full-range
H.264 input is independently decoded to confirm exact frame count,
dimensions, FPS, duration and luma within a two-code quantization
tolerance before actual HTTP registration.

The actual fixture will call the unmodified product default translation
route on the clean translation, experimental route on clean and partly
occluded similarity clips, and require all six exact temporal sample
keys and independent known pose tolerance (legacy ≤4 source pixels,
experimental ≤2 pixels, ≤4 degrees, ≤.08 scale; predetermined).
It will save/reopen the partial-occlusion keyframes through the native
project API and require exact equality; complete-occlusion must return
400 at known sample 3 with no keys, no modified registered input or
saved project. All imported MP4 bytes are checked against authored
bytes; no rendered alpha/browser/Adobe/MCP/real-camera claim.

Guard uses the unchanged prior guarded hidden-PSD owned process group
and positioned-mask resource/idle checkpoint helpers, no threshold
change; exact 75-second wall and existing 64KiB output cap, nice 15,
owner-only private stage, no ordinary launched app or live user
project. Browser is not involved. The actual server binds OS-assigned
ephemeral 127.0.0.1 high port only (49152–65535, never live 8768);
fixture and separately spawned server/child verify inherited strict
loopback-only policy. Exact 416 source files, policy SHA256
9988d55bcfc6aa31054c514fb299ede34c952bd90b67475c5a64d9c2107a28d5
and existing resolved Python, FFmpeg, FFprobe, sandbox-exec and nice
executable bytes/size/path/mode are pinned, not a full independently
certified dynamic-library closure. No alternate runtime/download or
fallback if identity/resource/policy checks fail. Evidence parser
accepts only closed fields and stage sequence. Parent and child
cleanup must be verified before success; no retries on resource
deferral. Source-only pure author/pose oracle, exact pin check,
closed diagnostic/refusal 3/3 tests passed. No actual server, FFmpeg,
FFprobe, network or browser process, no real animal case and no push
occurred here. Real held-out animal data remains a separate lane,
not a tuning source for the synthetic fixture.

### Actual synthetic HTTP first attempt and diagnostic-only follow-up

The first actual guarded attempt at 6ce33f215c383bac032f24faf6d971f88af518b7
exited 1 (`fixtureFailed`) in the combined track stage. Policy, author,
server and imports stages were entered; a mask-track call expecting 200
returned 400. There was no guard evidence; owned session and marker
cleanup were confirmed. That result does not identify which of the
three tracking calls refused, and does not prove the feature.

This diagnostic-only follow-up uses exactly the same authored fixtures,
requests, acceptance criteria, product bytes, runtime identities,
resource gates and network policy. It splits the combined stage into
trackLegacy (unchanged default translation), trackClean (experimental
translation), and trackPartial (experimental partial-occlusion similarity).
For an unexpected JSON 400 only, an exact, bounded response shape can
report trackingFailure with known reason and sample (0–5 or a preflight
null), or errorOnly with a finite pinned error category. Unknown,
malformed, duplicate, oversized, or keys-bearing responses are marked
unclassified with noKeys false (no claim that keys were absent).
Actual error text, body, IDs or paths are never emitted. A valid
diagnostic remains a failure and cannot produce proof. Pure closed
diagnostic and exact pin tests pass (4/4 overall). No retry, actual
media/server execution or push has been performed for this change.

### Second actual diagnostic and separate comparison candidate

The actual guarded diagnostic at c674e8406aa526eeab2743e4bb600ae6f12202d2
exited 1: unchanged **default legacy translation** refused sample 1
(HTTP400, weakMatch, noKeys true). It had not reached experimental
clean or partial tracking, so neither new route had been verified.

A separate explicit guard `--compare` mode retains the original
acceptance mode unchanged. Same exact three synthetic clips, encoded
and independently decoded, same four HTTP requests and independent
six-sample pose checks, same 75-second wall and resource/ownership/
loopback/runtime guards. Independently observe all four calls (legacy
clean, experimental clean, experimental partial, experimental complete
occlusion) even if a preceding call returns a bounded refusal or fails
the unchanged pose oracle. Every completed observation requires
registered data inventory equality, emits only closed fields; a state
change/guard/transport failure still stops, never retries. A partial
pose must pass the original six-key, time and pose check before any
save; all four calls occur before that optional save. Thus complete
occlusion inventory is checked before project creation, not against
a saved project in this comparison. Conditional save/reopen uses the
same exact keys and project equality oracle. If it fails, completed
tracking observations remain separate.

This mode emits `comparisonComplete` only for diagnostic completion,
not feature acceptance; `proof` is always null and
`fullAcceptanceProof` always false, even if all four cases match their
criteria. No claim of legacy pass from its known prior failure or
real camera/browser/render/MCP/QA completion. Pure mocked independent
request/order, skip-save, mutation abort, closed evidence and exact
pin tests passed 5/5; no actual execution or push.

### Actual independent comparison (not full acceptance)

Exact comparison commit 459931034eb7cfb684af9c132068ee3dbe30986d,
actual parent session 7025, exit 0 with comparisonComplete:

- Default legacy clean translation: HTTP 400, weakMatch at sample 1,
  no keys; it did not pass.
- Experimental clean translation: HTTP 200, poseAccepted. All six
  samples met the unchanged independent time, position, angle and
  scale acceptance criteria.
- Experimental partial-occlusion translation/rotation/scale: HTTP 400,
  weakMatch at sample 3, no keys; not solved.
- Experimental complete-occlusion case: HTTP 400, expected weakMatch
  at sample 3, no keys.

All four observations confirmed the registered data inventory unchanged.
Three independently decoded source clips, 18 independent frames;
kernel loopback and owned group/temporary cleanup verified. Native
save/reopen was skipped because the partial-similarity case did not
produce verified poses. This was a genuine bounded synthetic clean
comparison improvement over the old tracker, with a correct complete
occlusion refusal, not full acceptance or proof of partial occlusion,
real camera, browser, render, MCP or QA completion. Diagnostic
completion is not feature completion.
