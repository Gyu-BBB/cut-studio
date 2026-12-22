# GFX-08 · Native clone stamp (still-image subset)

Select an ordinary still clip, open **Edit clone stamp**, and click a sample
point and a target. Choose a radius between 1 and 128 source pixels; both
circles must fit completely inside the image (3–1920 px per side). A sample
is always taken from the unchanged original, including its alpha, and only
pixels inside the target circle change. The sample and destination may
overlap. The dialog can compare the result and original without saving.

One editable stamp per clip is retained in the native project/portable
package with a distinct same-size rendered PNG and the untouched source.
Use the inspector switch to restore either original or stamped appearance
without deleting the recipe. The ordinary clip geometry and effects still
apply. Applying the stamp on a clip already carrying a brush, fill, vector,
or region-fill document is not supported. Project exchange rejects editable
stamp recipes rather than discarding them silently. This is a hard-edged
clone, not a healing algorithm, unrestricted multi-stroke brush, Photoshop
editable layer, or separate timeline track.

Mac Chrome regression: `node qa/test_clone_stamp_browser.cjs` uses only
a synthetic color tile, tests before/after, save/reopening, actual PNG
download pixel values, original-byte equality, and package ref remapping
with the stamp disabled.
