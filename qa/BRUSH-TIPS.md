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
