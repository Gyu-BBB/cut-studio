### CUT-07: approved single-track ripple end trim

`--enable-ripple-trim-preview` exposes `preview_ripple_trim`.
`--approve-ripple-trim-copy PROJECT CLIP TRACK END_FRAME REVISION` permits
one matching `apply_approved_ripple_trim_copy` in a private new project.
The original clip stays present: only its exclusive right edge moves
earlier, remaining nonempty. Its timeline start and source In do not move.
Up to eight ordinary later clips in the same track shift back by exactly
the trimmed frame count, retaining offsets, gaps and source windows.
Other project data remains unchanged. The original is never modified.

The native ordinary cut validator and the CUT-06 ripple guard are shared.
Locked, linked, overlapping, dynamic, special-role, transition and matte
dependencies or any other sync-ripple track fail closed. No left trim, growth,
multiple tracks, media reads, caller-supplied destinations or remote access.

Official SDK exercises approval, half-open frame bounds, immutable bytes,
no partial copy on downstream failure and mode inventory. Isolated Mac
Chrome tests native right-edge pointer drag with Ripple Trim enabled,
save/reopen, decoded timeline cut and PCM equality against the MCP copy.
