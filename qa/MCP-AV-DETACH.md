### CUT-20: exact native audio detachment into a new track

`--enable-av-detach-preview` exposes `preview_av_detach`.
`--approve-av-detach-copy PROJECT CLIP TRACK WINDOW_JSON REVISION`
permits one exact `apply_approved_av_detach_copy` in a distinct private
project. The closed window carries `timeline_start_frame`,
`source_in_frame`, and `source_out_frame_exclusive` and must match the
current frame-aligned ordinary video clip exactly. The source is already
registered with embedded audio and a same-rate saved frame-count hint.
No media files are opened by the tool.

The native **Audio Detach · New Track** operation allocates a new empty
audio track just before the first visual track, copies mute/gain/solo and
clip level, and reuses the exact source and timeline windows. It disables
embedded audio in the video row and creates reciprocal peer IDs, with the
audio row pointing to its originating video. No existing track is selected,
and no source media, other clips, or original project are changed.

This subset refuses locked, overlapping, already split, linked or dynamic
material, fades, active audio processing, transitions, mattes and track
or clip limits. Relink and unlink are not added here. The official SDK
checks scope and all-or-none copy semantics. Isolated Mac Chrome uses the
actual native detach button, resaves both copies and compares decoded
output to the unsplit baseline to detect doubled audio.
