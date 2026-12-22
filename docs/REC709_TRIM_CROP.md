# Explicit Rec.709 trim/crop output (bounded COL-08 slice)

The export format dialog has **Render trimmed/cropped Rec.709 MP4**.
It is a render, not the untouched-source or hard-cut packet-copy option.
It accepts one tagged limited-range Rec.709 8-bit H.264 source at 1280×720,
30 fps, up to four seconds. A source-frame trim and even-pixel crop with
black outside the surviving native-aligned image are supported; the
unchanged 4:2:0 channel grid is kept throughout. The renderer verifies each
input/output frame's color tags and presentation time. It does not apply a
matrix conversion to a source that already matches. Other editing
effects, layer composition, speed changes, odd-pixel crop boundaries,
mixed sources, unidentified or HDR inputs, and overriding the export
settings are outside this mode.

Silent input stays silent. Verified 48 kHz mono/stereo AAC may be
trimmed by source sample count and encoded as AAC at the same sample rate
and channels. AAC is not lossless here. The actual Mac Chrome download
was verified against a fresh original decode: six trimmed chart frames,
all tested interior Y/U/V patches matched exactly, four cropped edges
were limited-range black, and decoded stereo AAC had zero best-fit sample
lag. This is not project-wide SDR/HDR color management or a complete
COL-08 result.
