# Explicit bottom-first PSD source-stack visibility profile

Separate opt-in native source-stack export/import for 2–8 registered equal-size
PNG sources, each edge at most 512 pixels and total at most 1,048,576 layer pixels.
All ordinary full-canvas normal RGB8 layers; opaque visible base with opacity
255, upper layers binary alpha and exact opacity byte. Adobe Photoshop File
Formats Specification, Layer and Mask Information, Layer Records: flag bit 1
(hidden) = 0x02
(https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/).
The flag does not zero the hidden source or its independent opacity byte; the
cached preview excludes that source. Composition uses exact rational encoded-RGB
source-over and one final byte rounding, not a claim about host color or rounding.
At least one upper layer must be hidden; all-visible profiles and old routes
remain unchanged. Canonical closed readback requires all bytes match exactly;
no arbitrary PSD import, partial source pixel alpha, groups, masks, effects,
smart objects, other flags, unknown tags or unsupported blends.

The existing source-stack panel starts with every layer visible; uncheck an
upper layer to opt into the distinct visibility export profile. Import uses a
separate explicitly checked hidden-profile option. Digest binds visibility,
order, labels, opacity, original PNG bytes and complete metadata bytes before
export; import confirms exact PSD SHA before registering PNG sources. Import
reuses the prior exclusive held-FD publisher, no unlink/rename/overwrite.
Publication errors after creation are explicitly uncertain; inspect media before
retry. Project receives only selected new source records with restored stack
selection, no timeline insertion or project canvas change. No actual browser,
native HTTP, Photoshop, third-party SDK forced compositor, MCP or full QA
verification is asserted by this source-only change.
