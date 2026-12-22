# Explicit Rec.709 trim/crop output (bounded COL-08 slice)

The export format dialog has **Render trimmed/cropped Rec.709 MP4**.
It is a render, not the untouched-source or hard-cut packet-copy option.
It accepts one clip or two adjacent clips on the same track, from tagged
limited-range Rec.709 8-bit H.264 sources at 1280×720, 30 fps. Each source and
the completed output are limited to four seconds. A source-frame trim and even-pixel crop with
black outside the surviving native-aligned image are supported; the
unchanged 4:2:0 channel grid is kept throughout. The renderer verifies each
input/output frame's color tags and presentation time. It does not apply a
matrix conversion to a source that already matches. Other editing
effects, layer composition, speed changes, odd-pixel crop boundaries,
gaps, overlaps, unidentified or HDR inputs, and overriding the export
settings are outside this mode.

All-silent input stays silent. All sources with matching verified 48 kHz
mono/stereo AAC can be trimmed by native sample count and concatenated in
cut order before the final AAC encode. Mixed silent/audio sources are
refused rather than dropping or inventing audio. AAC is not lossless here. The actual Mac Chrome download
was verified against a fresh original decode: six trimmed chart frames,
all tested interior Y/U/V patches matched exactly, four cropped edges
were limited-range black, and decoded stereo AAC had zero best-fit sample
lag. This is not project-wide SDR/HDR color management or a complete
COL-08 result.

The two-cut Mac Chrome test used two distinct native sources and crops:
eight exact picture frames at the hard cut, matched interior Y/U/V patches,
limited-range black along each clip's own crop edges, and independently
verified decoded AAC alignment on each side of the join (use
`CUT_STUDIO_REC709_JOIN=1`). Gaps, odd-pixel crop, unrelated effects
and mixed audio were rejected without a result.
