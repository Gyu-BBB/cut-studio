# XCH-05 · 제목과 정적 오디오 레벨의 xmeml 교환

* FCP 7 XML의 `generatoritem` / `Text`를 사용합니다. 일반 텍스트·글꼴 이름·글자 크기·정렬·RGB 색과 타임라인 시작·끝을 보존합니다. 글꼴 파일은 복사하거나 자동 설치하지 않습니다. 이 맥에 없는 글꼴은 기존 명시적 대체 흐름을 따릅니다.
* 독립적인 오디오 미디어 클립에 대해 클립 전체의 일정한 선형 볼륨 0–2를 표준 `audiolevels/level`로 보존합니다. 키프레임·구간 한정 레벨·범위 초과 값은 적용하지 않고 알려 줍니다. 활성 영상 원음, 분리 원음 편집, 트랙 믹스·솔로의 완전 왕복은 지원하지 않습니다.
* 지원하지 않는 제목 위치·글꼴 형태·색상 알파·추가 매개변수·생성기·영상 효과·비활성 클립 등을 확인 창에서 별도 항목으로 표시합니다. 원본 프로젝트는 덮어쓰지 않으며 참조 파일 경로는 이미 가져온 자료를 찾는 이름 힌트 외에 사용하지 않습니다.
* [Apple xmeml 텍스트 생성기 예제](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Applications/Applications.html), [Apple 오디오 선형 값 설명](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Topics/Topics.html), [Blender Studio의 실제 XML 오디오 매핑 기록](https://studio.blender.org/blog/opentimelineio-in-blender/).

검증: `python3 -B -m unittest qa.test_exchange`, `PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_xmeml_titles_effects_browser.cjs`. Mac Chrome에서 문서 구조를 따른 합성 파일을 실제 업로드해 한글/영문 + 특수문자 및 줄바꿈, 다섯 제목 필드, 독립 WAV의 0.42 볼륨과 프레임 위치, 미지원 세 항목 확인 창을 대조했습니다. XML 다운로드 후 재가져오기와 원래 프로젝트 바이트 보존을 검증했습니다. Adobe Premiere나 Final Cut Pro의 자체 앱에서 열어 본 검증은 별도입니다. 이식 가능한 제목 디자인이나 모든 효과를 보존한다는 뜻은 아닙니다.
