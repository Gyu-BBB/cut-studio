# PLG-04 / FX-05 · Fixed native monochrome image copy

Open a local PNG in the Media source monitor and expand **Native image copy**.
Choose **Monochrome** (or **Copy without color changes** for a neutral copy)
and click **Add a copy to Media**. This calls the app’s own compiled C worker
for a single supported input image. The source remains unchanged; the
result is a separate PNG that can be used on the timeline. Save the project
to keep its new Media item. The option does not install arbitrary effects
or add an editable effect instance to the selected clip.

Input is a non-interlaced, single-frame, 8-bit RGB/RGBA PNG up to 512×512 and
2 MiB. The bounded local decoder checks every chunk CRC and decoded byte
count. It accepts an ordinary untagged image or a standard sRGB declaration,
which it preserves. ICC, conflicting or custom signaling, animated PNG,
indexed/high-bit-depth PNGs and unsupported ancillary structures are
refused. Monochrome uses rounded 0.2126/0.7152/0.0722 weights on existing
**encoded RGB values**; this is a simple grayscale effect, not a
color-managed linear-light conversion or a proof. Neutral preserves the
decoded RGBA values, not every input metadata chunk or PNG file byte.
The effect retains the original alpha byte at every pixel.

The compiler, checked-in C source, allowed mode strings, file size,
worker arguments, scratch directory, environment, I/O byte count and
timeouts are fixed by the app; requests can only refer to an existing
local Media asset ID and choose one of the two modes. macOS Command Line
Tools are required; the app does not install them. The worker receives
RGBA bytes on stdin, has no input or output path API, and returns only
RGBA bytes on stdout. The parent checks exit code, stderr, exact size,
alpha, and expected color values before writing a staged copy and
publishing its Media metadata last. No sandbox or privilege-isolation
claim, external code discovery, Adobe/AU/video plugin ABI, or general
third-party plugin host is provided by this slice.

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin nice -n 12 python3 -B -m unittest qa.test_native_tone
    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
      nice -n 12 node qa/test_native_tone_browser.cjs

Mac checks include actual C compilation/processing, a regular PNG Sub
filter, malformed/capped input rejected before launch, and unit-injected
failed process status (even accompanied by complete candidate output),
short output, stderr, changed alpha, and incorrect equal-channel gray.
The Chrome workflow imports two real native copies, verifies the
independently decoded RGB/alpha values (including zero and half alpha),
checks the original bytes and explicit project save/reopen, and adds
the new item to the timeline. Requests with unsupported color chunks,
arbitrary modes/fields, invalid asset IDs or without the app authorization
header leave project and Media unchanged.
