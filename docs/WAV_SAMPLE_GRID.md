# PCM WAV frame-to-sample trims

Ordinary newly imported 48 kHz mono/stereo PCM WAV with a single zero-origin
stream and verified sample count is cut on the project frame grid (24, 25, 30,
50 or 60 fps). This covers supported normal-speed program exports and track
stems without altering the mixer, filters, encoder, or source bytes.

WAV PCM can seek directly to the requested sample, then the filter uses a
sample-count end and sample-count delay instead of rounding the timeline to
milliseconds. Output cannot include samples beyond the declared source
extent. Existing registered assets without the verified metadata can be
reimported; other rates, compressed WAV, reverse and retime keep existing
paths without a precision claim. AAC output remains lossy.

`qa/test_native_wav_clock_browser.cjs` uses synthesized 24-bit integer and
32-bit float WAVs; the program begins at a 16⅔ ms frame offset at 60 fps and a
second source is trimmed up to its actual final sample. The float stem
oracle is the byte-level source output sliced at independent sample indices.
The PCM24 program check allows two LSBs after the existing limiter, and
AAC MP4 is validated by cross-correlation against known source samples.
