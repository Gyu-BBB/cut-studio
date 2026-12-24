# QA-03 — 50-source editing and scoped 4K output

Run on the isolated editor with Mac Chrome and FFmpeg:

    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/benchmark_media_volume.cjs

The benchmark uses the same media picker, timeline placement, save, reload, playback
and range export UI paths a person uses, in a new Chrome profile and loopback-only
app store. It creates 50 separate 12-second, 320×180, 30 fps H.264 + AAC clips
with alternating colors and unique tones (combined size 6.0 MB). It verifies exact
600-second editing geometry at 3840×2160/30 fps, verifies all asset references and
boundaries before and after reopening, and checks a decoded H.264/AAC 4K 15-frame
range across the first cut with different colors either side.

## Baseline: Apple M1, 16 GiB, Chrome 159, public 0.45.0

| Measurement | Observed |
| --- | ---: |
| Browser upload of 50 sources (five batches) | 3.47 s |
| Place 50 consecutive clips and save | 3.02 s |
| Reload/editor DOM hydrated with 50 cards and clips | 155 ms |
| One-second playback probes at first, middle and last sources | 0 decoder drops / 91 total decoder frames |
| Browser errors / HTTP API errors | 0 / 0 |
| First-cut 4K range until download link | 19.99 s |
| Minimum sampled system free-memory percentage | 61% |
| Peak sampled process-tree RSS sum | 3,771 MiB |

Single run, not an SLA. The memory samples are one second apart; RSS is not
physical RAM usage (shared pages can be counted twice), and the system-wide
free percentage includes activity outside the benchmark. Chrome decoder
statistics do not measure canvas presentation or prove continuous playback.
Reload is on the same running server and is not cold startup.

## Outstanding range-render scaling

An exploratory run on the same exact edit asked for roughly 299.75–300.25 s
instead of the first cut. It was manually stopped after more than 35 seconds
while the isolated FFmpeg process was still active at about 3.0 GiB RSS; it
did not produce a verified output. The current renderer filters disjoint
clips out of the input list but renders at global timeline timestamps and
trims at the end; those observations are consistent with prefix rendering.
The routine above intentionally does not repeat that costly probe.

This is partial QA-03 evidence only: sources are light synthetic clips, not
50 camera masters; playback was sampled, not continuous; and neither an
end-to-end 10-minute 4K export nor a resource-limited late 4K range export
has passed on this 50-source edit. The separate one-source OUT-04 long
benchmark covers a different workload. No comparison to Kdenlive is implied.

## 50-source preview cache regression (baseline public 0.68.0 and bounded cache)

After opening the same isolated 600s 4K project, this mode visits each source
at +3s, then revisits the first/middle/last. It waits for a decoded video at
the requested time and the actual preview canvas to show the expected source.
The benchmark tracks native media elements with weak references so its probe
does not retain released GPU/decode resources. The bounded preview engine
preserves all sources active in the current scene and at most eight recently
used *idle* video/audio players; this is not a cap on the number of visible
layer inputs or image resources. Reopening an evicted player reinitializes
its decode/audio route naturally. Still snapshots and render jobs use their
existing paths.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 10 node qa/benchmark_media_volume.cjs --scrub-cache
```

On the prior engine, applying only the harness changes and setting
`CUT_STUDIO_QA_IDLE_BUDGET=50` reproduces the unbounded baseline. The new default
requires no more than nine attached players for this non-overlapping timeline.

| Same M1/16GB and Chrome 159, one run each | Baseline | Bounded |
| --- | ---: | ---: |
| Max / last attached original preview players, 53 seeks | 50 / 50 | 9 / 9 |
| Median / p95 settled preview, including 4K canvas sample | 79 / 89 ms | 80 / 103 ms |
| Sampled decoder drops / frames, three 1-second windows | 0 / 91 | 0 / 91 |
| Browser / HTTP API errors | 0 / 0 | 0 / 0 |
| Whole-test process-tree peak sampled RSS, including export | 4,526 MiB | 3,888 MiB |
| Minimum sampled system-wide free percentage | 68% | 67% |

All 53 settled center RGB samples were exactly equal. First-cut 15-frame 4K
30fps H.264/AAC outputs matched decoded video/PCM and timestamps exactly:
SHA-256 over FFmpeg `framemd5`
`6aca0ad98c4b24647abd8cf1010c421e1e05fdd967241fdae96ce58b758c8e41`.
The single-run RSS difference is not physical RAM or a guaranteed saving;
the render dominated peak measurements and the visits show that far
revisits can be colder. The output equality check covers only the benchmarked
cut. This is not a 50-camera-master, continuous playback, complex composite
or full 10-minute 4K export acceptance.

## Bounded multi-minute 4K gate

On a quiet Mac, opt in with:

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/benchmark_media_volume.cjs --long-4k
```

The existing 50-source/600-second project is created and reopened in an
isolated browser/server. The harness sends click events to each real timeline
add control, so off-screen scrolling or sticky controls cannot click the wrong
element in headless Chrome. The save POST and all 50 clip spans are verified.
Via the actual 4K export format dialog, select hardware-required HEVC and
render **288–408 s** (ten different synthetic sources, 120 seconds). Independent
loopback HTTP polls have short timeouts and use the returned job ID. Original
preview content, live projects and application servers are not touched.

Before the run and before submission, require at least 55% sampled system-wide
free memory and no other visible FFmpeg/FFprobe process. During the render and
decode polls, stop on under 40% free, over 5,500 MiB summed child-process RSS,
or another FFmpeg/FFprobe job. Limit rendering to 300 s and each verification
decode to 120 s. The server writes into a private temporary directory and the
gate cancels if its in-progress output exceeds 256 MiB. A normal cancellation
is sent only to the isolated job; if the local cancellation call is unavailable,
the benchmark terminates media processes parented by its isolated server.
These are sampled, cooperative boundaries, not OS quotas or a machine SLA.

Verify the output uses HEVC VideoToolbox with software fallback disabled,
3840×2160/30fps for 120s with AAC, and records the expected range-prefix parity
path. Decode every frame with `-xerror` and compare its native center patch
against the 10 segment colors (all 9 cut boundaries). Decode audio and compare
the expected unique tone with both neighboring frequencies at offsets
0.5, 6 and 11.5 seconds within every segment. This gate does not test audio
dropouts at other instants, per-pixel fidelity, long camera media, or the full
600-second output in one file.

### 0.72.0 M1/16 GiB measurement

- 50 synthesized A/V sources (6,044,391 bytes) imported in 3,158 ms; placed
  and saved in 1,926 ms; reloaded in 119 ms. 0 dropped in 90 sampled decoder
  frames at first/middle/last preview positions.
- 120-second range finished in **179,479 ms**, 5,537,516 output bytes,
  hardware-required HEVC + AAC; 8,280 idle prefix frames skipped. At the
  90% progress sample, summed process-tree RSS was 4,367 MiB and system-wide
  free percentage was 69%; no resource guard tripped. This was not a measured
  worst-case physical-memory peak.
- All 3,600 video frames fully decoded and matched their respective native
  center color, including each of 9 cut boundaries. Audio decoded to exactly
  5,760,000 mono PCM samples and all 30 window/frequency checks passed
  (490–580 Hz, 10 Hz spacing).
- The first audio oracle used a 0.25 s rectangular window: a coherent 490 Hz
  signal leaked into the ±10 Hz comparators and was rejected at expected
  magnitude 2982.77 vs 380.96. Rechecking the **same saved synthetic output**
  with corrected 0.20 s coherent windows passed; the expensive 4K render was
  not repeated. The committed version uses the corrected oracle.
  `node qa/test_volume_tone_window.cjs` checks its selectivity with independently
  generated known tones. Browser layout, hardware job delivery, and decoded
  video assertions were executed by the original run; the audio confirmation
  was the separate corrected run on its preserved output.

## Whole 10-minute/50-source 4K opt-in (not yet executed)

Only run in a verified quiet Mac session; do not run beside another render
or open it from the normal editor store:

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 14 node qa/benchmark_media_volume.cjs --check-full-4k
PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 14 node qa/benchmark_media_volume.cjs --full-4k
```

The read-only precheck makes no fixtures, starts no server/browser and does
not submit a job. Both commands require three passing quiet observations,
two seconds apart; a failed observation immediately returns
`phase: full_deferred`, actionable reason codes, exit status **75**, and
`retryScheduled: false`. A ready precheck applies only to those observations
and is not a reservation. Do not loop on exit 75. The full variant opens the isolated 50-source, 600s project and clicks the
normal **entire project** output button for 3840×2160 HEVC VideoToolbox 30 fps
with no software fallback, not a selected range or a padded one-source file.
It demands 18,000 exact video packet PTS positions/durations, full native
decoding with checked center colors and 49 cuts, and 150 audio frequency
windows over 50 distinct tones. The scope remains synthetic 320×180 inputs
laid out in a 4K timeline. There is no separate full-resolution 50-camera source
test implied by this path.

Full-run start checks: at least 65% sampled system-wide free memory, idle at
least 90 seconds, no unrelated FFmpeg/FFprobe, no more than 200% summed
outside-process CPU on the eight-core test Mac, 2 GiB free scratch disk and
process niceness at least 12. While rendering/decoding, a one-second gate
stops the isolated workload on less than 45% free memory, less than 15 seconds
of HID idle, over 5,500 MiB of summed isolated RSS, another FFmpeg/FFprobe,
outside CPU above 200%, or output/temporary export over 256 MiB.
The full run also checks resources every five fixture encodes, at each upload
batch, and every ten clip placements. An owner-only temporary lease prevents
two full runs on the same login; an interrupted or failed full invocation
records a five-minute cooldown instead of retrying. If an abrupt kill leaves
the lease active, first verify there is no full session; otherwise keep the
guard closed. The check-only mode never creates the lease or cooldown.
`node --test qa/test_full_4k_resource_gate.cjs` proves the no-work behavior
with synthetic telemetry.
The render cap is 18 minutes and each verification decode cap is 6 minutes;
Control-C stops through the isolated cancel path. The idle/CPU observations are
conservative heuristics, not proof a person is not working or OS-enforced
resource limits. These checks never cancel other processes. Do not increase
the limits to force a run.

On M1/16 GiB, 0.79.0, the explicit dry precheck **stopped before fixtures**:
outside CPU sampled 217%, 351%, 218%, and 277% against the unchanged 200%
ceiling. Free memory was 70–71%, swap was zero, scratch free space 1072 GiB,
idle ~11 minutes, and no outside FFmpeg/FFprobe was active. Based on the
measured earlier 120s render, the 600s render alone was estimated at ~15
minutes, plus verification; the 50-input graph's aggregate memory peak is
unknown and might itself hit the cap. No full 600s HEVC export or replay was
started. The exact 18,000-position packet timing oracle is independently
unit-tested with reordered, duplicate, missing, off-grid and wrong-duration
examples (`node qa/test_volume_tone_window.cjs`). The earlier verified
120s range remains the longest 50-source-project export evidence.


The newer guard's single Mac read-only verification exited 75 on its first
sample (295% outside CPU and an outside media worker, 70% free memory).
No browser, fixture or render started and no retry was scheduled.
Read-only container headers still report the preserved 120-second synthetic
file as 3840×2160 HEVC 30 fps, 3,600 video frames, with 120 seconds of AAC;
this hardware/format check did not decode the output again and is not new
performance or a full 600-second result.

### Manual, quiet one-shot with a separate evidence log

Only after confirming no normal editing, regression runs, or parallel agents
are using the Mac, run this once. The benchmark itself still checks the guard
before any heavy work. A denied precheck does not launch the full phase.

```sh
export PATH=/opt/homebrew/bin:/usr/bin:/bin
log="$(mktemp -t cut-qa03-full)"
if nice -n 14 node qa/benchmark_media_volume.cjs --check-full-4k; then
  nice -n 14 node qa/benchmark_media_volume.cjs --full-4k >"$log" 2>&1
  rc=$?
  node qa/report_media_volume.cjs --log "$log"
  printf 'benchmark exit: %s; log: %s\n' "$rc" "$log"
fi
```

On an explicitly selected preserved 120s file you may run
`node qa/report_media_volume.cjs --prior-120 /path/to/proof-120s.mp4`.
It checks the 3,600 video packet positions/durations as exact native timeline
ticks and reads video/audio headers; it does not decode or re-render.
Historical provenance, wall time, encoder backend and decoded pixel/audio
quality cannot be recovered from a container header. The currently preserved
120s proof recheck independently found all 3,600 ticks, file size 5,537,516
bytes, 3840×2160/30 HEVC and 48 kHz AAC, result explicitly
`metadata-verified` and `fullAccepted:false`.

The new JSONL report reader distinguishes preflight-only readiness, deferral,
incomplete results, verified 120s, and a coherent completed 600s run.
A whole-run report demands hardware-required HEVC, 18,000 exact video
ticks, 49 checked cut boundaries, 150 audio windows across 50 known tones,
the bounded PCM count and a final successful marker. It never upgrades the
120s artifact or a partial run to the 600s acceptance.

### 2026-12-23: Full quiet run reached rendering, safely deferred

On M1/16 GiB, 0.140.0, two successive quiet checks allowed the isolated full 50-source 600s timeline. Import 6.280s, placement/save 2.250s, reload 127ms; sampled playback 0 drops / 91 decoded frames. Native entire-project 4K hardware HEVC export actually started: 10% sampled process-tree RSS 4869 MiB; then 5515 MiB exceeded unchanged 5500 MiB cap (free memory 63%, outside CPU 25%). Guard exited 75 at render stage with isolated-rss. No complete output, decode or full acceptance; 120s proof remains. No immediate retry; optimize renderer memory without increasing limits. Synthetic 320x180 source media only.

### 2026-12-23: source-sized hard-cut graph optimization and new quiet attempt

Narrow certified contiguous full-source neutral 30fps HEVC path concatenates small pre-scale video and exact sample-length audio before one shared compositor and limiter. Other shapes use prior path. A 6-source 720p comparison against old full-range route had identical 180 full decoded RGB/PTS and stereo PCM; sampled direct child FFmpeg peaks 202080 vs 365968 KiB (250ms; not whole-machine memory). Exact fixture preflight separately checked three 12s 320x180 H.264/AAC sources and 50×12s static geometry. Optimized 600s full quiet run imported 50 sources in 6.336s, layout/save 2.200s, reload 126ms, sampled playback 0 drops/91. At render start outside CPU spiked to206% above unchanged 200% guard; isolated RSS2257MiB, free67%, exit75. This is not a completed output or worst-case memory measurement. No thresholds changed or immediate retry; 120s verified evidence alone remains.

### Deferred outside CPU attribution

The quiet/full QA03 and MED10 guards still count **all** CPU outside
their process trees, using the same rounded `otherCpu` total and
200% maximum. No system process or hardware-assisted worker receives an
exemption. For a deferred sample only, `otherCpuBreakdown` groups the
same process observation into fixed allowlisted basename categories
(VideoToolbox decode/encode/service, system media/audio/display/kernel/
launch/indexing, outside media tool) and an aggregate unknown category,
ordered by contribution. Values are percent-CPU rounded to one decimal;
the total gate and original reason codes are unchanged. Unknown process
names, executable paths, command arguments and raw PIDs are never
included in the breakdown; outside media-worker presence is logged
without raw PIDs. A malformed row or mismatch against the gate's
original total marks classification unavailable, not passing.

An encoder-service category can show that CPU was attributed to a
process bearing a familiar executable basename, but does not prove the
process belonged to this export, nor authenticate a hardware XPC worker.
An unknown category cannot identify which app contributed. Earlier
deferred runs recorded only outside totals (e.g. 206% and 233%); they
cannot be retrospectively attributed from these logs. This addition
does not authorize a rerun or change the shared cooldown.

### 2026-12-23 optimized whole-program attempt 3

Actual M1 16 GiB 50 generated sources / 600 seconds; import 6.273 s,
layout and save 2.218 s, reload 128 ms, sampled first/middle/last browser
playback 0 drops in 90 frames. At render guard stopped on outside CPU
233% > 200% (isolated tree RSS 2375 MiB; memory free 68%; no final output).
The previous optimized attempt also deferred on outside CPU. The new
privacy-preserving resource diagnostic records allowlisted system/media CPU
categories and aggregate unknown contribution only on deferred samples;
it keeps the same total CPU guard, threshold, lease and abort. The earlier
samples cannot establish which process caused the spike. 18,000-frame
full-program acceptance is not met.

## Narrow opaque full-frame compositor bypass (small parity proof)

When the existing full native HEVC hard-cut certificate succeeds, all source
color tags (range, matrix, transfer and primaries) are absent, and the input
and project dimensions have exactly the same aspect ratio, the concatenated
opaque decoded image already covers the full canvas. Keep the same bicubic
scale, RGBA conversion, output cadence, encoder and audio path but omit the
no-op alpha mixer and black-canvas overlay. Tagged inputs retain the previous
compositor: an exploratory six-frame BT709 test showed that direct output
would preserve primaries/transfer that the existing overlay does not retain.
Aspect mismatch retains letterboxing and the previous bounded compositor.
All other certification gates and the long-run resource guard are unchanged.

Actual isolated Mac Chrome/native QA with three separate 320×180, 30fps
one-second sources: 720p hardware HEVC full fast-path output vs old range
renderer matched all 90 decoded RGB and YUV frame hashes/PTS, decoded stereo
AAC PCM, and stream/frame color metadata. The 720×720 aspect mismatch, tagged
BT709 three-source full output, and non-neutral opacity case matched their
old range renderer without using the opaque shortcut. Cancellation was
also confirmed. The direct child RSS sampled every 250ms was 94,352 KiB
versus 240,240 KiB for the original range renderer.

A separate one-off same-graph comparison at 720p (three 1s moving test
sources, same bounded concatenate and audio path; only mixer/overlay changed)
recorded FFmpeg maximum RSS 198,737,920 bytes with old bounded compositor
vs 102,465,536 bytes with shortcut, and wall time 1.15s vs 0.67s; decoded
YUV frame/timestamp hashes and PCM hash matched. This is a small single-run
process peak, not 4K or full machine performance, not a bound on outside CPU.

`nice -n 15 python3 -B qa/check_bounded_opaque_benchmark_admission.py` also
generated three exact benchmark-pattern 12-second 320×180 H.264/AAC
sources (red/blue solid colors, 250+10*i Hz audio). The existing media
certificate succeeded, the source color tags were absent, and 3840×2160
graph construction admitted the shortcut. This creates no 4K output, nor
does it prove all 50 actual inputs. The same profile uses strict 16:9
aspect equality at 720p and 4K. Do not relax/loop the existing resource guard.
The 600s full-output acceptance remains deferred.

Targeted tests only:
`python3 -B -m unittest qa.test_bounded_cut_mix`;
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 15 node qa/test_bounded_opaque_canvas_browser.cjs`.

### 2026-12-23 certified opaque compositor attempt 4

After the exact small-output opaque bypass, 50 generated sources imported
in 6.306 s, laid out/saved in 2.232 s, reopened in 129 ms; 0/91 sampled
playback frames dropped. Render preflight passed at 69% free with outside
CPU 37%. The unchanged gate stopped early at outside CPU 205% > 200%,
64% free memory and tree RSS 1669 MiB. No final file was produced.
New defer-only breakdown: unknown 194%, system display 7.7%, VideoToolbox
decode 1.8%, system launch 0.9%, VideoToolbox encode 0.7%, system indexing
0.1% (rounded total 205). Basename categorization does not establish process
ownership; no unverified exclusion, higher threshold or repeated automatic
retry. The 4K full criterion remains unverified. The exact same-input small
720p proof in the preceding optimization commit is valid independently.
## QA-only video checkpoint strategy: three seconds, no 4K attempt

The latest deferred full run was stopped by outside-CPU 205%, not isolated
RSS (1669 MiB). The basename diagnostic reports unknown 194% and known
VideoToolbox encoder 0.7%; it does not identify ownership or prove the cause.
A segmented strategy does not remove that guard or establish an improvement
in outside CPU. It may eventually prevent losing accepted work when the guard
stops a long export.

`nice -n 15 python3 -B qa/check_chunked_native_hevc.py` generates three
one-second moving 320×180 sources and renders at 1280×720/30fps with the
existing hardware HEVC settings (main/q65/hvc1, no software fallback).
The reference is the current certified bounded full-frame graph. A separate
candidate encodes one silent video chunk per whole-source hard cut, encodes
AAC once from the same continuous stereo sample clock/mix/limiter, then
stream-copies video via the FFmpeg concat demuxer and muxes the continuous
AAC. No independent AAC reset or approximation of limiter boundaries.

Observed:

- 90 decoded video timestamps and packet PTS/durations exactly equal.
- Declared 144,000 audio samples per channel, decoded 144,384 stereo sample
  frames (same encoder padding in both), decoded stereo PCM byte-identical.
- HEVC chunk header hashes equal to each other; final stream metadata
  including extradata hash and per-frame color metadata equal to monolithic.
- **Decoded video hashes DIFFER**, so this is not a transparent optimization
  or appropriate for an exact-image-contract route.
- Reference-relative YUV PSNR, monolithic vs segmented: mean 20.4973 vs
  20.4975 dB, minimum frame 13.8672 vs 13.8672 dB; worst individual frame
  delta −0.0062 dB, no frame degraded >1 dB. These are relative comparisons
  on this small artificial source only, not an absolute quality endorsement
  or proof about real footage, codec resets, or long export.

Prospective architecture only: freeze exact approved project revision,
source certificates/bytes, output profile, encoder implementation/flags and
chunk boundaries. Each independently encoded video chunk requires a valid
closed decodable start, exact expected frame count/PTS/durations, matching
codec headers/color/format and digest before private checkpoint publication.
Keep the audio path continuous, with one AAC encoder and limiter state,
verify program sample clock before mux. On final mux recheck whole program
timestamps, duration, decode, audio, metadata and source/project binding.
Any mismatch discards the candidate result rather than silently switching
quality. Versioned private staging would also need capped bytes, cancel
cleanup/retention and explicit user-visible resume semantics; no unpublished
chunks may appear as complete outputs. Do not resume automatically after a
guard denial or treat a gap in sampling as quiet. All existing admission,
cooldown, outside-CPU, RSS, idle, disk and cancellation requirements still
apply to any future separately approved evaluation.

No product algorithm or options were changed in this QA experiment. No long
4K render/retry was submitted and no guard threshold was changed. Exact
pixel parity with the normal native output is still required for a transparent
default optimization; a non-identical checkpoint encoder would need an
explicit alternative profile with broader independent quality testing.

### QA-only private checkpoint state and explicit reopen

A second independent small experiment is available:
`nice -n 15 python3 -B qa/check_private_chunk_checkpoint.py`.
It accepts no media/project paths, uses freshly generated synthetic inputs
and an owner-private temporary directory, and uses the separate profile
`qa.experimental.chunked-hevc-v1`. It does not expose an app/MCP/CLI
product mode. Manifest state binds exact project bytes (canonical JSON),
SHA-256 source bytes, encoder/filter/audio profile, FFmpeg version and OS
version. Only fixed ordered chunk names are used. Before each resume/advance
a private, regular, single-link file is checked, and each committed chunk is
revalidated for hash, header, full standalone decode, frame clock, packet
clock, leading keyframe and color/stream metadata. The candidate writes a
pending chunk first, certifies and atomically renames it, then atomically
records it. An unrecorded pending/renamed orphan is not a checkpoint. File
and directory fsync calls accompany record/publish operations.

Proof: encoded chunk 0; discarded the in-memory session object; wrote an
uncommitted truncated chunk 1 to model interruption between stages; explicitly
opened a new Checkpoint with the exact binding. The 3 individual project,
source and codec/config modifications each refused reopening. A corrupted
committed chunk also refused. Finalization before all three certified chunks
refused with no continuous audio or final output. The reopened session
reused chunk 0 (byte SHA and file modification time unchanged), discarded
the uncommitted candidate, generated chunks 1 and 2, then encoded continuous
AAC once and atomically published final output after verification. Actual
native hardware 720p output verified 90 video frames, exact timestamps and
stream/frame metadata vs monolithic, exact decoded stereo PCM (144,384
sample frames including matching padding; 144,000 declared). As above,
decoded video pixel identity is not claimed.

This experiment simulates a controlled interruption/reopen within one
trusted QA process; no forced power loss, hostile concurrent process, real
guard failure/resume, persistent crash recovery, file-lock coordination,
or OS-specific durable-rename guarantee was tested. It refuses existing
final/audio/intermediate state during finalize. A production implementation
would require a durable single-writer private lease, safe directory-fd file
operations under adversarial changes, bounded staging/disk and explicit
cleanup/retention/recovery semantics, exact application-version binding and
broader independent content quality proof. It must never resume automatically
or bypass any current resource check. No real user data, 4K/long run, product
fallback, or automatic retry occurs here.

### Gated native checkpoint export profile (first bounded milestone)

Set `CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT=1` on a separate local server
to enable the experimental checkpoint workbench. It is disabled by default,
has no ordinary render fallback, and admits only a saved 1280×720/30fps
neutral whole-source program of exactly three independent one-second,
320×180 H.264/AAC sources with the existing bounded media certificate and
untagged full-frame compositor. No arbitrary paths, source trims, overlap,
transition, 4K output, or custom encoder settings. A preflight token binds
raw saved revision, source registration bytes/digests, profile implementation
and tool versions; the saved project and registered sources must remain
unchanged for every subsequent action. No source/project writes.

Explicit create creates an owner-private job; each explicit step encodes only
one silent HEVC chunk, fully validates it and records a checksum, frame and
packet clock, stream/header/color and decoded frame hashes. A persisted step
can be reopened in another native server. One global nonblocking private-root
file lock and in-process lock serialize job operations. Unrecorded artifacts
cannot be reused; only freshly verified data can replace an orphan. There
are at most four jobs, capped source/part/final bytes, and bounded per-command
timeouts. Status does not auto-advance. Finalize requires three certified
chunks, encodes continuous AAC once and verifies the final mux against all
certified decoded chunk frames and the continuous audio bytes. Final result
is atomically stored privately before state publication and only an explicit
download of a verified complete job releases it; discard removes fixed
private job files. Changes, corrupt data and unknown fields are refused.
Errors do not include local paths. No background retry, large-job or resource
guard bypass.

Actual isolated Mac Chrome/native route test imported three generated moving
sources, placed and saved the timeline. After one step the saved checkpoint
was reopened by a second native server process against the same temporary
store. Wrong revision/binding/extra path, changed project bytes, changed
source bytes and corrupt committed part were refused; an uncommitted part
was replaced only by a new certified encode. Reused chunk digest and mtime
unchanged across resume steps. Premature finalization/download refused.
Final output had 90 frames, selected stream-frame color/time fields and
decoded PCM equal to normal native HEVC; joined decoded YUV hashes exactly
matched certified chunks. Encoder-generated unregistered SEI data and
decoded video pixels may differ from normal monolithic output: this is an
explicit experimental profile, not a transparent substitute. Saved project
unchanged; discard and subsequent download refusal verified.

Run:
`CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 15 node qa/test_chunk_export_route_browser.cjs`.
No real user media, full-suite, long render, actual crash/power-loss guarantee,
or normal export change. The QA03 full 600-second acceptance remains open.

### Exact approved local MCP counterpart (720p only)

The verified bounded experimental native checkpoint lane also supports two
exclusive stdio MCP server modes, not exposed in the ordinary tool list:
- `--approve-chunk-checkpoint-status APPROVAL_ID JOB_ID BINDING STATE_SHA256`
  registers only `inspect_approved_chunk_checkpoint` (read-only).
- `--approve-chunk-checkpoint-action APPROVAL_ID JOB_ID BINDING STATE_SHA256 step|finalize`
  registers only `apply_approved_chunk_checkpoint_action` (single explicit
  mutation, no creation, discard, download or background retry).

The exact private checkpoint state file SHA-256 and binding are supplied
by the local operator, not discovered through MCP enumeration. The tool
accepts only the approval ID. A matching token is consumed once, even on
failure; an incorrect token or extra argument does not execute anything.
The native backend verifies raw state SHA while holding the same private
root file lock as native UI operations, then rechecks saved project/source
binding, certificates and bounded 720p scope. A completed mutation changes
the state digest so the prior approval is stale even in a new stdio
session. Persistent writes are only the normal native checkpoint step or
finalize transaction. Receipt contains profile, action, state and count,
download readiness and proof flags; never raw bytes, job ID, project,
binding, source identifiers, filenames, paths or approval token. No 4K
mode and no implicit continuation. Normal HTTP routes/default MCP tools
are unchanged. Private jobs remain implementation-version bound; a job
created under another code hash is intentionally stale.

Actual Mac Chrome + official pinned SDK test
`qa/test_mcp_chunk_checkpoint_browser.cjs` created a native synthetic
three-source saved 720p program and native checkpoint; exact SDK status
read-only, one explicitly approved SDK segment and native status/reopen
agreed. Wrong token, extra action, wrong binding, stale digest, corrupt
committed part and second use refused. Native finished two other segments,
then a **separate exact SDK approval** finalized. Native download returned
90 frames, selected color/PTS metadata and decoded stereo PCM byte-exact
against normal native output; joined decoded hashes matched the certified
chunks, and first committed part hash/mtime was retained. Saved project
unchanged, native discard and post-discard download refusal passed.
Monolithic pixel identity is not claimed. Only this 3-second 720p
synthetic scope was verified; no 4K/long acceptance, live app or broad
MCP functionality is implied.

Reproduction with the installed official SDK:
`CUT_STUDIO_MCP_PYTHON=<sdk-python> CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_chunk_checkpoint_browser.cjs`.


### Guarded synthetic 4K checkpoint, completed in isolated QA (2026-12-23)

The separate opt-in experimental profile successfully rendered and retained three
one-second HEVC chunks across three independently invoked quiet windows.
A fourth explicit verification invocation completed the final mux. The native
route certified 90 decoded video frame hashes in order against the three
chunks and checked their color fields. An independent packet probe confirmed
3840×2160, 30 fps, 90 packets at exact 512-tick intervals (1/15360 time base);
decoded stereo PCM (144,384 frames) matched the same project's ordinary
720p native output exactly. Source and saved project hashes remained unchanged.
The original experiment used three synthetic 320×180 moving pattern/tone
sources scaled to 4K; this does **not** establish 4K-source, long-duration,
mixed-rate, ordinary monolithic video pixel identity, or complex effect parity.

The isolated workbench code is copied byte-for-byte into
`chunk_export_workbench_4k.py`. The existing 720p module remains unchanged
including its implementation-bound checkpoint fingerprints and exact-state
MCP approval. The isolated 4K endpoint is disabled by default, requires
both explicit QA environment flags (`CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT_4K=1`
and `CUT_STUDIO_QA_LOOPBACK_ONLY=1`), macOS, and the 720p flag off. It is
not a default UI or MCP feature. Its root and native process lock are separate;
no guarantee of simultaneous cross-process render safety is made. Native
status/download recertify existing chunks and may be expensive. Guarded
large encoder/decoder subprocesses enforce resource gates; small bounded
source-probe and version-query children are not subject to the same guard.
The QA-only harness uses a distinct new fixed owner-private root; existing
historical checkpoint/receipt must remain unchanged. Each harness action
must be invoked separately: create, one-step ×3, verify; no automatic retries.
Any guard refusal preserves completed state. No user media or outputs
are included. Full 600-second QA03 acceptance remains outstanding.
Eight focused tests passed, including real isolated loopback default refusal,
conflicting flags, missing QA flag, authority and schema rejection. The 720p
MCP real browser regression passed (one SDK step, explicit SDK finalize,
90-frame and PCM parity, reopen and unchanged source). A subsequent quiet-window integration replay passed: with the synthetic
certified checkpoint copied into a fresh private temporary store, the
integrated native download recertified existing chunks and matched the
previous verified output SHA and size exactly. The source and historical
checkpoint remained unchanged. No fresh 4K encode was asserted.
The full integrated regression ran 861 tests, 858 passed/3 skipped; two
existing pinned PSD negatives then passed independently (860 unique tests
passed/one optional fixture skipped).

### Pure planning and certificate ledger for the 600-second neutral benchmark

`qa/long_chunk_plan.py` implements the next long-run data contract, separate
from the native three-second workbench and ordinary renderer. It accepts only
the exact 50 distinct, neutral contiguous 12-second, 320×180 CFR/AAC full
sources on a 3840×2160/30 project. Exact saved bytes, chronological asset
registration/media SHA-256 and byte sizes, and an implementation/toolchain
configuration SHA-256 supplied by the caller bind the plan. It allocates 600
one-second windows (the duration proven in the isolated short experiment),
with exact source frame ranges, global frame/tick/sample coordinates, and
fixed safe part names. No 50-source in-memory media staging or unbounded
output size is implied.

The immutable ordered ledger requires actual independent source/range and
one-second output observations supplied by a future executor: byte hashes,
30 HEVC frame/packet positions and first keyframe, identical stream/extradata
signature, display-order decoded YUV MD5 and color observations. It rejects
noncontiguous/foreign-plan certificates, source/range mismatch, changed
parts, stream incompatibility, wrong clock, and cumulative output exceeding
the existing 256 MiB limit; each part remains limited to 16 MiB. Canonical
state reopen requires the exact independently retained SHA-256. The ledger
stores compact per-window observation hashes rather than unbounded probe
JSON. Final preparation requires every certified part in order, and the
streaming final validator requires every global window, the exact 18,000
video packets/frames, 28,800,000 declared audio samples, exact whole decoded
PCM digest/count against the independent continuous 48 kHz stereo reference,
and a bounded output size. These are validation functions over supplied
observations, not media execution or proof of their provenance.

`PYTHONPATH=.:qa python3 -B -m unittest qa.test_long_chunk_plan -v` passed
seven pure tests, including all 600 synthetic metadata ledger entries and
final observation windows, source/goal/config rebinding, stale/hash tamper,
skipped/reordered/modified ranges and frames, cumulative size, final counts
and PCM checks. No media, process sampling, actual HEVC render, or live app
was used.

**Still required:** guarded long native executor capable of one certified
source-range render without decoding 49 other sources or retaining prior
chunks in staging; authoritative per-source CFR/AAC input verification;
transactional private checkpoint lease and durable manifest plus actual
per-window output proof. The legacy short-route 16 MiB final and 96 MiB
staging limits cannot directly serve a 600-second final mux. A separate
guarded streaming concat/continuous audio executor with the existing long
QA output ceiling and chunk/window validation is needed; do not enlarge or
weaken the short guard. In particular 600 independent 1s encode sessions,
header compatibility, total encoded size and continuous AAC parity have
not been measured. QA03 remains partial.
