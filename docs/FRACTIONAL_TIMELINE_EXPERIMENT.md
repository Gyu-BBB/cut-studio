# Native 23.976 / 29.97 / 59.94 fps project experiment

This is a separate experimental editor, not an FPS toggle on an integer
project. Choose a rational timebase at creation: `24000/1001` NDF, `30000/1001` or `60000/1001` DF. Existing documents retain their saved rate.
Boundaries are exact integer frame indices at `frame × 1001 ÷ numerator` seconds,
never rounded milliseconds or nominal 24/30 fps. Positioned cuts on the base track form the timeline. The timecode label does not alter frame sampling.
Capture, saved revision and export all keep the same clock.

## Isolated launch

Use a development checkout, fresh private data directory and separate
loopback port. Do not start over a live editor instance:

```sh
scratch="$(mktemp -d)"
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_DATA="$scratch" python3 server.py --port 0
```

Append `fractional-workbench.html` to the printed loopback URL. The routes
and page are disabled unless the opt-in flag is exactly `1`. Select a
resolution and clock, create the blank project, import a matching original MP4,
add a cut, set the source In and length in frames, and explicitly save.
Copy the project ID to reopen. An output is generated only for a verified
saved revision. Preview and Download use the same local output blob (MP4 for silent cuts,
MOV with PCM24 when the project contains audio). If a browser cannot play
MOV, the download remains available; it is not replaced by a silent preview.

## Boundaries

- 320×180, 640×360 or 1280×720, identical source and output sizes; up to
  four cuts and 120 total frames per project, including gaps. Each input is at
  most 240 frames and 24 MiB. The output cap is 12 MiB.
- Untouched original registered, square-pixel, progressive MP4 with one
  H.264 8-bit 4:2:0 video stream, explicit limited Rec.709 (primaries,
  transfer and matrix), same constant rate as the saved project, verified across decoded
  frame timestamps and durations. A single optional AAC-LC audio stream
  is allowed: 48 kHz, stereo, sample zero start, certified priming and
  constant decoded sample continuity. Video and audio are not regenerated
  from a proxy. Other streams, variable/mixed rates, rotation metadata,
  overlaps, effects, captions, transitions and render-setting overrides are
  outside scope. Unsupported inputs are rejected rather than flattened or
  muted silently.
- The dedicated data directory stores only project JSON; media imports
  use the app's existing local media registry. Ordinary integer project
  files/validators are not reused to interpret this schema. Older revisions
  cannot overwrite a newer edit. No new endpoint exposes arbitrary paths.
- FFmpeg decodes/trims by exact integer frame, concatenates, then assigns
  each output frame PTS in 1/24000, 1/30000 or 1/60000 units at steps of 1001. Output is re-probed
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
revisions, unknown options, out-of-bounds / nonintegral trims, unsupported audio
and variable-frame-rate sources, and the ordinary edit API's refusal. The
ordinary project files and output directory remain untouched.

## Exact stereo audio

At 29.97 fps, one picture frame is **1601.6** 48 kHz sample intervals;
five frames align to exactly **8008** samples. With any audible cut, each
cut length must be a multiple of five frames, and each audible cut's
source In must also be a multiple of five. An off-lattice edit is rejected:
there is no sample rounding or retiming of either clock. An originally
silent cut in an audible project contributes the exact expected number of
zero samples. An audible source cannot silently become a video-only cut. At 23.976 fps,
each frame is exactly 2,002 samples; no five-frame restriction is needed. At 59.94 fps, five frames align to
exactly 4,004 samples, so it shares the five-frame alignment rule.

The encoder reads each selected AAC stream from sample zero, trims off
only declared end padding, then slices the PCM24 data using the integer
bounds and assembles the output. The MOV uses a common movie clock of 240 kHz at 29.97/59.94 or 48 kHz at
23.976, exact for both the picture and sample clocks. Output is decoded
again and must exactly match both the expected PCM24 bytes and declared
audio duration before delivery. This preserves **decoded samples at
24-bit precision**, not the original AAC packets.

```sh
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_audio_browser.cjs
```

The test verifies two AAC-backed cuts around a genuinely silent cut.
It matches all 25 picture IDs and 40,040 stereo PCM samples against the
decoded input slices and verifies the exact 8,008-sample silent section,
Chrome MOV readiness, and rejection of off-lattice source or timeline edits.

## Physical source frames and timecode

One native MP4 `tmcd` track is supported if its 29.97/59.94 DF or 23.976 NDF start, sample
extent and repeated video metadata agree and every physical picture
frame is on the exact source clock. A lone label without the track is
not accepted as proof. The workbench opens the registered original
rather than a playback derivative. It reads only the frame timestamp
that Chromium actually presents, not the requested seek point, to step
or mark a source In / exclusive Out. Untagged sources have physical frame
indices but no invented embedded display label. With no marks, Add Cut
still adds a one-frame editable cut. Once one marker is set, both are
required and Out must be after In. From saved rows, Open Source reopens
that original without changing the cut. For a bound at the end of media,
an editable frame count can include the final frame.

A sequence can have a saved starting label different from its sources
and can wrap at midnight. The saved sequence start is written as a native
timecode track (DF or NDF) in both the silent MP4 and PCM MOV. The media
timeline itself still starts at zero and stores exact ticks. The renderer
checks the track rate, label, extent, zero PTS and single, four-byte timecode
sample against the saved start before returning any output. Source and
sequence labels are independent. Ordinary desktop-app interchange is not
verified. When an audible edit is saved, the original
audio lattice restrictions still apply; a source mark is never
rounded to nearest audio sample.

```sh
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_timecode_browser.cjs
```

The Chrome check crosses the source hour boundary with actual decoded
pictures, sets two source intervals from those pictures, saves a distinct
sequence DF start across midnight, reopens, and verifies seven expected
decoded output frames with exact 1001-tick cadence and an independently
read drop-frame timecode track sample at the intended start. Skipped DF labels
are refused rather than normalized. This does not certify real-time source
scrubbing or export any remote media.


The 23.976 Chrome fixture uses actual frame markers across an hour
boundary on a tagged AAC source and saves an independent sequence origin
across midnight. Reopening and exporting verifies three selected picture
IDs at 1001/24000 second spacing, all 6,006 stereo PCM24 samples at the
exact offset, and the independent NDF timecode in the MOV. A two-frame
silent cut also exports an exact linked timecode track in MP4. The app
rejects rounded rates, native source/project mismatches and attempts to
change an existing project's profile. This remains a bounded workbench experiment; no rate switching or mixed-rate editing is supported.

```sh
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_23976_browser.cjs
```


The 59.94 fixture steps across a DF minute boundary where four timecode
labels are skipped and exports the five physical frames the user marked.
It independently verifies the 60,000 Hz video track, zero-start DF
timecode and 4,004 PCM stereo samples identical to the selected decoded
source segment at sample offset 4,004. The silent MP4 path is checked too.
EDL is a separate experiment gated to 29.97 DF, with up to four explicitly
linked registered, tagged silent sources; it is not exposed at 23.976 or 59.94. See
[FRACTIONAL-EDL-EXPERIMENT.md](FRACTIONAL-EDL-EXPERIMENT.md).

```sh
CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_5994_browser.cjs
```

### Launch beside the ordinary editor

On macOS, run the existing launcher with an explicit opt-in. Pass an
existing folder you own that is separate from ordinary project data and
not writable by other accounts. A previously created workspace must
still have private 0700 permissions; shared folders are refused without
changing their permissions.

    "./컷 스튜디오 열기.command" --fractional-workspace "/absolute/path/to/private-test-folder"

The launcher uses an OS-assigned loopback port and a private
.cut-studio-fractional subdirectory; it does not attach to or restart
the regular app. It prints the URL, runs in the foreground and stops on
Ctrl+C. Reuse the same folder to reopen the same saved experiments.
This is an opt-in test workspace, not a conversion tool or release setting.

At that workspace's main editor URL, click **Fractional FPS editor
(Experimental)** to open a separate tab. Open one of the saved
fractional projects from its own picker, or create a blank one.
Selecting a picker item does not load or mutate a document until you
choose Open. The ordinary integer project list, storage and current tab
are separate. Normal launcher sessions keep the feature off and do not
show the link.


### Exact black and silent gaps

Set an integer number of blank frames before each cut or after the last
cut. Earlier project documents omit both fields and therefore keep a
zero-gap timeline. The sequence In/Out labels and the 120-frame limit
include these gaps. They render as black frames and, on an audible
timeline, exactly zero samples at the rational audio boundary. 29.97
and 59.94 audible timelines need five-frame gaps; 23.976 permits each
frame because that is exactly 2,002 samples. Silent timelines can use
single-frame gaps at any profile and remain video-only. The EDL tool
refuses to export a timeline with gaps rather than moving cuts.
A gap may contain independent audio if placed on the separate WAV track.
There is no transition or general compositing. See the bounded upper video track below.

    CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_gaps_browser.cjs


### Separate exact PCM WAV track

Use the Audio Original picker for a registered 48 kHz stereo PCM16 or
PCM24 WAV (no resampling, up to 12 seconds and 4 MiB). Add a clip, then
set its source In, sequence start and length in project frames. Source
references are bounded to the first 240 project frames of the WAV. At most
four clips on this audio track may lie within the video extent; clips
cannot overlap each other. They can overlap embedded video sound or
play over black gaps. At 23.976 each frame is 2,002 samples; at 29.97
and 59.94 audible boundaries use five-frame units. With no embedded
sound, the video can still contain individual-frame cuts or gaps if
the complete timeline and the WAV clips align to exact samples.

The renderer keeps source sample order and left/right channels. By default it sums signed PCM24 samples at unity. The optional track
mix settings below apply before the sum. There is no limiter or resampling. If any exact sum would overflow PCM24, output is refused
without a partial file: use a quieter audio copy. An audible timeline
uses PCM MOV and is decoded after muxing to check every expected sample.
EDL export refuses a separate audio track rather than discarding it.
Existing projects without the optional audio track keep their behavior.

    CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_audio_track_browser.cjs


### Video/WAV track gain and mute

The embedded video audio and the independent WAV lane each support
integer −24 to +12 dB and independent mute. Set both on the fractional
workbench; changes are stored in the saved revision. Projects without
settings use unity gain and no mute. The picture, clip positions and
clock do not change. Muting a present audio lane writes exact zeros
at its affected samples and retains the audio track's sample duration.

The mixer fixes each dB coefficient on the rational 1/2^24 grid, rounds
each signed scaled PCM24 sample to nearest with ties away from zero,
and sums in wider integers. Only the final sum is checked for PCM24
overload. It refuses a clipped master instead of limiting or changing
gain. Any non-default gain/mute configuration prevents EDL export so
the mix is never lost silently. There is no per-clip gain, pan, keyframe
automation or generalized audio mixing graph in this workbench.

    CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_audio_mixer_browser.cjs


### Opaque upper video cuts

Add up to four same-profile silent originals to the upper video track.
Set their source frame, position and length inside the base timeline.
Upper cuts cannot overlap each other. They replace the full-frame image
while present, including over a black gap, and the base image resumes
at its original frame. Embedded base audio and the independent WAV lane
keep their exact clocks and settings even when the upper track covers
the picture. A source with audio is refused on the upper track rather
than silently stripping it. EDL will not discard an upper track.

The planner chooses the winning picture source at integer frame
boundaries before transcoding, without a floating overlay clock.
This proves opaque cuts on two picture lanes, not transforms, partial
coverage, blending, transitions, alpha, more tracks or the ordinary
editor's timeline.

    CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fractional_upper_browser.cjs
