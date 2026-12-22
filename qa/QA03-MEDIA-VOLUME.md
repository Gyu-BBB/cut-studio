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
