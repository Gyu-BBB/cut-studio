# Cold-prefix skip for eligible range exports

Ordinary opaque MP4/H.264, MOV/ProRes 422 and MP4/HEVC range exports can
skip the timeline before the relevant cuts. An eligible export keeps the
original source trims and retained clips' exact durations, shifts their
timeline offsets by whole seconds, and shifts the integer frame range
by the same amount. The source files and project are never edited. The
export retains one second of pre/post audio history where available.

This path is intentionally narrow. It applies to non-overlapping ordinary
video/audio cuts, and requires retained clip boundaries at whole seconds
(the selected range can start and end on any frame). Video must pass the
existing importer check for known integer-rate H.264 MP4/M4V. Effects,
retiming, transitions, masks, linked/special media, multiple layered or
mixed tracks with overlapping content, PNG sequences, alpha output,
untested source profiles, and MCP all retain the legacy path. This does
not trim into a long relevant clip. New clip fields default to fallback
until reviewed. The render job reports `rangePrefixSkippedFrames` only
when the optimization is used.

Under the same edit, the lossless parity test compares 25 and 30 fps output
against both a cropped *full* render and the original range renderer. It
uses noninteger In/Out, pre-cut sources, two distinct audio tones, and
nonzero source trim. It also tests an exact OUT cut with an adjacent hot
audio clip to cover future limiter lookahead. Decoded video pixels and
48 kHz PCM match exactly.
Changing the lossless encoding leaves the production compositor intact.
The fallback tests include unsupported source, fractional placement,
overlap, fades, timed effects, and graph dependencies. In exploratory
testing fractional **clip placement** (distinct from a fractional range)
could change frame choice after PTS rebasing. That placement is excluded.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_range_prefix
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_manual_range_render.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/benchmark_media_volume.cjs --late

The opt-in late integration probe uses the same 50-source, ten-minute
project as [QA-03](QA03-MEDIA-VOLUME.md) and checks a real 15-frame 4K
H.264/AAC export across 05:00, including both sides of the cut and the
number of skipped frames. It is not the full ten-minute encode or
camera-source acceptance benchmark; layered effects-heavy timelines
still need separate performance evidence.

Observed on M1/16 GiB and Chrome 159: range frames [8992, 9007) at 30 fps,
20.183 s from export to link, 8,640 prefix frames skipped, 2,576 MiB peak
sampled process-tree RSS sum and 64% minimum sampled free-memory percentage.
The first and final decoded center pixels are red [251, 0, 0] and blue
[0, 0, 252]. The original benchmark was canceled, so no exact speedup
ratio is inferred.
