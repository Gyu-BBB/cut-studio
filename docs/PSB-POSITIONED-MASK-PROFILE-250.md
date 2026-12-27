# XCH-10: explicit positioned bitmap mask in PSB v2 (source candidate)
Separate Korean/English PSB import and export controls preserve the existing positioned
PSD native two-clip representation: visible source RGB/alpha, muted full-canvas black
matte, authored crop and outside default 0 or 255, independent layer opacity.
Only single full-canvas visible normal RGB8 sRGB layer, positive count, user bitmap
mask channel -2, no other mask flags, effects, folders, hidden or concealed RGB/alpha,
other annotations or external references. Exact merged cache over black required.
PSB v2 64-bit layer/mask and channel lengths, four-byte aligned layer info,
32-bit RLE scanline lengths, RAW/RLE/ZIP/ZIP prediction in; canonical RAW out.
Reference: Adobe Photoshop File Formats Specification
https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/
(layer and mask information, layer records and channel image data).
Admission <=16 MiB and <=1,000,000 pixels, 2–16 spare slots, exact project dimensions,
the project bin must initially be empty (existing ordinary empty tracks can remain),
and existing bounded registered PNG encode limits (including aggregate PNG byte cap).
This is not general PSB, Photoshop, smart-object or text host compatibility.

Preview parses exact file read-only; explicit consent and separate PSB SHA256 header
required. Reused in-memory PNG encoder validates bytes before exclusive publication,
with existing held-directory and output identity/readback checks. Multi-leaf
publication is not filesystem atomic; uncertainty is reported and no destructive
cleanup or automatic retry is attempted. A lost/malformed confirmed response or
registered-but-unapplied result produces a localized explicit warning; a later
try in the same editor session requires separate affirmative inspection confirmation.
This is not persistent cross-session duplicate prevention. Export uses two registered original owned PNG+JSON
pairs only; no symlink/hardlink/path reopen, full held source and metadata hashes
verified again immediately before output, native still plan and raw field retention
checked. It exports a still at the chosen frame, not project timing or editorial
state metadata. Legacy PSD and other PSB routes unchanged.

Prepared independent synthetic binary fixture tests cover four compressions,
both outside defaults, source pixels/expanded matte, canonical RAW equality,
malformed length/duplicate/flags/cache/concealed-data refusal, approval separation,
publication uncertainty, held identity/source substitution. Native application,
browser, external SDK, real Adobe and MCP remain unverified. Tests are prepared
only; no runtime execution or status promotion is implied.
