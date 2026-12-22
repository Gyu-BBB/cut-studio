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
