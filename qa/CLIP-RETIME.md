# CUT-16 · Clip speed and freeze frame

Select a time-based clip on the timeline and use **속도 · 정지 프레임** / **Speed · Freeze Frame**. The tool keeps the timeline In and duration fixed. Play rate maps sequence time t to source In + t × rate. The source window shown is half-open and must fit in the available asset. Video/audio rates are 0.5, 0.75, 1, 1.25, 1.5 and 2×; audio uses browser pitch-preserving playback and FFmpeg atempo on export. Choose 1× to remove the setting.

To freeze a video clip, put the playhead inside that clip before opening the tool, then select **Freeze frame at playhead (silent)**. This holds one source frame for the whole clip and does not ripple the timeline. For a different frame, first restore 1×. Use Undo to restore the previous setting. A freeze makes only that clip silent. Effects/transforms remain in timeline time and can still animate over the held source.

Locked tracks and linked/detached/extracted audio are rejected. First remove existing tracked masks (ordinary masks are fine). Trim, split, boundary slicing and Roll/Slip/Slide require returning to 1×; whole-clip moves remain supported. Retimed waveforms are hidden rather than showing an incorrect unscaled envelope. FCPXML/XML/EDL export rejects retimed timelines rather than silently losing these settings. No ramp, reverse, interpolation/optical flow, audio stretch on freeze, or ripple mode. Fractional timestamps, variable-rate and source/sequence mixed-rate preview frame selection are not verified to be bit/frame identical across browser/decoder implementations.

Run on Mac:
- `python3 qa/test_clip_retime.py`: bounded schema / source checks, exact decoded same-rate CFR frame identities for five non-default speeds at 24/25/30/50/60 fps;
- `node qa/test_clip_retime_browser.cjs`: isolated real Chrome, 30 fps synthetic source, Korean + English dialog, nonzero source In and timeline start, locked/out-of-source refusals, project save/reopen, preview pixel checks, output MP4 decoded boundary pixels for 0.5× / 2× and freeze; decoded source tone frequency at 2× and silence for held video; single undo.

## Reverse subset (CUT-21)

The speed dialog offers **1× Reverse (silent)** for an unlinked local video. The selected source span is played and rendered from its last frame through its first frame; timeline start, length, and the in point stay fixed. Reverse is always silent for this clip (other timeline tracks remain audible). It uses paused frame-indexed original-video seeks in preview, not negative browser playback rate or a proxy. Existing project operations requiring a forward timing model stay blocked until normal speed is restored.

Supported inputs are newly imported browser-compatible H.264 MP4/M4V (supported AAC if audio is present), with declared matching integer sequence/source FPS and consistent duration, zero video start, and frame-count metadata. Existing media without the timing metadata must be imported again. Video is capped at three seconds, 90 million decoded source pixel-frames per clip and 180 million per render. Matching metadata guards declared cadence; VFR or mixed-rate accuracy is not guaranteed. Ramps, optical flow, reverse audio, MCP approved export, and linked/tracked editing are not implemented by this subset.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_reverse_video_browser.cjs
python3 -m unittest qa.test_clip_retime
```

Actual isolated Mac Chrome test: select on a trimmed CFR 30fps H.264/AAC asset, scrub frames 7 down through 2 with a nonzero timeline start, save and reopen, decode all six emitted clip frames in reverse order, verify zero audio samples in its export while the source has a tone, preserve source bytes, and restore normal playback using the speed dialog.
