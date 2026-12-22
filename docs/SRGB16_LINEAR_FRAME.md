# Project-frame linear-light sRGB16 proof

The Still dialog has a separate **sRGB 16-bit proof PNG · linear-light
composite** option with a proof preview and download. It runs on the active
frame of a 1280×720 project with one to four static non-interlaced RGBA16
PNG layers at native size and integer positions. Each input must carry
the exact local Apple sRGB or Display P3 ICC. Layer positions, per-layer opacity and normal
straight alpha are respected; other blends, layer effects, canvas
transforms or additional color/metadata signals are refused. Existing
8-bit still exports and the ordinary editing preview are unchanged.

This constrained proof interprets the two allowlisted spaces using the
[W3C D65 reference matrices and transfer functions](https://www.w3.org/TR/css-color-4/#color-conversion-code).
It decodes the original 16-bit channel words, transforms the RGB values
into **extended linear-light sRGB**, blends linear RGB with straight
alpha, clips to the destination sRGB gamut only after the final
composite, and applies the standard sRGB encoding curve when writing
the PNG. Effective source alpha is the original alpha multiplied by clip opacity.
The multi-layer path retains extended premultiplied RGB and alpha at full
working precision through the stack; only the final alpha is written to
the unsigned 16-bit grid, without gamma encoding. A transparent pixel from just one source keeps its straight
hidden RGB; coincident zero-alpha overlap is canonical clear.
No 8-bit renderer or per-source gamut clamp enters this path.

The preview displays this exact artifact using the browser's ordinary
screen depth and color management. Saving the preview writes the same
bytes, after checking the frame/revision did not change. The file is
real RGBA16 with the Apple sRGB output ICC, not a 16-bit canvas claim.

Mac Chrome QA combines independently generated Apple sRGB/Display P3
RGBA16 charts, checks the browser proof and actual saved file, compares
eight patches for both two- and four-layer projects against a separate
two-matrix D65 implementation and independent source-over weights, and
verifies exact alpha and unchanged background words. The clipping-order
patch also distinguishes this output from transforming each source into
clipped sRGB before compositing. Unknown ICC, fractional placement,
rotation and non-normal blend are refused. Zero-opacity layers have
no coverage; support for opacity does not allow opacity keyframes.
The 8-bit transparent proof remains limited to two layers. No source or project
writes are made.

This is a bounded project-frame proof, not a project-wide editing space,
ICC conversion for arbitrary profiles, CMYK print proof, wide-gamut output,
or a general 16-bit editor.

## Per-project still working color

In the Still dialog, **Use 16-bit linear-light sRGB for this project’s
still images** makes the true linear compositor the project’s still export
policy. Save the project normally to retain the checkbox after reopening.
It applies to both the ordinary **Frame PNG** button and the Still
dialog’s preview and save. While enabled, the dialog does not permit
formats that would bypass this policy or drop precision; turn it off
explicitly to use the other still formats. An unsupported active frame
produces an error rather than silently generating 8-bit/unmanaged output.
Old projects have no policy and behave as before.

This setting is limited to eligible 720p still images. Normal timeline
playback, PSD output, video output and image sequences are separate
pipelines and do not adopt this setting. The proof preview is the managed
display for the current frame; this is not a general project-wide color
pipeline, Adobe document support or print proof.

Set `CUT_STUDIO_STILL_COLOR=1` for the Mac Chrome QA variant that checks
real setting save/reopen, the ordinary quick PNG’s byte agreement with
the managed proof, and error/no download on a frame with an unapproved
source.
