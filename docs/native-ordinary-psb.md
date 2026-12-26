# Experimental flat ordinary PSB v2 (XCH-10, partial)

The original top-down route below is retained unchanged as an explicitly
experimental profile. Actual hosted independent psd-tools 1.29.0 proof
85c36e0 (run 51930217949, job 160557280478) failed its combined layer count/name
order assertion after the version/dimension/channel/depth/ICC gate passed.
This does not disambiguate the reason. It is not evidence of external
compatibility. A distinct explicit bottom-first candidate is described in
[native-ordinary-psb-bottom-first.md](native-ordinary-psb-bottom-first.md).

Existing flat PSB `psb_layers` admits the earlier bottom-first RAW/RLE
raster profile (including sparse crops), and the explicit top-down nested
PSB v2 route already handles exact RAW/RLE/ZIP/prediction with two folder
levels. The strict ordinary PSD profile uses v1 only. This new separately
selected **ordinary PSB** route fills the different flat/top-down exact
container gap without changing any of those previous codecs or outputs.

Format reference: Adobe's [Photoshop File Formats Specification, Layer and
Mask Information / Layer Info / Image Data](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
and the already implemented exact PSB nested and v1 ordinary profiles. A PSB
v2 header and 64-bit outer/layer-info/channel lengths are required; layer-info
size is divisible by four with zero padding, global mask length zero, and
extra layer/name metadata uses the documented existing 32-bit fields. The
PSB RLE row table is uint32 (not PSD uint16). ZIP streams decode to exactly
the declared raster or full merged planar length, without trailing or
concatenated streams; prediction resets each RGB8 row and plane. No fallback
or automatic file format/order detection.

Three to five visible normal ordinary RGB8 layers, one full-canvas opaque
bottom raster, cropped upper source rectangles, distinct byte opacity and
no hidden RGB under zero alpha or unrepresentable fully covered lower data.
The bottom record may use implicit RGB-only opaque coverage; upper records
must carry explicit alpha. Exact local sRGB resource and exact matching
legacy/Unicode names; no unknown layer tags, folders, hidden layers,
descriptors, masks or effects. Stored merged RGB must be byte-exact to the
independent-layer composition, no one-unit tolerance. Matching blank
native canvas at most 1,000,000 pixels, axis8192, modeled full-canvas
decoded bytes22,000,000 and upload/output24MiB. This is intentionally not
arbitrary large PSB support.

`/api/psb/ordinary-exact` is a separate read-only preview then explicit
X-PSB-Ordinary-Exact-Digest confirmation. Source registration reuses the
existing ordinaryExact native raster rectangle schema and confirmed source
PNG registration. No hidden opt-in accepted. Korean/English control and
report explicitly identify PSB v2 and visible profile. Existing native
ordinary layers can be renamed/opacity-adjusted and saved/revalidated;
`/api/psb/export-ordinary-exact` writes a canonical RAW PSB, not original
compressed bytes. Only the distinct referenced ordinary raster asset IDs
are sent by the new control (unused media remains in the project). The new
route binds exact owner-regular registration JSON and PNG to nonblocking
nofollow FD identity and full bytes, validates with isolated metadata,
decodes only captured PNG bytes, and rechecks all source hashes/stamps
before output. No legacy blocking decoder or arbitrary file path is used. Existing PSD v1 and PSB legacy/nested routes are unchanged.

Pure independent small fixtures cover 3/5 ordinary layers, five compression
combinations, implicit/explicit base alpha, independent 64-bit RAW wire
and merged/source oracle, 26 malformed classes in preview/confirm, exact
digest/render-free mock registration, native JSON revalidation and an
canonical export from compact synthetic registered PNGs, mocked FIFO/name
swap before read, and stale metadata/PNG refusal before response output. KR/EN mocked UI checks scope, replay/consent,
wrong/stale responses, fixed filename and hidden refusal. No actual browser,
native HTTP, registered user media, external SDK, Photoshop host, MCP,
rendering/ICC fidelity or full XCH-10 completion is claimed.
