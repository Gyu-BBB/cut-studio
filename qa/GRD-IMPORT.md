# PST-08: edited Photoshop GRD color/opacity stops
Open **Fill layer → Import Photoshop GRD** and select a compatible preset. Its RGB and opacity tracks stay independent; their stop positions/values and fill angle can be adjusted separately. Endpoints remain fixed at 0 and 4096. Applying the gradient creates a normal native editable fill document plus its generated PNG image. Reopen **Edit fill layer** to change the recipe. The composited raster is used for ordinary output; the app does not serialize GRD or claim editable Adobe exchange.

The data-only reader opens an 8BGR version-5 file with a version-16 descriptor and explicit custom RGB colors, default 50% midpoints, smoothness 0, separate ordered stops with both endpoints on each track, and 2–16 stops per track. Input is bounded to 128 KiB, bounded descriptor depth/count, and validated units. Channels are rounded to RGB8; Cut Studio interpolates the encoded RGB components and alpha separately. This is a defined native rendering, **not** a claim that Photoshop's color-managed interpolation or dithering is identical. Other smoothness, custom midpoints, noise, foreground/background colors, non-RGB, and additional descriptors/unknown fields are never converted.

References: [Adobe Photoshop File Formats descriptor structure](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) and [tonton-pixel's GRD v5 ActionDescriptor documentation](https://github.com/Investigamer/json-photoshop-scripting/blob/616412475633340eeb01840bdabcdea9b6c1d084/Documentation/Photoshop-Gradients-File-Format/README.md). No external executable or source code is incorporated.

Run `node qa/test_grd_gradient_browser.cjs` on Mac. It downloads actual Chrome PNG output at five positions against a data-format fixture with 3 RGB and 4 independent opacity stops. Predeclared bounds are RGB ≤2 and alpha ≤1 code values; measured RGB max was 1 and alpha max 0. Native save/reopen/edit and rejected files are covered. Optional `CUT_STUDIO_EXTERNAL_GRD` can point to [the pinned independent Photoshop fixture Fantasy.grd](https://raw.githubusercontent.com/Investigamer/json-photoshop-scripting/616412475633340eeb01840bdabcdea9b6c1d084/JSON-Action-Manager/tests/resources/Fantasy.grd). The actual Adobe fixture decodes correct magenta/yellow and 100%→50.196% opacity but uses smoothness 4096, so the UI displays its stored stops and explicitly refuses conversion. No Photoshop desktop comparison was performed.

## GRD preset collections and inspection

Photoshop GRD v5 stores a list of gradients, not a single mandatory preset.
On files with up to 16 list entries, the fill dialog exposes the entries in
file order and requires **Use selected gradient** for a compatible one. It
does not silently pick the first member. The 128 KiB file, descriptor item,
stop count and nesting limits still apply; unknown descriptor encodings,
truncated structures and trailing data fail closed for the file.
When an RGB custom-stops entry is readable but smoothing or a midpoint is
not supported by the editor's native interpolation, it is shown read-only.
The original positions, RGB8 values, opacity percentages and midpoint tags
remain separate; no layer is produced. The display rounds percentages to six
decimal places, not the stored alpha used for an eligible edit. Other member
structures with known descriptor encoding may appear as unsupported names
without guessed stop values. Single compatible presets still load directly
into the editing form without committing a layer.

The optional independent fixture is pinned to repository commit
`616412475633340eeb01840bdabcdea9b6c1d084` and SHA-256
`5a7535651b240c7dc5aa932f76dce158bbc9099cdccf1df6b266d59f7bb9e42c`.
The upstream repository's [GPLv3 license notice](https://github.com/Investigamer/json-photoshop-scripting/blob/616412475633340eeb01840bdabcdea9b6c1d084/LICENSE.txt)
is not imported as editor code. No third-party fixture is checked in. For
the mixed collection test, the unmodified member descriptor is wrapped
at test time alongside native synthetic fixtures, one with a custom
midpoint (read-only) and one with known 0/50 interpolation (editable).
The pinned source proves format readback, not pixel parity: it reports
magenta/yellow, 100% / 50.196078% opacity and 100% smoothness. Only the
independently defined editable chart is compared at five positions.
