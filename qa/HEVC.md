# OUT-05: HEVC MP4
- Export format → MP4 · HEVC / AAC uses the Apple VideoToolbox hardware encoder (no software fallback). The file is tagged hvc1 and uses 8-bit 4:2:0 HEVC Main with 48 kHz stereo AAC. No alpha or HDR profile.
- Current Mac mini result: real Chrome full and range exports of H.264 MP4, ProRes MOV and HEVC MP4, six downloaded files decoded end to end. The 1280×720 test used 30fps at 2 seconds full / 1 second range and verified codec, container tag, sample rate, channels and non-silent audio.
- The default remains H.264 on a new browser profile, and the selected format persists in the browser. Invalid API profiles are rejected. Output sizes and throughput were not benchmarked.
- Run: PUPPETEER_CORE=/path/to/node_modules/puppeteer-core node qa/prores_ui_check.cjs
