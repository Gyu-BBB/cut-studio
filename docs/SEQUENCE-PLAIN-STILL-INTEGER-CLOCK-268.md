# Plain PNG still alpha-sequence integer clock candidate

The corrected combined native smoke reached the third decoded PNG but
failed before its blue-pixel/inventory marker. No exact pixel or inventory
failure was observed. Source independently shows the sequence branch
excludes transparent output from existing plain integer timing; image2
-framerate 30 at one frame start 1/30 is emitted as 0.033333/TB (0.99999
ticks), not exactly one tick. This is a concrete frame-clock construction
defect, not proof of the observed immediate failure cause.

Reuse the existing exact-still frame-count trim, 1/fps timebase,
N+first PTS and half-open frame-index overlay gate for ordinary neutral
PNG input stills on PNG/TIFF sequence output only. Strict normalized
clip shape, no effects/retime/masks/adjustments/matte/transition/motion/
nontrivial transform/special source or track. Other paths, including
vignette-bearing stills and ordinary opaque output, remain unchanged.
Prepared pure cases cover five clocks, bounded edge frames, scope
and existing command construction. No runtime execution or acceptance
claim; peer review then actual corrected combined workflow required.
