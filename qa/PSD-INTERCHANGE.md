# PSD Interchange
- Import reads the embedded flattened Photoshop composite and adds a PNG asset. It does not expose or modify original Photoshop layers, unsupported color layouts are rejected, .psb is not supported; documents may need Maximize Compatibility.
- Export writes the current composited preview frame to a valid 8-bit, flattened RGB PSD. Photoshop native application testing and layered/color-profile round-trip are unverified.
- An isolated Mac Chrome profile tested Korean default, English labels, 8×8 PSD import, PNG pixel [255,0,0,255], timeline insertion and PSD download, and independent decoding using both macOS sips (PSD 1920×1080) and FFmpeg (sample RGB [255,0,0]). Test completed with zero browser JavaScript errors.
- A separate deterministic 8×8 four-color raw RGB round-trip through FFmpeg preserved every RGBA byte, and malformed header and excessive dimensions were rejected.
