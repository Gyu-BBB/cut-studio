# Explicit bottom-first raster stack with independent upper opacity

The existing full-opacity profile and writer are unchanged. In the existing
Korean-default/English selected-source stack UI, the base byte is fixed at
255 and each upper layer has its own exact integer opacity byte 0–255,
corresponding to 0/255 through 255/255 of full opacity. All 255 selections
retain the old API, request/digest/report, file name and byte-identical
writer output. If any upper value differs from 255, the UI selects the
separate `bottom-first-raster-stack-opacity-v1` profile and requires a new
preview/explicit consent displaying each exact byte and the external
recomposition limitation.

`POST /api/psd/export-bottom-first-raster-stack-opacity` accepts only
`{profile:"bottom-first-raster-stack-opacity-v1", layers:[{assetId,name,opacityByte},...]}`
and optional exact confirmationDigest. 2–8 distinct registered PNG IDs,
same 1–512 dimensions, 1,048,576 total layer pixels and 8 MiB encoded budget,
owner-local exact source and full registration-byte checks are reused from
the reviewed stack. Opacity bytes are bound to the same digest along with
order/names/dimensions/source hashes/metadata hashes and rechecked before
output. Base must be opaque and byte255; each upper opacity independently
0–255 (at least one different from255 for this route). Each upper source
must still be opaque or exact binary pixel alpha with zero RGB under
transparent pixels and at least one opaque pixel. No fractional pixel alpha,
hidden layers, alternate blends, groups, transforms, smart objects or effects.
No project/timeline mutation, output registration, source rewrite, new
import path, or legacy reinterpretation.

The [Adobe PSD Layer Records specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
defines the normal blend key and one-byte layer opacity; the
[W3C Compositing and Blending Level 1 source-over formula](https://www.w3.org/TR/compositing-1/)
gives the opaque-backdrop recurrence C = Cs × a + Cb × (1−a).
Here binary source alpha gates the independent opacity fraction op/255.
For the cached image, in encoded RGB sample space, the app carries exact
integer numerator and denominator through all layers and rounds only once
to nearest byte (odd denominator: no half tie). This is an explicit
deterministic preview contract, not a claim about host color processing or
quantization. No opacity is baked into the source planes. The exact
normal layer opacity byte is written in each standard layer record; internal
readback checks the canonical record/planes and same preview. The
independent test oracle sums top-to-bottom visibility weights using exact
Fractions and parses the raw PSD independently. Cases include zero and
fractional opacity, repeated partial overlays where intermediate rounding
would differ, mixed binary alpha, eight layers, wire mutation, unsupported
alpha/blend/opacity and stale opacity/metadata/PNG confirmation. All-255
writer output directly compares byte-identical to the prior writer.

External SDK parser and forced composite for this new opacity profile have
not yet been executed. The prior full-opacity external proof remains
separate. No Photoshop/host quantization, general color fidelity,
actual HTTP/browser/MCP, or full XCH09 acceptance claim.
