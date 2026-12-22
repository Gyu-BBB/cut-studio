# MOT-07 — Position Bézier time handles

Use **Position keyframes → Bézier (position)** on the segment's first key.
Edit both handles’ time (horizontal) and progress (vertical) in the fields.
The graph shows each handle’s actual location. Both axes are bounded to
0–100% and each handle pair remains ordered; overshoot is intentionally
unsupported. Start/end coordinates and keyframe times do not move.
The old fixed ⅓ and ⅔ time handles remain the exact default for older
projects. Custom handles are stored only for Bézier segments.

The editor and FFmpeg use the same bounded 30-step monotone inverse to map
timeline time onto the cubic before computing movement. Splits retain the
original curve and reslice its time domain, rather than redefining endpoints
with a new ease. The graph in a split segment shows the original handles;
editing them intentionally resets that segment’s local curve.

Position X/Y is the only supported property. This is not spatial spline
authoring, freeform overshoot, or Bézier timing for scale, rotation, opacity,
or other properties.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_position_bezier_time
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_position_bezier_browser.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_position_bezier_time_browser.cjs

Mac Chrome 1280×720 fixture, fixed 20%/80% progress handles. The start and
end marker centers were 319.5 px and 959.5 px in both preview and decoded
H.264 output. The middle marker center for the 0%/0% time handles was
852.5 px in preview and 851.5 px in MP4; for the 100%/100% handles, it
was 426.5 px and 427 px. Checks at five frames matched the independent
analytic curve within 3 px. Both settings were saved and reopened before
actual output. Three split cases (including exactly on a key) were checked
across 101 samples each: max difference < 8e-10 normalized width.

## Local MCP: precise handles for one existing segment (MOT-07 partial)

`--enable-position-bezier-preview` enables read-only
`preview_position_bezier`. With
`--approve-position-bezier-copy SOURCE_ID CLIP_ID TRACK_ID TIME1 TIME2
PROGRESS1 PROGRESS2 REVISION`, `apply_approved_position_bezier_copy`
uses one exact approval in a separate private project. All four handle
values are required integers from 0–100; time and progress pairs must
be independently ordered (equal controls are allowed). The clip must
already have a canonical two-key unsplit 0%–100% X/Y position segment with
different endpoints. A linear segment may become Bézier, or its existing
unsplit Bézier controls can be changed without changing either endpoint's
time or coordinates. Previously split domains, multiple segments, other
animated properties, effects, known HDR, retiming and nonordinary clips
are refused. The original project and registered media are unchanged.

Official SDK tests cover exact approval, stale revision, one-use
publication, etc. Isolated Mac Chrome matched manual handle entry and the
MCP saved/reopened result at four preview positions and in all 18 full
decoded 720p30 ProRes RGB frames. For times 0/0% and progress 20/80%, the
independent inverse cube-root calculation predicted every red marker
center within three pixels. Measured x=319.5 at frame 0, 851.5 at frame 9
(plain linear midpoint x=640), and 951.5 at frame 17. The right endpoint at
100% is on the exclusive clip boundary beyond the last sample.
