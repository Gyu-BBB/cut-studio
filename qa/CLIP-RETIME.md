# CUT-16 · Clip speed and freeze frame

Select a time-based clip on the timeline and use **속도 · 정지 프레임** / **Speed · Freeze Frame**. The tool keeps the timeline In and duration fixed. Play rate maps sequence time t to source In + t × rate. The source window shown is half-open and must fit in the available asset. Video/audio rates are 0.5, 0.75, 1, 1.25, 1.5 and 2×; audio uses browser pitch-preserving playback and FFmpeg atempo on export. Choose 1× to remove the setting.

To freeze a video clip, put the playhead inside that clip before opening the tool, then select **Freeze frame at playhead (silent)**. This holds one source frame for the whole clip and does not ripple the timeline. For a different frame, first restore 1×. Use Undo to restore the previous setting. A freeze makes only that clip silent. Effects/transforms remain in timeline time and can still animate over the held source.

Locked tracks and linked/detached/extracted audio are rejected. First remove existing tracked masks (ordinary masks are fine). Trim, split, boundary slicing and Roll/Slip/Slide require returning to 1×; whole-clip moves remain supported. Retimed waveforms are hidden rather than showing an incorrect unscaled envelope. FCPXML/XML/EDL export rejects retimed timelines rather than silently losing these settings. No ramp, reverse, interpolation/optical flow, audio stretch on freeze, or ripple mode. Fractional timestamps, variable-rate and source/sequence mixed-rate preview frame selection are not verified to be bit/frame identical across browser/decoder implementations.

Run on Mac:
- `python3 qa/test_clip_retime.py`: bounded schema / source checks, exact decoded same-rate CFR frame identities for five non-default speeds at 24/25/30/50/60 fps;
- `node qa/test_clip_retime_browser.cjs`: isolated real Chrome, 30 fps synthetic source, Korean + English dialog, nonzero source In and timeline start, locked/out-of-source refusals, project save/reopen, preview pixel checks, output MP4 decoded boundary pixels for 0.5× / 2× and freeze; decoded source tone frequency at 2× and silence for held video; single undo.
