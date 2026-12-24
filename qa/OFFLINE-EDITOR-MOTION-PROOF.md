# Third fixed private ordinary editor project: linear motion (source-only)

This is a distinct third bounded QA04 representative project candidate.
It does not accept a user project, asset, path, arbitrary effect, or output
settings. The ordinary two-cut default and separately opt-in
`mirror-composite` proof retain their existing input, output and oracle.
The new selection `--project-proof linear-motion` is usable only alongside
the same explicit private-render environment opt-in, explicit approval,
exact source archive/plan/receipt/report pins, and exact deny-root arguments.

The one synthetic 1280x720 opaque white still is scaled to 50% (640x360)
over the editor's native black canvas and spans 6 frames at 30fps. There
is no additional black layer, alpha blending fixture, title/font dependency,
or arbitrary imported media. The ordinary native position keys are
`(t=0, x=.25, y=.5, linear)` and `(t=1, x=.625, y=.5, linear)`.
The existing exact 0.162.0 source's half-open linear endpoint still path
normalizes and stabilizes position expressions before FFmpeg integer
coordinates. The actual worker verifies the exact single clip, one visual
track, full six-frame span, scale, centre defaults, two native keys, and
absence of other effect/transform keys before calling the same ordinary
render entrypoint. No new sandbox permissions or renderer settings.

The independent RGB oracle specifies a 640x360 rectangle from y=180
through y=539 and six left edges x=0,80,160,240,320,400. Derivation:
the centre moves 480 pixels in six frame intervals. The final endpoint
at x=480 is excluded at the project end, not substituted for the last
visible frame. Every pixel away from an exact geometric edge must be
white (all channels >=240) or black (all <=16); the four-column / four-row
margin around each expected edge is explicitly bounded to neutral grayscale
(max channel minus min channel <=16). At the frame-0 image edge x=0 no
offscreen left seam is needed. All seam pixels are checked, and the
adjacent interior is still checked at every frame: the narrow margin is
a lossy H.264 spatial tolerance, not bit-exact lossless output or an
unbounded ignored region. Incorrect rect size, stationary or wrong-speed
motion, incorrect phase, hidden hue at seam, or an individual corrupt
interior pixel refuses the output. The existing exact presentation six
video frames, 9,600 stereo PCM presentation samples, AAC priming/packet
clock and decoded silent padding verification are unchanged.

Pure source checks verify the actual ordinary native validator with
mocked fixed source metadata and the exact worker assertions. Read-only
checks confirmed the pinned old source ZIP SHA and exact bytes of server.py,
motion.py, transform_keys.py and scale/position modules against 0.162.0;
the validate/render ASTs and motion/transform source are unchanged relative
to the 0.164.0 checkout. The pure test suite checks fixed fixture, geometry,
incorrect timing/scale, report and selector isolation, and unchanged exact
sandbox/verifier command scopes. No copied process, actual FFmpeg, media
decode, renderer, live app, user files, browser or network is used.

A separate explicit actual run from this candidate, only after a fresh
quiet guard pass, uses the same exact prior 17 positional pinned arguments
and `--deny-original-root /opt/homebrew --approve-private-editor-render`
command as the successful private ordinary proof, plus
`--project-proof linear-motion` and a distinct private result filename.
There is no automatic retry. A successful report must additionally contain
`projectProof: linear-motion`, `linearMotionAndHalfScaleVerified: true`,
`motionStartXPixels: 0`, `motionStepPixels: 80`,
`motionRectWidthPixels: 640`, `motionRectHeightPixels: 360`, and
`boundedMotionSeamWidthPixels: 8`, with all existing bound pins, ordinary
renderer/frame/audio/output/owned cleanup flags. The worker's exact internal
report binds this selection to one validated clip; a prior two-clip report
cannot pass. Failure preserves the selection label but no success evidence.

Source-only tests do not certify that the third copied-runtime render runs
successfully. Even a successful bounded third ordinary render would not
certify clean-Mac installation, representative real user projects,
interactive offline editor operation, compatibility with external hosts,
or redistribution rights.

## Actual third fixed ordinary project (0.165.0)

The private copied-runtime linear-motion fixture passed using the same exact
already-bound public 0.162 source archive. Six 1280x720 30fps frames passed
full-frame independent black/white bounds, a 640x360 rectangle starting at
x=0 and moving 80 pixels per frame, and the bounded eight-pixel seam.
9,600 presentation stereo samples and 10,240 decoded samples including
silent AAC padding, exact packet/priming clock, source/runtime pins/static
signatures and own output/process cleanup were verified. No HTTP started and
network was denied. Three bounded synthetic ordinary renderer projects now
pass. This does not certify ordinary interactive editing, a clean Mac install
or runtime redistribution rights. Private files/reports/binaries are not
part of the public release.
