# XCH-16 · PSB 합성 이미지 가져오기

맥의 **PSD·PSB 합성 이미지 가져오기**에서 Photoshop PSB 버전 2 파일을 선택합니다. [Adobe Photoshop 파일 형식 명세](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)의 64비트 레이어/마스크 구간 길이와 PackBits 행 길이 표를 따릅니다. 입력의 내장 합성 픽셀만 행 단위로 읽어 단일 RGB PNG를 만듭니다. 원본은 고치거나 저장소에 복제하지 않습니다.

- PSB는 RGB 8비트, 불투명 3채널, RAW 또는 PackBits RLE 내장 합성만 지원합니다. 파일 최대 96 MiB, 변마다 최대 8192픽셀, 전체 최대 1200만 픽셀입니다.
- 합성 파일이라도 각 레이어/편집 구조를 가져오지 않는다는 안내를 확인해야 앱에 추가됩니다. 렌더를 위해 레이어 스택이나 외부 연결을 따라가지 않으며 컬러/편집 메타데이터를 복사하지 않습니다.
- 레이어 편집, 알파/추가 채널, 16·32비트, CMYK, ZIP·ZIP-prediction, 형식의 상한에 가까운 문서는 미지원입니다. 선언한 길이가 맞지 않거나 손상된 데이터는 거절합니다. 96 MiB 입력 상한 안에서 받으며 합성 복호화는 행 단위로 진행됩니다. Photoshop 앱의 실제 대형 파일이나 편집 가능한 레이어 왕복은 검증되지 않았습니다.

재현: `PYTHONPATH=. python3 -B -m unittest qa.test_psb_composite`, `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_psb_composite_browser.cjs`, `PYTHONPATH=. python3 -B qa/psd_import_report_check.py`. Chrome에서 독립 9×5 RAW/RLE 파일의 실제 RGB 및 불투명 알파, 동의·취소, 8193픽셀 거절과 파일 생성 없음, 클립 저장·재열기 및 원본 바이트 불변을 확인했습니다. 별도 단위 테스트에서 4097×3 RLE 이미지 전체 픽셀과 잘못된 64비트 길이·행·압축 방식을 검사했습니다.
