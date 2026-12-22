# Local MCP native clip audio EQ

Explicit stdio opt-in:

- `--enable-clip-audio-eq-preview` enables `preview_clip_audio_eq` only.
- `--approve-clip-audio-eq-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON`
  additionally enables one exact copy operation
  `apply_approved_clip_audio_eq_copy`.

Settings require `enabled` and exactly three ordered `bands`; each band
has exactly `frequency` (30–16,000 Hz), `q` (0.2–10) and `gain`
(−18 to +18 dB), with finite JSON numbers exactly representable at the
native stored five decimal places. String or Boolean numbers, out-of-range
values, unknown fields and silently rounded settings are refused. Changing
a single band still requires the complete reviewed EQ setting. The copied
project uses the same persisted native `audioFX.eq` schema and normalization
as browser edits. Other audio effects, clip volume, source/time placement,
project/media bytes and source paths are unchanged.

This bounded mode requires an ordinary registered separate audio clip,
its exact saved project revision and unlocked track. It is not a generic
effect setter: linked audio, retimed/reverse audio, crossfades that touch
this clip, unsupported kinds and invalid existing effect metadata are
rejected. Existing canonical compressor, limiter and other effect settings
are retained. Preview reads saved metadata only and explicitly reports
that source files were not verified. The one-use approved operation stores
only a new private project copy using the existing no-overwrite publisher;
it does not open or render source audio. No external model/network is used.

Verified with the pinned official SDK 2.4.0 and actual Mac Chrome.
The approved copy and manually edited native controls both produced
identical decoded 61,440-frame stereo PCM24 output, with the same leading
silence, at the original clip's explicit source/timeline offsets. An
independent 250/1,000/4,000 Hz tone comparison against bypass measured
+5.615, −7.472 and +3.150 dB respectively (three cascaded bands, not
isolated single-filter gains). Existing compressor/limiter settings were
present and preserved; there was no guarantee about activating their
nonlinear action for this low-level fixture.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B qa/test_mcp_clip_audio_eq.py -v
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
      nice -n 18 node qa/test_mcp_clip_audio_eq_browser.cjs
