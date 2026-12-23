# Protected standalone mask extent renderer
`mask_extent_render.py` consumes the separately validated workbench
document and exact registered source metadata. The invoking local route
must authorize the standalone source and pin/hash it before providing a
private snapshot path; the helper independently checks regular owner-only
link identity and bounded size, makes a private copy, optionally checks
the supplied SHA-256, and checks unchanged identity before returning.
No ordinary timeline, existing alpha masks/layers or privacy operation.

- `render_frame(doc,asset,source,relative_frame,...)`: one masked RGBA PNG.
- `preview_frame(...)`: original standalone source frame only for approved
  fresh source; not a route for viewing beneath a mask on a timeline.
- `render(doc,asset,source,new_output_zip,...)`: owner-only newly linked
  PNG ZIP, fixed safe frame names, receipt width/height/frameCount/fps/
  sourceInFrame/format/sizeBytes. No overwrite. All frame PNGs <=1 MiB,
  archive <=64 MiB; no arbitrary destination exposed by the helper's caller.

For video, exact silent H.264 8-bit yuv420p MP4/MOV, independent whole
bounded source frame-clock proof (<=120 frames, no audio, 30 fps, source
presentation timestamps 0..N-1, no rotation/HDR) before selecting the
relative ordinal plus sourceInFrame. Static supported PNGs preserve
straight RGBA. Rectangle coverage inclusive on normalized pixel centers;
ellipse unit disk inclusive. Original RGBA inside, fully zero outside.
No inferred details or restored hidden source content.

Independent integer oracle, 32x24 synthetic source, rectangle and ellipse,
three keyframes sampled (horizontal expansion 8/16/24 pixels, vertical
contraction 18/12/6). Static alpha-gradient exact full RGBA PNGs and
8-frame synthetic silent H.264 source with sourceInFrame=2; all 12 ZIP
frames plus frame/preview independently exact, source unchanged, no
overwrite, invalid SHA/frame/symlink and stale registered frame count
rejected. Workbench core regression also passed. No real user media.

### Protected MCP geometry plan (not a renderer)

`--approve-mask-extent-plan APPROVAL_ID PROJECT_ID REVISION RECORD_SHA256`
starts an **exclusive** local stdio host registering only
`inspect_approved_mask_extent_plan(approval_id)`, not ordinary project/media
tools. The operator supplies the SHA-256 of the exact owner-only native
append-only revision record in the dedicated workbench directory. The host
pins that private directory, opens only the approved revision record and
checks possible newer revision names for that same project, without listing
any directories. It rejects stale revisions, altered bytes, links, unsafe
permissions and caller-supplied paths. The result contains the native
aggregate plan, exact paired geometry keys and integer revision only, never
project/asset IDs, sourceToken, digest, path, approval token, source bytes or
render output. Neither protected source files nor ordinary projects/media
are opened; sourceBindingRechecked is explicitly false. It is a manual
geometry read-only plan, not automatic tracking or a fresh source proof.
