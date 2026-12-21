# Final Cut Pro FCPXML 영상 컷 가져오기 (XCH-14)

컷 스튜디오에서 원본 영상을 먼저 현재 프로젝트에 가져온 뒤, **교환 → Final Cut 영상 컷 가져오기**를 선택합니다. `.fcpxml` 파일 또는 `.fcpxmld` 번들의 패키지 내용에서 직접 복사한 `Info.fcpxml` 파일을 고릅니다. 번들 폴더 자체나 번들 안의 다른 파일은 읽지 않습니다. FCP 7 XML(xmeml) 메뉴와는 별개입니다.

- FCPXML 1.9–1.14 표기를 가진 UTF-8 문서의 제한된 부분만 지원합니다. 프로젝트 하나, 기본 스토리라인 하나에 있는 `asset-clip` 영상 컷과 중간/앞 빈 구간(`gap`)만 옮겨 **별도 무음 프로젝트**로 저장합니다. 원래 프로젝트는 그대로 유지합니다.
- 지원하는 해상도와 정수 24/25/30/50/60fps만 허용합니다. `1/25s`와 같은 초 값을 정수 분수로 읽어 시퀀스의 `tcStart`를 배치 위치에서, 자산의 `start`를 소스 위치에서 빼고 전체 프레임 위치를 복원합니다. 반 프레임이나 분수 FPS, 드롭 프레임, 명시된 소스와 시퀀스의 서로 다른 FPS, 범위 밖 값은 반올림하거나 바꾸지 않고 거절합니다. 프로젝트의 지원 해상도와 일반 Rec.709·정사각 프로그레시브 범위 밖도 가져오지 않습니다.
- `original-media` 파일명(또는 오래된 `src`/이름)을 이미 추가한 영상의 고유 이름과 비교합니다. 원본 URL을 열거나 다운로드하거나 자동 파일 연결하지 않습니다. 누락, 동일 이름 충돌, 프록시만 있는 자산은 오류로 알립니다.
- 컴파운드·멀티캠·연결 클립, 추가·비활성 레인, 전환, 영상 효과, 리타이밍, 별도 오디오 컷, 마지막 검은 구간은 조용히 누락하지 않고 가져오기를 중단합니다. 원래 소스의 음성 및 오디오 역할·믹스, 마커와 기타 메타데이터는 모두 제외합니다. 해당 제외는 저장 전 확인창에 표시합니다. 편집 컷 레이블·타임코드 표시 형식과 렌더 설정은 교환하지 않습니다. 최대 1MB, 영상 컷 180개, 30분 범위입니다.
- FCPXML 내보내기, 전체 프로젝트 교환, 실제 Final Cut Pro 앱에서 만든 프로젝트의 왕복 검증은 이번 범위에 포함되지 않습니다. Apple 공식 문서에 맞춘 합성 FCPXML과 독립 Mac Chrome에서 검증했습니다.

공식 참고: [Apple FCPXML 미디어 샘플](https://developer.apple.com/documentation/professional-video-applications/describing-final-cut-pro-items-in-fcpxml), [시간 속성](https://developer.apple.com/documentation/professional-video-applications/timing-attributes), [FCPXML 번들](https://developer.apple.com/documentation/professional-video-applications/fcpxml-bundle-reference), [Final Cut Pro 릴리스 노트](https://support.apple.com/en-us/102825).

## 확인

- `PYTHONDONTWRITEBYTECODE=1 python3 qa/test_fcpxml.py` (9건) 및 기존 XML(5건)·EDL(6건) 테스트를 통과했습니다.
- `CUT_EDL_APP="$PWD" node qa/browser_fcpxml.cjs` (Mac QA 환경의 독립 Chrome 헬퍼 경로를 `CUT_FCP_HELPER`로 변경 가능): 자동 합성 영상을 가져와 잘못된 전환을 먼저 거절한 다음 실제 파일 선택기로 FCPXML 1.14를 가져왔습니다. 음성·마커 제외 경고, 정확한 간격·소스 프레임, 새 프로젝트 저장·재열기, 원래 프로젝트 유지, 영어 메뉴, 네트워크 경로에 대한 요청 없음까지 확인했습니다.
