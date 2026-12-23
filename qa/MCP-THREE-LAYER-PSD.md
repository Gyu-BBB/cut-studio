# XCH-09: approved three-source native layered PSD
`--approve-three-layer-psd PROJECT FRAME SHA256_JSON REVISION` opens
`preview_approved_three_layer_psd` and `export_approved_three_layer_psd`.
Hashes are exactly three registered PNGs in saved bottom-to-top track order,
including one optional muted track. Only a private root and image/PSD output
folders; one exact revision/frame and no arbitrary paths, source edits, or
publications. Metadata preview reads no PNGs. Export verifies all three
registered sidecars, PNG source hashes and pinned file identities, before
writing exactly one private PSD. Muted track pixels are never emitted in
the PSD (native visible-only output, **not** a hidden editable layer).
Reject effects, masks, privacy mosaic, overlays, adjustments, unusual
project colors, noninteger placement, nonnative scale, and unusual source
formats. Source RGB and alpha channels limited to 0/255; zero-alpha
hidden RGB rejected. Scope is 1280x720, full-canvas or small <=320 px
native-size sources, opacity 25/50/75/100%. Full-frame opacity remains
editable PSD layer metadata, placed small layer opacity is baked into
pixels as native UI does. Ordinary binary-alpha layers and composite,
not Photoshop-host fidelity or arbitrary alpha/color/transform support.

Verification: official SDK wrong approval, invalid hash count, unknown
path, stale project, changed source, one-time output, owner-only output
mode, original files unchanged. Existing XCH-07 official SDK regression
and static catalog schema passed. Actual isolated Mac Chrome generated
three synthetic red/green/blue source PNGs and exported two native
snapshots (all visible, upper muted). Independent decoded layer images,
bounds, names, visibility and opacity matched exactly for both; whole
embedded composite was within one 8-bit code value. No user media or
Photoshop host used; XCH-09 remains partial.
