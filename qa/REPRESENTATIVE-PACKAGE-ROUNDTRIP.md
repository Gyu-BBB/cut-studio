# QA-01: 대표 편집 프로젝트 왕복 (자체 패키지 부분 검증)

## 무엇을 확인했나

컷 스튜디오 0.59.0에서 서로 다른 Mac Chrome 프로필과 데이터 폴더 2개를 띄우고, 브라우저의 실제 ZIP 다운로드와 가져오기를 사용했습니다. 합성 영상 두 개, 투명 PNG 레이어 및 독립 WAV를 사용한 4트랙·5클립 작업입니다. 별도 WAV에 게인·EQ, 영상 컷에 밝기·채도·포스터화, 다른 시각 트랙에 위치·크기·불투명도를 적용한 PNG 및 편집 가능한 한글 제목을 포함합니다.

| 검수 | 실제 관찰 |
|---|---|
| 소스와 타임라인 | 새 프로젝트/미디어 ID로 교체. 원본 4파일은 바이트 단위 일치. 트랙 순서와 각 컷의 원본 시작·타임라인 위치·길이 및 모든 저장된 속성 보존. |
| 그래픽/효과와 오디오 | 720p ProRes 4444 출력 36프레임 중 3·14·20·27·34번 RGBA 전체를 비교. RGB 허용 최대 1/255, 알파 0/255, 관측 오차 모두 0. 48kHz 스테레오 PCM24 345,600바이트 완전 일치, 421/733/1097Hz 신호 확인. |
| 편집 가능한 복원 | 복원본을 브라우저에서 열고 한글 제목만 편집, 저장, 다시 열고 렌더. 제목 활성 구간 표본의 5,929 픽셀이 변했고, 제목 밖 시간대 3개 프레임과 PCM은 바뀌지 않았습니다. 원본 프로젝트도 그대로였습니다. |
| 제한 경고 | 기본이 아닌 글꼴(Georgia)을 갖는 패키지 내보내기 요청이 HTTP 400과 글꼴 제한 안내로 거절되었습니다. |

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin \
  node qa/test_representative_package_browser.cjs
```

## Kdenlive 프로젝트 이관 제한

맥의 기존 Kdenlive 앱 번들은 메타데이터에서 26.12임을 확인했습니다. [Kdenlive 공식 File Menu 매뉴얼](https://docs.kdenlive.org/en/user_interface/menu/file_menu.html)은 프로젝트 열기에 `.kdenlive`, 타임라인 교환에 OpenTimelineIO를 명시합니다. 이 Cut Studio 버전에는 두 포맷의 가져오기·내보내기 경로가 없습니다. Cut Studio의 EDL·FCP 7 XML·FCPXML은 Kdenlive의 문서화된 직접 왕복 경로로 취급하지 않았고, 확장자 변경이나 Kdenlive 수정으로 우회하지 않았습니다. 이 작업에서는 Kdenlive를 실행하지 않았으므로 실제 가져오기 오류를 관찰했다는 뜻은 아닙니다. 기존 [동일 합성 소스 렌더 대조](KDENLIVE-OUTPUT-COMPARISON.md)는 개별 프로젝트를 각각 만든 시험이며 교환 증거가 아닙니다.

**판정:** 이번 결과는 동일 버전의 자체 ZIP 복원·편집·출력에 대한 부분 근거입니다. 원본 Kdenlive/Adobe 프로젝트, 실제 사용자 작업, 긴 영상, 플러그인·LUT·사용자 글꼴 패키징 및 모든 효과 조합은 검증하지 않았습니다.

## 통합 게이트: 서로 다른 세 가지 자체 작업

```sh
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  nice -n 12 node qa/check_representative_native_projects.cjs
```

각 작업에 별도 Chrome 프로필과 임시 브라우저·서버 저장소를 만들고 순차 실행합니다.
모든 입력은 테스트가 직접 생성한 색상·도형·신호입니다. 기존 프로젝트, 포트,
사용자 파일, 외부 계정 및 다운로드는 사용하지 않습니다.

| 작업 | 검증 | 손실·제한을 보는 지점 |
|---|---|---|
| 여러 트랙이 있는 영상 납품 | 원본 MP4·PNG·WAV와 소스 인점·타임라인·제목·FX·PCM을 대조. 다른 저장소에서 제목 변경 후 저장·재열기·출력. | 패키지에서 WAV만 빼면 UI가 원본 누락을 안내하고 원본 포함 패키지 재저장을 제안. 프로젝트 및 미디어가 하나도 추가되지 않아야 함. 사용자 글꼴은 패키지에 숨겨서 빼지 않고 거부. |
| RGB16 레이어가 있는 아트워크 | 별도 ZIP으로 원본 PSD 바이트를 보존하고, 다른 저장소에서 3개 레이어와 위치·불투명도를 복원. | 일반 ZIP은 RGB16 원본을 포함하지 않음. 대응하지 않는 원본을 넣은 ZIP은 전체 거부. 편집본을 원본 PSD로 내보낼 수 없음. |
| HDR10 마스터와 SDR 편집 사본 | PQ 입력과 SDR 사본을 구분하고 HDR10 ZIP에서 모두 복원. 15개 전체 출력을 원본 패킷·프레임과 대조하고 7개 선택 컷은 원본 프레임 4~10 및 마스터링 메타데이터와 대조. | 일반 ZIP은 HDR10 원본을 포함하지 않음. 입력과 SDR 사본이 일치하지 않으면 전체 거부. 합성 인코드로 검증했으며 카메라 특성이나 임의 장소에서의 무손실 컷은 보증하지 않음. |

이 게이트는 해당 입력의 자체 교환 및 편집 검증이며, 실제 Adobe/Kdenlive 프로젝트
열기·편집·저장이나 임의 구조에 대한 손실 보고가 완성되었다는 뜻은 아닙니다.

## 720p 실촬영 원본으로 같은 편집 흐름을 다시 검증

브라우저끼리 전달하는 4초짜리 자연 관찰 영상으로 테스트를 넓혔습니다.
실촬영 샷 2개를 컷으로 이어 붙이고, 밝기·채도·포스터화 효과, 투명 그래픽,
다시 편집할 수 있는 한글 제목과 독립 오디오 EQ를 조합했습니다. 음원은
배치와 박자를 측정하기 위해 별도로 만든 테스트 신호이며, 촬영 원본의
소리가 보존됐다는 뜻은 아닙니다.

원본 검증은 저장소에 이미 기록한 두 SHA-256과 라이선스에 의존합니다.

| 제공자 | 원본과 라이선스 | 테스트에 사용한 편집 |
|---|---|---|
| Rick Hoppmann | [Cepaea nemoralis Footage](https://commons.wikimedia.org/w/index.php?title=File:Cepaea_nemoralis_Footage.webm&oldid=853186284), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 짧은 구간을 30fps MP4로 변환하고 테스트 신호를 추가 |
| dcz | [A moving caterpillar](https://commons.wikimedia.org/w/index.php?title=File:A_moving_caterpillar.webm&oldid=778567155), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 짧은 구간을 30fps MP4로 변환하고 테스트 신호를 추가 |

입력 디렉터리에 원본을 정확히 각각 snail.webm과 caterpillar.webm이라는
이름으로 준비합니다. 해시가 다르면 실행하지 않습니다. 테스트 실행 중 네트워크로
영상을 받지 않으며 원본, 편집용 변환본, 패키지나 출력 영상을 저장소에 넣지
않습니다. 새 임시 폴더에서 두 편집기 세션을 시작하고 시험 후 정리합니다.

    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_NATIVE_SERIAL=1 \
      CUT_STUDIO_QA_REAL_REEL_DIR="/absolute/path/to/verified-originals" \
      PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_representative_package_browser.cjs

검증 범위는 같은 버전끼리 자체 ZIP을 옮겨 원본 미디어와 편집 구조를 보존하는
것입니다. Adobe/Kdenlive 왕복, 고객 작업물, 장시간 편집이나 여러 제작 환경은
이 시험에 포함되지 않습니다.

컷 스튜디오 0.112.0 실측: 4트랙·5클립, 720p ProRes 4444 총 120프레임.
10·44·70·84·115번의 전체 RGBA 표본은 왕복 전후 오차 0이었고 스테레오
48 kHz PCM24 1,152,000바이트도 같았습니다. 가져온 프로젝트에서 제목만
고쳐 저장하고 다시 열었을 때 제목이 있는 표본의 13,024픽셀이 바뀌었고,
제목 밖의 프레임 표본과 오디오는 그대로였습니다. 누락 파일 및 지원하지
않는 글꼴을 가진 패키지는 거부했습니다. 편집에 등록한 4개 미디어 파일은
다른 프로젝트 ID로 다시 가져온 뒤에도 바이트가 같았습니다.
