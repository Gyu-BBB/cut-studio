# GFX-08 · Native clone and manual healing (still-image subset)

Select an ordinary still clip, open **Edit clone or healing**, and click a sample
point and a target. Choose a radius between 1 and 128 source pixels; both
circles must fit completely inside the image (3–1920 px per side). A sample
is always taken from the unchanged original, including its alpha, and only
pixels inside the target circle change. The sample and destination may
overlap. The dialog can compare the result and original without saving.

A single editable operation, or the stack described below, is retained in the native project or portable
package with a distinct same-size rendered PNG and the untouched source.
Use the inspector switch to restore either original or stamped appearance
without deleting the recipe. The ordinary clip geometry and effects still
apply. Applying the stamp on a clip already carrying a brush, fill, vector,
or region-fill document is not supported. Project exchange rejects editable
stamp recipes rather than discarding them silently. **Clone** copies a hard-edged
circle. **Tone-matched healing** uses a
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
with the stamp disabled. The same suite with `--healing` checks a separate synthetic defect,
adapted source texture and target tone, transparent reference rejection,
feather boundary, and unchanged partial/transparent alpha.

## Editable retouch stack

After defining the first sample and target, select **Add retouch operation**
to keep up to six ordered clone and healing operations in the same clip.
Select an operation in the list to adjust its points, mode, and radius.
Each operation has its own visibility switch. Move its application
earlier/later or remove it without flattening the remaining settings.
The dialog can compare the whole working stack against the original; the
inspector can disable and reenable the entire applied stack.

Sample pixels always come from the unchanged source image. Operations
are computed in displayed order onto the previous results, so later
operations affect overlapping targets and use the current destination
ring for healing. Clone copies sampled RGBA; healing retains destination
alpha. The project stores editable metadata and a separate full-size
PNG result, not permanent edits to the source. Undo/redo, native
projects and portable packages preserve the stack. Legacy single-stamp
version 1 and single-healing version 2 are unchanged and only become
version 3 stacks when another operation is added.

This is an editable stack within a still clip, not separate tracks in
the timeline, a freehand multi-stroke brush, automatic inpainting,
Photoshop retouch-layer interchange, or moving-video repair.

`node qa/test_retouch_stack_browser.cjs` in Mac Chrome creates clone
and healing operations, reorders them, compares before/after, toggles
each independently, tests undo/redo and native/portable reopening,
and checks a real transparent PNG against unmodified original bytes,
zero/half alpha and both selected pixel regions.

## Named child layer

After applying a retouch, choose **Add retouch to the layer list** in the
inspector. Open **Layers**, then expand the parent image's clip group.
Its retouch child has an independent display name and visibility switch,
and **Edit retouch layer** opens its editable operations. Editing a hidden
layer does not display it. Each still clip can have one such child; other
clips, including separate uses of the same original image, are unaffected.

The child inherits the clip position/scale/duration. Instead of overlaying
a derived image on top of the original and making erased alpha show
through, it selects the same-position retouched raster or the untouched
source as mutually exclusive inputs. Its identifier and name persist
across native reopen and ZIP import; the ZIP remaps media identifiers
normally. It is not a detached movable track, a layer in a Photoshop
file, or an effect on moving-video clips. Legacy v1, v2, v3 recipes
remain usable without conversion, or can be promoted without rebaking.

Mac Chrome: `node qa/test_retouch_child_layer_browser.cjs` tests a
positioned alpha-removal clone, opening the layer tree, naming and
independent visibility, hidden edits without a visibility change,
native/portable preservation, and decoded still PNG, transparent PNG
sequence, and MP4.
