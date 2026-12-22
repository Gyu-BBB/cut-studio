# GFX-15 · Linked native still sources

On an ordinary still-image clip, use **Linked image source → Enable
editable source link**. The section remembers the unmodified original,
lets you choose a same-dimension project image as the active source,
and can restore the original in one click. No uploaded pixels are
changed. The clip's existing transform, opacity, and editable effect
stack remain independent of the images. Supported originals have
sides between 1 and 1920 pixels. Other authored graphic documents
such as editable brush strokes or a clone stamp cannot share this
source link on the same clip.

Use chronological effect stack move-up/down to change filter order.
The native project and portable package preserve original/current
sources and effect ordering. PNG outputs composite the active source
and effects; interchange cannot preserve the editable link and is
rejected. This is neither a Photoshop Smart Object exchange nor shared
multiple-instance updating, deeply nested compositions, or external
paths/plugins.

Mac Chrome regression: `node qa/test_linked_source_browser.cjs` checks a
pair of same-size synthetic images and an ignored mismatched image,
source replacement and reset, unchanged filter settings and transforms,
different results on swapping posterize and grayscale, native reopening,
pixel assertions on exported PNG, original bytes, and media-inclusive
portable ZIP import.
