# Source-only 16-bit sRGB PNG proof

Open a PNG in the Source Monitor and choose **Download source sRGB 16-bit
proof** under the ICC controls. This writes a real tagged 16-bit PNG. It
is separate from the existing 8-bit screen proof, the editable canvas,
and all timeline/export controls. No source media, project, or automatically
generated output is modified.

Accepted input: one static, non-interlaced RGB16 or straight RGBA16 PNG with
the exact local Apple sRGB or Display P3 ICC. Limits: 8 MiB source, max
2048 pixels per side and 2 million pixels total. No inferred source spaces,
arbitrary ICC, animation, indexed, grayscale, orientation metadata or
independent color signals. The in-gamut sRGB case preserves the complete
decoded source sample words. Display P3 uses the [native ColorSync RGB16
pixel layout](https://developer.apple.com/documentation/colorsync/pixel-format)
and relative intent, encoding an actual RGB16 or RGBA16 sRGB PNG, not an
8-bit image expanded afterwards. Values outside sRGB are clipped.
Color is transformed independently of alpha; not a premultiplied matte.
Alpha and RGB at zero alpha are not thrown away.

The browser QA compares decoded output words with a
[W3C independent Display P3/D65 reference](https://www.w3.org/TR/css-color-4/#color-conversion-code).
Nine chart patches measured a maximum difference of 64/65535 (under 0.1% of
the full 16-bit component range) on the test Mac. This is measured against
the W3C matrices/TRCs, not an assertion that the profiles and oracle are
identical. Both alpha and identity-sRGB words are exact; inputs within a
single 8-bit step remain distinguishable in the result. The
16-bit precision is in the downloaded data, regardless of browser
display precision.

This is not a 16-bit timeline compositor, Photoshop import/round-trip,
arbitrary ICC conversion, HDR output, or a CMYK/print proof.
