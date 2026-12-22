# GFX-08 · Native clone and manual healing (still-image subset)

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
stamp recipes rather than discarding them silently. **Clone** copies a hard-edged circle. **Tone-matched healing** uses a
4–128 px radius to sample the texture and adapt its color to the existing
destination ring, then feathers the edge; the destination alpha remains
unchanged. Healing refuses circles that do not have enough visible ring
pixels. It is useful on manually selected small defects over a similar
background, not general-purpose inpainting; a hard background edge or
large defect is not a supported automatic repair. Neither tool is an
unrestricted multi-stroke brush, an editable Photoshop layer, or a separate
timeline track. Old native clone recipes remain version 1; healing stores
a distinct bounded version 2 recipe.

Mac Chrome regression: `node qa/test_clone_stamp_browser.cjs` uses only
a synthetic color tile, tests before/after, save/reopening, actual PNG
download pixel values, original-byte equality, and package ref remapping
with the stamp disabled. The same suite with `--healing` checks a separate synthetic defect, adapted source texture and target tone, transparent reference rejection, feather boundary, and unchanged partial/transparent alpha.
