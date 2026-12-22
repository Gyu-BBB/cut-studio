# 같은 원본의 컷 스튜디오·Kdenlive 720p 편집 렌더 대조

맥 미니 M1에서 컷 스튜디오 0.29.0 (`b3db548`)과 기존 공식 Kdenlive 26.12.0 Apple Silicon 번들을 비교했습니다. 소스 MP4 두 개를 실행마다 새로 합성하고 두 프로그램에 **같은 파일**을 줍니다. 작업은 회색 클립 중간 분할, 오른쪽 구간 밝기 +25%, 파란 클립 이어 배치, 음성 유지입니다. 프로젝트를 합성 XML/앱 API로 준비하여 편집 결과를 비교했습니다. 사용자가 있는 Kdenlive 창이나 실제 프로젝트는 열지 않았습니다.

| 확인 지점 | 컷 스튜디오 | Kdenlive |
| --- | --- | --- |
| 타임라인 구간 | 0–14, 15–29, 30–59프레임 | 0–14, 15–29, 30–59프레임 |
| MP4 | H.264/AAC, 1280×720, 30fps, 디코딩 60프레임 | 동일 |
| 세 구간 중앙 RGB | (94,94,94) / (117,117,117) / (0,0,253) | (94,94,94) / (122,122,122) / (0,13,255) |
| 두 원본 음성 | 421Hz·733Hz 각 구간에서 검출; 다른 원본 신호 상한 미만 | 동일 |
| 처리 과정 관찰 1회 | 이미 실행된 로컬 API 요청→완료 약 455ms | 공식 앱 오프스크린 프로세스 시작→렌더 종료 약 4,917ms |

프레임 60장의 중앙 픽셀을 각각 확인했습니다. Kdenlive의 클립 인텐시티 125%와 컷 스튜디오의 밝기 +25%는 같은 편집 의도를 검증하는 설정이며 수학적 보정이나 색 변환이 일치하는 것은 아닙니다. 따라서 동일 픽셀 출력을 주장하지 않습니다. 두 시간은 시작 조건이 달라 **속도 우열 비교가 아닙니다**. Kdenlive UI를 클릭하지 않았으며 별도의 Cut Studio Chrome 작업 흐름 측정과 대조해 앱 간 조작 편의·지연·스크럽을 입증할 수 없습니다. 긴 영상·4K, 다양한 색공간, 실사용 프로젝트도 검증 범위 밖입니다.

## 다시 실행

macOS에서 기존 공식 Kdenlive 번들과 **내용이 비어 있는 합성 테스트용** Kdenlive 템플릿만 사용합니다. 기본 경로는 지정하지 않으므로 임의 프로젝트나 사용자 Kdenlive 설정을 찾지 않습니다.

```sh
python3 -B qa/benchmark_kdenlive_output.py \
  --kdenlive /path/to/kdenlive.app/Contents/MacOS/kdenlive \
  --template /path/to/empty-synthetic-horizontal.kdenlive
```

이미 설치된 FFmpeg/ffprobe가 필요합니다. Kdenlive를 오프스크린에서 `--verify-file`과 `--render`로 실행하며 HOME, XDG 및 설정 파일은 임시 폴더로 지정합니다. macOS 샌드박스가 지정 임시 경로 외 쓰기와 모든 네트워크 접근을 거부합니다. 컷 스튜디오도 임시 데이터 폴더와 별도 로컬 포트를 사용합니다. 합성 소스와 렌더는 작업이 끝나면 제거됩니다.

### 정적 회색조 효과 프리셋 왕복

설치된 Kdenlive의 stock `greyscale.xml`은 `greyscale` 효과에 조절
항목을 제공하지 않습니다. [MLT 프레임워크](https://www.mltframework.org/docs/framework/)에서도
이 고정 서비스를 사용합니다. 컷 스튜디오는 Save Effect Stack XML에서
추가 속성이 없는 `greyscale` 행만 기존 회색조 효과로 변환하며, 같은 행으로
내보냅니다. 알 수 없는 매개변수·꺼진 효과를 임의로 생략하지 않습니다.
다른 서비스 `grayscale`이나 밝기 제어 `brightness`·`avfilter.eq`의
대체 매핑은 아닙니다.

격리된 Mac Chrome에서 stock 행 가져오기·취소·승인, 저장·재열기,
브라우저 실제 다운로드·재가져오기를 확인했습니다. 생성한 SDR Rec.709
색·중성 12패치의 중심에서 실제 MP4와 설치된 stock MLT의 무손실 출력을
비교했습니다. 모두 R=G=B이고 관측 최대 차이는 1/255였습니다(허용 2/255).
색 보정을 적용하지 않은 stock 대조군은 8개 유채색 패치에서 채도 차이가
남았습니다. 이 검증은 정적 SDR 영상 1프레임이며, 다른 색공간·투명도,
효과 조합 전체 및 Kdenlive GUI 프로젝트 읽기/쓰기는 증명하지 않습니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/absolute/kdenlive.app \
  node qa/test_kdenlive_greyscale_browser.cjs
python3 -B -m unittest qa.test_kdenlive_effect_stack
```
