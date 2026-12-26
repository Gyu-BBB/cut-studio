# GFX-16 · Brush tip profiles

Inside Brush, choose a pressure curve, hardness, built-in smooth/grain alpha texture, and stamp spacing. Pen PointerEvents supply pressure; mouse and other pointer types use fixed full pressure. The curves alter radius while retaining a 15% floor. Hardness controls the alpha edge, grain is a deterministic built-in mask, and spacing is a percentage of the unpressured brush diameter. There is no texture-file import, tilt or arbitrary curve editor. Captured samples and chosen settings remain with each native editable stroke. Older geometry-only strokes keep the exact old raster replay method. Limits bound retained points and the amount of stamps one stroke can draw.

Mac Chrome check: `node qa/test_brush_tips_browser.cjs` uses normal mouse plus synthetic CDP pen events with real browser pressure fields, compares pixels and saves/reopens before a real PNG download. It does not claim verification on physical tablet hardware. Run `node qa/test_editable_brush_browser.cjs` to verify existing stroke edit behavior.

## Re-edit a saved stroke

In the brush layer editor, open **Saved brush strokes** and choose
**Stroke settings** beside a pressure-aware stroke. Its curve, hardness,
alpha texture and spacing can now be changed independently after
reopening. The preview redraws from the recorded coordinates and
pressure values; the controls do not edit those samples or alter
neighboring strokes. **Apply stroke changes** commits the brush document;
closing beforehand discards the local edits. The top controls are still
used only for new strokes. Legacy flat strokes remain unchanged; sampled
ABR bitmap strokes allow curve and spacing edits but keep their original
bitmap edge/alpha, so hardness and texture controls are disabled.

The Mac Chrome browser regression creates two standard DevTools pen
pressure fixtures and real mouse strokes; it does not use a physical
tablet. Changing the saved 0.25-pressure stroke from Firm to Soft
increased measured radius from 16 to 46 px, with the other test pen
stroke remaining 62 px. Changing one mouse stroke from 100% spacing
to 15% (with its own hardness/texture changes) filled a measured gap
from alpha 0 to 255; the other grained stroke retained its original
samples. Reopening preserves all input points/pressure values, edited
tip values, and preview; an actual decoded PNG confirms the new
appearance. The ABR browser regression checks that bitmap alpha
controls remain unavailable with original bitmap pixels unaffected.
Legacy raster brushes, the curve formulas, texture seeds and spacing
rendering algorithms are not modified.

The same protected test reopens a deliberately installed native legacy
two-coordinate flat stroke alongside pressure-aware strokes, confirms
there is no tip-edit action for the legacy stroke, and confirms it
remains byte-equivalent as a JSON stroke after reapplying the document.


## Physical pen operator handoff (separate optional diagnostic)

A standalone local test page is available in versions including this feature.
Start Cut Studio normally, then open a **new tab** at the same local loopback
host/port with `/pen-diagnostic.html` appended. Do not navigate away from an
open unsaved project. This page does not load a project or media, alter
editor state, retain strokes, or change preferences. Korean is the default;
English is selectable without persisting a preference.

1. Connect the chosen pen tablet and driver to the Mac. Click **시작 / Start**
   on the diagnostic page. The displayed platform capability booleans show
   whether this browser exposes PointerEvent and pointer capture.
2. Touch the pad lightly and then more firmly, make a few movements entirely
   inside the pad, tilt the pen horizontally/vertically, lift, and repeat.
   Move the contacting pen outside once before lifting to check capture
   lifecycle. Mouse/touch presses are counted separately, not treated as pen.
3. Select **종료 / Stop**. Review the browser-reported pen-contact counts,
   pressure min/max, native brush-normalized pressure min/max, tilt axis
   min/max, completed/cancelled/interrupted contact counts and pointer
   capture attempts/acquired/got/lost counts. A min/max of the same force
   or tilt does not establish variable force or tilt support.
4. Click **집계 JSON 저장 / Save aggregate JSON** to download
   `cut-studio-pen-diagnostic.json` if you choose to share the result.
   Reset discards this page's counters. Closing/reloading the page also
   discards the in-memory session. No automatic file or network upload
   takes place. Collection starts only on the explicit Start action,
   stops on request or after 2,048 accepted events, and only the pad
   receives pointer handlers. A captured outside move does not contribute
   pressure or tilt; release/cancel/capture lifecycle counts can complete
   an already started in-pad contact. Raw positions, stroke paths,
   pressure/tilt sequences, time series, pointer IDs, device identity and
   browser identification are not retained in the report.

This is a bounded diagnostic, **not** automated physical hardware
certification. Chrome's browser-trusted input can be generated by DevTools;
`fixtureStatus` reports browser observations/untrusted scripted events and
`physicalHardwareVerified` is always false. A real operator must separately
confirm physical use and actual editor brush behavior. Tilt is inspected
only as a browser capability; brush tilt rendering is not implemented.
The report describes delivered browser events, not raw sensor sampling.

Verification on Mac: four Node tests of the recorder, the editor's existing
pressure normalization, explicit-start local DOM, contact/capture safety,
privacy, unavailable API handling and aggregate download cap passed.
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_pen_diagnostic_browser.cjs`
passed the isolated actual native Chrome page, with synthetic DevTools forces
.25/.85 and tilt X -25/35, Y -22/20. Capture acquired/got/lost, pressure .99
from a move outside the pad was excluded, and the local downloaded JSON
exactly matched the displayed aggregate. No source media, video or actual
tablet was used. GFX-16 stays partial pending a physical tablet acceptance.

## Bounded coalesced stylus movement (separate .191 candidate)

The existing editor recorded only one dispatched `pointermove` location and
pressure. Fast pen moves can contain multiple actual browser samples within
that event; using only the aggregate loses bends and intermediate pressure
peaks. The editor now consumes a valid bounded `getCoalescedEvents()` list
for the active captured pen only, instead of drawing the aggregate as an
extra sample. W3C Pointer Events 3, [§10.1](https://www.w3.org/TR/pointerevents3/#coalesced-events),
describes the coalesced list and chronological order. The parent event is a
summary and is not appended to a valid list. Predicted events are never
requested or retained. This improves recorded motion fidelity when a
browser actually provides multiple samples; it does not invent detail.

- Same pointer ID/type/primary, bounded finite pressure/coordinates,
  chronological event timestamps not later than the parent. Invalid, empty,
  missing, throwing or oversized (>2,000) lists use the original single
  dispatched event path. Non-pen mouse/touch behavior is unchanged.
- Consecutive identical normalized position+pressure triples need not consume
  point budget; same-position different-pressure samples remain valid. A
  bounded batch still shares the existing 2,000-point per stroke and
  10,000-point per layer limits, ordered append and existing localized limit
  messages. Existing pressure clamp, interpolation, dab geometry/limits,
  erase and bitmap modes, input capture/cancel, undo and v1 saved documents
  are unchanged; no new fields, persisted timestamp/device identity or
  migration. Existing data and all former brush strokes replay as before.
- Pure deterministic Node fixture checks three actual synthetic coalesced
  samples preserve bend and .9 intermediate peak against the old single
  parent .2 endpoint; independently rasterizes the actual generated tip
  alpha/dab rectangles in a software Canvas command model, verifying the
  bent region is covered only by the new sample sequence. Tests include
  malformed/foreign/out-of-order lists, oversized input, no API, no predicted
  events, mouse fallback, exact capacity, identical-point dedup, stationary
  pressure change, deterministic JSON replay and eraser geometry. This pixel
  model is not actual browser Canvas rasterization. Native Python validation
  confirms identical v1 roundtrip and previous bounds. Existing four pure
  pen diagnostic tests pass. No hardware, browser, local HTTP or actual
  project file was used. Physical tablet calibration and real editor/browser
  acceptance remain open; GFX-16 remains partial/reverification.
