# FX-08: directional and radial zoom blur

The visual clip effect stack has optional Directional blur (0–179° angle, 0–72 scaled-layer px span) and Radial blur (zoom) (center X/Y from top-left as 0–100%, strength 0–55%). Zero is a bypass. This is a seven-tap sampled effect, not a continuous camera-shutter simulator, and the radial implementation is a zoom, not a spin. The kernels sample premultiplied RGBA and unpremultiply the result, so hidden RGB does not cast color into the visible blur fringe. The preview and browser PNG use WebGL; rendered video uses bounded FFmpeg filters. Sampling, quantization and rescaling can differ slightly at edges.

The effect's longest internal layer dimension is capped at 1024 px before re-expanding to the clip size. Photos are processed once before timed fades and transforms. Moving layers are substantially slower in CPU export: a standalone Mac M1 run at 1280×720, 1024 px effect intermediate and two filter threads processed 10 radial frames in 9.3 seconds. FFmpeg rendering rejects requests over 2.5 billion estimated taps across all active directional/radial clip stages; at approximately 1024×576 internal resolution and 30 fps that is roughly 20 seconds of moving material for one stage. Processing may vary with sources, active layers and effects. Long projects with the effect through an entire video, heavy combinations, and 4K performance were not verified.

On Mac, run `PUPPETEER_CORE=/path/to/puppeteer-core node qa/sampled_blur_browser.cjs` for a real isolated Chrome app run with PNG and ProRes 4444 downloads, FFprobe codec verification, directional and radial pixel traces, orientation/center changes, alpha and invisible-color regression, and visual preset round-trip. The test measured alpha 37 in both formats at the horizontal fringe and 26 at the radial fringe; empty background remained transparent. Backend parameter/preset bounds are covered by `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -m unittest discover -s qa -p 'test_sampled_blur.py' -v`. Existing chroma-key and unsharp filter tests also passed.

## Rotational radial blur

A separate **Radial blur (spin)** uses seven symmetric taps over a 0–90°
arc around a percent-positioned center (0° bypass). Rotation uses physical
pixel aspect, not a circle in normalized UV coordinates, so a wide clip
does not turn the kernel into an ellipse. Preview and output use the same
bounded premultiplied-alpha approach; legacy zoom controls and presets do
not change. This is sampled blur, not sub-frame motion reconstruction.

On the 1280×720 Mac Chrome fixture, 60° around the center produced red
traces at the two expected 30° arc ends off the horizontal ray. Both PNG
and decoded ProRes 4444 measured alpha 26 there; off-arc and invisible
background stayed transparent. Center adjustment, zero-angle bypass, and
save/reopen were exercised in the real UI. The long-moving-video cost
limit above is shared, not a claim of new realtime GPU/export throughput.

## Local MCP: directional blur only (FX-08 partial MCP)

Use `--enable-directional-blur-preview` for read-only
`preview_directional_blur`, or launch with
`--approve-directional-blur-copy SOURCE_ID CLIP_ID TRACK_ID ANGLE LENGTH REVISION`
to expose one exact `apply_approved_directional_blur_copy`. Angles are integer
0–179°; lengths are integer 0–72 scaled-layer pixels (0 bypass). This
edits only an existing enabled canonical Directional blur effect on an
ordinary visual clip. The old and proposed pair and row index are reported.
Preview does not verify source files or renderability. Apply writes a new
private project once; it never overwrites a project or edits media. Existing
static mirror, posterize and gray companion rows retain their order and
values. Ambiguous stacks, known HDR, masks, links, transitions and retimes
are out of scope. Radial zoom and spin are not included.

`qa/test_mcp_directional_blur.py` exercises the official SDK, exact paired
authorization, revision changes, and unchanged originals.
`qa/test_mcp_directional_blur_browser.cjs` uses a generated still on a
three-frame synthetic timeline. Actual Mac Chrome inspector edits and
the MCP copy agree byte-for-byte within decoded PNG and ProRes 4444 RGBA
after save/reopen (not a claim that PNG and ProRes are identical to each
other). Changing 15°/9 px to 65°/42 px affected 17,412 resulting PNG pixels
by at least four RGB levels, including changes of at least ten; raw
registered media stayed byte-identical. High-cost moving-footage projects,
MCP rendering, and external-host parity were not part of this test.
