### CUT-12: exact operator-supplied native track rename

`--enable-track-rename-preview` exposes `preview_track_rename`.
`--approve-track-rename-copy PROJECT TRACK REVISION LABEL_JSON` permits
one exact `apply_approved_track_rename_copy` on the saved revision. The final
argument is an ASCII JSON string (Unicode can use JSON escapes). The new
label must be single-line, already trimmed, and 1–80 UTF-16 units; control,
invisible format, surrogate and line-separator characters are rejected.
Use only intended local operator-supplied text: the startup argument is
visible to the local operator.

The read-only preview never compares against the saved label or reveals any
label. The exact approved write declines a no-op and does not echo either
label. Existing clip locations, track locks and other project fields remain.
The original is unchanged. Native track settings permit renaming even when
the track's clip edits are locked; this tool follows that distinction.
No media reads, filesystem paths, remote access or live-project writes.

Official MCP SDK fixtures check redaction, no comparison oracle in preview,
multilingual UTF-16 boundaries, exact scope, stored locks and stale/reused
approval. Isolated Mac Chrome compares save/reopen state and decoded
H.264/PCM with a separate native track-settings rename.
