# Native 29.97 fps project experiment

This is a separate experimental editor, not a FPS toggle on an integer
project. It stores a versioned project with the rational timebase
`30000/1001` and integer frame-index source trims. Boundaries are exact
fractions `frame * 1001 / 30000` seconds, never rounded milliseconds or
nominal 30 fps. Adjacent cuts on the one supported video track form the
timeline. The DF label is display only; it does not alter source frame
sampling. Capture, saved revision and export all keep the same clock.

## Isolated launch

Use a development checkout, fresh private data directory and separate
loopback port. Do not start over a live editor instance:

```sh
scratch="$(mktemp -d)"
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_DATA="$scratch" python3 server.py --port 0
```

Append `fractional-workbench.html` to the printed loopback URL. The routes
and page are disabled unless the opt-in flag is exactly `1`. Select a
resolution, create the blank project, import a matching original MP4,
add a cut, set the source In and length in frames, and explicitly save.
Copy the project ID to reopen. An output is generated only for a verified
saved revision. Preview and Download use the same local MP4 blob.

## Boundaries

- 320×180, 640×360 or 1280×720, identical source and output sizes; up to
  four adjacent cuts and 120 total frames per project. Each input is at
  most 240 frames and 24 MiB. The output cap is 12 MiB.
- Untouched original registered, square-pixel, progressive MP4 with one
  H.264 8-bit 4:2:0 video stream, explicit limited Rec.709 (primaries,
  transfer and matrix), 30000/1001 constant rate verified across decoded
  frame timestamps and durations. Other streams, variable/mixed rates,
  rotation metadata, audio, proxies as a source, gaps, effects, captions,
  transitions and render-setting overrides are outside scope. Unsupported
  inputs are rejected rather than flattened or muted silently.
- The dedicated data directory stores only project JSON; media imports
  use the app's existing local media registry. Ordinary integer project
  files/validators are not reused to interpret this schema. Older revisions
  cannot overwrite a newer edit. No new endpoint exposes arbitrary paths.
- FFmpeg decodes/trims by exact integer frame, concatenates, then assigns
  each output frame PTS in 1/30000 units at steps of 1001. Output is re-probed
  for exact shape/metadata/PTS/count and held in memory for download.
  Standard production profile selection or fractional multi-track rendering
  is not enabled.
- Future migration should replace nominal seconds with a versioned frame
  clock throughout the transport, timeline/cut and undo helpers, proxies
  and interchange, make sample rounding policy explicit per stream, and
  opt in effects independently with retained timing references. Do not
  rescale ordinary project media or clip times by silently replacing 30
  with 29.97.

Mac Chrome QA (uses a fresh independent data directory/port):

```sh
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_project_browser.cjs
```

The test creates an empty native document, makes two non-overlapping
source trims, reopens and renders their 16 frames. It compares the actual
decoded picture identities, exact duration 16016 ticks at 30000 Hz,
browser preview and untouched source bytes. It also verifies stale
revisions, unknown options, out-of-bounds / nonintegral trims, real audio
and variable-frame-rate sources, and the ordinary edit API's refusal. The
ordinary project files and output directory remain untouched.
