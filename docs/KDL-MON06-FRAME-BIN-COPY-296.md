# KDL-MON-06 bounded frame-to-bin saved copy candidate

New explicit Korean/English button next to Frame PNG. The source must be an
already-saved, exact ordinary v1 1280x720 graph without 16-bit working mode.
The command makes a NEW saved project copy, does not modify the current saved
project or clips/tracks/markers/range, and adds one registered frame at bin
root. It reuses the native transparent sRGB proof compositor, admitting only
its supported still PNG cases with exact local sRGB profile, no P3 conversion,
video/title/transition/effect changes, or generic rendering. The native
result encoder is checked for exact RGBA8 dimensions, profile, chunk order,
CRC and bounded filter-zero scanline data; no original ancillary metadata.
Source bytes are captured from active registered assets into disposable
staging and identity/digests checked again before publication. The copy and
PNG registry are prepared in owned staging; publication uses exclusive links
with the project linked last and rollback only for created links (not a
crash-atomic multi-file filesystem transaction). The saved input must stay
byte-identical and original graph/registered source must still validate.
No source deletion, live project overwrite, alternate paths or arbitrary
media scan. On receipt failure the UI advises finding an independently
created copy in Open Project; never retries automatically. Stale editor
state cannot replace current edits. On confirmed unchanged UI the copy opens
and the same-origin registered PNG is downloadable.

## Future native guarded acceptance (not run)

Use a new isolated exact source worktree with the verified existing native
HTTP bootstrap, resource guards, kernel loopback policy, no existing user
projects or media, unchanged limits (do not broaden guard or reuse a failed
lane); peer review exact source/fixture/tool hashes before one scheduled run.
Synthesize two 1280x720 tagged sRGB RGBA8 stills with constant quadrants,
known opaque/transparent and 127-alpha overlap; use fixed actual local sRGB
ICC as already accepted proof profile. Independent PNG author/decoder,
not the product encoder/decoder, must compute expected source-over with
integer displacement and oracle all or fixed independently selected pixels
including transparent, upper/lower and partial-alpha pixels. Create bounded
native project with two stills and a marker, save/reopen, POST exact frame,
require 201, then independently GET the media file and saved new project.
Verify exact downloaded identity (size/SHA), RGBA PNG chunk/profile and
pixel oracle, new project ID and only name/id/assets changed, registry
exactly one new image+metadata, original project bytes and source bytes
unchanged. Refuse changed graph, wrong ID, noninteger/outside frame,
group/16bit project, unsupported video/title/effect/transition/untagged
profile; no registration or project changes on refusal. Independent
controlled publication collision must roll back owned links without touching
the prior file. Actual browser click/confirm/stale/copy-switch/download
and arbitrary video preview/transition parity/multi-format behavior are
additional gates, not inferred from native HTTP or pure tests.

The included pure tests exercise known exact encoder container validation,
extra metadata/wrong geometry/truncation refusal, exclusive link rollback,
bound descriptor reads and malformed pre-I/O input rejection. They are
source-only pending independent review. No runtime, full KDL-MON06,
UI browser, MCP, host, full regression or 188-core advancement claimed.
