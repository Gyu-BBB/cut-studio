# GFX-05 · Editable brush strokes

Draw via **Brush**. Save the project; select its brush image clip, then choose **Edit brush strokes** in Properties. The ordered stroke list can delete one brush or eraser stroke and retain all others. New strokes can also be added. Cancel does not change the clip. Applying a change creates a fresh PNG snapshot and preserves the original source media, timeline geometry, and previous undo state. Existing flattened brush images are not retroactively made editable.

The native image clip stores its bounded stroke document (100 strokes, up to 2,000 points per stroke, and 10,000 points total), paired with a PNG raster read by normal preview and render. Opening the editor shows the untransformed brush canvas; other layer content is not baked into its raster. Native portable packages carry the stroke document and its corresponding PNG. Exported frames/MP4 and other editor interchange do not carry editable strokes.

Mac Chrome regression: `node qa/test_editable_brush_browser.cjs`. It draws two strokes with actual pointer events, saves and reopens the project, deletes only the first stroke, verifies source and prior PNG bytes, then checks the expected background and retained stroke in the program preview and a downloaded frame PNG.
