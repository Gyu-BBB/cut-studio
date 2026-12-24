# Explicit short H.264 VideoToolbox proxy

Native media card H button explicitly makes and uses the hardware proxy for
that asset. Press H✓ to stop using it. This selection is in the current
browser session only; pressing H again checks the separate cache. Existing P
software proxy, proxy queue, proxy preview setting and MCP approved software
proxy routes are unchanged. The H button is not a launcher override or a
substitute for software when the requested hardware operation fails.

First bounded lane: ordinary H.264/avc1 yuv420p SDR source MP4, exact 1280×720
or 1920×1080 square-pixel 30fps, zero origin, ≤90 frames, ≤3 seconds, ≤24 MiB;
no special preview, HDR, VFR, rotation, data/extra streams; optional LC AAC at
48kHz and 1 or 2 channels. FFprobe checks actual video frame timestamps,
stream shape and audio duration tolerance before and after the single
hardware-only command. Output is a 960×540 H.264 MP4 with AAC if present. AAC
is re-encoded; bit-identical audio versus the original is not claimed.

One synchronous bounded native loopback action `/api/hardware-proxy`, explicit
`{assetId, mode: 'h264Hardware'}`. It uses `h264_videotoolbox -allow_sw 0` only,
not the existing x264 helper. A missing inventory or encode/clock/validation
failure refuses without x264 fallback. Other native proxy jobs and shutdown
are barred while it runs. Final export still uses original media; the
hardware selection is not persisted in the project serializer or published
as a normal `proxyUrl`.

Private 0700 `.hardware-proxy-v1` cache inside media, up to 24 receipts. Each
entry has explicit source SHA-256, output SHA-256, exact encoder recipe and
executable SHA-256, dimensions and bounded clock receipt. Key is SHA-256 of
schema, source SHA and executable SHA. Source copy is snapshot-based, source
and encoder bytes rechecked before publish, and hard-link publication never
overwrites existing objects (receipt is the last visibility marker). Serving
uses verified output bytes with HTTP range support after checking live source
SHA and strict receipt/output hash; tampered or stale entries fail closed,
not repaired automatically. Cache hashes protect consistency, not against
an attacker who controls the same local user and can replace all records.
The receipt does not certify transitive FFmpeg dylibs or system firmware.

Pure tests `python3 -B -m unittest qa.test_hardware_proxy_policy
qa.test_offline_media_routes -v` passed (8 tests; synthetic fixtures). Actual
isolated browser + native output verification prepared in
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_hardware_proxy_browser.cjs` and must
be executed in a quiet session before release. It tests real H264 output,
RGB center and decoded AAC parity versus native software proxy, media-card
selection, reuse, byte unchanged source/software proxy, source/output tamper.
The subsequent isolated Mac browser run passed with the inherited loopback-only
Seatbelt guard and a 0.6 s synthetic SDR 720p30 H.264/AAC source. All 18
960×540 frames had the expected CFR timestamps, the RGB center stayed within
six levels of the ordinary software proxy, and decoded stereo PCM matched
exactly. The source monitor loaded the explicit hardware proxy, toggled off
when its modal was closed, and reusing the same cache returned its original
key. Source and ordinary proxy bytes remained unchanged; same-size source and
output tampering were refused; the corrupt cache was not overwritten. The
original failed API attempt came from passing a video-only encoder inventory
to a route also requiring AAC. The route now reads the complete encoder table,
without changing the existing export diagnostics or relaxing audio validation.
No live-app change or external runtime installation occurred.

The existing launcher still requires x264. Automatic import preview, long
proxy timing, WebM, MCP hardware proxy and every other source resolution/
codec are not provided by this bounded new path. QA04 remains partial.

The integrated follow-up test explicitly binds both UI proxy requests to the
asset ID in the actual upload response and verifies the corresponding registry
entry, source bytes, and software HTTP/file cache before the hardware run.
It checks source, legacy, and hardware clocks independently (18 frames each)
and checks the hardware receipt against the exact response key. This prevents
UI row-order ambiguity and labels any future source/legacy/hardware mismatch.
The fresh integrated native run passed; no product frame tolerance changed.
