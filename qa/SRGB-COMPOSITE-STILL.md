# COL-11: bounded opt-in ColorSync timeline still proof

**Still image format → sRGB proof PNG** produces a new real composited
PNG, not a retagged screenshot or a copy of an input. The existing
ordinary Frame PNG/JPEG/TIFF/video paths are unchanged. This mode is
limited to a landscape 1280×720 sequence and a selected frame in its
first minute, up to four visible opaque registered RGB8 PNGs, one
still per visual track, a bottom image covering the complete canvas,
and native-size integer-pixel translations. Frame timing and paint
order follow the ordinary timeline. No resampling or blending is
needed: a fully opaque upper pixel replaces the lower pixel wherever
inside the translated source.

Before decoding, every participating image is checked against the exact
local Apple sRGB or Display P3 ICC profile. Untagged inputs, any other
ICC, conflicting signals, alpha, animation, and orientation metadata
are refused. sRGB sources preserve their numeric samples. Display P3
sources go through the same bounded ColorSync relative-colorimetric
conversion as the separate source proof; the resulting sRGB ICC and
dimensions must verify before decoding. The output contains exact
Apple sRGB ICC and opaque 8-bit RGB samples. Unsupported moving/title
layers, masks/mattes, transitions, adjustment tracks, effects,
scaling/rotation/fractional positions, partially transparent blends and
empty frames do not silently fall back to the normal export. No design
change to the ordinary preview, saved project or original assets.
CMYK remains source-proof-only; no project-wide working RGB space,
HDR workflow, general alpha compositing or print soft-proof claim.

## Verification

On Mac with Chrome/FFmpeg and the system ColorSync profiles:

```sh
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
export CUT_STUDIO_QA_LOOPBACK_ONLY=1
node qa/test_srgb_still_browser.cjs
node qa/test_color_proof_browser.cjs
node qa/still_formats_check.cjs
```

The actual format dialog downloads a 1280×720 proof with a solid sRGB
base and translated P3 patch overlay. The base RGB bytes at sampled
positions are exact, and five independently calculated P3 patches are
within one level per channel (test gate ≤2) of a D65 linear transform
based on [W3C CSS Color 4, conversion sample matrices](https://www.w3.org/TR/css-color-4/#color-conversion-code).
Chrome's sRGB Canvas sampling of the actual proof equals FFmpeg's raw
decoded output at the same positions. The embedded ICC was extracted
by macOS `sips` and compared byte-for-byte to the local Apple sRGB ICC.
Ordinary Frame PNG byte equality before/after and original media/project
bytes were checked. Unknown AdobeRGB, absent profile, RGBA, subpixel
translation, partial opacity and a built-in effect each returned an
explicit refusal. No test copied a general color-space tag onto
unmanaged output samples.

## 투명 sRGB 프루프 PNG (COL-11 부분 지원)

프로그램 모니터 **정지 이미지 → sRGB 프루프 PNG · 투명도 유지**는 정수 위치에 놓인 RGBA8 이미지 한 장을 Apple sRGB ICC가 포함된 PNG로 저장합니다. 가로 1280×720 프로젝트와 원본 1280×720, 이 Mac의 정확한 sRGB 또는 Display P3 ICC, 회전·확대·효과 없는 배치만 지원합니다. 캔버스에 비는 영역은 RGBA 0이며, 두 장까지 겹치는 일반 합성만 지원하며, 알파에 영향을 주는 속성을 해석해 다시 만들지는 않습니다. 미확인 프로필, 고심도, EXIF 방향, 팔레트 알파·APNG, HDR, 다른 크기, 효과는 거절합니다. 기존 불투명 색상 프루프와 일반 프레임 PNG는 변경되지 않습니다.

P3는 알파를 곱하지 않은 RGB를 ColorSync 상대 색도계로 변환한 뒤 원래 알파 바이트를 그대로 붙입니다. 알파 0인 픽셀 안의 원본 RGB도 변환 대상으로 남고, 기존 sRGB 입력은 RGB까지 그대로 유지합니다. 인쇄 교정, HDR, 타임라인 전체 색관리 기능은 아닙니다.

Mac Chrome 실제 저장 시험 `node qa/test_srgb_still_browser.cjs`: 불투명 기존 출력과 일반 PNG 회귀 통과, P3→sRGB 투명 이미지의 921,600개 알파 표본 일치, 5개 [W3C D65 변환 기준 표본](https://www.w3.org/TR/css-color-4/#color-conversion-code)의 채널 최대 오차 1/255. Chrome에서 다시 디코딩한 표본과 동일한 알파도 확인했습니다. 반투명 및 알파 0, 화면 바깥 패딩, sRGB 입력의 전체 RGBA 바이트 보존, 내장 Apple sRGB ICC, 원본/프로젝트 불변을 검증했습니다.


### 두 장을 겹칠 때의 색과 알파

위와 같은 크기·프로필·배치 조건의 RGBA8 PNG 두 장을 서로 다른 영상 트랙에 놓을 수 있습니다. 각 원본에서 색과 알파를 분리하여 필요한 RGB에만 ColorSync를 적용한 뒤, sRGB **인코딩 값**에서 정상 Source Over로 겹칩니다. 선형광 합성 방식이 아니라 프로그램 모니터의 sRGB Canvas 2D와 맞춘 규칙입니다. 한 장만 닿는 영역은 그 PNG의 변환된 픽셀을 그대로 쓰며, 두 장이 모두 투명한 교차 영역은 0으로 저장합니다. 한 장짜리 출력의 숨은 RGB는 이전대로 유지합니다.

`qa/test_srgb_still_browser.cjs`의 두 원본(P3와 sRGB)을 각각 160px 가로·72px 세로 이동한 Chrome 검증에서, 독립적인 부동소수점 Source Over 계산 기준 알파 921,600개와 RGB 표본이 일치했습니다. 별도 Canvas에 두 원본을 보통 합성한 표본 및 실제 프로그램 모니터 표본은 내려받은 PNG의 같은 배경 합성과 채널당 최대 1/255 차이였습니다. ICC는 정확한 Apple sRGB이며, 세 장 및 Multiply는 거절했습니다. 여전히 일반 프로젝트 색공간, 선형광·HDR 합성, 영상 또는 프린트/Adobe 교환을 제공하지 않습니다.
