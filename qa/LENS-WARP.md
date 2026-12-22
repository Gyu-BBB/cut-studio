# FX-14: Lens distortion and correction

Add Lens distortion and correction to an image or video clip in the Effects stack. The signed coefficient applies centered radial resampling in square-pixel coordinates; use the opposite bend to compensate visible barrel/pincushion, with zero disabling the effect. It is manual, not camera-profile, calibrated inverse correction, or a guarantee of straight geometry for any lens. Outside the frame is transparent (reveals the next layer, or black in flattened MP4). The original stays intact. Native project save/reopen carries the coefficient; exchange formats reject active distortion rather than dropping it.

Uses nearest pixel sampling; downscaled previews may vary along hard edges. For SDR image/video clips only. Variable lens center, camera calibration, anamorphic profiles, 4K performance and HDR not covered. Exports enforce a combined 150 million affected-pixel budget before publishing a file.

Mac Chrome verification: `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_lens_warp_browser.cjs`. Tests both signs and analytic output coordinates on a 1280×720 grid, transparent input and outside edges in PNG sequence, zero/bypass, save/reopen, English, MP4 decoding and exchange rejection. Lossless output matched expected sample values exactly; sampled negative video differed by at most 2 RGB levels away from the alpha-only fixture.

## Local MCP: signed native lens amount (FX-14 partial)

`--enable-lens-amount-preview` exposes read-only `preview_lens_amount`.
`--approve-lens-amount-copy SOURCE_ID CLIP_ID TRACK_ID AMOUNT REVISION`
additionally exposes one exact `apply_approved_lens_amount_copy`.
The existing enabled lens row must be canonical and unique. Accepted
integer amount is −30…+30 (0 neutral), in the native signed scale.
The original remains untouched. Canonical static mirror, posterize and
gray companion effects are retained in their original order. Other
stacks, known HDR and complex/retimed clips are refused rather than
flattened. Neither tool reads media or renders anything.

Official SDK tests check the mode inventory and revision-pinned single
authorization, including a negative signed amount. In isolated Mac Chrome
a synthetic three-frame 720p grid compares real inspector and approved
MCP saves and reopening. Decoded RGBA matches byte-for-byte within PNG
and within ProRes 4444. At +24, the stripe's center and off-axis midpoint
are y=122 and 140.5 in both formats instead of the neutral y=115.5 at both
columns, and corner alpha changes from 255 to 0. 236,960 decoded PNG
pixels visibly changed by the test criterion. Source bytes and original
project stayed unchanged. Gamma/alpha equivalence between formats,
high-resolution export, and host exchange are outside this test.
