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
