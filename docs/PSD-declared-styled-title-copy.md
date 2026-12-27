# Experimental declared-style PSD title conversion

Choose **Copy declared PSD text style** (PSD 선언 스타일 편집 제목 사본)
on an empty 1280×720 timeline with no adjustment and two available tracks.
This is an explicit separate route, not automatic PSD text import or an
extension of the older visible CUT-glyph title-copy/MCP routes.

The supported authored profile is one visible Normal RGB8 sRGB full-canvas
layer with exact 72×72 dpi resolution, explicit four-channel merged alpha,
exact raw cache/merged planes and one TySh descriptor. The text descriptor
contains a bounded ASCII literal and independently structured EngineData:
one font, one complete uniform character run and one paragraph run,
(original verified left profile; right/center source extension described below),
the same text plus exactly one terminal CR in the engine string, direct
ArialMT PostScript font name (the fixed local Arial font file must expose
that exact name), 24–96 integral points, explicit non-stroked fill with
exact 8-bit RGB, neutral typography fields and a no-warp descriptor.
Pure translation maps the declared point-text anchor to native title coordinates
using the editor's baseline offset (x=tx/1280, y=(ty−0.32×size)/720).
No unknown keys, duplicate fields, other fonts, multiple runs, styles,
wrapping, transformations or resource/metadata guessing are accepted.

The consent preview separately displays the declared literal and style data
and the exact cached source raster. This is **not OCR** or a proof that the
metadata literal, original font rendering and visible source have pixel or
glyph parity. The source bounds/color/alpha envelope is checked, including
zero RGB beneath transparent pixels; the user's original PSD file is untouched.
Approval binds the exact source SHA256 and UI verifies that returned title
fields match those previewed. The original source raster is registered byte
exact as a PNG and stays visible. A new ordinary editable text clip inherits
the explicit font/size/color/alignment and baseline placement, initially
muted on its own track. Change its text or style, reveal the title and mute
the source for a replacement; restore the source by switching track visibility.
No Photoshop text re-export or MCP expansion is claimed.

References for the framing and researched read-only dictionary structure:
- Adobe Photoshop File Formats Specification, TySh, Descriptor,
  resolution resource and layer info:
  https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/
- psd-tools upstream EngineData and typesetting read-only structure:
  https://github.com/psd-tools/psd-tools/blob/main/src/psd_tools/psd/engine_data.py
  https://github.com/psd-tools/psd-tools/blob/main/src/psd_tools/api/typesetting.py

This implementation deliberately accepts only the independently authored
dialect. Photoshop's other engine dictionaries and fields are not claimed
covered, and the native font renderer and layout may differ from Photoshop.

## Proof boundaries and held native render acceptance

The independent pure fixture authors TySh and typed EngineData without
product serializers, using a small recognizable synthetic bitmap (not
claimed Arial rendering) and verifies the exact original cached pixels,
declared style fields and native baseline geometry. Shared native project
validation checks both tracks, exact title fields, changed text/size/color,
and source restoration without altering original bytes. Refusals cover
unknown/duplicate fields, multiple or wrong-length runs, mismatched text,
font, warp, transform, non-neutral style, DPI, hidden RGB, outside bounds,
fill, merged mismatch, unavailable font and incorrect SHA. The pure JS
fixture runs the actual report/consent logic with mocked DOM/fetch only.

Actual native renderer/UI proof is **held**, not executed. A later fresh
reviewed disposable worker must explicitly exercise the following separate
acceptance cases with no ordinary app or project access:

1. Register the independently authored fixture through exact preview/cancel
   and SHA-bound apply in a new private native root; verify the decoded PNG
   RGBA and original file digest. Save/reopen a two-track native project.
2. One-frame native PNG sequence export with the title muted must match
   the independent cached source RGBA. This is the default visual state.
3. Reveal the native title and mute the raster. Render a single frame using
   native font/size/color/left baseline. Compare against an independently
   authored fixed Arial reference at the declared native geometry (native
   renderer parity only, not Photoshop raster parity). Verify visible
   pixels and that subsequent edit of text, size and RGB changes the
   rendered reference appropriately. Original source bytes remain exact.
4. Restore the source raster, mute the title, save/reopen, and rerender; exact
   original cached pixels and source hash must be recovered. Reject unsupported
   input and wrong digest without registering new assets or changing inventory.

Use existing owned-session WNOWAIT/idle/resource guard limits with fresh
read-only source verification, private scratch, fixed loopback exclusion and
explicit authorization; no old browser/live server launcher. This profile
does not satisfy XCH-10 general Photoshop compatibility.

## Accepted bounded native witness

The reviewed witness commit `aeb8d769138562e6810d174fa67f059aac6bf8d8`
was executed in an isolated guarded session (14495), exiting 0 with status
`passed`. All stages entered and were accepted without mismatch. Four native
PNG outputs were checked: the initial and restored raster each exactly matched
all 921,600 source RGBA pixels; the declared title and edited title passed
the independent native geometry and opaque-color checks. The edited text,
color and size persisted. All eight invalid-preview and eight invalid-confirmed
cases, and wrong or stale consent digests, were refused. Prior inventory,
input and retained original source were unchanged. Kernel loopback control,
owned process-group cleanup and private scratch cleanup passed.

This verifies only the stated native declared-style profile. Photoshop host,
browser UI, and MCP were not exercised. It does not certify Adobe glyph/layout
parity, arbitrary text layers, full XCH-10, or a public application release.

## XCH-10 alignment extension (source candidate, not executed)

Explicit authored one-run right/center point-text styles now retain the native
`textAlign` value instead of rejecting them. The upstream psd-tools
[Justification enum](https://github.com/psd-tools/psd-tools/blob/main/src/psd_tools/constants.py)
maps 0 left, 1 right and 2 center. No justification variants are admitted.
The cache rectangle must be exactly anchor-relative: left starts at zero,
right ends at zero, center is symmetric. Integer bounds, basic font/style,
exact RGBA, neutral transform, consent digest, source preservation and the
muted editable-title workflow are unchanged. No host equivalence or extra
paragraph styles. New independent fixture checks both right/center wire IDs,
geometry, cache pixels, preview/apply and invalid anchor; mocked consent checks
alignment matching and rejects altered response. These tests are written, not
executed; actual native app/PNG render and browser/Photoshop/MCP remain open.
