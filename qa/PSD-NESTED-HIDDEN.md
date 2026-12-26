# XCH-09/10: standard nested PSD with one hidden child

The explicit **Import nested PSD incl. one hidden child** action accepts the
existing standard top-down PSD v1 two-level visible Pass Through hierarchy
with exactly one hidden non-base child raster. The authored hidden bit maps
to a native muted visual track, preserving its editable source RGBA, crop,
byte-exact opacity and folder ancestry. Other conditions are unchanged:
3–5 RGB8 sRGB raster layers, visible full-canvas opaque loose base,
bounded RAW/RLE/ZIP/prediction per-leaf and merged streams, no group effects,
hidden groups, hidden loose layers, multiple hidden leaves, or nonzero RGB
under zero alpha. The merged RGB is independently checked with the hidden
child excluded. There is no fallback or flattened import. The default,
legacy bottom-to-top PSD and PSB profiles remain visible-only.

The standard-order PSD export action asks explicit confirmation before
including recoverable hidden pixels. The resulting file has
`includes-hidden.psd` in its name; it is not a redacted sharing file.
The hidden flag, source planes, folder structure and visible-only composite
are written separately. Reveal the child in the editor to return to the
normal visible-only standard export. The existing project format already
stores muted tracks and folder paths; there is no new guessed metadata.

## Verification

Pure tests and a mocked DOM exercise the actual import report headers,
digest confirmation, explicit output consent/cancel, native validation and
independent binary source/merged comparison. Separate fixed guarded
HTTP acceptance is **not run in this candidate**. It is limited to a
synthetic 720p still with a closed nested inner folder and one hidden child,
mixed compression, independent source/merged comparison, save/reopen and
folder rename, canonical re-export/re-import, reveal-and-export comparison,
and refusal-before-mutation of invalid modes/digests/structures. Uses the
same existing resource, wall-time, idle, sandbox-loopback and cleanup
protections, not a weakened or extended execution boundary.

After separate exact source/clean-worktree review and approval, and fresh
resource and idle checks, the fixed witness invocation is:

```sh
cd /private/tmp/cut-hidden-ffmpeg-integrated-195
CUT_STUDIO_QA_GUARDED_PSD_NESTED_FOLDERS_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_nested_hidden_http --hidden
```

No browser/render/MCP/Photoshop host execution is asserted. XCH-09/10
remain partial, not general PSD/PSB equivalence.
