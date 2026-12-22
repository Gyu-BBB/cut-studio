# PST-10 — Adobe ASE palette import

- Open **ASE Swatches** in the Media panel, pick a local `.ase` file, review its colors and omissions, then select **Use supported colors**. The palette is available from the title text color and the brush color fields. One palette is stored in this browser; a cancelled, malformed or unsupported-only file does not replace it. No file is uploaded; no paths or script data are evaluated.
- ASE 1.0 RGB and Gray channel values use direct 8-bit quantization. Korean/Unicode color names and nested group paths are preserved; Gray produces matching RGB channels. Lab/CMYK, spot, and unknown entries are skipped with an explicit notice. Supported RGB/Gray global colors are fixed local colors, with the loss of global linking disclosed. ASE import does not reuse Adobe's ICC conversions or guarantee print matching. Photoshop desktop interoperability was not tested.
- Node QA: `node qa/ase_swatches_check.cjs` creates bounded synthetic binary fixtures covering nested group and Unicode, RGB/Gray channel values, unsupported color and special swatch notices, group truncation, invalid floats/channel values and oversize.
- Isolated macOS Chrome tested real file picker, Korean/English dialogs, named grouped swatches, explicit supported-color confirmation, 5,290 true RGBA title pixels with RGB [51,51,153] in the actual transparent PNG export, Gray `#808080` in the brush picker, saved-palette retention after reload and rejected input not overwriting the previous palette. No page errors.
- Format references: [Adobe's swatch exchange help](https://helpx.adobe.com/photoshop/desktop/adjust-color/choose-colors/share-color-swatches-between-applications.html) and [the swatch parser author's format implementation](https://github.com/nsfmc/swatch).

## ACO RGB extension

**Adobe Swatches** now also accepts Photoshop `.aco`: unnamed version 1,
named version 2, and paired version 1+2 when all stored color records agree
and in the same order. Named entries use the version 2 Unicode labels. ACO
RGB16 uses nearest RGB8 rounding (`round(channel / 257)`). Every non-RGB
ACO color, including Gray, CMYK and Lab, is explicitly skipped: this is not
a Photoshop ICC color-space transformation. Extra trailing data or inconsistent
paired records leave the previous palette intact. One local browser palette
with explicit confirmation is still used; no file is uploaded.

Source: [Adobe Photoshop File Formats Specification, Color Swatches and
Color structure](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/).
The independently distributed [CRAN swatches Tomorrow Night Eighties ACO](https://github.com/cran/swatches/blob/690dca5c3e8e9c58fa0421d8dc76fc7fe269ae19/inst/palettes/tomorrow_night_eighties.aco)
is pinned to SHA-256
`8290cf6478545f280a8af76c773598314c796339e5037c73fa5b6ca838bcd820`.
The file is not checked in and its source code is not used.

`node qa/aco_swatches_check.cjs` verifies documented layouts and fallback.
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_REAL_ACO=/tmp/aco-fixtures/cran.aco node qa/test_aco_swatches_browser.cjs`
tests the real picker and palette. The external 12-swatch paired file
imports six-digit red #F2777A; an actual saved/reopened title PNG contains
5,290 opaque pixels with RGB [242,119,122]. Cancelling or choosing a mixed
unsupported-only/inconsistent source cannot replace a previous palette.
No browser request occurs during inspection or palette import. Photoshop
editing or Premiere effects are not part of this check.


## ACO HSB as fixed sRGB

Color model ID 1 is now supported for the same standalone/paired ACO layouts and bounds. The [Adobe Photoshop color swatch specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) defines the unsigned 16-bit HSB triple. Following [GIMP’s uint16 normalization](https://github.com/GNOME/gimp/blob/master/app/core/gimppalette-load.c), each channel is divided by 65536, the six HSV sectors convert to encoded sRGB, and then the channels are rounded to 8 bits. The UI discloses a conversion to fixed sRGB; no profile is inferred, and Photoshop color-management parity is not claimed. Gray, Lab, CMYK and spot records are not converted. In particular, the ACO Gray specification does not specify endpoint polarity, and independent writer/reader examples disagree.

Independent GPLv3 samples (not committed here): [HSB](https://github.com/behreajj/AsepriteSwatchExchange/blob/259cdba4936005e59d6103c0b196fea683c8ff28/samples/aco/sampleHsb.aco) SHA-256 `8491aabcf2b0604315c7c53135a3637b0626368472301cfbef735bcd10710bcb`; [RGB](https://github.com/behreajj/AsepriteSwatchExchange/blob/259cdba4936005e59d6103c0b196fea683c8ff28/samples/aco/sampleRgb.aco) SHA-256 `75c4770ddaa25ba372b9a32ed8e21cdb08b16951453a0d9c24f4a5f8e85feefe`. All 14 resulting colors exactly matched the paired RGB samples and an independent Python `colorsys` comparison. Actual Chrome chose the imported orange swatch, saved/reopened the title, and decoded 5,290 opaque pixels exactly RGB (242,122,42). No network requests were made by the palette UI, and no Adobe host was executed.

Run with `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_HSB_ACO=/path/to/sampleHsb.aco CUT_STUDIO_HSB_REFERENCE=/path/to/sampleRgb.aco node qa/test_aco_swatches_browser.cjs`.

## Export the applied palette as RGB ASE

After applying a palette, **Export applied palette as ASE** makes a local ASE 1.0 file. The confirmation distinguishes the current palette from any pending file. The writer preserves supported swatch order, Unicode labels and the group hierarchy for nonempty groups. It always writes the edited application's fixed eight-bit sRGB values as ordinary RGB swatches. It does not retain original model IDs, extra bit depth, empty groups, ICC information, spot settings or global links. Nothing is uploaded and export does not change the saved palette. The [Adobe swatch exchange help](https://helpx.adobe.com/photoshop/desktop/adjust-color/choose-colors/share-color-swatches-between-applications.html) and [published GIMP ASE reader](https://github.com/GNOME/gimp/blob/master/app/core/gimppalette-load.c) document the interoperability surface; no Adobe host was used.

A pinned [independent GPLv3 RGB palette](https://github.com/behreajj/AsepriteSwatchExchange/blob/259cdba4936005e59d6103c0b196fea683c8ff28/samples/ase/sampleRgb.ase), SHA-256 `42eb41b1dc5cc2fe3280f07cf78a14dddb8ce15fc0032033aac4cbc298eaca1e`, was not bundled. Actual Mac Chrome loaded this grouped 14-color palette, downloaded a byte-identical ASE and reimported it; a reopened title used the chosen red, with 5,290 opaque exported PNG pixels exactly RGB (220,58,58). The unit test also checks bytes independently for nested Unicode grouping, explicitly converted grayscale and global-only linking loss.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_REAL_ASE=/path/to/sampleRgb.ase node qa/test_aco_swatches_browser.cjs`
