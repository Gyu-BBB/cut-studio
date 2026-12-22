# OUT-09 — Native output frame rate

In **Export format**, **Output frame rate** defaults to Match project or can be set to 24, 25, 30, 50 or 60 fps for the existing MP4/MOV video presets. A v3 native JSON preset can save that choice together with the encoder, format, bitrate and loudness values. v1/v2 presets still load and match the project frame rate.

The native sequence and audio remain at their original timing. The already-composited and, where applicable, range-trimmed picture is resampled with previous-frame hold (not interpolation). Exact duration is required: at project FPS P and output FPS R, a range of N project frames is permitted only when N×R is divisible by P. An incompatible length is rejected before the render queues. Fractional frame rates, Adobe .epr, independent resolution and separate image-sequence cadence are not supported by this option. No color conversion is part of this control.

Mac Chrome regression: `node qa/test_output_fps_browser.cjs` uses a one-second 30fps synthetic video with an A/V cue:
- Full H.264 MP4 24 fps, 24 frames/1 second. Video cue 0.41667 s, audio cue 0.400125 s.
- Range H.264 MP4 60 fps, 30 frames/0.5 s. Video cue 0.200 s, audio cue 0.200125 s.
- Range ProRes 422 MOV 24 fps, 12 frames/0.5 s. Video cue 0.20833 s, audio cue 0.200125 s.

Project bytes were unchanged; all cues are within one output frame. Also covers v3 save, file round-trip, reload and v2 import; rejecting an exact-length mismatch, fractional value, boolean and unsupported image sequence. Independent HEVC/ProRes Alpha pixel parity is not covered by this fixture.
