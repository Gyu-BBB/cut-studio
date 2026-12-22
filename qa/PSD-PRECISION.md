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
