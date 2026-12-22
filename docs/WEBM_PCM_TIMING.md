# WebM audio sample-clock scope

For full-program/range PCM24 WAV and float WAV track-stem ZIP, an eligible local
48 kHz Opus WebM soundtrack uses the original audio decoder from its verified
presentation origin, including Opus codec delay. Trim endpoints and placement
use project-frame indices on the integer sample grid, not rounded milliseconds.
The audio filter rebuilds contiguous PTS from decoded samples before mixing.
No video decode is needed for the exact audio-only path.

Applies to normal-speed audio-only WebM or audio from the previously verified
small VP9/Opus WebM source shape; mono/stereo, ≤30 seconds per source, ≤120
seconds combined decoded prefixes for one export. This does not change the
existing master limiter, channels, FX, mutes, proxy media, or source files.
Other clocks, larger prefix budgets, retiming, and reverse audio stay on the
ordinary paths without a sample-exact claim. No generalized Matroska/phone VFR
or interchange claim.

The Mac Chrome test `qa/test_webm_pcm_stem_browser.cjs` uses independent PCM
samples decoded from zero, software-generated stereo sources, non-integer-ms
placements, and 30fps source cuts. It verifies exact float stereo stem data
against the source samples for full and range export, and master PCM24 within
2 quantization units after the existing master limiter.
