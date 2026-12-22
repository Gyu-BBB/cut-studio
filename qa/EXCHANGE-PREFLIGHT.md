# QA-05 — Local exchange preflight

Open **Exchange → Project exchange preflight**, choose Final Cut FCPXML, FCP 7 XML, or CMX3600 EDL, then run. The check invokes the same supported-format validator and serializer as the matching regular export, on the current project and authorized local sources. It reports a format-specific blocker or omission counts without returning serialized XML/EDL, source paths, marker names or title contents, and it creates or downloads no file. Inspect the result before choosing the existing export action. Normal FCP 7 XML export preserves supported named sequence point markers; it reports unsupported marker locations and custom export ranges separately.

The result does not certify interoperability in Premiere, Final Cut, or another external editor. It covers the existing supported subset only; broader interchange, third-party validation, and approval of actual user projects are not assumed.

`node qa/test_exchange_preflight_browser.cjs` on Mac Chrome verifies clean FCPXML, format-specific omissions in all three formats, the two-active-video-track FCPXML blocker, scope wording in English, no paths/payloads in the preflight response and no saved-project or output-file changes. `python3 -B -m unittest qa.test_exchange_preflight qa.test_exchange` verifies sanitization and the existing exchange regression.

### EDL의 소스 오디오와 편집 설정을 따로 표시

CMX3600 EDL은 활성 영상 트랙의 영상 컷과 제한된 디졸브를 담지만
오디오 이벤트나 믹스를 담지 않습니다. 사전점검과 실제 다운로드 직전
확인에는 소스 오디오가 빠지는 영상 컷 수와, 해당 영상 컷의 볼륨·페이드·
오디오 효과 또는 트랙 게인·솔로 설정이 빠지는 컷 수를 별개로 표시합니다.
예를 들어 볼륨 0으로 음소거한 영상은 소스 오디오가 나올 컷으로 세지
않지만, 음소거 설정이 보존되지 않는다는 경고는 표시합니다. 다른 종류의
클립은 기존의 ‘제외되는 다른 클립’으로 보고합니다.

맥 Chrome에서 무음 컷은 경고 없이 점검됐고, 오디오 원본과 트랙 게인이
있는 컷은 두 경고가, 볼륨 0인 영상은 설정 경고만 나왔습니다. 첫 확인을
취소하면 다운로드가 없었고, 다음 확인을 승인하자 실제 EDL의 원본
프레임 3–18 및 레코드 0–15가 정확했고 오디오 이벤트는 없었습니다
(종료 프레임 제외). 원본과 저장된 프로젝트는 수정하지 않았습니다.
대상 편집기에서 음소거가 어떻게 복원되는지나 Adobe 호환성을 시험한
것은 아닙니다.
