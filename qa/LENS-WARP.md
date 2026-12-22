# FX-14: Lens distortion and correction

Add Lens distortion and correction to an image or video clip in the Effects stack. The signed coefficient applies centered radial resampling in square-pixel coordinates; use the opposite bend to compensate visible barrel/pincushion, with zero disabling the effect. It is manual, not camera-profile, calibrated inverse correction, or a guarantee of straight geometry for any lens. Outside the frame is transparent (reveals the next layer, or black in flattened MP4). The original stays intact. Native project save/reopen carries the coefficient; exchange formats reject active distortion rather than dropping it.

Uses nearest pixel sampling; downscaled previews may vary along hard edges. For SDR image/video clips only. Variable lens center, camera calibration, anamorphic profiles, 4K performance and HDR not covered. Exports enforce a combined 150 million affected-pixel budget before publishing a file.

Mac Chrome verification: `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_lens_warp_browser.cjs`. Tests both signs and analytic output coordinates on a 1280×720 grid, transparent input and outside edges in PNG sequence, zero/bypass, save/reopen, English, MP4 decoding and exchange rejection. Lossless output matched expected sample values exactly; sampled negative video differed by at most 2 RGB levels away from the alpha-only fixture.
