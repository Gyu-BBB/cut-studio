# GFX-16 approved native brush pressure geometry
`--approve-brush-pressure PROJECT CLIP TRACK STROKE_NUMBER REVISION`
enables `inspect_approved_brush_pressure` for just that saved snapshot
and 1-based stroke. Only a private root, ordinary single native image
clip and its single asset with valid built-in non-erasing brush document
are allowed. No media opens, file verification, rendering or settings
writes. Imported bitmap, legacy flat and erasing strokes are excluded.
The fixed Node adapter shares actual JS spacing and pressure-radius
walking with the native renderer. Reports aggregate pressure range,
point/dab count, spacing, tip curve/hardness/texture and continuous
geometric bounds/radius, rounded to 0.001 pixels (not exact alpha mask);
cap truncation is explicit. No color, raw stroke point data or paths
are returned. The tool does not claim transparency or pixel integrity
for arbitrary saved files; geometry describes the authored stroke only.

Verified SDK explicit approval and strict input errors, unchanged private
project with no media folder, schema/catalog. In isolated actual Mac
Chrome, synthetic transparent artwork received two simulated CDP pen
forces .25/.85 and a separate mouse grain stroke. Official SDK bounds
agreed with actual transparent frame PNG alpha footprint within 5 pixels
per edge; original saved project and source PNG remained byte-identical.
Existing native brush tip regression passed for texture and spacing,
independent saved tip edits, cancel, reopen and PNG output. Physical
tablet hardware is not present or tested; no GFX-16 completion claim.
