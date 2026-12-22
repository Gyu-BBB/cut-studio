# XCH-16 · PSB 합성 이미지 가져오기

맥의 **PSD·PSB 합성 이미지 가져오기**에서 Photoshop PSB 버전 2 파일을 선택합니다. [Adobe Photoshop 파일 형식 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)의 64비트 레이어/마스크 구간 길이와 PackBits 행 길이 표를 따릅니다. 입력의 내장 합성 픽셀만 행 단위로 읽어 단일 RGB PNG를 만듭니다. 원본은 고치거나 저장소에 복제하지 않습니다.

- PSB는 RGB 8비트, 불투명 3채널, RAW 또는 PackBits RLE 내장 합성만 지원합니다. 파일 최대 96 MiB, 변마다 최대 8192픽셀, 전체 최대 1800만 픽셀입니다.
- 합성 파일이라도 각 레이어/편집 구조를 가져오지 않는다는 안내를 확인해야 앱에 추가됩니다. 렌더를 위해 레이어 스택이나 외부 연결을 따라가지 않으며 컬러/편집 메타데이터를 복사하지 않습니다.
- 레이어 편집, 알파/추가 채널, 16·32비트, CMYK, ZIP·ZIP-prediction, 형식의 상한에 가까운 문서는 미지원입니다. 선언한 길이가 맞지 않거나 손상된 데이터는 거절합니다. 96 MiB 입력 상한 안에서 받으며 합성 복호화는 행 단위로 진행됩니다. Photoshop 앱의 실제 대형 파일이나 편집 가능한 레이어 왕복은 검증되지 않았습니다.

재현: `PYTHONPATH=. python3 -B -m unittest qa.test_psb_composite`, `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_psb_composite_browser.cjs`, `PYTHONPATH=. python3 -B qa/psd_import_report_check.py`. Chrome에서 독립 9×5 RAW/RLE 파일의 실제 RGB 및 불투명 알파, 동의·취소, 8193픽셀 거절과 파일 생성 없음, 클립 저장·재열기 및 원본 바이트 불변을 확인했습니다. 별도 단위 테스트에서 4097×3 RLE 이미지 전체 픽셀과 잘못된 64비트 길이·행·압축 방식을 검사했습니다.

### 실제 외부 문서 검증 및 레이어 레코드 경고

[Adobe PSB 형식 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)의 PSB 64비트 레이어 정보/채널 길이에 맞춰, 기본 레이어 정보에서 최대 512개 레코드를 확인합니다. 이 값에는 그룹 구분자 등 편집 불가능한 레코드가 포함될 수 있고, 대체 레이어 정보는 세지 않습니다. 따라서 **원본 레이어 레코드**로만 표시합니다. 길이·서명·채널 범위·정렬 바이트 이상 또는 해당 정보가 없을 때는 개수를 알 수 없다고 표시합니다. 이 검사는 레이어 픽셀을 읽거나 합성 이미지 가져오기 허용 여부를 바꾸지 않습니다.

다음 선택 테스트는 [psd-tools의 MIT 테스트 규칙](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/docs/contributing.rst)에 따라 제공된 [실제 PSB 파일](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/2layers.psb)을 임시 폴더에만 받습니다. 버전과 SHA-256을 고정했습니다. 저장소에는 바이너리를 넣지 않습니다.

```sh
fixture="$(mktemp -d)/2layers.psb"
curl -fsSL 'https://raw.githubusercontent.com/psd-tools/psd-tools/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/2layers.psb' -o "$fixture"
CUT_STUDIO_PSB_FIXTURE="$fixture" CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psb_composite_browser.cjs
```

Mac Chrome에서 이 101×55px RGB8/RLE 문서의 레코드 2개가 표시되고, 취소하면 미디어에 아무것도 추가되지 않음을 확인했습니다. 합성으로 명시적으로 가져왔을 때만 미디어에 한 장이 추가됐으며, FFmpeg로 디코딩한 5,555픽셀의 RGB가 macOS `sips`의 독립 출력과 완전히 같았습니다. 원본 PSB 바이트는 그대로였습니다. 이 확인은 PSB의 레이어 편집, 알파·프로파일 보존, 점진 로드 또는 전체 대형 문서 지원을 뜻하지 않습니다.

### 26바이트 사전 검사와 1,800만 픽셀 한도

브라우저는 PSB를 선택하면 먼저 파일 헤더 26바이트만 검사 API로
보냅니다. 파일 크기, 변 길이, 전체 픽셀 수, 채널·정밀도·색 형식이
허용 범위를 넘으면 문서 크기와 이유를 표시하고 본문 업로드를
시작하지 않습니다. 이 단계는 레이어 수나 내장 합성의 존재를
확인하지 않으며 가져오기 승인도 아닙니다. 형식의 최대 치수와
컷 스튜디오의 한도는 다릅니다. 96 MiB / 8192px / 1800만
픽셀 한도는 서버에서도 확인합니다.

허용 범위의 파일은 기존 최대 96 MiB 수신 경로와 행 단위 RAW/RLE
합성 디코더를 사용합니다. 1,200만 픽셀보다 큰 입력은 합성 전
확인창에 픽셀만 RGBA로 펴는 데 필요한 메모리 추정치를 따로 표시합니다.
추정치는 앱 전체의 메모리 사용량을 뜻하지 않습니다. 확인을 거친
합성 PNG는 한 장만 추가됩니다. 원본 파일의 점진 레이어 로드 또는
개별 편집 레이어 보존은 여전히 구현하지 않았습니다.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psb_large_preflight_browser.cjs`는
실제로 스펙에 맞는 합성 RLE 원본 두 편을 생성합니다. 5000×3000
(1,500만 픽셀)은 취소 시 추가되지 않고 승인 후 PNG 한 장의
정확한 크기와 다섯 위치의 RGB·불투명 알파가 Chrome에서 확인됩니다.
6200×4000 (2,480만 픽셀)은 26바이트 헤더 요청 한 번만 발생하고
전체 가져오기 요청을 만들지 않으며, 치수와 약 95 MiB 픽셀 메모리
추정치를 보여줍니다. 기존 고정 MIT 2레이어 PSB 파일과 5,555
픽셀 독립 macOS 비교도 유지됩니다.

For the separate, opt-in and much narrower editable pixel-layer route, see
[PSB editable raster layers](PSB-EDITABLE-LAYERS.md). The limits and behavior
on this page apply only to the composite import.
