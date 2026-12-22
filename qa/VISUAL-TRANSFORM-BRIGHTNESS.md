# GFX-03 and COL-01: visual parity

On the Mac mini, run `node qa/test_visual_transform_brightness_browser.cjs`. This uses an isolated Cut Studio server and Chrome profile. The only input is an asymmetric transparent PNG generated from three known RGBA patches.

- **GFX-03:** Set position to 55%/45%, scale to 150%, clockwise rotation to 90°, and opacity to 75% in the inspector. Check the saved project values and restore them by reopening the project. Compare the preview frame PNG and the exported ProRes 4444 first frame against independent geometric bounds for red and blue patches. Both formats produced exact measured bounds; the tolerance is 2 pixels for edge rounding. Check an interior alpha sample and a transparent gap.
- **COL-01:** Set brightness to +25% and −25% with a 120/255 neutral patch and a 75%-opaque image. Predicted codes are 150 and 90. The preview PNG and decoded ProRes RGB were 150/150 and 89/90 respectively (absolute tolerance 4/255). Alpha stayed near 191/255 and the transparent gap stayed transparent.

This covers static PNG clip attributes and the ordinary brightness control. It does not validate animation keyframes, HDR transfer functions, color-management workflows, other export formats, or Photoshop transform exchange.
