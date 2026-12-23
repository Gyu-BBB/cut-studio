# MED-10 — real variable-frame-rate phone source: opt-in range proof

This is a bounded, isolated app check on a licensed external **camera recording**.
It is not a complete MED-10 acceptance or a proof of the physical capture clock.
No video, audio, contact-sheet images or other source-derived footage are stored
in the repository. Do not put the licensed source in the editor's source tree.

## Pinned source and attribution

- CaryX AI. *CaryX Everyday Ego (sample dataset)*, 2026, [dataset](https://huggingface.co/datasets/CaryxAI/everyday-activities-ego-raw).
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode), [producer license and exact release scope](https://huggingface.co/datasets/CaryxAI/everyday-activities-ego-raw/raw/b91f4aaeff8c354411ce3882b993bcdd4869ffa8/LICENSE).
- [Pinned EA1-0019.mp4](https://huggingface.co/datasets/CaryxAI/everyday-activities-ego-raw/resolve/b91f4aaeff8c354411ce3882b993bcdd4869ffa8/clips/EA1-0019.mp4), 750,139,657 bytes.
- SHA-256 `2d6f2319d2de9eeaeec3f0b2bb8bb605baf4d5a33e437ad1174eb5bb12ac6ead`.
- Dataset index identifies realme RMX3941, 1920×1080, 430.7s, a kitchen preparation recording. The producer states the collected camera video and phone AAC streams were copied into a new MP4 without re-encoding; tags were stripped except MP4 defaults/rotation. Thus the released file preserves the recorded streams but is not a byte-identical original camera container. The producer labels are machine-generated, not physical synchronization truth.

Acquire the above licensed file separately only if wanted and store it in a
private folder outside the checkout. This script **never downloads** the file;
it requires a local absolute path and rejects all other bytes by size/SHA.
Allowance: ~0.70GiB for source, additional private copy plus temporary upload
and tiny outputs; reserve at least 6GiB free. Do not run alongside heavy jobs.
The app/Chrome browser launch is isolated, private and loopback-only. A streaming
upload goes through the normal app asset-registration API (not browser file
picker), to avoid large intercepted browser upload buffers. The actual browser
opens the registered original (no transcoded preview) and seeks in its source
panel. Three eight-frame app MP4 outputs are decoded, not a full-length render.

```sh
python3 -B -m unittest qa.test_independent_mp4_clock
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 19 node \
  qa/check_real_phone_vfr_ranges.cjs /absolute/private/path/EA1-0019.mp4
```

## Independent timing and output comparison

The small independent MP4 parser reads bounded `moov/trak/mdia/minf/stbl`
`stts`, optional signed/unsigned `ctts`, and `elst` tables. It expands decode
samples, sorts presentation ticks, and applies edit lists without the editor
or FFmpeg. Tiny synthetic-box tests verify signed composition offsets,
presentation reordering, empty edit and unequal frame intervals. This is a
scope-limited QA parser, not a general-purpose MP4 validator.

Pinned source metadata: movie timescale 720000, duration 310125888 ticks
(430.7304s). Video timescale 90000, 12,731 frames, initial empty edit 30ms,
duration 430.7004s. Mono AAC 48000Hz, start 0, 20,188 packets of 1024 samples,
duration 430.677333s. There are seven video intervals exceeding 60ms, from
54.614888889–54.730666667s through 382.345888889–382.461700000s; longest
149.555556ms. No full decode is required to establish these clocks.

Observed on an isolated Mac mini M1 checkout (3525c0d):

| Selected source start (s) | Native browser held source PTS (s) | Closest source frames in 8-frame output | Mono PCM reference/result samples | Peak normalized correlation at 4-sample lag grid |
|---:|---:|---:|---:|---:|
| 54.700000000 | 54.614889 | 8/8 | 12800/12800 | 0.999720, lag 0 |
| 218.566666667 | 218.480789 | 8/8 | 12800/12800 | 0.999834, lag 0 |
| 382.433333333 | 382.345889 | 8/8 | 12800/12800 | 0.999308, lag 0 |

The browser source-frame timestamp differs from independent expectations by
less than two microseconds (observed about 0.111 microseconds). Early-to-late
range-start span is 327.733s. The middle output repeats the prior source frame
twice, as required by the gap. For each output frame, its 32×18 grayscale
comparison against nine nearby independently indexed source frames (±4)
selected the expected frame, with observed MSE about 2.59–3.72 (8-bit scale).
This measures frame choice, not pixel-identical color/scale/codec parity.
Audio reference is bounded accurate seek and mono PCM decode of the released
source; correlation searches ±1600 samples in steps of four, not exact
sample-level bit equality. Source SHA after app registration and after all
tests remains unchanged. Browser page errors were absent; connection resets
from normal browser range-seek cancellation occurred on the isolated server.

### Remaining acceptance gap

In a source-only pass before opening the app, the overhead knife/board
recording showed candidate audio impulses around 122.99, 123.71,
241.46/241.82, 420.31/420.74/421.19 and 423.93/424.63s. An overhead view
cannot independently resolve physical contact depth, and the early hand
occludes the contact. No human verified frame-precise contact labels,
separate hardware/reference clock or external A/V ground truth was available.
These candidates are deliberately **not** treated as synchronization truth.
The verified comparison is output-to-native-source timestamps and recorded
audio across separated windows, not a claim of correct physical sensor
synchrony or continuous full 7-minute output/proxy/playback. Keep MED-10
partial/revalidation-needed.

## Opt-in continuous 315-second acceptance candidate (not yet executed)

The worksheet's five-minute edited sample and end-of-program one-frame A/V
limit can be assessed independently of a physical-camera synchronization
claim. This additional test deliberately creates one **uninterrupted native
720p30 H.264/AAC export**, not three isolated short exports. It uses the
same pinned private EA1-0019 file; no new acquisition or source media is
included. Four hard cuts use source intervals 15–95s,
218.566667–298.566667s, 120–200s, and 340–415s, in that order, at program
times 0, 80, 160, and 240s. Total is 315s (9,450 output frames). The
second cut starts in a previously measured long VFR hold; two additional
interior video windows sample the source gaps around 54.7 and 382.433s.

```sh
node --test qa/test_real_phone_vfr_continuous_plan.cjs
node qa/check_real_phone_vfr_continuous.cjs --plan
# Only when owner-authorized and the M1/16GiB host is idle:
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 19 node \
  qa/check_real_phone_vfr_continuous.cjs --full /absolute/private/path/EA1-0019.mp4
```

The first two commands only test/print the fixed plan and arithmetic, do
not open the real source, and never start a renderer. The full command
requires explicit file path, original byte length and SHA, and uses an
isolated Finder/Seatbelt launch, reject-only Chrome network proxy and
private data store. It streams native bytes to the regular import API,
verifies the staged copy, saves/reopens the four-cut project in Chrome,
then requests native full timeline export through the app render API.
No edits or exports go to the live owner projects.

Quiet launch requires three valid checks, ≥90s idle, ≥65% system memory
free, no separate FFmpeg/FFprobe process, ≤200% CPU outside the tree,
nice ≥12, and ≥6GiB free scratch (source copy plus isolated output/scratch
and browser). While running, use the same shared QA03 exclusivity lease
and cooldown, ≥15s idle, ≥45% memory free, ≤4500MiB process-tree RSS,
≤768MiB render scratch/final output bytes, ≥6GiB free storage, and the
same outside-worker/CPU/nice constraints. Gates are fail-closed and
checked approximately each second during the native job and bounded
verification subprocesses. Native export is capped at 20 minutes;
allow an idle maintenance window of up to about 25 minutes (not a
measured render estimate). On deferral cancel the isolated native job,
clean temporary workspace, and do not automatically retry. A failed
render or cleanup is not a pass.

The independent ISO BMFF parser verifies **all 9450** output presentation
timestamps on the exact 30fps program grid, and validates duration/end
and audio track duration/start. A bounded decoded picture comparison
uses 8 frames before and after each cut (plus program beginning/end and
two gap interiors: 80 decoded frames total), against the source PTS
predecessor and ±4 nearby original frames. It requires MSE ≤8 against
the expected frame and nearest source time within one frame. PCM
reference/output comparisons use the corresponding one-second windows
at each cut side and beginning/end (8 windows), 48kHz mono, normalized
correlation >0.95, best lag within ±1,600 samples, and the relative error
between audio lag and signed video match within one program frame.
These are conservative thresholds fixed before execution; ambiguous
matches or failures must be reported, not tuned to pass.

This driver provides source-clock and output preservation evidence, not
absolute capture sensor synchronization, physical contact truth, a
continuous real-time UI playback test, or a decode of every output pixel.
It has **not yet completed the full native render**. A successful
source-clock comparison would address the worksheet's specific
continuous-edited-program criteria only; do not claim an acceptance
result until the full opt-in run passes.

### 2026-12-23 continuous native acceptance result

Actual opt-in run on Apple M1 16 GiB, the same pinned CC BY 4.0 source
and isolated loopback native application; exit status 0. 315 seconds,
4 deliberately nonsequential source cuts, 720p30 H.264 + AAC. Independent
container tables verified all 9,450 exact contiguous output video PTS;
10 windows (80 picture signatures), including both sides of the three
cuts, first/last frames and two interior VFR gaps, all matched the expected
source timestamp (maximum source video timing error 0 s). Eight one-second
PCM comparisons around the same cut/edge windows showed maximum lag 0
samples and minimum correlation 0.9992598908291073. Maximum measured
relative edge A/V timing error 0 s (required ≤ 1 frame). Source hash stayed
unchanged. Native 5-minute-plus output cut/relative A/V preservation
worksheet criterion is satisfied. This does not prove the original physical
capture sync or every output pixel/audio sample; all output PTS and sampled
windows were tested, not a full decoded-pixel comparison. No original
footage or output is redistributed.
