# HW-01 — Video export encoding acceleration

Open **Export format → Video encoding acceleration**. The setting is local to this browser/site, independent of projects, and never controls preview, decoding, filtering, compositing, still exports, or PNG sequence exports. H.264 and ProRes keep the software encoders already configured for them; the app does not expose inferred hardware support just because another encoder appears in FFmpeg. Output status includes the selected encoder. Processing diagnostics tracks HEVC VideoToolbox and libx265 completions separately.

| Setting | HEVC MP4 behavior |
| --- | --- |
| Auto | Existing VideoToolbox (`-allow_sw 0`) when listed or the list cannot be checked. If VideoToolbox is confirmed absent and libx265 is listed, same-format software HEVC is selected and disclosed before export. If both are absent the job is rejected. |
| Prefer hardware | Existing VideoToolbox only for HEVC. If it is known absent, reject before queuing. H.264 and ProRes explicitly remain on their existing software paths. |
| Off | Verified-in-build libx265 only for HEVC; if missing or unknown, reject before queuing. |

No option changes the selected format or retries a failed encode at runtime. HEVC hardware and software keep MP4/hvc1, HEVC Main, 8-bit 4:2:0 and AAC; they need not produce identical bitstreams, quality, render time or file sizes. FFmpeg build listing does not guarantee runtime hardware availability.

**Reproduction:** `PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 qa/encode_policy_check.py` and `node qa/test_encode_policy_browser.cjs` (existing Puppeteer Core, Mac Chrome, and installed FFmpeg/FFprobe). Isolated Chrome selected both actual encoders: FFprobe matched HEVC Main, hvc1, yuv420p, 1280×720, 30fps, 18 frames and 48kHz stereo AAC; both were 0.6s, and independently decoded center RGB [100,72,176]. H.264 continued with libx264, ProRes showed software status, local preference survived reload; synthetic build-absence disabled HEVC Prefer Hardware before file creation and Auto explicitly saved the same HEVC using libx265. A separate simulated VideoToolbox execution failure produced no output and no libx265 attempt even in Auto. The missing-build tests use controlled encoder-list fixtures, not an assertion about other devices or versions.

References: [FFmpeg codecs](https://ffmpeg.org/ffmpeg-codecs.html), [FFmpeg VideoToolbox no-software-fallback behavior](https://ffmpeg.org/pipermail/ffmpeg-cvslog/2016-May/099802.html).
