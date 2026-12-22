# XCH-17 · 16/32비트 PSD의 정밀도 손실 차단

[Adobe Photoshop 파일 형식 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)에 따라 PSD 헤더의 채널 수·색상 모드·채널당 심도와 이미지 리소스의 ICC 메타데이터를 읽습니다. 기존 가져오기 경로는 합성 PNG를 8비트 RGBA로 만들며, PSD 출력도 8비트입니다. 16/32비트를 8비트로 자동 변환하면 원래 채널 값과 밝기 범위를 보존할 수 없어, 합성 가져오기와 편집 가능한 레이어 가져오기 모두 차단합니다. 손실 동의 헤더를 전달해도 우회되지 않습니다.

읽을 수 있는 ICC 버전·색공간만 알려주고, 16/32비트의 ICC 프로필을 적용·변환하지 않습니다. 상위 심도의 문서는 대체 레이어 블록을 이용할 수 있으므로 기본 레이어 섹션에 레코드가 없더라도 실제 레이어 수가 0개라고 표시하지 않습니다. 원본과 기존 프로젝트를 변경하지 않습니다.

## 외부 실물 검증

[psd-tools의 MIT 테스트 규칙](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/docs/contributing.rst)을 따르는 실제 [16비트 PSD](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/16bit5x5.psd)와 [32비트 PSD](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/32bit5x5.psd)를 사용합니다. 바이너리를 체크인하지 않고, 검증 스크립트가 각 SHA-256을 확인합니다.

```sh
folder="$(mktemp -d)"
for depth in 16 32; do
  curl -fsSL "https://raw.githubusercontent.com/psd-tools/psd-tools/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/${depth}bit5x5.psd" -o "$folder/${depth}bit5x5.psd"
done
CUT_STUDIO_PSD_FIXTURES="$folder" CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_precision_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_icc_browser.cjs
python3 -B -m unittest qa.test_psd_icc qa.test_psb_composite
```

Mac Chrome에서 두 파일 모두 5×5 RGB 3채널, ICC v2.1 RGB로 검출했고, 양쪽 가져오기에서 출력이나 새 클립을 만들지 않았습니다. 기존 RGB8의 검증된 로컬 sRGB ICC는 합성·레이어 PNG와 합성·레이어 PSD에 원본 프로필 바이트를 그대로 유지하며 픽셀도 확인했습니다. **16/32비트 출력, 임의 ICC 적용, 광색역/HDR, Adobe 앱에서의 왕복 및 혼합 모드 전체는 지원을 입증하지 않았습니다.**

### Original high-precision layer proof

With an untouched imported RGB16 copy selected, use **Download selected original
RGB16 layer** in the Media area. The preview/editor retains its native 8-bit
raster; the new output is specifically the selected archived source layer, not a
roundtrip of edits at 16 bits. It contains the original cropped samples as
straight RGBA16 in a standard PNG with the exact source sRGB or Display P3 ICC
profile. The PSD document dimensions, source rectangle, original layer opacity,
and visibility are included as PNG text metadata; opacity is not baked. A layer
without explicit alpha receives an opaque 65535 alpha channel. Reads remain
restricted to the verified first-party archive, validated project identity,
receipts, untouched native stack and digest-checked registered raster files.
Pixel packing expands only a row of the selected raw/PackBits channels per pass.

The [Adobe specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
defines the Lr16 layer/channel structure; the [PNG specification](https://www.w3.org/TR/png-3/)
defines RGBA16 straight alpha, iCCP profile storage and tEXt metadata.
No Photoshop host, 32-bit float PSD, arbitrary ICC, new 16-bit editing engine
or edited high-precision export is claimed.

Mac Chrome downloaded the P3 source proof after save/reopen. Independent
FFmpeg RGBA64BE decoding checked **all 4,096 pixels, every original 16-bit
channel exactly**, including nonzero hidden RGB at zero alpha. The original
Display P3 ICC bytes, crop rectangle and unbaked opacity metadata matched.
An altered native opacity and unknown clip ID were rejected; restoring the
portable RGB16 pack in a fresh isolated store produced a byte-identical proof.
An independent 16-bit sRGB fixture/PNG inflate check in
`qa.test_psd_rgb16` checks raw source order and exact channels separately.

### Original PSD float32 TIFF proof

The **Inspect original float32 PSD layer** Media action opens a local eligible
PSD v1/Lr32 file for read-only inspection. Select a supported ordinary normal
raster layer and download its **cropped, uncompressed IEEE-754 RGBA32 floating
TIFF**. Original finite RGB words, including negative and above-one samples
and hidden RGB under zero alpha, are not quantized, clipped, gamma converted
or premultiplied. Original finite alpha must be within 0–1; absent alpha is
opaque. Rectangle, canvas, visibility and unbaked native layer opacity are
stored as TIFF ImageDescription. ICC is copied only when exactly matching the
known system sRGB profile or the pinned independent Adobe linear-sRGB fixture
profile. This action cannot import projects, edit an image at float precision,
or decode/composite layers, masks, effects, color-mode annotations, HDR
preview, arbitrary ICC, or proprietary runtime data.

Input cap 8 MiB, 1,024 pixels per side / 262,144 pixels, at most four ordinary
source layers; output only the explicitly selected layer. Channel support:
Raw, Adobe PackBits, ZIP and ZIP with prediction using exact bounded expansion.
Document must have RAW RGB composite presence, but that raster is not decoded.
The inspected and downloaded file bytes must match the displayed check digest;
no files/paths embedded in the PSD are opened, and no project/media is touched.

References: [Adobe PSD spec](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
for Lr32 and channel containers, [psd-tools 32-bit float interpretation](https://github.com/psd-tools/psd-tools/blob/main/src/psd_tools/api/numpy_io.py)
and [ZIP predictor](https://github.com/psd-tools/psd-tools/blob/main/src/psd_tools/compression/__init__.py),
and [TIFF 6](https://www.itu.int/itudoc/itu-t/com16/tiff-fx/docs/tiff6.pdf)
for BitsPerSample=32, SampleFormat=3 (IEEEFP), ExtraSamples=2 (unassociated alpha)
and ICC container behavior.

Pinned independent MIT sample
[32bit5x5.psd](https://github.com/psd-tools/psd-tools/blob/9ca55aa09f35504ff93eed0057ae882accedd8bb/tests/psd_files/32bit5x5.psd)
SHA-256 `66a4260e6bb8a60deff94031a66fa502c74870d75a723b4180aef02c35a97d0e`
(no fixture bundled). Actual Mac Chrome downloaded the 1×3 and 5×5 independent
ZIP-predicted layers plus a synthetic RAW 2×2 HDR chart. Independent libtiff
decoded all numeric words exactly, including alpha; an independent Node
predictor baseline supplied the expected external fixture words. Exact source
ICC, rectangle, unbaked opacity and no project/media mutation were verified.
No Adobe host was run.

## Native RGB16 re-export of layer metadata edits (XCH-17)

After explicit RGB16 layer-copy import, **Export editable RGB16 PSD** can write one local archived ordinary PSD stack (up to three normal raster layers, at most 1,000,000 canvas pixels). The browser preview is still 8-bit. This export uses the retained original 16-bit source channels, never up-converted preview pixels. Saved raster rectangles, exact RGB and alpha channel bytes, RAW/PackBits encoding and original trusted local sRGB or Display P3 ICC are preserved. Layer name, visibility, and opacity can change, except that the base must remain visible, full-canvas and fully opaque, independent of its name. Opacities must be exact multiples of 1/255; 20%, 40%, 60%, and 80% are examples. Timing, order, transforms, replacement raster pixels, masks, edit effects, and non-trusted ICC profiles are not supported. The previous unchanged-source download stays strict.

The stored PSD RGB16 composite is regenerated directly in the original profile's encoded RGB values, with independent straight 16-bit alpha and exact byte layer opacity over the opaque base. It is not a claim to match Photoshop's optional linear-light/custom compositing preferences.

Mac verification: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_rgb16_edit_export_browser.cjs` imports a synthetic RGB16 PSD in an isolated app, edits the native clip opacity, previews a hidden state, and downloads both PSDs. macOS `sips` decodes the results as RGB16 PNG, FFmpeg loads both PSD and PNG, and output values are checked against an independent channel calculation. Repeat with `CUT_STUDIO_RGB16_P3=1` for an independently checked P3 ramp with non-8-bit fractional alpha and zero-alpha hidden color. Original channel blocks and cropped rectangles are identical, including hidden channels/PackBits and original ICC. Reimport retains opacity and Unicode name and saves/reopens as an editable ordinary project. A rotated clip and a non-exact 61% opacity are rejected. The browser supports the usual 8-bit layer-copy edit experience; this workflow is not a general high-bit painting, full Adobe compatibility, or Photoshop host verification.

### sRGB RGB16 Multiply

One archived non-base raster can use **Multiply** in the regular clip inspector. Re-export writes Adobe's standard PSD `mul ` record without baking the blend into the source raster. This path accepts only the exact trusted local sRGB ICC, an opaque normal base, and at most one Multiply overlay within the existing 1,000,000-pixel/three-layer limit. P3 normal remains supported; P3 Multiply, additional blends and unknown composites are rejected rather than converted or approximated. Imported RGB16 Multiply files must include a RAW RGB16 composite that independently agrees with the supported per-channel rule. Original color and alpha channels, geometry and layer opacity are preserved when exporting and reimporting.

The rule uses [W3C Multiply and source-over](https://www.w3.org/TR/compositing-1/#blendingmultiply) on unassociated sRGB code values, quantized once to the destination code value for each overlay. This does not claim Photoshop's custom gamma/linear-light modes. Repeat the real browser QA with `CUT_STUDIO_RGB16_MULTIPLY=1` to exercise the clip inspector, standard record reimport, source layer equality and independent sips/FFmpeg native RGB16 decode. There is no Adobe host test.

## Standalone float32 layer names and visibility (XCH-17)

**Edit float32 PSD layers** is a separate, local tool, not an import into the 8-bit editing timeline. It can rename both layers and toggle one normal raster overlay over an unchanged fully opaque normal base. It downloads a real Lr32 PSD with original ICC, bounds, 32-bit straight channel blocks and layer opacity intact. The untouched source file is not replaced. An optional IEEEFP RGBA TIFF exposes the resulting composite without color-space conversion or clipping to 0–1.

Strict subset: PSD v1 Lr32, 2 raster layers, <=8 MiB, <=262,144 pixels, longest edge <=1024, structural metadata limited to the recognized RGB profile (exact Apple sRGB or exact pinned Adobe linear ICC) and layer names; no masks, effects, external links, adjustment layers, blend modes other than normal, custom gamma settings, scene/HDR metadata or arbitrary ICC. Only finite sampled RGB and normalized alpha are accepted. The tool refuses to open a layer stack if the existing merged pixels differ from the supported straight-alpha source-over result; it does not infer unverified Photoshop behavior. For Apple sRGB the calculation uses native encoded values, not a conversion into linear light. The base must stay visible. Layer edits preserve underlying negative/HDR/transparent samples, rather than attempting to reconstruct them from a preview.

Reproduce the installed Mac Chrome test with `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_float_edit_browser.cjs`. Add `CUT_STUDIO_FLOAT_PSD=/path/to/pinned/32bit5x5.psd` to use the known Adobe linear ICC from that fixture for the authorized synthetic document; the public fixture's entire layer setup is not accepted by this edit tool. The test compares raw layer words and original ICC in PSD with a separately authored structure/float reader, checks both visibility states and re-enabling after reopening, and checks the composite IEEE bits through independent libtiff TIFF decode. macOS sips/FFmpeg do not provide a demonstrated independent Float32 PSD decoder here, so this is not a Photoshop or Apple PSD host-compatibility claim. The editor's working preview remains 8-bit.

### Approved local original-layer RGB16 proof via MCP (XCH-17)

Stage an owner-private 0600 `mcp-media-import/<32-hex-token>.psd`. Start
local stdio with `--approve-psd16-source-layer APPROVAL_ID LAYER_INDEX PSD_SHA256`
and call `export_approved_psd16_source_layer` with the token only. Index is
zero-based in bottom-to-top layer order and approved by the operator,
not picked by the caller at runtime. The native PSD v1 Lr16 parser must
accept a document of at most 2 MiB with a 1280×720 canvas, up to three
ordinary layers, and the exact installed Apple sRGB or Display P3 profile.
The selected normal-blend source rectangle must be at most 256×256.

The native original-layer writer publishes a private 0600 RGBA16 PNG under
`mcp-render-output`. Pixels are original straight source-layer samples
(including hidden color/alpha), with exact embedded ICC and source rectangle,
opacity and visibility metadata. Neither project data nor the staged source is
changed. The receipt has only an opaque output ID and bounded technical fields.
No edited layer/composite, CMYK, arbitrary profiles, Photoshop host, or any
ability to edit 16-bit pixels in the 8-bit workbench is claimed.

Focused Mac QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_psd16_layer_browser.cjs`
with the official SDK interpreter set in `CUT_STUDIO_MCP_QA_PYTHON`.
