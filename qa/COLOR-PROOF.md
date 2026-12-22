# COL-11 · 원본 ICC와 sRGB 프루프

미디어의 소스 모니터에서 **원본 ICC · sRGB 프루프**를 열고 버튼을 누르면, 내장 ICC가 이 Mac의 알려진 sRGB/Display P3 프로필과 정확히 같은지 확인합니다. Display P3는 Apple ColorSync의 상대 색도계 변환으로 별도 sRGB PNG 프루프를 만들어 표시합니다. 이미 sRGB라면 원래 색 값은 그대로 비교합니다. 두 경우 프루프 PNG에 이 Mac의 정확한 sRGB ICC를 넣습니다. ColorSync가 sRGB 출력에 표준 sRGB 신호만 기록하면, 표본 값을 바꾸지 않고 변환에 지정했던 동일한 프로필을 포함합니다.

소스 파일의 내용, 프로젝트 작업 색공간, 타임라인 처리와 내보내기는 바뀌지 않습니다. 프루프는 실제 내보내기 내용이 아닙니다. 변당 최대 2048px 및 8MiB의 비인터레이스 불투명 8비트 RGB PNG만 지원하고, 미지 ICC·ICC 없는 파일·상충 신호·알파·HDR·CMYK는 이 소스 PNG 경로에서 색을 가정하지 않고 거부합니다. 별도의 CMYK TIFF 프루프는 아래를 참고하세요.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_color_proof_browser.cjs
```

Mac Chrome 실제 프루프에서 Apple Display P3와 sRGB ICC를 포함한 합성 RGB 패치를 사용합니다. Display P3 다섯 패치의 FFmpeg 디코딩 결과는 [W3C CSS Color 4](https://www.w3.org/TR/css-color-4/#color-conversion-code)의 D65 Display P3→XYZ→sRGB 수식으로 계산한 값과 채널당 2/255 이하였습니다. Chrome 프루프 픽셀과 디코딩된 PNG 표본이 맞고, 삽입된 sRGB ICC를 macOS에서 추출해 원본 프로필 바이트와 대조했습니다. sRGB→sRGB 픽셀 동일, 네 가지 미지원 입력 차단, 원본과 미디어·렌더 산출물 불변을 확인했습니다.

**아직 미지원:** 프로젝트 전역 작업 색공간, 색관리된 영상/PSD 내보내기, 범용 CMYK 및 인쇄 프로필/용지 교정, Adobe 앱·고심도 왕복 및 실제 디스플레이 물리 캘리브레이션.

### 독립 파일 검사: CMYK TIFF

미디어 패널의 **CMYK TIFF 색상 프루프**에서 파일을 고르면 타임라인이나 미디어에 넣지 않고 sRGB 이미지로만 볼 수 있습니다. 이 Mac 설치본의 Generic CMYK ICC와 바이트 단위로 동일한 프로필만 받습니다. ColorSync의 상대 색도계 변환이며 인쇄기·종이색이나 실제 인쇄를 흉내 내는 기능은 아닙니다.

지원 범위는 [TIFF 6.0 분판 형식](https://www.itu.int/itudoc/itu-t/com16/tiff-fx/docs/tiff6.pdf#page=70) 중 비압축 단일 IFD/스트립, 정방향, 4개 잉크의 8비트 CMYK 픽셀입니다. 최대 8 MiB, 변당 2048픽셀입니다. 색에 영향을 줄 수 있는 추가 태그, CMYK가 아닌 잉크, 다른 프로필, 데이터 영역의 겹침은 거부합니다. 변환기는 검사한 픽셀과 검증한 ICC로 새로 작성한 최소 TIFF만 임시 폴더에서 처리하며, 프로젝트/미디어/내보내기 파일을 만들지 않습니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_cmyk_proof_browser.cjs
```

QA는 Mac에서 제공된 실제 Generic CMYK ICC(SHA-256 고정)를 포함하는 CMYK 픽셀 램프를 생성합니다. macOS 또한 이를 4채널 CMYK로 읽으며, Mac Chrome의 별도 파일 프루프가 만든 sRGB의 8가지 패치가 [Little CMS](https://github.com/mm2/Little-CMS)의 독립 상대 색도계 결과와 채널당 최대 2/255 차이였습니다. 프루프에 포함된 ICC는 Mac sRGB ICC 바이트와 동일하고, 브라우저 픽셀도 디코딩 PNG와 동일했습니다. 7가지 미지원/손상 입력은 차단되고 원본·프로젝트·미디어·출력 파일은 그대로였습니다. Little CMS는 이 테스트의 비교 기준이며 제품 실행 의존성이 아닙니다.
