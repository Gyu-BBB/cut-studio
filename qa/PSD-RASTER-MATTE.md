# XCH-10 부분: PSD 래스터 마스크를 별도 알파 매트로 가져오기

일반 **PSD 레이어 가져오기** 및 **PSD 합성 이미지 가져오기**는 그대로입니다. 새 **PSD 래스터 마스크 가져오기**에서 알림을 확인하면, PSD
픽셀 레이어와 마스크를 각각 PNG 미디어로 추가하고 편집 가능한 별도
트랙으로 배치합니다. 구현은 마스크 픽셀을 대상 이미지에 굽지 않습니다.
대상 클립의 **트랙 매트**에서 연결을 끊거나 다른 PNG 매트로 바꿀 수
있으며 연결을 끊으면 원래 RGB와 알파가 남습니다. 생성한 매트 트랙은
음소거 상태라 연결을 끊어도 화면을 덮지 않습니다. 이는 Photoshop
마스크를 개별 픽셀 단위로 페인팅하는 기능은 아닙니다. PSD 재출력
범위는 아래에 별도로 명시합니다.

[Adobe PSD 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
가 설명하는 레이어 마스크 20바이트 헤더와 사용자 마스크 채널 −2의
아래 범위만 사용합니다. 프로젝트와 문서 크기가 같아야 하고 400만
픽셀 이하여야 합니다. PSD v1/RGB 8비트/일반 픽셀 레이어, 전체
캔버스 크기인 대상 레이어, 캔버스 안의 정수 좌표 마스크 사각형,
마스크 플래그 0, 단순 사용자 마스크가 문서에 정확히 하나인 경우입니다.
마스크 사각형 밖은 파일의 기본값 0 또는 255로 채웁니다. 그 결과는
별도 전체 크기 매트로 저장하므로 가져온 뒤 원래 PSD 마스크 사각형이
별도 메타데이터로 남지는 않습니다. 레이어 자체의
알파를 보존하며 매트가 범위 0–255를 별도로 곱합니다. 지원되지 않는
프로파일·마스크 공간·비활성/반전/밀도/페더/렌더링 마스크·벡터/실제
사용자 채널 −3·문서 전체 마스크·텍스트·스마트 오브젝트는 가져오지
않습니다. 첨부 문서나 외부 참조를 열지 않으며, 이 모드에서 합성
이미지로 조용히 바꾸지 않습니다.

실제 Mac Chrome에서, 자체 제작한 1280×720 일반 PSD의 원본 알파
192와 별도 매트 알파 0/128/255를 가진 두 PNG를 각각 디코딩해서
검사했습니다. 동의를 취소하거나 지원하지 않는 파일을 확인할 때는
미디어를 만들지 않았습니다. 저장·재열기 후 브라우저 미리보기와
다운로드한 PNG의 알파 0/96/192를 확인했으며, 매트만 떼어 내 저장하고
다시 PNG를 받으면 192/192/192였습니다. PSD 내장 합성은 의도적으로
다른 색으로 작성해 레이어 합성을 그 합성에서 가져오지 않는 것도
확인했습니다. 이 양성 예시는 합성 시험 파일이며 Adobe 앱이 만든
원본에서의 범용 마스크 가져오기를 뜻하지 않습니다.

[psd-tools의 고정 MIT 원본 mask-index.psd](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/mask-index.psd)
(SHA-256 0fa601f84afa646472484a21556b6947f89773e9ce9fa172b96b4f37d8846963)
에는 단순 래스터 마스크 외에 별도 문서 전체 마스크 정보가 있습니다.
거절 시 레이어/매트 미디어가 생성되지 않는 것을 실제 브라우저로
확인했습니다. 이 원본은 저장소에 포함하지 않았습니다.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_psd_raster_matte
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PSD_MASK_REAL=/path/to/mask-index.psd \
  node qa/test_psd_raster_matte_browser.cjs
```


## Native raster mask export and round-trip
The explicit **PSD raster mask export** action writes one ordinary Adobe PSD v1 RGB8 layer with 20-byte full-canvas mask geometry, unchanged RGB and original alpha in channels 0/1/2/-1, and independent PNG coverage in channel -2. The matte asset's RGB colors are not part of the alpha mask. The embedded composite is regular opaque RGB over black and checked separately. This opt-in operation does not alter the older raster-only Layered PSD action.

Limited to one visible untransformed, neutral RGBA8 full-canvas raster and one separate muted full-canvas Alpha matte on the selected frame (≤4 million pixels). Source PNGs are untagged or have the exact local sRGB ICC; Adobe document output is tagged sRGB. Other effects, clip transitions, project adjustments, complex color-marked PNGs and luma mattes are refused. Only explicitly registered PNG data are decoded from bounded stdin; no external paths or document payloads.

The same Mac Chrome check now downloads the PSD, independently decodes the embedded composite with FFmpeg, imports the generated file through the strict native mask dialog, proves exact full-source RGBA and exact full-mask bytes after reimport, then saves/reopens and verifies alpha 0/96/192 while masked and 192/192/192 after detaching. Photoshop-host and hidden/profile variants are not certified.


### Positioned mask verification
The Mac suite also imports self-authored PSDs with a rectangle at (310,180) to (970,480) and different 0/128/255 stencil bands. One uses raw data and outside coverage 0, the other uses ZIP and outside coverage 255. It compares the complete imported matte alpha plane against the independently expected placement and default, verifies the complete source RGBA is unchanged, and checks actual PNG export and detachment after save/reopen. A subsequent export stores an equivalent full-canvas mask, not the original rectangular metadata. Relative positions, rectangles crossing the canvas boundary, density, feathering and complex mask structures are still refused.
