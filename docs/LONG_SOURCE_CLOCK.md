# Long MOV/MP4 original packet-clock check (MED-10, partial)

In Source Monitor → Original media information → **Check long source
clock**, Cut Studio reports native rational timestamps for the registered
original. The audit reads compressed packet metadata only, not the proxy
or a color-converted derivative. It covers one AVC or HEVC video track
and one AAC mono/stereo track (44.1/48 kHz) in ordinary MP4/MOV/M4V,
5–12 minutes, at most 512 MiB, with packet/minimum-time/size budgets.
Files with extra tracks, unverifiable timestamps, or audio clock holes
are refused rather than guessed. Only one audit runs at a time.

The audit sorts native video presentation times independently of decode
order and compares packet timing with the declared track ends. It
reports the smallest and largest observed display intervals plus
the held video sample and audio sample coordinate at three common
track-clock points (first, midpoint, near the end). Track duration and
packet preroll are reported independently. This measures structural
container timing, not audio decoder clock, visible event sync, silent
or corrupt audio, playback speed/drift, or rendered output quality.

The real Mac Chrome fixture is an intentionally synthetic, low-resolution
301-second H.264 VFR/AAC source. Sample counts, short/long intervals and
the three reported positions are compared with an independent decoded
video frame list and audio sample arithmetic. Packet lists with a
missing middle audio packet or truncated final frame are rejected in
unit tests. Actual long phone VFR and separately annotated visual/audio
event timing remain unverified; see the rights-clear acquisition
checkpoint in MOV_AAC_SAMPLE_TRIM.md.
